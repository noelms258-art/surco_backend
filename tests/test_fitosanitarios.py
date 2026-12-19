"""Pruebas sin conexión real a PostgreSQL."""
import unittest
from decimal import Decimal
from unittest.mock import MagicMock, patch
from app.services import tratamientos_service as servicio


class TratamientosTest(unittest.TestCase):
    def setUp(self):
        self.conn = MagicMock()
        self.conn.__enter__.return_value = self.conn
        db = patch.object(servicio, "get_db_connection", return_value=self.conn)
        db.start()
        self.addCleanup(db.stop)
        self.cur = self.conn.cursor.return_value
        self.cur.rowcount = 1
        self.cur.fetchall.return_value = [{"cod_fruta": 9}, {"cod_fruta": 10}]
        self.compra = {"cod_producto": 4, "nom_producto": "Prueba", "cod_ud_med": 7}
        self.t = dict(codGasto=8, codProd=4, codProblema=1, codTipoProblema=2,
                      codJustificacion=5, codEficacia=3, aplicacionManual=True,
                      fechaTrat="2026-12-01", fechaFin="2026-12-02",
                      cantTrat="0,75", superficies={"9": "1,23", "10": "0.5"})

    def test_manual_y_equipo(self):
        self.cur.fetchone.side_effect = [self.compra, 1, {"cod_trata": 80},
                                         self.compra, 1, 1, {"cod_trata": 81}]
        lote = [self.t, dict(self.t, aplicacionManual=False, codActivo=6)]
        self.assertEqual(servicio.insert_tratamientos_service(lote, 12, 3)["insertados"], 2)
        self.assertEqual(self.cur.executemany.call_args.args[1],
                         [(81, 9, Decimal("1.23")), (81, 10, Decimal("0.5"))])
        for call in self.cur.execute.call_args_list:
            sql, params = call.args
            self.assertEqual(sql.count("%s"), len(params))
        datos = self.cur.execute.call_args.args[1]
        self.assertEqual(datos[2], Decimal("0.75"))
        self.assertEqual(datos[7:13], (1, 5, 3, False, 6, 7))
        self.conn.__exit__.assert_called_once_with(None, None, None)

    def test_error_segundo_sale_con_excepcion_para_rollback(self):
        self.cur.fetchone.side_effect = [self.compra, 1, {"cod_trata": 80}, None]
        with self.assertRaises(ValueError):
            servicio.insert_tratamientos_service([self.t, self.t], 12, 3)
        self.assertIs(self.conn.__exit__.call_args.args[0], ValueError)
        self.conn.commit.assert_not_called()

    def test_validacion(self):
        for cambio in (dict(fechaFin="2025-01-01"), dict(superficies={"8": "1"}),
                       dict(superficies={"9": "0.001"}), dict(cantTrat="NaN"),
                       dict(cantTrat="-1"), dict(superficies={}), dict(codActivo=None, aplicacionManual=False)):
            self.cur.fetchone.side_effect = [self.compra, 1]
            with self.subTest(cambio=cambio), self.assertRaises(ValueError):
                servicio.insert_tratamientos_service([dict(self.t, **cambio)], 12, 3)
        self.cur.executemany.assert_not_called()

    def test_saldo_insuficiente_en_segundo_tratamiento(self):
        self.cur.fetchone.side_effect = [self.compra, 1, {"cod_trata": 80}, self.compra, 1]
        consumos = []

        def ejecutar(sql, params):
            if "UPDATE gastos_productos" in sql:
                consumos.append(params)
                self.cur.rowcount = int(len(consumos) == 1)

        self.cur.execute.side_effect = ejecutar
        with self.assertRaisesRegex(ValueError, "Existencias insuficientes"):
            servicio.insert_tratamientos_service([self.t, self.t], 12, 3)
        self.assertEqual(consumos, [(Decimal("0.75"), 8, 3, 4, Decimal("0.75"))] * 2)
        self.cur.executemany.assert_called_once()
        self.assertIs(self.conn.__exit__.call_args.args[0], ValueError)

    def test_no_redondea_consumos(self):
        self.cur.fetchone.side_effect = [self.compra, 1]
        with self.assertRaisesRegex(ValueError, "cuatro decimales"):
            servicio.insert_tratamientos_service([dict(self.t, cantTrat="0.00001")], 12, 3)
        self.assertFalse(any("UPDATE gastos_productos" in c.args[0] for c in self.cur.execute.call_args_list))

    def test_campo_ajeno(self):
        self.cur.fetchall.return_value = []
        with self.assertRaises(ValueError):
            servicio.insert_tratamientos_service([self.t], 12, 3)

    def test_equipo_ajeno(self):
        self.cur.fetchone.side_effect = [self.compra, None]
        with self.assertRaises(ValueError):
            servicio.insert_tratamientos_service([dict(self.t, aplicacionManual=False, codActivo=3)], 12, 3)
