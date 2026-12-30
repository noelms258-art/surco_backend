import sqlite3
import unittest
from datetime import date
from decimal import Decimal
from unittest.mock import patch

from app import create_app
from app.services.alta_service import documento_valido


class Temporal(sqlite3.Connection):
    def execute(self, sql, params=()):
        valores = tuple(str(v) if isinstance(v, (Decimal, date)) else v for v in params)
        return super().execute(sql.replace("%s", "?"), valores)


class AltaTest(unittest.TestCase):
    def setUp(self):
        app = create_app()
        app.config.update(TESTING=True, JWT_SECRET_KEY="test" * 12)
        self.client = app.test_client()
        self.db = sqlite3.connect(":memory:", factory=Temporal)
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE medidas(cod_ud_med,ud_medida,ud_medida_ext);
            INSERT INTO medidas VALUES (7,'ha','Hectárea');
            CREATE TABLE usuarios(cod_cliente INTEGER PRIMARY KEY,dni_cliente,email,
                nom_cliente,ape_cliente,cod_ud_med,contra,telefono,cod_ropo,fec_alta);
            CREATE TABLE explotaciones(cod_campo INTEGER PRIMARY KEY,cod_cliente,nom_campo,
                superficie NUMERIC,mes_cierre,alquilado,coste_alq,ultimo_cierre,cod_sistema_riego);
            CREATE TABLE sistemas_riego(cod_sistema_riego,fecha_alta,fecha_baja);
            INSERT INTO sistemas_riego VALUES('6',NULL,NULL);
            CREATE TABLE explotaciones_cultivos(cod_campo,cod_fruta,num_arboles);
            CREATE TABLE activos_clientes(cod_cliente,nom_activo,cod_tipo_activo,coste,
                vida_util,fec_compra,cod_roma);
            CREATE TABLE terceros(cod_cliente,cod_tercero,salario_anual,horario_mes,fecha_inicio);
        """)
        for modulo in ("alta_service", "auth_service"):
            db = patch(f"app.services.{modulo}.get_db_connection", return_value=self.db)
            db.start()
            self.addCleanup(db.stop)
        self.datos = dict(nombre="Ana", apellidos="Prueba", dni="12345678Z",
                          correo="Ana@example.org", contra="Ejemplo123", ropo="ABC",
                          explotaciones=[dict(nomCampo="Huerto", codSistemaRiego="6", superficie="2,50", mesCierre="06",
                                              cultivos=[dict(codFruta=1, numArboles="30"),
                                                        dict(codFruta=2, numArboles="20")])],
                          activos=[dict(nomActivo="Tractor", codTipActivo=3, txtImp="2500",
                                        txtVidaUtil="10", fechaActivo="2025-01-02")],
                          terceros=[dict(nomTercero="Luis", dniTercero="X1234567L",
                                         correoTercero="luis@example.org", asalariado=False)])

    def alta(self):
        return self.client.post("/surco/datos/registro", json=self.datos)

    def test_roma_en_registro(self):
        self.datos["activos"][0]["codRoma"] = "  001-AB  "
        self.assertEqual(self.alta().status_code, 201)
        self.assertEqual(self.db.execute("SELECT cod_roma FROM activos_clientes").fetchone()[0], "001-AB")

    def test_alta_y_login(self):
        self.assertEqual(self.alta().status_code, 201)
        self.assertEqual(self.db.execute("SELECT cod_sistema_riego FROM explotaciones").fetchone()[0], "6")
        usuario, contacto = self.db.execute("SELECT * FROM usuarios ORDER BY cod_cliente")
        self.assertEqual(usuario["cod_ropo"], "ABC")
        self.assertNotEqual(usuario["contra"], self.datos["contra"])
        self.assertIsNone(contacto["contra"])
        self.assertIsNone(self.db.execute("SELECT salario_anual FROM terceros").fetchone()[0])
        self.assertEqual(self.db.execute("SELECT superficie FROM explotaciones").fetchone()[0], 2.5)
        self.assertEqual(self.db.execute("SELECT count(*) FROM explotaciones_cultivos").fetchone()[0], 2)
        self.assertEqual(self.db.execute("SELECT count(*) FROM activos_clientes").fetchone()[0], 1)
        login = self.client.post("/surco/auth/login", json=dict(email=self.datos["correo"],
                                                               password=self.datos["contra"]))
        self.assertEqual(login.status_code, 200)

    def test_reversion_salario_ausente(self):
        self.datos["terceros"][0]["asalariado"] = True
        self.assertEqual(self.alta().status_code, 400)
        for tabla in ("usuarios", "explotaciones", "explotaciones_cultivos", "activos_clientes"):
            self.assertEqual(self.db.execute(f"SELECT count(*) FROM {tabla}").fetchone()[0], 0)

    def test_variedad_repetida(self):
        self.datos["explotaciones"][0]["cultivos"][1]["codFruta"] = "1"
        self.assertEqual(self.alta().status_code, 400)
        self.assertEqual(self.db.execute("SELECT count(*) FROM usuarios").fetchone()[0], 0)

    def test_documentos(self):
        for doc in ("12345678Z", "X1234567L", "B12345674"):
            self.assertTrue(documento_valido(doc))
            self.assertFalse(documento_valido(doc[:-1] + "A"))

    def test_asalariado_y_superficie(self):
        self.datos["terceros"][0].update(asalariado=True, salario="24000", horario="160")
        self.datos["explotaciones"][0]["superficie"] = "0"
        self.assertEqual(self.alta().status_code, 400)
        self.datos["explotaciones"][0]["superficie"] = "0,25"
        self.assertEqual(self.alta().status_code, 201)
        fila = self.db.execute("SELECT salario_anual, horario_mes FROM terceros").fetchone()
        self.assertEqual(tuple(fila), ("24000", "160"))
