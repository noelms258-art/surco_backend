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
        self.enterContext(patch.object(informes, "_hoy", return_value=date(2026, 10, 4)))
        self.c = Conexion()
        self.addCleanup(self.c.db.close)
        for servicio in (activos, gastos, ingresos, tareas, informes):
            self.enterContext(patch.object(servicio, "get_db_connection", return_value=self.c))
        self.c.executescript("""
            CREATE TABLE explotaciones(cod_cliente,cod_campo,mes_cierre,ultimo_cierre);
            INSERT INTO explotaciones VALUES(7,4,6,1),(8,5,6,1);
            ALTER TABLE explotaciones ADD COLUMN nom_campo;
            ALTER TABLE explotaciones ADD COLUMN superficie;
            CREATE TABLE cultivo(cod_fruta, variedad);
            INSERT INTO cultivo VALUES(9,'Navel'),(10,'Clementina');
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
            CREATE TABLE activos_clientes(cod_activo,cod_cliente,nom_activo,cod_tipo_activo,coste,vida_util,fec_compra,cod_roma);
            CREATE TABLE terceros(cod_cliente,cod_tercero,salario_anual,horario_mes);
            INSERT INTO terceros VALUES(7,8,100,10),(7,9,200,10);
            ALTER TABLE terceros ADD COLUMN fecha_inicio;
            ALTER TABLE terceros ADD COLUMN fecha_baja;
            UPDATE terceros SET fecha_inicio='2026-07-01';
            CREATE TABLE gastos_tareas(cod_tarea,cod_campo,cod_cliente,horas,fec_tarea,cod_activo,cod_tercero);
        """)
        self.fecha = "2026-07-01"
        self.venta = dict(codTipIngreso=1, codCampo=4, codFruta=9, txtKgs="5", txtImpKgs="2,5", fecIngreso=self.fecha)

    def test_selector_con_cierres_distintos(self):
        self.c.execute("INSERT INTO explotaciones(cod_cliente,cod_campo,mes_cierre) VALUES(7,6,12)")
        for dia, ultimo in [(date(2026, 6, 30), 2026), (date(2026, 7, 1), 2027)]:
            with patch.object(informes, "_hoy", return_value=dia):
                self.assertEqual(informes.campanas_disponibles(self.c, 7),
                                 dict(anioCierre=2026, ultimoAnioDisponible=ultimo))
                self.assertEqual(informes.campanas_disponibles(self.c, 99),
                                 dict(anioCierre=2026, ultimoAnioDisponible=2026))

    def test_acumulado_mensual(self):
        self.c.executescript("""
            UPDATE explotaciones SET mes_cierre=12;
            DELETE FROM terceros;
            INSERT INTO terceros VALUES(7,8,24000,160,'2025-01-01',NULL);
            INSERT INTO activos_clientes(cod_cliente,cod_activo,coste,vida_util,fec_compra)
                VALUES(7,1,24000,10,'2025-01-01');
        """)
        for mes in (1, 2, 12):
            with patch.object(informes, "_hoy", return_value=date(2026, mes, 5)):
                _, gastos, _ = informes._informe(self.c, 7, 2026)
                self.assertEqual(gastos[informes.SIN_CAMPO]["salarios"], 2000 * mes)
                self.assertEqual(gastos[informes.SIN_CAMPO]["activos"], 200 * mes)

    def test_cierre_por_campo_y_cliente(self):
        self.c.executescript("""
            INSERT INTO explotaciones(cod_cliente,cod_campo,mes_cierre,ultimo_cierre) VALUES (7,6,3,0),(7,7,9,0),(7,8,12,0);
        """)
        for campo, mes in [(6, 3), (4, 6), (7, 9), (8, 12)]:
            inicio, fin = informes.obtener_periodo_campana_campo(self.c, 7, campo, 2026)
            self.assertEqual(inicio, date(2026 if mes == 12 else 2025, mes % 12 + 1, 1))
            self.assertEqual(fin, date(2027 if mes == 12 else 2026, mes % 12 + 1, 1))
        self.assertEqual(informes.obtener_cierre_anual(self.c, 7), 12)
        self.c.execute("DELETE FROM explotaciones WHERE cod_campo=8")
        self.assertEqual(informes.obtener_cierre_anual(self.c, 7), 9)
        self.assertEqual(informes.obtener_cierre_anual(self.c, 8), 6)
        self.assertEqual(informes.obtener_cierre_anual(self.c, 99), 12)

    def test_limites_y_movimientos_sin_campo(self):
        self.c.execute("INSERT INTO explotaciones(cod_cliente,cod_campo,mes_cierre,ultimo_cierre) VALUES (7,6,12,0)")
        general = dict(codTipIngreso=2, txtImporte="10", fecIngreso=self.fecha)
        anterior = dict(self.venta, fecIngreso="2026-06-30")
        ingresos.insert_ingresos_service({"ingresos": [anterior, self.venta, general]}, 7)
        self.assertEqual(informes.get_ingresos_totales_service(7, 2026)[0]["ingresoTotal"], 22.5)
        self.assertEqual(informes.get_ingresos_totales_service(7, 2027)[0]["ingresoTotal"], 12.5)

    def test_fechas_invalidas_no_generan_movimientos_invisibles(self):
        for valor in (None, "", "2026-02-30"):
            with self.subTest(fecha=valor), self.assertRaises(ValueError):
                ingresos.insert_ingresos_service({"ingresos": [self.venta, dict(self.venta, fecIngreso=valor)]}, 7)
        with self.assertRaises(ValueError):
            gastos.insert_gasto({"gastos":[dict(codTipGasto=2, txtImp="50")]}, 7)
        self.assertEqual(self.c.db.execute("SELECT COUNT(*) FROM ingresos_clientes").fetchone()[0], 0)
        self.assertEqual(self.c.db.execute("SELECT COUNT(*) FROM gastos_cliente").fetchone()[0], 0)

    def test_rutas_movimientos_y_reportes(self):
        from flask import Flask
        from flask_jwt_extended import JWTManager, create_access_token
        from app.routes import gastos as rg, ingresos as ri, reportes as rr
        app = Flask(__name__)
        app.config.update(TESTING=True, JWT_SECRET_KEY="x"*40)
        JWTManager(app)
        for modulo, blueprint in [(rg, rg.gastos_bp), (ri, ri.ingresos_bp), (rr, rr.reportes_eco_bp)]:
            app.register_blueprint(blueprint)
            # SQLite sin afinidad de tipo requiere comparar los códigos como enteros.
            self.enterContext(patch.object(modulo, "get_jwt_identity", return_value=7))
        with app.app_context():
            token = create_access_token(identity="7")
        cliente = app.test_client()
        cliente.environ_base["HTTP_AUTHORIZATION"] = "Bearer " + token
        self.c.execute("UPDATE terceros SET salario_anual=0")
        self.assertEqual(cliente.post("/surco/ingresos", json={"ingresos":[self.venta]}).status_code,201)
        gastos_lote = [
            dict(codTipGasto=1, codCampo=4, txtUnd="2", txtImp="10", fechaGast=self.fecha),
            dict(codTipGasto=2, txtImp="5", fechaGast=self.fecha),
        ]
        self.assertEqual(cliente.post("/surco/insert/gastos", json={"gastos":gastos_lote}).status_code,201)

        def consultar(ruta, **params):
            respuesta = cliente.get("/surco/"+ruta, query_string=dict(anioCierre=2027, **params))
            self.assertEqual(respuesta.status_code, 200)
            return respuesta.get_json()

        campos = consultar("graficaCampos")
        self.assertEqual(campos["sin_campo"]["gastos"],5)
        self.assertEqual(campos["4"]["ingresos"]-campos["4"]["gastos"],-8.75)
        self.assertEqual(consultar("ingresosTotales")[0]["ingresoTotal"],12.5)
        self.assertEqual(consultar("gastossTotales")[0]["gastosTotales"],26.25)
        self.assertEqual(consultar("desgloseGastosCampo",codCampo=4)["4"]["iva"],1.25)
        self.assertEqual(consultar("desgloseGastosCampo",codCampo="sin_campo")["sin_campo"]["administrativos"],5)
        frutas = consultar("graficaCultivos")
        self.assertEqual(sum(f["gastos"] for f in frutas),21.25)
        for fruta in frutas:
            detalle = consultar("desgloseGastosCultivo",codFruta=fruta["codFruta"])
            self.assertAlmostEqual(informes.total_campo(detalle),fruta["gastos"])
        self.assertEqual(cliente.get("/surco/desgloseGastosCultivo?codFruta=undefined").status_code,400)

    def test_ingresos(self):
        general = dict(codTipIngreso=2, txtImporte="10", fecIngreso=self.fecha)
        ingresos.insert_ingresos_service({"ingresos": [self.venta, general]}, 7)
        self.assertEqual(tuple(self.c.db.execute("SELECT cod_fruta,total_neto FROM ingresos_clientes").fetchone()), (9, 11.25))
        self.assertEqual(informes.get_ingresos_totales_service(7, 2027)[0]["ingresoTotal"], 22.5)

    def test_rollback(self):
        for campo, fruta in [(4, None), (4, 11), (5, 11)]:
            with self.assertRaises(ValueError):
                ingresos.insert_ingresos_service({"ingresos": [self.venta, dict(self.venta, codCampo=campo, codFruta=fruta)]}, 7)
        self.assertEqual(self.c.db.execute("SELECT COUNT(*) FROM ingresos_clientes").fetchone()[0], 0)

    def test_sin_campo(self):
        self.c.executescript("""
            UPDATE terceros SET salario_anual=CASE cod_tercero WHEN 8 THEN 24000 ELSE 0 END;
            INSERT INTO activos_clientes(cod_activo,cod_cliente,nom_activo,cod_tipo_activo,coste,vida_util,fec_compra) VALUES(1,7,'Tractor',1,20000,5,'2026-07-01');
            INSERT INTO gastos_tareas VALUES(1,4,7,10,'2026-07-10',1,8);
            INSERT INTO gastos_cliente(cod_tip_gasto,cod_cliente,imp_gasto,fec_gasto)
                VALUES(2,7,150,'2026-10-01'),(2,8,999,'2026-10-01');
        """)
        campos = informes.get_grafica_campos_servicio(7, 2027)
        general = informes.get_desglose_gastos_campo_servicio(7, "sin_campo", 2027)["sin_campo"]
        self.assertEqual(general["salarios"], 6000)
        self.assertEqual(general["activos"], 1000)
        self.assertEqual(general["administrativos"], 150)
        self.assertEqual(campos["sin_campo"]["gastos"], 7150)
        self.assertAlmostEqual(campos["4"]["gastos"], 2000 + 4000/12)
        self.assertAlmostEqual(informes.get_gastos_totales_service(7, 2027)[0]["gastosTotales"],
                               sum(c["gastos"] for c in campos.values()))
        self.assertAlmostEqual(sum(c["gastos"] for c in informes.get_grafica_culotivo_services(7, 2027)),
                               campos["4"]["gastos"])

    def test_reparto_y_vigencia(self):
        self.c.executescript("""
            UPDATE terceros SET salario_anual=24000, fecha_baja='2026-07-31' WHERE cod_tercero=8;
            UPDATE terceros SET salario_anual=0 WHERE cod_tercero=9;
            INSERT INTO explotaciones(cod_cliente,cod_campo,mes_cierre) VALUES(7,6,6);
            INSERT INTO gastos_tareas VALUES(1,4,7,30,'2026-07-10',NULL,8),(2,6,7,50,'2026-07-10',NULL,8);
            INSERT INTO activos_clientes(cod_activo,cod_cliente,nom_activo,cod_tipo_activo,coste,vida_util,fec_compra) VALUES(1,7,'Tractor',1,20000,5,'2021-07-01');
        """)
        campos = informes.get_grafica_campos_servicio(7, 2027)
        self.assertEqual(campos["4"]["gastos"], 750)
        self.assertEqual(campos["6"]["gastos"], 1250)
        self.assertNotIn("sin_campo", campos)

    def test_mismo_mes_dos_cierres(self):
        self.c.executescript("""
            UPDATE terceros SET salario_anual=24000, fecha_baja='2026-07-31' WHERE cod_tercero=8;
            UPDATE terceros SET salario_anual=0 WHERE cod_tercero=9;
            INSERT INTO explotaciones(cod_cliente,cod_campo,mes_cierre) VALUES(7,6,12);
            INSERT INTO gastos_tareas VALUES(1,4,7,30,'2026-07-10',NULL,8),(2,6,7,50,'2026-07-10',NULL,8);
        """)
        self.assertEqual(informes.get_gastos_totales_service(7, 2026)[0]["gastosTotales"], 1250)
        self.assertEqual(informes.get_gastos_totales_service(7, 2027)[0]["gastosTotales"], 750)

    def test_consumo_e_iva(self):
        ingresos.insert_ingresos_service({"ingresos":[self.venta]},7)
        self.c.executescript("""
            UPDATE terceros SET salario_anual=0;
            INSERT INTO gastos_productos VALUES(1,2,7,100,2,200,4,'2026-07-01',30);
            INSERT INTO tratamientos VALUES(4,30,1,7,'2026-07-02');
        """)
        campo = informes.get_grafica_campos_servicio(7,2027)["4"]
        self.assertEqual(campo["ingresos"],12.5)
        self.assertEqual(campo["gastos"],61.25)
        self.assertEqual(informes.get_desglose_gastos_cultivo_servicio(7,9,2027)["productos"],18)

    def test_gastos(self):
        gastos.insert_gasto({"gastos": [
            dict(codTipGasto=1, txtUnd="3", txtImp="10", codCampo=4, fechaGast=self.fecha),
            dict(codTipGasto=2, txtImp="2,5", fechaGast=self.fecha),
            dict(codTipGasto=2, txtImp="5", codCampo=4, fechaGast=self.fecha)]}, 7)
        tareas.insert_tareas_service({"tareas": [dict(codCampo=4,codTercero=8,codTarea=1,txtHoras="1,5",fechaTarea=self.fecha)]}, 7)
        self.assertEqual(informes.get_gastos_totales_service(7, 2027)[0]["gastosTotales"], 137.5)
        self.assertEqual(informes.get_gastos_totales_service(7, 2026)[0]["gastosTotales"], 0)
        detalle = informes.get_desglose_gastos_cultivo_servicio(7, 9, 2027)
        self.assertAlmostEqual(informes.total_campo(detalle), (35 + 100/12)*0.3)

    def test_roma_opcional(self):
        dato = dict(codTipActivo=1, nomActivo="Tractor", txtImp="50", txtVidaUtil="2", fechaActivo=self.fecha)
        activos.insert_activos_servicio({"activos": [dato, dict(dato, codRoma=" "), dict(dato, codRoma=" 001-A ")]}, 7)
        filas = self.c.db.execute("SELECT cod_roma FROM activos_clientes ORDER BY rowid")
        self.assertEqual([fila[0] for fila in filas], [None, None, "001-A"])

    def test_compras(self):
        gastos.insert_gastos_agricolas({"gastosAgricolas": [dict(codProd=2,txtUnd="2,5",txtImp="3.5",fechaGast=self.fecha)]}, 7)
        self.assertEqual(tuple(self.c.db.execute("SELECT imp_total_prod,uds_consumido FROM gastos_productos").fetchone()), (8.75, 0))
        activos.insert_activos_servicio({"activos": [dict(codTipActivo=1,nomActivo="Prueba",txtImp="5,5",txtVidaUtil="2",fechaActivo=self.fecha)]}, 7)
        self.assertEqual(self.c.db.execute("SELECT coste FROM activos_clientes").fetchone()[0], 5.5)
