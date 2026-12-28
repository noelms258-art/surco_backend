from app.utils.nutrientes import COLUMNAS, aportes
from app.db import get_db_connection
from datetime import datetime
from decimal import Decimal
import re
from app.services.importes import positivo

from app.utils.utils import obtener_mes_cierre, ejercicios_vigentes



def _inicio_campana(cierre):
    return ejercicios_vigentes(cierre, datetime.now())[0]


def get_plan_abonado_service(cod_campo):
    conn = get_db_connection()
    cursor = conn.cursor()
    meses = [
        "Enero",
        "Febrero",
        "Marzo",
        "Abril",
        "Mayo",
        "Junio",
        "Julio",
        "Agosto",
        "Septiembre",
        "Octubre",
        "Noviembre",
        "Diciembre",
    ]

    mes_cierre = obtener_mes_cierre(cursor, cod_campo)

    meses_ordenados = meses[mes_cierre:] + meses[:mes_cierre]

    inicio = _inicio_campana(mes_cierre)
    params = (
        cod_campo,
        inicio,
        mes_cierre,
        inicio if mes_cierre == 12 else inicio + 1,
        mes_cierre,
    )

    resultado = {mes: {"nutrientes": {}, "nutrientesManuales": {}, "productos": []} for mes in meses_ordenados}

    cursor.execute(
        "select (CASE MES WHEN 1 THEN 'Enero' WHEN 2 THEN 'Febrero' WHEN 3 THEN 'Marzo' WHEN 4 THEN 'Abril' WHEN 5 THEN 'Mayo' WHEN 6 THEN 'Junio' WHEN 7 THEN 'Julio'"
        " WHEN 8 THEN 'Agosto' WHEN 9 THEN 'Septiembre' WHEN 10 THEN 'Octubre' WHEN 11 THEN 'Noviembre' WHEN 12 THEN 'Diciembre' END) AS MES,"
        " MACRO_PH, MACRO_N, MACRO_K, MACRO_CA, MICRO_FE, MICRO_ZN, MICRO_MN, MICRO_CU,"
        " macro_ph_manual, macro_n_manual, macro_k_manual, macro_ca_manual,"
        " micro_fe_manual, micro_zn_manual, micro_mn_manual, micro_cu_manual, objetivos_separados"
        " from Plan_Abonado"
        " where COD_CAMPO = %s and ((EJERCICIO = %s AND mes > %s) OR (ejercicio = %s and mes <= %s))",
        params,
    )
    rows = cursor.fetchall()

    for r in rows:
        mes = r["mes"]
        if mes in resultado:
            totales = {k: r[col] for k, col in zip(NUTRIENTES, COLUMNAS)}
            resultado[mes]["nutrientes"] = totales
            resultado[mes]["historico"] = not r["objetivos_separados"]
            resultado[mes]["nutrientesManuales"] = (
                {k: r[col + "_manual"] for k, col in zip(NUTRIENTES, COLUMNAS)}
                if r["objetivos_separados"] else totales.copy()
            )

    cursor.execute(
        "select (CASE pl.MES WHEN 1 THEN 'Enero' WHEN 2 THEN 'Febrero' WHEN 3 THEN 'Marzo' WHEN 4 THEN 'Abril' WHEN 5 THEN 'Mayo' WHEN 6 THEN 'Junio' WHEN 7 THEN 'Julio'"
        " WHEN 8 THEN 'Agosto' WHEN 9 THEN 'Septiembre' WHEN 10 THEN 'Octubre' WHEN 11 THEN 'Noviembre' WHEN 12 THEN 'Diciembre' END) AS MES, p.cod_producto , p.NOM_PRODUCTO, pl.cantidad"
        " from Productos_plan pl"
        " join Productos p on p.COD_PRODUCTO = pl.cod_producto"
        " where pl.COD_CAMPO = %s and ((pl.EJERCICIO = %s AND pl.mes > %s) OR (pl.ejercicio = %s and pl.mes <= %s))",
        params,
    )
    rows = cursor.fetchall()

    for r in rows:
        mes = r["mes"]
        if mes in resultado:
            resultado[mes]["productos"].append(
                {"codProd": r["cod_producto"], "nomProd": r["nom_producto"], "cant": r["cantidad"]}
            )

    conn.close()
    return resultado


def mes_a_numero(mes):
    meses = {
        "Enero": 1,
        "Febrero": 2,
        "Marzo": 3,
        "Abril": 4,
        "Mayo": 5,
        "Junio": 6,
        "Julio": 7,
        "Agosto": 8,
        "Septiembre": 9,
        "Octubre": 10,
        "Noviembre": 11,
        "Diciembre": 12,
    }
    return meses.get(mes)


NUTRIENTES = ("fosforo", "nitrogeno", "potasio", "calcio", "hierro", "zinc", "manganeso", "cobre")


def _cantidad(valor, campo, producto=False):
    texto = "" if valor is None else str(valor).strip()
    if not texto and not producto:
        return None
    if not re.fullmatch(r"[0-9]+(?:[.,][0-9]+)?|[.,][0-9]+", texto):
        raise ValueError(f"{campo}: cantidad incorrecta")
    if producto:
        try:
            return positivo(texto)
        except ValueError:
            raise ValueError(f"{campo}: la cantidad debe ser mayor que cero") from None
    return Decimal(texto.replace(",", "."))


def _normalizar_meses(meses):
    if not isinstance(meses, dict) or not meses:
        raise ValueError("Faltan los meses del plan")
    resultado = {}
    for mes, datos in meses.items():
        if not mes_a_numero(mes) or not isinstance(datos, dict):
            raise ValueError(f"Mes incorrecto: {mes}")
        manual = datos.get("nutrientes", {})
        productos = datos.get("productos", [])
        if not isinstance(manual, dict) or not isinstance(productos, list):
            raise ValueError(f"{mes}: formato incorrecto")
        if set(manual).difference(NUTRIENTES):
            raise ValueError(f"{mes}: nutriente desconocido")
        nutrientes = {k: _cantidad(manual.get(k), f"{mes} - {k}") for k in NUTRIENTES}
        lineas = []
        for i, prod in enumerate(productos, 1):
            campo = f"{mes} - producto {i}"
            if not isinstance(prod, dict) or not prod.get("codProd"):
                raise ValueError(f"{campo}: falta el producto")
            lineas.append({**prod, "cant": _cantidad(prod.get("cant"), campo, producto=True)})
        if lineas or any(v is not None for v in nutrientes.values()):
            resultado[mes] = {"productos": lineas, "nutrientes": nutrientes}
    return resultado


def calcular_nutrientes_desde_productos(cursor, prods, avisos, mes):
    totales = dict.fromkeys(NUTRIENTES, Decimal(0))
    for prod in prods:
        cursor.execute("""
            SELECT p.*, d.ud_medida AS unidad_densidad
            FROM productos p LEFT JOIN medidas d ON d.cod_ud_med = p.cod_ud_densidad
            WHERE p.cod_producto = %s
        """, (prod["codProd"],))
        producto = cursor.fetchone()
        if not producto:
            raise ValueError("Producto no encontrado")
        valores = aportes(producto, prod["cant"])
        if valores is None:
            avisos.append(f"{mes} - {producto['nom_producto']}: sin cálculo nutricional. Revisa unidad y densidad.")
            continue
        for clave, valor in zip(NUTRIENTES, valores):
            totales[clave] += valor
    return totales


def insert_plan_abonado_service(data):
    try:
        plan_meses = _normalizar_meses(data.get("meses") if isinstance(data, dict) else None)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}, 400

    conn = get_db_connection()
    cursor = conn.cursor()
    cod_campo = data.get("codCampo", "")

    try:
        mes_cierre = obtener_mes_cierre(cursor, cod_campo)
        anio_inicio = _inicio_campana(mes_cierre)
        anio_fin = anio_inicio if mes_cierre == 12 else anio_inicio + 1

        cod_abonado = eliminar_plan_abonado(cursor, cod_campo, mes_cierre, anio_inicio, anio_fin)

        if cod_abonado is None:
            cursor.execute("""
                SELECT nextval(
                    pg_get_serial_sequence('plan_abonado', 'cod_abonado')
                ) AS cod_abonado
            """)
            cod_abonado = cursor.fetchone()["cod_abonado"]

        sql = """
            INSERT INTO Plan_Abonado (cod_abonado, COD_CAMPO, EJERCICIO, MES, COD_PRODUCTO, cant_abonado,
                MACRO_PH, MACRO_N, MACRO_K, MACRO_CA,
                MICRO_FE, MICRO_ZN, MICRO_MN, MICRO_CU,
                macro_ph_manual, macro_n_manual, macro_k_manual, macro_ca_manual,
                micro_fe_manual, micro_zn_manual, micro_mn_manual, micro_cu_manual, objetivos_separados
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s, %s, %s, TRUE)
        """

        sqlProds = """
            INSERT INTO Productos_plan (
               cod_abonado, COD_CAMPO, COD_PRODUCTO, MES, EJERCICIO, CANTIDAD
            )
            VALUES (%s, %s, %s, %s, %s, %s)
        """

        insertados = 0
        avisos = []

        for mes, plan_mes in plan_meses.items():

            mes_num = mes_a_numero(mes)

            if not mes_num:
                raise ValueError(f"Mes no válido: {mes}")

            if mes_cierre == 12:
                ejer = anio_inicio

            elif mes_num > mes_cierre:
                ejer = anio_inicio

            else:
                ejer = anio_fin

            prods = plan_mes["productos"]
            nutrs_prod = calcular_nutrientes_desde_productos(cursor, prods, avisos, mes)
            manual = plan_mes["nutrientes"]
            objetivos = []
            for k in NUTRIENTES:
                objetivos.append(nutrs_prod[k] if manual[k] is None else manual[k])
                if manual[k] is not None and nutrs_prod[k] > manual[k]:
                    avisos.append(f"{mes} - {k}: los productos superan el objetivo en {nutrs_prod[k] - manual[k]:f}")

            params = (
                cod_abonado, cod_campo, ejer, mes_num, None, None,
                *objetivos, *(manual[k] for k in NUTRIENTES),
            )

            cursor.execute(sql, params)

            # ----------------------------------------
            # 2. INSERTAMOS LOS PRODUCTOS
            # ----------------------------------------

            for prod in prods:

                paramsProd = (
                    cod_abonado,
                    cod_campo,
                    prod.get("codProd"),
                    mes_num,
                    ejer,
                    prod.get("cant"),
                )

                cursor.execute(sqlProds, paramsProd)

            insertados += 1

        conn.commit()
        return {"ok": True, "insertados": insertados, "avisos": avisos}, 201

    except Exception as e:
        conn.rollback()

        import traceback

        print("========== ERROR INSERT PLAN ABONADO ==========")
        print("TIPO ERROR:", type(e).__name__)
        print("ERROR STR:", str(e))
        print("ERROR REPR:", repr(e))
        traceback.print_exc()

        return {"ok": False, "error": repr(e), "tipo": type(e).__name__}, 500

    finally:
        cursor.close()
        conn.close()


def eliminar_plan_abonado(cursor, cod_campo, mes_cierre, anio_inicio, anio_fin):
    cursor.execute(
        """
            SELECT DISTINCT cod_abonado FROM plan_abonado WHERE cod_campo = %s AND ((ejercicio = %s AND mes > %s) OR (ejercicio = %s AND mes <= %s))
        """,
        (cod_campo, anio_inicio, mes_cierre, anio_fin, mes_cierre),
    )

    row = cursor.fetchone()

    if not row:
        return None
    
    cod_abonado = row["cod_abonado"]

    cursor.execute(
        """
            DELETE FROM productos_plan WHERE cod_abonado = %s and cod_campo = %s
        """,
        (cod_abonado, cod_campo),
    )

    cursor.execute("""
            DELETE FROM plan_abonado WHERE cod_abonado = %s AND cod_campo = %s
        """,
        (cod_abonado, cod_campo)
    )

    return cod_abonado
