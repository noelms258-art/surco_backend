import unittest
from decimal import Decimal
from unittest.mock import patch

from app.services import plan_abonado_service as servicio


class PlanAbonadoTest(unittest.TestCase):
    def guardar(self, meses):
        with patch.object(servicio, "get_db_connection") as db, patch.object(
            servicio, "obtener_mes_cierre", return_value=6
        ):
            conn = db.return_value
            cursor = conn.cursor.return_value
            cursor.fetchone.side_effect = [
                None, {"cod_abonado": 1},
                dict(ud_med_p="kg", macro_n=Decimal("0.20"), macro_ph=0, macro_k=0, macro_ca=0,
                     micro_fe=0, micro_zn=0, micro_mn=0, micro_cu=0),
            ]
            respuesta, estado = servicio.insert_plan_abonado_service(
                {"codCampo": 1, "meses": meses}
            )
            self.assertEqual(estado, 201, respuesta)
            conn.commit.assert_called_once()
            self.avisos = respuesta["avisos"]
            self.filas = []
            for llamada in cursor.execute.call_args_list:
                sql = llamada.args[0]
                if "INSERT INTO Plan_Abonado" in sql:
                    self.assertEqual(sql.count("%s"), len(llamada.args[1]))
                    self.filas.append(llamada.args[1])
            return [(args[3], args[7]) for sql, args in (
                llamada.args for llamada in cursor.execute.call_args_list
                if "INSERT INTO Plan_Abonado" in llamada.args[0]
            )]

    def test_primer_mes_manual(self):
        self.assertEqual(self.guardar({"Julio": {"nutrientes": {"nitrogeno": 1}}}), [(7, 1)])

    def test_no_arrastra_aportes_del_mes_anterior(self):
        meses = {
            "Julio": {"productos": [{"codProd": 1, "cant": 10}]},
            "Agosto": {"nutrientes": {"nitrogeno": 1}},
        }
        self.assertEqual(self.guardar(meses), [(7, 2), (8, 1)])

    def test_decimales_mixtos(self):
        for separador in (",", "."):
            with self.subTest(separador=separador):
                meses = {
                    "Julio": {
                        "productos": [{"codProd": 1, "cant": " 10" + separador + "5 "}],
                        "nutrientes": {"nitrogeno": "1" + separador + "5", "calcio": ""},
                    },
                    "Agosto": {"nutrientes": {"nitrogeno": "0", "zinc": None}},
                    "Septiembre": {"nutrientes": {"nitrogeno": "3,2"}},
                }
                self.assertEqual(self.guardar(meses), [(7, Decimal("1.5")), (8, 0), (9, Decimal("3.2"))])

    @patch.object(servicio, "get_db_connection")
    def test_rechaza_antes_de_borrar(self, db):
        for valor in ("-1", "abc", "NaN", "Infinity", "1.2,3", True, "0", "", None):
            muestras = [{"productos": [{"codProd": 1, "cant": valor}]}]
            if valor not in ("0", "", None):
                muestras.append({"nutrientes": {"nitrogeno": valor}})
            for mes in muestras:
                with self.subTest(mes=mes):
                    meses = {"Julio": {"nutrientes": {"zinc": 1}}, "Agosto": mes}
                    respuesta, estado = servicio.insert_plan_abonado_service({"meses": meses})
                    self.assertEqual(estado, 400)
                    self.assertIn("Agosto", respuesta["error"])
                    db.assert_not_called()

    def test_objetivo_independiente_y_exceso(self):
        mes = {"productos": [{"codProd": 1, "cant": "10"}],
               "nutrientes": {"nitrogeno": "0", "fosforo": "4"}}
        self.assertEqual(self.guardar({"Julio": mes}), [(7, 0)])
        self.assertEqual(self.filas[0][14:17], (4, 0, None))
        self.assertEqual(len(self.avisos), 1)
        mes["nutrientes"]["nitrogeno"] = "40"
        for cantidad in ("10", "20"):
            mes["productos"][0]["cant"] = cantidad
            self.assertEqual(self.guardar({"Julio": mes}), [(7, 40)])
            self.assertFalse(self.avisos)
        mes["productos"].clear()
        self.assertEqual(self.guardar({"Julio": mes}), [(7, 40)])

    def test_editar_dos_veces_y_quitar_producto(self):
        mes = {"productos": [{"codProd": 1, "cant": "10"}], "nutrientes": {"zinc": "5"}}
        for cantidad in (10, 10, 20):
            mes["productos"][0]["cant"] = cantidad
            self.assertEqual(self.guardar({"Julio": mes}), [(7, cantidad // 5)])
            fila = self.filas[0]
            self.assertIsNone(fila[15])
            row = dict(zip(servicio.COLUMNAS, fila[6:14]))
            row.update({k + "_manual": v for k, v in zip(servicio.COLUMNAS, fila[14:])})
            row.update(mes="Julio", objetivos_separados=True)
            with patch.object(servicio, "get_db_connection") as db, patch.object(
                servicio, "obtener_mes_cierre", return_value=6
            ):
                cur = db.return_value.cursor.return_value
                cur.fetchall.side_effect = [[row], [dict(mes="Julio", cod_producto=1,
                                                         nom_producto="Abono", cantidad=cantidad)]]
                datos = servicio.get_plan_abonado_service(1)["Julio"]
                self.assertEqual(datos["nutrientes"]["nitrogeno"], cantidad // 5)
                mes = {"productos": datos["productos"], "nutrientes": datos["nutrientesManuales"]}
        mes["productos"].clear()
        self.assertEqual(self.guardar({"Julio": mes}), [(7, 0)])
        self.assertEqual(self.filas[0][11], 5)

    def test_historico_conserva_total(self):
        with patch.object(servicio, "get_db_connection") as db, patch.object(
            servicio, "obtener_mes_cierre", return_value=6
        ):
            row = dict.fromkeys(servicio.COLUMNAS, 0)
            row.update(mes="Julio", macro_n=40, objetivos_separados=False)
            db.return_value.cursor.return_value.fetchall.side_effect = [[row], []]
            datos = servicio.get_plan_abonado_service(1)["Julio"]
            self.assertTrue(datos["historico"])
            self.assertEqual(datos["nutrientesManuales"]["nitrogeno"], 40)

    @patch.object(servicio, "datetime")
    def test_inicio_campana(self, reloj):
        reloj.now.return_value.year = 2026
        reloj.now.return_value.month = 2
        self.assertEqual(servicio._inicio_campana(6), 2025)
        self.assertEqual(servicio._inicio_campana(12), 2026)
        reloj.now.return_value.month = 7
        self.assertEqual(servicio._inicio_campana(6), 2026)

    def test_rollback_conserva_plan_y_productos_del_propietario(self):
        import sqlite3
        from contextlib import redirect_stderr, redirect_stdout
        from io import StringIO
        from unittest.mock import Mock

        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        columnas = ", ".join(servicio.COLUMNAS)
        manuales = ", ".join(c + "_manual" for c in servicio.COLUMNAS)
        db.executescript(f"""
            CREATE TABLE plan_abonado (cod_abonado, cod_campo, ejercicio, mes,
                cod_producto, cant_abonado, {columnas}, {manuales}, objetivos_separados);
            CREATE TABLE productos_plan (cod_abonado, cod_campo, cod_producto,
                mes, ejercicio, cantidad CHECK (cantidad < 50));
            CREATE TABLE medidas (cod_ud_med, ud_medida);
            CREATE TABLE productos (cod_producto, ud_med_p DEFAULT 'kg', cod_ud_densidad, {columnas});
            INSERT INTO productos (cod_producto, macro_n) VALUES (9, 1);
            INSERT INTO plan_abonado (cod_abonado, cod_campo, ejercicio, mes, macro_n)
                VALUES (5, 10, 2026, 7, 40);
            INSERT INTO productos_plan VALUES (5, 10, 9, 7, 2026, 15);
        """)
        cur = db.cursor()
        cursor = Mock(wraps=cur)
        conn = Mock(wraps=db)
        conn.cursor.return_value = cursor
        conn.close.return_value = None  # Mantener la BD en memoria para comprobar las filas.

        def ejecutar(sql, params):
            valores = [float(v) if isinstance(v, Decimal) else v for v in params]
            return cur.execute(sql.replace("%s", "?"), valores)

        cursor.execute.side_effect = ejecutar
        datos = {"codCampo": 10, "meses": {"Julio": {
            "nutrientes": {"nitrogeno": "60"}, "productos": [{"codProd": 9, "cant": "55"}]
        }}}
        with patch.object(servicio, "get_db_connection", return_value=conn),                 patch.object(servicio, "obtener_mes_cierre", return_value=6),                 patch.object(servicio, "_inicio_campana", return_value=2026),                 redirect_stderr(StringIO()), redirect_stdout(StringIO()):
            respuesta, estado = servicio.insert_plan_abonado_service(datos)
        self.assertEqual(estado, 500)
        self.assertIn("CHECK constraint failed", respuesta["error"])
        conn.rollback.assert_called_once()
        conn.commit.assert_not_called()
        self.assertEqual([r[0] for r in db.execute("SELECT macro_n FROM plan_abonado")], [40])
        self.assertEqual([r[0] for r in db.execute("SELECT cantidad FROM productos_plan")], [15])
