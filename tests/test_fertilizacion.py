import unittest
from decimal import Decimal
from unittest.mock import patch

from app.services import fertilizacion_service as servicio


class FertilizacionTest(unittest.TestCase):
    def setUp(self):
        db = patch.object(servicio, "get_db_connection")
        self.addCleanup(db.stop)
        self.conn = db.start().return_value
        self.cur = self.conn.__enter__.return_value.cursor.return_value.__enter__.return_value
        self.cur.rowcount = 1
        self.cur.fetchall.side_effect = [
            [{"cod_fruta": i, "superficie": 5} for i in (3, 4)],
            [{"cod_ud_med": i, "ud_medida": u} for i, u in enumerate(["kg", "kg/ha"], 1)],
        ]
        self.producto = {"nom_producto": "Abono", "ud_med_p": "Kilos"}
        self.form = dict(campo=1, idSolicitud="prueba123456", inicio="2026-12-27", fin="2026-12-28",
                         areas={"3": "1,5", "4": "0,5"}, practicas=[], declara=False,
                         gestion=False, tipo="1", metodo="1",
                         productos=[dict(codGasto=i, codProd=7, cantidad="2,5", material="14")
                                    for i in (2, 1)])

    def test_riego_sin_consumo(self):
        datos = dict(campo=1, idSolicitud="riego123456", inicio="2026-12-27", fin="2026-12-28",
                     areas={"3": "1,5", "4": "0,5"}, sistema="6", agua="12,5", unidad="L")
        self.cur.fetchall.side_effect = [
            [{"cod_fruta": i, "superficie": 5} for i in (3, 4)],
            [{"cod_ud_med": 17, "ud_medida": "L"}],
        ]
        self.cur.fetchone.side_effect = [{"cod_actuacion": 10}, {"cod_sistema_riego": "6"}, 1]
        self.assertEqual(servicio.insert_riego_service(datos, 8)["codActuacion"], 10)
        llamadas = [(c.args[0], c.args[1] if len(c.args) > 1 else ()) for c in self.cur.execute.call_args_list]
        self.assertEqual([args[4] for sql, args in llamadas if "INSERT INTO actuaciones " in sql], ["RIEGO"])
        self.assertEqual([args for sql, args in llamadas if "INSERT INTO riegos" in sql],
                         [(10, "6", Decimal("12.5"), 17)])
        self.assertFalse(any("gastos_productos" in sql or "INSERT INTO tratamientos" in sql
                             for sql, _ in llamadas))

    def test_fertirriego_una_actuacion_y_un_consumo(self):
        self.form.update(metodo="6", sistema="6", agua="15", unidad="m³", nitrico="0", fosforo="0,1")
        self.form["productos"] = self.form["productos"][:1]
        self.cur.fetchall.side_effect = [
            [{"cod_fruta": i, "superficie": 5} for i in (3, 4)],
            [{"cod_ud_med": i, "ud_medida": u} for i, u in enumerate(["kg", "kg/ha", "m³"], 1)],
        ]
        self.cur.fetchone.side_effect = [{"cod_actuacion": 10}, 1, 1, {"cod_sistema_riego": "6"}, 1, {"cod_fertilizacion": 11},
                                         1, self.producto, {"cod_fertilizacion_producto": 12}]
        servicio.insert_fertilizacion_service(self.form, 8)
        def params(texto):
            return [c.args[1] for c in self.cur.execute.call_args_list if texto in c.args[0]]
        self.assertEqual([p[4] for p in params("INSERT INTO actuaciones ")], ["FERTIRRIGACION"])
        self.assertEqual([p[0] for p in params("INSERT INTO riegos")], [10])
        self.assertEqual([p[0] for p in params("INSERT INTO fertilizaciones\n")], [10])
        self.assertEqual(len(params("UPDATE gastos_productos")), 1)
        self.assertEqual(len(params("INSERT INTO tratamientos")), 1)

    def test_una_linea_por_compra_no_por_cultivo(self):
        self.cur.fetchone.side_effect = [
            {"cod_actuacion": 10}, 1, 1, {"cod_fertilizacion": 11},
            1, self.producto, {"cod_fertilizacion_producto": 12},
            1, self.producto, {"cod_fertilizacion_producto": 13},
        ]
        resultado = servicio.insert_fertilizacion_service(self.form, 8)
        self.assertEqual(resultado["tratamientos"], 2)
        lineas = [c.args[1] for c in self.cur.execute.call_args_list
                  if "INSERT INTO tratamientos" in c.args[0]]
        self.assertEqual([x[:5] for x in lineas],
                         [(12, 7, 1, Decimal("2.5"), 1), (13, 7, 2, Decimal("2.5"), 1)])
        self.assertEqual(lineas[0][7:11], (12, 2026, 8, Decimal("1.25")))
        self.conn.__exit__.assert_called_once_with(None, None, None)

    def test_reintento_no_consume(self):
        def respuesta():
            if "SELECT cod_actuacion, huella_solicitud" in self.cur.execute.call_args.args[0]:
                huella = self.cur.execute.call_args_list[-2].args[1][-1]
                return {"cod_actuacion": 10, "huella_solicitud": huella}
            return None
        self.cur.fetchone.side_effect = respuesta
        self.assertTrue(servicio.insert_fertilizacion_service(self.form, 8)["repetida"])
        self.assertFalse(any("UPDATE gastos_productos" in c.args[0] for c in self.cur.execute.call_args_list))

    def test_sin_stock_revierte(self):
        self.cur.fetchone.side_effect = [{"cod_actuacion": 1}, 1, 1, {"cod_fertilizacion": 2}, 1]
        self.cur.rowcount = 0
        with self.assertRaisesRegex(ValueError, "existencias"):
            servicio.insert_fertilizacion_service(self.form, 8)
        self.assertIs(self.conn.__exit__.call_args.args[0], ValueError)

    def test_lote_comparte_transaccion_y_campo(self):
        segunda = dict(self.form, idSolicitud="prueba654321", campo=99)
        with patch.object(servicio, "_insertar", return_value={"ok": True}) as insertar:
            resultado = servicio.insert_fertilizacion_service(
                {"campo": 1, "fertilizaciones": [self.form, segunda]}, 8)
        self.assertEqual(len(resultado["resultados"]), 2)
        for llamada in insertar.call_args_list:
            self.assertIs(llamada.args[0], self.cur)
            self.assertEqual(llamada.args[1]["campo"], 1)
        self.conn.__exit__.assert_called_once_with(None, None, None)

    def test_lote_revierte_si_falla_segunda(self):
        segunda = dict(self.form, idSolicitud="prueba654321")
        with patch.object(servicio, "_insertar", side_effect=[{"ok": True}, ValueError("sin saldo")]):
            with self.assertRaisesRegex(ValueError, "Fertilización 2: sin saldo"):
                servicio.insert_fertilizacion_service(
                    {"campo": 1, "fertilizaciones": [self.form, segunda]}, 8)
        self.assertIs(self.conn.__exit__.call_args.args[0], ValueError)

    def test_abonado_verde_no_genera_consumo(self):
        self.cur.fetchone.side_effect = [{"cod_actuacion": 1}, {"cod_fertilizacion": 2}, 1]
        self.form.update(practicas=["20"], declara=True, productos=[], tipo=None, metodo=None)
        self.assertEqual(servicio.insert_fertilizacion_service(self.form, 8)["tratamientos"], 0)
        self.assertFalse(any("UPDATE gastos_productos" in c.args[0] for c in self.cur.execute.call_args_list))
