"""Prueba las escrituras del servicio en una transacción SQLite sin tocar INTE."""
import sqlite3
import unittest
from contextlib import closing
from decimal import Decimal
from unittest.mock import patch

from app.services import fertilizacion_service as servicio


class Cursor(sqlite3.Cursor):
    @staticmethod
    def adaptar(params):
        return tuple(float(x) if isinstance(x, Decimal) else x.isoformat()
                     if hasattr(x, "isoformat") else x for x in params)

    def execute(self, sql, params=()):
        return super().execute(sql.replace("%s", "?"), self.adaptar(params))

    def executemany(self, sql, filas):
        return super().executemany(sql.replace("%s", "?"), map(self.adaptar, filas))


class Conexion(sqlite3.Connection):
    def cursor(self):
        return closing(super().cursor(Cursor))


class StockTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:", factory=Conexion)
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.enterContext(patch.object(servicio, "get_db_connection", return_value=self.db))
        self.db.executescript("""
            CREATE TABLE explotaciones(cod_campo, cod_cliente, superficie,cod_sistema_riego);
            INSERT INTO explotaciones VALUES(1,8,1,NULL);
            CREATE TABLE explotaciones_cultivos(cod_campo,cod_fruta);
            INSERT INTO explotaciones_cultivos VALUES(1,3),(1,4);
            CREATE TABLE cultivo(cod_fruta,nom_fruta,variedad);
            INSERT INTO cultivo VALUES(3,'Naranja','A'),(4,'Mandarina','B');
            CREATE TABLE gastos_productos(cod_gasto_prod,cod_cliente,cod_producto,
                unidades_prod NUMERIC, uds_consumido NUMERIC, imp_ud_prod NUMERIC);
            INSERT INTO gastos_productos VALUES(1,8,7,100,NULL,2),(2,8,7,10,0,3),(3,9,7,100,0,5);
            CREATE TABLE productos(cod_producto,nom_producto,ud_med_p,sub_tip_producto);
            INSERT INTO productos VALUES(7,'Abono','Kilos','ABONO - FERTILIZANTE');
            CREATE TABLE medidas(cod_ud_med,ud_medida);
            INSERT INTO medidas VALUES(1,'kg'),(2,'kg/ha'),(3,'L'),(4,'m³');
            CREATE TABLE actuaciones(cod_actuacion INTEGER PRIMARY KEY,cod_campo,fecha_inicio,fecha_fin,
                superficie,tipo_actuacion,id_solicitud,huella_solicitud,UNIQUE(cod_campo,id_solicitud));
            CREATE TABLE actuaciones_cultivos(cod_actuacion,cod_campo,cod_fruta,superficie);
            CREATE TABLE riegos(cod_actuacion,cod_sistema_riego,cantidad_agua,cod_ud_med);
            CREATE TABLE fertilizaciones(cod_fertilizacion INTEGER PRIMARY KEY,cod_actuacion,
                cod_tipo_fertilizacion,cod_metodo_aplicacion,gestion_sostenible,cod_regfer,
                documento_lodos,nitrogeno_nitrico_mg_l,p2o5_soluble_mg_l,cod_sistema_riego,cantidad_agua,cod_ud_agua);
            CREATE TABLE fertilizaciones_buenas_practicas(cod_fertilizacion,cod_buena_practica);
            CREATE TABLE fertilizaciones_productos(cod_fertilizacion_producto INTEGER PRIMARY KEY,
                cod_fertilizacion,cod_gasto_prod,cod_producto,cod_material_fertilizante,cantidad,
                cod_ud_med,dosis, cod_ud_dosis,empresa_suministradora,nif_suministrador,cod_rega,
                cod_nima,cod_tratamiento_estiercol);
            CREATE TABLE tratamientos(cod_fertilizacion_producto UNIQUE,cod_producto,cod_gasto,
                cant_trata NUMERIC,cod_campo,fec_trata,fec_fin_trata,mes,ejercicio,cod_cliente,dosis,
                cod_ud_med,nombre_comercial);
        """)
        for tabla, clave, codigo in [
            ("tipos_fertilizacion", "cod_tipo_fertilizacion", "1"),
            ("metodos_aplicacion_fertilizacion", "cod_metodo_aplicacion", "1"),
            ("materiales_fertilizantes", "cod_material_fertilizante", "14"),
            ("sistemas_riego", "cod_sistema_riego", "1"),
            ("buenas_practicas", "cod_buena_practica", "20"),
        ]:
            self.db.execute(f"CREATE TABLE {tabla}({clave},fecha_alta,fecha_baja)")
            self.db.execute(f"INSERT INTO {tabla} VALUES(?,NULL,NULL)", (codigo,))
        self.db.execute("INSERT INTO metodos_aplicacion_fertilizacion VALUES('5',NULL,NULL)")
        self.db.commit()
        self.form = dict(campo=1, idSolicitud="solicitud01", inicio="2026-12-01", fin="2026-12-01",
                         areas={"3":"0,6","4":"0,4"}, practicas=[], declara=False, gestion=False,
                         tipo="1", metodo="1", productos=[self.linea(1,30)])

    def linea(self, compra, cantidad):
        return dict(codGasto=compra, codProd=7, cantidad=str(cantidad), material="14")

    def enviar(self, *formularios):
        return servicio.insert_fertilizacion_service(dict(campo=1, fertilizaciones=list(formularios)), 8)

    def valor(self, sql):
        return self.db.execute(sql).fetchone()[0]

    def test_sistema_del_campo(self):
        form = dict(self.form, productos=[], metodo=None, agua="10", unidad="L", sistema="1")
        servicio.insert_riego_service(form, 8)
        self.assertEqual(self.valor("SELECT cod_sistema_riego FROM explotaciones"), "1")
        form.update(idSolicitud="solicitud02", sistema="otro")
        servicio.insert_riego_service(form, 8)
        self.assertEqual(self.valor("SELECT COUNT(*) FROM riegos WHERE cod_sistema_riego='1'"), 2)

    def test_sin_plan_reintento_y_cambio(self):
        self.enviar(self.form)
        self.assertTrue(self.enviar(self.form)["repetida"])
        with self.assertRaisesRegex(ValueError, "otros datos"):
            self.enviar(dict(self.form, productos=[self.linea(1,40)]))
        self.assertEqual(self.valor("SELECT unidades_prod-uds_consumido FROM gastos_productos WHERE cod_gasto_prod=1"),70)
        self.assertEqual(self.valor("SELECT COUNT(*) FROM actuaciones_cultivos"),2)
        for tabla in ("tratamientos","fertilizaciones_productos","fertilizaciones"):
            self.assertEqual(self.valor(f"SELECT COUNT(*) FROM {tabla}"),1)

    def test_segundo_sin_saldo_revierte_todo(self):
        for compra, cantidad in [(2,11),(1,71),(3,1)]:
            with self.subTest(compra=compra):
                otra = dict(self.form,idSolicitud="solicitud02",productos=[self.linea(compra,cantidad)])
                with self.assertRaisesRegex(ValueError,"Fertilización 2.*existencias"):
                    self.enviar(self.form,otra)
                self.assertEqual(self.valor("SELECT SUM(uds_consumido) FROM gastos_productos"),0)
                for tabla in ("actuaciones","actuaciones_cultivos","fertilizaciones","fertilizaciones_productos","tratamientos"):
                    self.assertEqual(self.valor(f"SELECT COUNT(*) FROM {tabla}"),0)

    def test_fertirriego_dos_compras(self):
        form = dict(self.form, metodo="5", sistema="1", agua="100", unidad="L", nitrico="0", fosforo="0",
                    productos=[self.linea(1,30),self.linea(2,10)])
        self.enviar(form)
        self.enviar(form)
        self.assertEqual(self.valor("SELECT COUNT(*) FROM riegos"),1)
        self.assertEqual(self.valor("SELECT COUNT(*) FROM tratamientos"),2)
        self.assertEqual(self.valor("SELECT SUM(cant_trata*imp_ud_prod) FROM tratamientos JOIN gastos_productos ON cod_gasto=cod_gasto_prod"),90)

    def test_unidad_extensa_y_saldo_exacto(self):
        self.db.execute("UPDATE productos SET ud_med_p='Kilogramo'")
        self.db.commit()
        self.enviar(self.form, dict(self.form,idSolicitud="solicitud02",productos=[self.linea(1,70)]))
        self.assertEqual(self.valor("SELECT uds_consumido FROM gastos_productos WHERE cod_gasto_prod=1"),100)
        self.assertEqual(self.valor("SELECT COUNT(*) FROM tratamientos"),2)

    def test_verde(self):
        self.enviar(dict(self.form,declara=True,practicas=["20"],productos=[]))
        self.assertEqual(self.valor("SELECT COUNT(*) FROM fertilizaciones"),1)
        self.assertEqual(self.valor("SELECT COUNT(*) FROM tratamientos"),0)
        self.assertEqual(self.valor("SELECT SUM(uds_consumido) FROM gastos_productos"),0)
