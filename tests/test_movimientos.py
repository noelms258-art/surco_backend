"""Ejecuta los INSERT y las consultas de totales en memoria, sin datos de usuarios."""
import sqlite3
import unittest
from datetime import date
from decimal import Decimal
from unittest.mock import patch

from app.services import activos_service as activos, gastos_service as gastos
from app.services import ingresos_service as ingresos, tareas_service as tareas
from app.services import reportes_service as informes


class Conexion:
    def __init__(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row

    def cursor(self):
        return self

    def close(self):
        pass

    def __getattr__(self, nombre):
        return getattr(self.db, nombre)

    def execute(self, sql, params=()):
        self.result = self.db.execute(sql.replace("%s", "?"), self.valores(params))

    def executemany(self, sql, filas):
        self.db.executemany(sql.replace("%s", "?"), map(self.valores, filas))

    @staticmethod
    def valores(params):
        return tuple(float(x) if isinstance(x, Decimal) else x.isoformat()
                     if isinstance(x, date) else x for x in params)

    def fetchone(self):
        return self.result.fetchone()

    def fetchall(self):
        return self.result.fetchall()


class Movimientos(unittest.TestCase):
    def setUp(self):
        self.c = Conexion()
        self.addCleanup(self.c.db.close)
        for servicio in (activos, gastos, ingresos, tareas, informes):
            self.enterContext(patch.object(servicio, "get_db_connection", return_value=self.c))
        self.c.executescript("""
            CREATE TABLE explotaciones(cod_cliente,cod_campo,mes_cierre,ultimo_cierre);
            INSERT INTO explotaciones VALUES(7,4,6,1),(8,5,6,1);
            CREATE TABLE explotaciones_cultivos(cod_campo,cod_fruta,num_arboles);
            INSERT INTO explotaciones_cultivos VALUES(4,9,30),(4,10,70),(5,11,100);
            CREATE TABLE ingresos(cod_tip_ingreso,forma_ingreso,iva);
            INSERT INTO ingresos VALUES(1,'CK',10),(2,'I',0);
            CREATE TABLE ingresos_clientes(cod_tip_ingreso,cod_campo,kg_ingreso,imp_ingreso,
                total_bruto,iva,total_neto,fec_ingreso,estimado,cod_fruta,cod_cliente);
            CREATE TABLE gastos(cod_tip_gasto,tip_gasto);
            INSERT INTO gastos VALUES(1,'OPERATIVOS'),(2,'ADMINISTRATIVOS');
            CREATE TABLE gastos_cliente(cod_tip_gasto,cod_cliente,unidades,horas,imp_gasto,cod_campo,fec_gasto,consumido);
            CREATE TABLE gastos_productos(cod_gasto_prod,cod_producto,cod_cliente,unidades_prod,imp_ud_prod,
                imp_total_prod,cod_campo,fec_compra,uds_consumido);
            CREATE TABLE tratamientos(cod_campo,cant_trata,cod_gasto,cod_cliente,fec_trata);
            CREATE TABLE activos_clientes(cod_activo,cod_cliente,nom_activo,cod_tipo_activo,coste,vida_util,fec_compra);
            CREATE TABLE terceros(cod_cliente,cod_tercero,salario_anual,horario_mes);
            INSERT INTO terceros VALUES(7,8,100,10),(7,9,200,10);
            CREATE TABLE gastos_tareas(cod_tarea,cod_campo,cod_cliente,horas,fec_tarea,cod_activo,cod_tercero);
        """)
        self.fecha = "2026-07-01"
        self.venta = dict(codTipIngreso=1, codCampo=4, codFruta=9, txtKgs="5", txtImpKgs="2,5", fecIngreso=self.fecha)

    def test_ingresos(self):
        general = dict(codTipIngreso=2, txtImporte="10", fecIngreso=self.fecha)
        ingresos.insert_ingresos_service({"ingresos": [self.venta, general]}, 7)
        self.assertEqual(tuple(self.c.db.execute("SELECT cod_fruta,total_neto FROM ingresos_clientes").fetchone()), (9, 11.25))
        self.assertEqual(informes.get_ingresos_totales_service(7, 2026)[0]["ingresoTotal"], 21.25)

    def test_rollback(self):
        for campo, fruta in [(4, None), (4, 11), (5, 11)]:
            with self.assertRaises(ValueError):
                ingresos.insert_ingresos_service({"ingresos": [self.venta, dict(self.venta, codCampo=campo, codFruta=fruta)]}, 7)
        self.assertEqual(self.c.db.execute("SELECT COUNT(*) FROM ingresos_clientes").fetchone()[0], 0)

    def test_gastos(self):
        gastos.insert_gasto({"gastos": [
            dict(codTipGasto=1, txtUnd="3", txtImp="10", codCampo=4, fechaGast=self.fecha),
            dict(codTipGasto=2, txtImp="2,5", fechaGast=self.fecha),
            dict(codTipGasto=2, txtImp="5", codCampo=4, fechaGast=self.fecha)]}, 7)
        tareas.insert_tareas_service({"tareas": [dict(codCampo=4,codTercero=8,codTarea=1,txtHoras="1,5",fechaTarea=self.fecha)]}, 7)
        self.assertEqual(informes.get_gastos_totales_service(7, 2026)[0]["gastosTotales"], 52.5)
        self.assertEqual(informes.get_gastos_totales_service(7, 2025)[0]["gastosTotales"], 0)
        detalle = informes.get_desglose_gastos_cultivo_servicio(7, 9, 2026)
        self.assertEqual(informes.total_campo(detalle), 15)

    def test_compras(self):
        gastos.insert_gastos_agricolas({"gastosAgricolas": [dict(codProd=2,txtUnd="2,5",txtImp="3.5",fechaGast=self.fecha)]}, 7)
        self.assertEqual(tuple(self.c.db.execute("SELECT imp_total_prod,uds_consumido FROM gastos_productos").fetchone()), (8.75, 0))
        activos.insert_activos_servicio({"activos": [dict(codTipActivo=1,nomActivo="Prueba",txtImp="5,5",txtVidaUtil="2",fechaActivo=self.fecha)]}, 7)
        self.assertEqual(self.c.db.execute("SELECT coste FROM activos_clientes").fetchone()[0], 5.5)
