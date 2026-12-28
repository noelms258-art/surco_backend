import sqlite3
import unittest
from contextlib import nullcontext
from datetime import datetime, date
from unittest.mock import patch

from app.services import cumplimiento_service as servicio


class CumplimientoTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE explotaciones(cod_campo,mes_cierre);
            INSERT INTO explotaciones VALUES(1,6);
            CREATE TABLE plan_abonado(cod_campo,mes,ejercicio,macro_n,macro_k,macro_ph,macro_ca,
                micro_fe,micro_zn,micro_mn,micro_cu);
            INSERT INTO plan_abonado(cod_campo,mes,ejercicio,macro_n) VALUES (1,2,2026,40);
            CREATE TABLE medidas(cod_ud_med,ud_medida);
            INSERT INTO medidas VALUES (1,'kg/L');
            CREATE TABLE productos(cod_producto,nom_producto,ud_med_p,densidad,cod_ud_densidad,
                macro_n,macro_k,macro_ph,macro_ca,micro_fe,micro_zn,micro_mn,micro_cu);
            INSERT INTO productos(cod_producto,nom_producto,ud_med_p,macro_n) VALUES
                (1,'Abono','Kilos',0.2),(2,'Fito','L',NULL);
            CREATE TABLE tratamientos(cod_campo,cod_producto,cant_trata,fec_trata);
            INSERT INTO tratamientos VALUES (1,1,30,'2026-02-01'),(1,2,40,'2026-02-02'),
                (1,1,100,'2025-06-30'),(1,1,100,'2026-02-20'),(2,1,25,'2026-02-01');
            CREATE TABLE productos_plan(cod_campo,cod_producto,cantidad,mes,ejercicio);
            INSERT INTO productos_plan VALUES(1,1,50,2,2026),(1,1,50,2,2026);
        """)
        reloj = self.enterContext(patch.object(servicio, "datetime"))
        reloj.now.return_value = datetime(2026, 2, 15)
        self.enterContext(patch.object(servicio, "get_db_connection", return_value=nullcontext(self)))

    def cursor(self):
        return nullcontext(self)

    def execute(self, sql, params):
        self.cur = self.db.execute(sql.replace("%s", "?"), [
            v.isoformat() if isinstance(v, date) else v for v in params
        ])

    def fetchone(self):
        return self.cur.fetchone()

    def fetchall(self):
        filas = [dict(r) for r in self.cur.fetchall()]
        for fila in filas:
            if "fec_trata" in fila:
                fila["fec_trata"] = date.fromisoformat(fila["fec_trata"])
        return filas

    def test_referencia(self):
        resumen = servicio.get_cumplimiento_resumen_service(1)
        self.assertEqual(resumen, dict(pct_mensual=15, pct_anual=15, sinConversion=[]))
        n = servicio.get_cumplimiento_macros_service(1)["macros_anuales"]["macroN"]
        self.assertEqual(n["objetivo"] - n["cumplimiento"], 34)
        grafica = servicio.get_cumplimiento_total_service(1)
        self.assertEqual(len(grafica), 12)
        self.assertEqual(grafica[0]["mes"], "Julio")
        self.assertEqual(grafica[7]["cumplimiento"], 15)
        self.assertIsNone(grafica[8]["cumplimiento"])
        self.assertTrue(all(m["objetivo"] == 100 for m in grafica))

    def test_exceso_y_micro(self):
        self.db.execute("UPDATE plan_abonado SET macro_n=4, micro_fe=1")
        self.assertEqual(servicio.get_cumplimiento_resumen_service(1)["pct_mensual"], 50)
        self.assertEqual(servicio.get_cumplimiento_total_service(1)[7]["cumplimiento"], 50)
        self.assertEqual(servicio.get_cumplimiento_macros_service(1)["macros_anuales"]["macroN"]["cumplimiento"], 6)

    def test_anual_y_cero(self):
        self.db.execute("INSERT INTO plan_abonado(cod_campo,mes,ejercicio,macro_n) VALUES(1,6,2026,60)")
        self.assertEqual(servicio.get_cumplimiento_resumen_service(1)["pct_anual"], 6)
        self.db.execute("UPDATE plan_abonado SET macro_n=0")
        self.assertEqual(servicio.get_cumplimiento_resumen_service(1)["pct_anual"], 0)

    def test_productos_repetidos(self):
        filas = servicio.get_cumplimiento_productos_service(1)["productos"]
        self.assertEqual(filas, [dict(codProd=1, nomProd="Abono", objetivo=100, cumplimiento=30, unidad="kg")])

    def test_liquido(self):
        self.db.execute("UPDATE productos SET ud_med_p='Litros' WHERE cod_producto=1")
        self.assertEqual(servicio.get_cumplimiento_resumen_service(1)["sinConversion"], ["Abono"])
        self.db.execute("UPDATE productos SET densidad=1.2,cod_ud_densidad=1 WHERE cod_producto=1")
        self.assertEqual(servicio.get_cumplimiento_resumen_service(1)["pct_mensual"], 18)
        self.assertEqual(servicio.get_cumplimiento_productos_service(1)["productos"][0]["unidad"], "L")
