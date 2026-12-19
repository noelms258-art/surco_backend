from app.db import get_db_connection
from datetime import date

from app.utils.utils import obtener_cierre_anual



CATEGORIAS = ("salarios", "activos", "productos", "operativos", "administrativos")


def total_campo(desglose):
    return sum(desglose[k] for k in CATEGORIAS)


def movimientos_generales(cursor, cliente, anio):
    # Sin campo se usa el cierre de referencia o el ejercicio natural si no hay campos.
    cursor.execute("SELECT mes_cierre FROM explotaciones WHERE cod_cliente=%s AND ultimo_cierre", (cliente,))
    referencia = cursor.fetchone()
    mes = int(referencia["mes_cierre"]) % 12 + 1 if referencia else 1
    inicio, fin = date(anio, mes, 1), date(anio + 1, mes, 1)
    cursor.execute("""
        SELECT (SELECT COALESCE(SUM(total_neto), 0) FROM ingresos_clientes
                WHERE cod_cliente=%s AND cod_campo IS NULL AND fec_ingreso >= %s AND fec_ingreso < %s) AS ingresos,
               (SELECT COALESCE(SUM(imp_gasto), 0) FROM gastos_cliente
                WHERE cod_cliente=%s AND cod_campo IS NULL AND fec_gasto >= %s AND fec_gasto < %s) AS gastos
    """, (cliente, inicio, fin) * 2)
    return cursor.fetchone()


def get_ingresos_totales_service(cod_cliente, anio_inicio):
    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        ingreso_total = 0.0

        cursor.execute(
            """
                SELECT cod_campo FROM explotaciones WHERE cod_cliente = %s
            """, (cod_cliente,)
        )

        campos = cursor.fetchall()

        for campo in campos:
            cod_campo = campo["cod_campo"]

            fecha_inicio, fecha_fin = obtener_periodo_campana_campo(cursor, cod_cliente, cod_campo, anio_inicio)

            cursor.execute(
                """
                    SELECT COALESCE(SUM(i.total_neto), 0) AS total_bruto FROM ingresos_clientes i WHERE i.cod_cliente = %s
                    AND i.cod_campo = %s AND i.fec_ingreso >= %s AND i.fec_ingreso < %s
                """, (cod_cliente, cod_campo, fecha_inicio, fecha_fin)
            )

            row = cursor.fetchone()

            ingresos = float(row["total_bruto"] or 0) if row else 0.0

            ingreso_total += ingresos

        ingreso_total += float(movimientos_generales(cursor, cod_cliente, anio_inicio)["ingresos"])
        return [{"ingresoTotal": ingreso_total}]

    finally:
        cursor.close()
        conn.close()

def get_gastos_totales_service(cod_cliente, anio_inicio):
    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        gastos_totales = 0.0

        cursor.execute(
            """
                SELECT cod_campo FROM explotaciones WHERE cod_cliente = %s
            """, (cod_cliente,)
        )

        campos = cursor.fetchall()

        for campo in campos:
            cod_campo = campo["cod_campo"]

            desglose = get_desglose_gastos_campo_servicio(cod_cliente, cod_campo, anio_inicio)

            gastos_campo = desglose[cod_campo]

            gastos_totales += total_campo(gastos_campo)

        gastos_totales += float(movimientos_generales(cursor, cod_cliente, anio_inicio)["gastos"])
        return [{"gastosTotales": gastos_totales}]

    finally:
        cursor.close()
        conn.close()

def get_grafica_culotivo_services(cod_cliente, anio_inicio):
    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        resultado = {}
        cultivos_campo = {}

        cursor.execute(
            """
                SELECT cod_campo FROM explotaciones WHERE cod_cliente = %s
            """, (cod_cliente,)
        )

        campos = cursor.fetchall()

        cursor.execute(
            """
                SELECT ec.cod_campo, c.variedad, ec.cod_fruta, SUM(ec.num_arboles) AS num_arboles FROM explotaciones_cultivos ec
                JOIN explotaciones e ON e.cod_campo = ec.cod_campo JOIN cultivo c ON ec.cod_fruta = c.cod_fruta
                WHERE e.cod_cliente = %s GROUP BY ec.cod_campo, ec.cod_fruta, c.variedad
            """,
            (cod_cliente,)
        )

        for row in cursor.fetchall():
            cod_campo = row["cod_campo"]
            cod_fruta = row["cod_fruta"]
            nom_fruta = row["variedad"]
            num_arboles = row["num_arboles"] or 0

            cultivos_campo.setdefault(cod_campo, []).append({
                "codFruta": cod_fruta,
                "numArboles": num_arboles
            })

            if cod_fruta not in resultado:
                resultado[cod_fruta] = {
                    "codFruta": cod_fruta,
                    "nomFruta": nom_fruta,
                    "KgIngreso": 0.0,
                    "ingresos": 0.0,
                    "gastos": 0.0
                }

        for campo in campos:
            cod_campo = campo["cod_campo"]

            fecha_inicio, fecha_fin = obtener_periodo_campana_campo(
                cursor,
                cod_cliente,
                cod_campo,
                anio_inicio
            )

            cursor.execute(
                """
                    SELECT i.cod_fruta, c.variedad, COALESCE(SUM(i.total_neto), 0) AS ingresos, COALESCE(SUM(i.kg_ingreso), 0) AS kg_ingreso
                    FROM ingresos_clientes i LEFT JOIN cultivo c ON c.cod_fruta = i.cod_fruta WHERE i.cod_cliente = %s
                    AND i.cod_campo = %s AND i.fec_ingreso >= %s AND i.fec_ingreso < %s GROUP BY i.cod_fruta, c.variedad
                """, (cod_cliente, cod_campo, fecha_inicio, fecha_fin)
            )

            for row in cursor.fetchall():
                cod_fruta = row["cod_fruta"]

                if cod_fruta is None:
                    continue

                if cod_fruta not in resultado:
                    resultado[cod_fruta] = {
                        "codFruta": cod_fruta,
                        "nomFruta": row["variedad"] or "",
                        "KgIngreso": 0.0,
                        "ingresos": 0.0,
                        "gastos": 0.0
                    }

                resultado[cod_fruta]["ingresos"] += float(row["ingresos"] or 0)

                resultado[cod_fruta]["KgIngreso"] += float(row["kg_ingreso"] or 0)

            cultivos = cultivos_campo.get(cod_campo, [])

            if not cultivos:
                continue

            total_arboles = sum(
                float(cultivo["numArboles"] or 0)
                for cultivo in cultivos
            )

            if total_arboles <= 0:
                continue

            desglose = get_desglose_gastos_campo_servicio(cod_cliente, cod_campo, anio_inicio)

            gastos_campo = desglose[cod_campo]

            gastos = total_campo(gastos_campo)

            for cultivo in cultivos:
                cod_fruta = cultivo["codFruta"]

                porcentaje = (float(cultivo["numArboles"] or 0) / total_arboles)
                resultado[cod_fruta]["gastos"] += (gastos * porcentaje)

        return list(resultado.values())

    finally:
        cursor.close()
        conn.close()

def get_grafica_campos_servicio(cod_cliente, anio_inicio):
    conn = get_db_connection()
    cursor = conn.cursor()

    resultado = {}

    try:
        cursor.execute(
            """
            SELECT cod_campo, nom_campo, superficie FROM explotaciones WHERE cod_cliente = %s
            """, (cod_cliente,)
        )

        campos = cursor.fetchall()

        for campo in campos:
            cod_campo = campo["cod_campo"]
            nom_campo = campo["nom_campo"] or ""
            superficie = campo["superficie"] or 0

            fecha_inicio, fecha_fin = obtener_periodo_campana_campo(cursor, cod_cliente, cod_campo, anio_inicio)

            cursor.execute(
                """
                    SELECT COALESCE(SUM(i.total_neto), 0) AS total_ingresos, COALESCE(SUM(i.kg_ingreso), 0) AS kg_ingreso
                    FROM ingresos_clientes i WHERE i.cod_cliente = %s AND i.cod_campo = %s AND i.fec_ingreso >= %s AND i.fec_ingreso < %s
                """,
                (cod_cliente, cod_campo, fecha_inicio, fecha_fin)
            )

            row_ingresos = cursor.fetchone()

            ingresos = float(row_ingresos["total_ingresos"] or 0) if row_ingresos else 0.0

            kg_ingreso = float(row_ingresos["kg_ingreso"] or 0) if row_ingresos else 0.0

            desglose = get_desglose_gastos_campo_servicio(cod_cliente, cod_campo, anio_inicio)

            gastos_campo = desglose[cod_campo]

            gastos = total_campo(gastos_campo)

            resultado[cod_campo] = {
                "codCampo": cod_campo,
                "nomCampo": nom_campo,
                "superficie": superficie,
                "kgIngreso": kg_ingreso,
                "ingresos": ingresos,
                "gastos": gastos
            }

        return resultado

    finally:
        cursor.close()
        conn.close()

def get_desglose_gastos_campo_servicio(cod_cliente, cod_campo, anio_inicio):
    conn = get_db_connection()
    cursor = conn.cursor()

    resultado = {}

    fecha_inicio, fecha_fin = obtener_periodo_campana_campo(cursor, cod_cliente, cod_campo, anio_inicio)
    paramsTar = (cod_cliente, cod_campo, fecha_inicio, fecha_fin)

    cursor.execute(
        """
        SELECT COALESCE( SUM( (CAST(te.salario_anual AS REAL) / NULLIF(te.horario_mes, 0)) * ta.horas ), 0 ) AS gastos_ter
        FROM Terceros te, Gastos_Tareas ta WHERE te.cod_cliente = ta.cod_cliente AND te.cod_tercero = ta.cod_tercero AND te.cod_cliente = %s AND ta.cod_campo = %s
        AND ta.fec_tarea >= %s AND ta.fec_tarea < %s
        """,
        paramsTar,
    )

    row_salarios = cursor.fetchone()
    salarios = float(row_salarios["gastos_ter"] or 0) if row_salarios else 0.0

    cursor.execute(
            """
                SELECT DISTINCT cod_campo FROM explotaciones WHERE cod_cliente = %s
            """,
            (cod_cliente,)
        )

    campos = cursor.fetchall()

    condiciones = []
    params_horas = []

    for campo in campos:
        cod = campo["cod_campo"]

        inicio, fin = obtener_periodo_campana_campo(cursor, cod_cliente, cod, anio_inicio )

        condiciones.append("(gt.cod_campo = %s  AND gt.fec_tarea >= %s  AND gt.fec_tarea < %s)")

        params_horas.extend((cod, inicio, fin))

    filtro_horas = (
        " OR ".join(condiciones)
        if condiciones else "FALSE"
    )

    paramsActivos = (
        *params_horas,
        cod_cliente,
        fecha_inicio,
        fecha_fin,
        cod_campo
    )

    cursor.execute(
        f"""
            SELECT COALESCE(SUM((CAST(a.coste AS REAL) / NULLIF(a.vida_util, 0)) * (CAST(ta.horas AS REAL) /
            NULLIF((SELECT SUM(gt.horas) FROM Gastos_Tareas gt WHERE gt.cod_activo = ta.cod_activo AND gt.cod_cliente = ta.cod_cliente
            AND ({filtro_horas})), 0))), 0) AS gasto_activo FROM activos_clientes a, Gastos_Tareas ta WHERE a.cod_cliente = ta.cod_cliente
            AND a.cod_activo = ta.cod_activo AND a.cod_cliente = %s AND ta.fec_tarea >= %s AND ta.fec_tarea < %s AND ta.cod_campo = %s
        """,
        paramsActivos,
    )

    row_activos = cursor.fetchone()
    activos = float(row_activos["gasto_activo"] or 0) if row_activos else 0.0

    paramsProd = (cod_cliente, cod_campo, fecha_inicio, fecha_fin)

    cursor.execute("""
        SELECT COALESCE(SUM(gc.imp_gasto) FILTER (WHERE g.tip_gasto='OPERATIVOS'), 0) AS operativos,
               COALESCE(SUM(gc.imp_gasto) FILTER (WHERE g.tip_gasto='ADMINISTRATIVOS'), 0) AS administrativos
        FROM gastos_cliente gc JOIN gastos g USING (cod_tip_gasto)
        WHERE gc.cod_cliente=%s AND gc.cod_campo=%s AND gc.fec_gasto >= %s AND gc.fec_gasto < %s
    """, paramsProd)
    directos = cursor.fetchone()

    cursor.execute(
        """
        SELECT t.cod_campo, COALESCE(SUM(t.cant_trata * gp.imp_ud_prod), 0) AS gasto_productos FROM tratamientos t JOIN gastos_productos gp
        ON gp.cod_gasto_prod = t.cod_gasto WHERE t.cod_cliente = %s AND t.cod_campo = %s 
        AND t.fec_trata >= %s AND t.fec_trata < %s GROUP BY t.cod_campo
        """,
        paramsProd,
    )

    row_productos = cursor.fetchone()
    productos = float(row_productos["gasto_productos"] or 0) if row_productos else 0.0

    resultado[cod_campo] = {
        "codCampo": cod_campo,
        "salarios": salarios,
        "activos": activos,
        "productos": productos,
        "operativos": float(directos["operativos"]),
        "administrativos": float(directos["administrativos"]),
    }

    cursor.close()
    conn.close()

    return resultado

def get_desglose_gastos_cultivo_servicio(cod_cliente, cod_fruta, anio_inicio):
    conn = get_db_connection()
    cursor = conn.cursor()

    resultado = {
        "codFruta": cod_fruta,
        **dict.fromkeys(CATEGORIAS, 0.0)
    }

    try:
        cursor.execute(
            """
            SELECT ec.cod_campo, SUM(ec.num_arboles) AS num_arboles, (SELECT COALESCE(SUM(ec2.num_arboles), 0)
            FROM explotaciones_cultivos ec2 WHERE ec2.cod_campo = ec.cod_campo) AS total_arboles
            FROM explotaciones_cultivos ec JOIN explotaciones e ON e.cod_campo = ec.cod_campo
            WHERE e.cod_cliente = %s AND ec.cod_fruta = %s GROUP BY ec.cod_campo
            """, (cod_cliente, cod_fruta)
        )

        campos = cursor.fetchall()

    finally:
        cursor.close()
        conn.close()

    for campo in campos:
        cod_campo = campo["cod_campo"]

        num_arboles = float(campo["num_arboles"] or 0)
        total_arboles = float(campo["total_arboles"] or 0)

        if total_arboles <= 0:
            continue

        porcentaje = num_arboles / total_arboles

        desglose = get_desglose_gastos_campo_servicio(cod_cliente, cod_campo, anio_inicio)

        gastos_campo = desglose[cod_campo]

        for categoria in CATEGORIAS:
            resultado[categoria] += gastos_campo[categoria] * porcentaje

    return resultado

def obtener_periodo_campana_campo(
    cursor, cod_cliente, cod_campo, anio_inicio
):
    # Mes de cierre del campo de referencia
    mes_cierre_ref = int(
        obtener_cierre_anual(cursor, cod_cliente)
    )

    # Mes de cierre del campo solicitado
    cursor.execute(
        """
        SELECT mes_cierre
        FROM explotaciones
        WHERE cod_cliente = %s
          AND cod_campo = %s
        """,
        (cod_cliente, cod_campo)
    )

    row = cursor.fetchone()

    if not row:
        raise ValueError("No se ha encontrado el campo")

    mes_cierre_campo = int(row["mes_cierre"])

    # Determinar en qué año cierra este campo
    if mes_cierre_campo <= mes_cierre_ref:
        anio_cierre = anio_inicio + 1
    else:
        anio_cierre = anio_inicio

    # Primer día del mes posterior al cierre
    mes_siguiente = (mes_cierre_campo % 12) + 1

    anio_siguiente = (
        anio_cierre + 1
        if mes_cierre_campo == 12
        else anio_cierre
    )

    fecha_fin = date(
        anio_siguiente, mes_siguiente, 1
    )

    # Inicio de la campaña: un año antes
    fecha_inicio = date(
        anio_siguiente - 1, mes_siguiente, 1
    )

    return fecha_inicio, fecha_fin