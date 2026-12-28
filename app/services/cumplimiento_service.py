from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal

from app.db import get_db_connection
from app.utils.nutrientes import COLUMNAS, aportes, unidad
from app.utils.utils import ejercicios_vigentes, obtener_mes_cierre, periodo_campana

CLAVES = ("macroP", "macroN", "macroK", "macroCa", "microFe", "microZn", "microMn", "microCu")
MESES = ("Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
         "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre")


def _ceros():
    return [Decimal(0)] * len(COLUMNAS)


def _porcentaje(objetivos, aplicados):
    ratios = [min(Decimal(1), max(Decimal(0), real / meta))
              for meta, real in zip(objetivos, aplicados) if meta > 0]
    return float(round(100 * sum(ratios) / len(ratios), 2)) if ratios else 0


def _campana(campo, hoy):
    objetivos, aplicados = defaultdict(_ceros), defaultdict(_ceros)
    omitidos = set()
    with get_db_connection() as conn, conn.cursor() as cur:
        cierre = obtener_mes_cierre(cur, campo)
        primero, ultimo = ejercicios_vigentes(cierre, hoy)
        inicio, _ = periodo_campana(cierre, ultimo)
        cur.execute("""
            SELECT mes, macro_ph, macro_n, macro_k, macro_ca, micro_fe, micro_zn, micro_mn, micro_cu
            FROM plan_abonado WHERE cod_campo = %s
              AND ((ejercicio = %s AND mes > %s) OR (ejercicio = %s AND mes <= %s))
        """, (campo, primero, cierre, ultimo, cierre))
        for fila in cur.fetchall():
            for i, col in enumerate(COLUMNAS):
                objetivos[fila["mes"]][i] += Decimal(str(fila[col] or 0))

        # Cada línea de tratamientos ya representa el total aplicado al campo.
        cur.execute("""
            SELECT t.fec_trata, t.cant_trata, p.nom_producto, p.ud_med_p, p.densidad,
                   d.ud_medida AS unidad_densidad, p.macro_ph, p.macro_n, p.macro_k,
                   p.macro_ca, p.micro_fe, p.micro_zn, p.micro_mn, p.micro_cu
            FROM tratamientos t JOIN productos p ON p.cod_producto = t.cod_producto
            LEFT JOIN medidas d ON d.cod_ud_med = p.cod_ud_densidad
            WHERE t.cod_campo = %s AND t.fec_trata >= %s AND t.fec_trata < %s
        """, (campo, inicio, hoy + timedelta(days=1)))
        for fila in cur.fetchall():
            valores = aportes(fila, fila["cant_trata"])
            if valores is None:
                omitidos.add(fila["nom_producto"] or "Producto sin nombre")
                continue
            mes = fila["fec_trata"].month
            for i, valor in enumerate(valores):
                aplicados[mes][i] += valor
    return cierre, objetivos, aplicados, sorted(omitidos)


def _acumular(meses):
    return [sum(columna) for columna in zip(_ceros(), *meses.values())]


def get_cumplimiento_resumen_service(cod_campo):
    hoy = datetime.now().date()
    _, objetivos, aplicados, omitidos = _campana(cod_campo, hoy)
    return {
        "pct_mensual": _porcentaje(objetivos[hoy.month], aplicados[hoy.month]),
        "pct_anual": _porcentaje(_acumular(objetivos), _acumular(aplicados)),
        "sinConversion": omitidos,
    }


def get_cumplimiento_total_service(cod_campo):
    hoy = datetime.now().date()
    cierre, objetivos, aplicados, _ = _campana(cod_campo, hoy)
    resultado = []
    for i in range(12):
        mes = (cierre + i) % 12 + 1
        futuro = i > (hoy.month - cierre - 1) % 12
        resultado.append({
            "mes": MESES[mes - 1], "objetivo": 100,
            "cumplimiento": None if futuro else _porcentaje(objetivos[mes], aplicados[mes]),
        })
    return resultado


def get_cumplimiento_macros_service(cod_campo):
    hoy = datetime.now().date()
    _, objetivos, aplicados, omitidos = _campana(cod_campo, hoy)
    # Mantener la clave de la app para el desglose del mes actual.
    return {"macros_anuales": {
        clave: {"objetivo": meta, "cumplimiento": real}
        for clave, meta, real in zip(CLAVES, objetivos[hoy.month], aplicados[hoy.month])
        if meta > 0
    }, "sinConversion": omitidos}


def get_cumplimiento_productos_service(cod_campo):
    hoy = datetime.now().date()
    with get_db_connection() as conn, conn.cursor() as cur:
        cur.execute("""
            WITH plan AS (
                SELECT cod_producto, SUM(cantidad) AS objetivo FROM productos_plan
                WHERE cod_campo = %s AND ejercicio = %s AND mes = %s GROUP BY cod_producto
            ), aplicado AS (
                SELECT cod_producto, SUM(cant_trata) AS cantidad FROM tratamientos
                WHERE cod_campo = %s AND fec_trata >= %s AND fec_trata < %s GROUP BY cod_producto
            )
            SELECT p.cod_producto, p.nom_producto, p.ud_med_p, plan.objetivo,
                   COALESCE(a.cantidad, 0) AS cumplimiento
            FROM plan JOIN productos p ON p.cod_producto = plan.cod_producto
            LEFT JOIN aplicado a ON a.cod_producto = plan.cod_producto
            ORDER BY p.nom_producto, p.cod_producto
        """, (cod_campo, hoy.year, hoy.month, cod_campo, hoy.replace(day=1), hoy + timedelta(days=1)))
        productos = []
        for fila in cur.fetchall():
            ud = unidad(fila["ud_med_p"])
            productos.append({
                "codProd": fila["cod_producto"], "nomProd": fila["nom_producto"],
                "objetivo": fila["objetivo"] or 0, "cumplimiento": fila["cumplimiento"],
                "unidad": {"l": "L", "ml": "mL", "m3": "m³"}.get(ud, ud or "ud."),
            })
    return {"productos": productos}
