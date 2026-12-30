import unittest
from unittest.mock import patch

from flask_jwt_extended import create_access_token

from app import create_app


class DatosTest(unittest.TestCase):
    def setUp(self):
        app = create_app()
        app.config.update(TESTING=True, JWT_SECRET_KEY="test" * 12)
        self.client = app.test_client()
        with app.app_context():
            token = create_access_token(identity="42")
        self.headers = {"Authorization": f"Bearer {token}"}
        db = patch("app.services.registro_service.get_db_connection")
        self.addCleanup(db.stop)
        self.execute = db.start().return_value.__enter__.return_value.execute

    def test_sin_token(self):
        for apartado in ("usuario", "explotaciones", "activos", "terceros"):
            self.assertEqual(self.client.get("/surco/datos/" + apartado).status_code, 401)
        self.execute.assert_not_called()

    def test_cliente_del_token_y_listas_vacias(self):
        self.execute.return_value.fetchall.return_value = []
        for apartado in ("explotaciones", "activos", "terceros"):
            response = self.client.get("/surco/datos/" + apartado + "?cod_cliente=99",
                                       headers=self.headers)
            self.assertEqual(response.json, [])
            self.assertEqual(self.execute.call_args.args[1], ("42",))

    def test_usuario(self):
        self.execute.return_value.fetchone.side_effect = [{"nombre": "Ana"}, None]
        response = self.client.get("/surco/datos/usuario", headers=self.headers)
        self.assertEqual(response.json, {"nombre": "Ana"})
        self.assertTrue(response.cache_control.no_store)
        self.assertEqual(self.execute.call_args.args[1], ("42",))
        self.assertEqual(self.client.get("/surco/datos/usuario", headers=self.headers).status_code, 404)

    def test_cultivos(self):
        cultivos = [{"codFruta": 1}, {"codFruta": 2}]
        self.execute.return_value.fetchall.return_value = [
            {"cultivos": []}, {"cultivos": cultivos[:1]}, {"cultivos": cultivos}
        ]
        campos = self.client.get("/surco/datos/explotaciones", headers=self.headers).json
        self.assertEqual(campos[0]["cultivos"], [])
        self.assertEqual(campos[1]["codFruta"], 1)
        self.assertEqual(campos[2], {"cultivos": cultivos})
