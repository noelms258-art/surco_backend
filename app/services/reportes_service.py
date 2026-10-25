from app.db import get_db_connection
from datetime import date, datetime

from app.utils.utils import obtener_cierre_anual


def get_ingresos_totales_service(cod_cliente):
    conn = get_db_connection()
    cursor = conn.cursor()
    mes_cierre = obtener_cierre_anual(cursor, cod_cliente)
    anio_inicio = datetime.now().year
    anio_fin = anio_inicio + 1

    params = (cod_cliente, anio_inicio, mes_cierre, anio_fin, mes_cierre)
    cursor.execute(
        "SELECT SUM(i.total_bruto) AS total_bruto FROM ingresos_clientes AS i JOIN explotaciones AS t ON i.cod_campo = t.cod_campo WHERE t.cod_cliente = %s"
        " AND ((EXTRACT(YEAR FROM i.fec_ingreso) = %s AND EXTRACT(MONTH FROM i.fec_ingreso) > %s) OR (EXTRACT(YEAR FROM i.fec_ingreso) = %s "
        " AND EXTRACT(MONTH FROM i.fec_ingreso) <= %s))",
        params,
    )

    row = cursor.fetchone()
    ingreso_total = row["total_bruto"] if row else 0
    return [{"ingresoTotal": ingreso_total}]


def get_gastos_totales_service(cod_cliente):
    conn = get_db_connection()
    cursor = conn.cursor()
    mes_cierre = obtener_cierre_anual(cursor, cod_cliente)
    anio_inicio = datetime.now().year
    anio_fin = anio_inicio + 1

    mes_inicio = mes_cierre + 1

    if mes_inicio == 13:
        mes_inicio = 1
        anio_inicio += 1

    fecha_inicio = date(anio_inicio, mes_inicio, 1)
    fecha_fin = date(fecha_inicio.year + 1, fecha_inicio.month, 1)

    paramsTer = (
        fecha_fin,
        fecha_fin,
        fecha_inicio,
        cod_cliente,
        fecha_fin,
        fecha_inicio,
    )
    cursor.execute(
        "select COALESCE(SUM((t.salario_anual / 365.0) * (LEAST(COALESCE(t.fecha_baja, %s::date), %s::date) - GREATEST( t.fecha_inicio, %s::date))), 0"
        ") AS salario_campana from Terceros t where t.cod_cliente = %s AND t.fecha_inicio < %s  AND (t.fecha_baja IS NULL OR t.fecha_baja >= %s )",
        paramsTer,
    )
    row = cursor.fetchone()
    salarios = row["salario_campana"] or 0

    params = (cod_cliente,)
    cursor.execute(
        "select COALESCE(sum((a.coste/NULLIF(a.vida_util, 0))), 0) AS activo_anual from activos_clientes a where a.cod_cliente  = %s"
        " AND CURRENT_DATE < (a.fec_compra + a.vida_util * INTERVAL '1 year')",
        params,
    )
    row = cursor.fetchone()
    activos = row["activo_anual"] or 0

    params_prod = (cod_cliente, anio_inicio, mes_cierre, anio_fin, mes_cierre)
    cursor.execute(
        "select COALESCE(sum(imp_total_prod), 0) AS gastos_prod from gastos_productos where cod_cliente = %s AND "
        " ((EXTRACT(YEAR FROM fec_compra) = %s AND EXTRACT(MONTH FROM fec_compra) > %s) OR (EXTRACT(YEAR FROM fec_compra) = %s "
        " AND EXTRACT(MONTH FROM fec_compra) <= %s))",
        params_prod,
    )
    row_prod = cursor.fetchone()
    productos = row_prod["gastos_prod"] or 0

    cursor.close()
    conn.close()

    return [{"gastosTotales": salarios + activos + productos}]


def get_grafica_culotivo_services(cod_cliente):
    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        mes_cierre = obtener_cierre_anual(cursor, cod_cliente)
        anio_inicio = datetime.now().year
        anio_fin = anio_inicio + 1

        params = (anio_inicio, mes_cierre, anio_fin, mes_cierre)
        resultado = {}
        cultivos_campo = {}

        cursor.execute(
            """
                SELECT ec.cod_campo, c.variedad, ec.cod_fruta, sum(ec.num_arboles) AS num_arboles FROM explotaciones_cultivos ec
                JOIN explotaciones e ON e.cod_campo = ec.cod_campo JOIN cultivo c ON ec.cod_fruta = c.cod_fruta 
                WHERE e.cod_cliente = %s GROUP BY ec.cod_campo, ec.cod_fruta, c.variedad
            """,
            (cod_cliente,),
        )

        for row in cursor.fetchall():
            cod_campo = row["cod_campo"]
            cod_fruta = row["cod_fruta"]
            nom_fruta = row["variedad"]
            num_arboles = row["num_arboles"] or 0

            cultivos_campo.setdefault(cod_campo, []).append(
                {"codFruta": cod_fruta, "numArboles": num_arboles}
            )

            if cod_fruta not in resultado:
                resultado[cod_fruta] = {
                    "codFruta": cod_fruta,
                    "nomFruta": nom_fruta,
                    "KgIngreso": 0.0,
                    "ingresos": 0.0,
                    "gastos": 0.0,
                }

        cursor.execute(
            """
                SELECT  i.cod_fruta, SUM(i.total_neto) AS ingresos, SUM(i.kg_ingreso) AS kg_ingreso FROM ingresos_clientes i
                JOIN explotaciones e ON e.cod_campo = i.cod_campo WHERE e.cod_cliente = %s  
                AND (EXTRACT(YEAR FROM i.fec_ingreso) = %s AND EXTRACT(MONTH FROM i.fec_ingreso) > %s) 
                OR (EXTRACT(YEAR FROM i.fec_ingreso) = %s AND EXTRACT(MONTH FROM i.fec_ingreso) <= %s) GROUP BY i.cod_fruta
            """,
            (cod_cliente, *params),
        )

        for row in cursor.fetchall():
            cod_fruta = row["cod_fruta"]

            if cod_fruta is None:
                continue

            if cod_fruta not in resultado:
                resultado[cod_fruta] = {
                    "codFruta": cod_fruta,
                    "nomFruta": nom_fruta,
                    "KgIngreso": 0.0,
                    "ingresos": 0.0,
                    "gastos": 0.0,
                }

            resultado[cod_fruta]["ingresos"] += float(row["ingresos"] or 0 )
            resultado[cod_fruta]["KgIngreso"] += float(row["kg_ingreso"] or 0 )

        for cod_campo, cultivos in cultivos_campo.items():

            cursor.execute(
                """
                    SELECT COALESCE(SUM((CAST(te.salario_anual AS REAL) / NULLIF(te.horario_mes, 0)) * ta.horas), 0) AS gastos_ter
                    FROM Terceros te JOIN Gastos_Tareas ta ON te.cod_cliente = ta.cod_cliente WHERE te.cod_cliente = %s AND ta.cod_campo = %s
                    AND (EXTRACT(YEAR FROM ta.fec_tarea) = %s AND EXTRACT(MONTH FROM ta.fec_tarea) > %s) 
                    OR (EXTRACT(YEAR FROM ta.fec_tarea) = %s AND EXTRACT(MONTH FROM ta.fec_tarea) <= %s)
                """, (cod_cliente, cod_campo, *params)
            )

            row_salarios = cursor.fetchone()
            salarios = float(row_salarios["gastos_ter"] or 0) if row_salarios else 0.0

            cursor.execute(
                """
                    SELECT COALESCE(SUM((CAST(a.coste AS REAL) / NULLIF(a.vida_util, 0)) * (CAST(ta.horas AS REAL) / NULLIF( 
                    (SELECT SUM(gt.horas) FROM Gastos_Tareas gt WHERE gt.cod_activo = ta.cod_activo AND gt.cod_cliente = ta.cod_cliente 
                    AND ( (EXTRACT(YEAR FROM gt.fec_tarea) = %s AND EXTRACT(MONTH FROM gt.fec_tarea) > %s) 
                    OR (EXTRACT(YEAR FROM gt.fec_tarea) = %s AND EXTRACT(MONTH FROM gt.fec_tarea) <= %s) )), 0))), 0) AS gasto_activo 
                    FROM activos_clientes a JOIN Gastos_Tareas ta ON a.cod_cliente = ta.cod_cliente AND a.cod_activo = ta.cod_activo
                    WHERE a.cod_cliente = %s AND ta.cod_campo = %s AND ((EXTRACT(YEAR FROM ta.fec_tarea) = %s AND EXTRACT(MONTH FROM ta.fec_tarea) > %s)
                    OR (EXTRACT(YEAR FROM ta.fec_tarea) = %s AND EXTRACT(MONTH FROM ta.fec_tarea) <= %s))
                """, (*params, cod_cliente, cod_campo, *params)
            )

            row_activos = cursor.fetchone()
            activos = float(row_activos["gasto_activo"] or 0) if row_activos else 0.0

            cursor.execute(
                """
                    SELECT COALESCE(SUM(t.cant_trata * gp.imp_ud_prod), 0) AS gasto_productos FROM Tratamientos t
                    JOIN gastos_productos gp ON gp.cod_gasto_prod = t.cod_gasto WHERE  t.cod_cliente = %s AND t.cod_campo = %s
                    AND ((EXTRACT(YEAR FROM t.fec_trata) = %s AND EXTRACT(MONTH FROM t.fec_trata) > %s )
                    OR (EXTRACT(YEAR FROM t.fec_trata) = %s AND EXTRACT(MONTH FROM t.fec_trata) <= %s ))
                """, (cod_cliente, cod_campo, *params)
            )

            row_productos = cursor.fetchone()
            productos = float(row_productos["gasto_productos"] or 0) if row_productos else 0.0

            gastos_campo = salarios + activos + productos

            total_arboles = sum(float(cultivo["numArboles"]) for cultivo in cultivos)

            if total_arboles <= 0:
                continue

            for cultivo in cultivos:
                cod_fruta = cultivo["codFruta"]
                porcentaje = (float(cultivo["numArboles"]) / total_arboles)

                resultado[cod_fruta]["gastos"] += (gastos_campo * porcentaje)

        return list(resultado.values())
    finally:
        cursor.close()
        conn.close()


def get_grafica_campos_servicio(cod_cliente):
    conn = get_db_connection()
    cursor = conn.cursor()

    mes_cierre = obtener_cierre_anual(cursor, cod_cliente)
    anio_inicio = datetime.now().year
    anio_fin = anio_inicio + 1

    params = (cod_cliente, anio_inicio, mes_cierre, anio_fin, mes_cierre)
    resultado = {}

    cursor.execute(
        """
        SELECT i.cod_campo, t.nom_campo, t.superficie, SUM(i.total_neto) AS total_ingresos, SUM(i.kg_ingreso) as kg_ingreso FROM ingresos_clientes i, explotaciones t WHERE t.cod_campo = i.cod_campo
          AND t.cod_cliente = %s AND ((EXTRACT(YEAR FROM i.fec_ingreso) = %s AND EXTRACT(MONTH FROM i.fec_ingreso) > %s ) OR 
          (EXTRACT(YEAR FROM i.fec_ingreso) = %s AND EXTRACT(MONTH FROM i.fec_ingreso) <= %s )) GROUP BY i.cod_campo, t.nom_campo, t.superficie
        """,
        params,
    )

    for row in cursor.fetchall():

        cod_campo = row["cod_campo"]
        nom_campo = row["nom_campo"] or ""
        superficie = row["superficie"] or 0
        kg_ingreso = row["kg_ingreso"] or 0
        ingresos = row["total_ingresos"] or 0

        paramsTar = (
            cod_cliente,
            cod_campo,
            anio_inicio,
            mes_cierre,
            anio_fin,
            mes_cierre,
        )

        cursor.execute(
            """
            SELECT COALESCE( SUM( (CAST(te.salario_anual AS REAL) / NULLIF(te.horario_mes, 0)) * ta.horas ), 0 ) AS gastos_ter
            FROM Terceros te, Gastos_Tareas ta WHERE te.cod_cliente = ta.cod_cliente AND te.cod_cliente = %s AND ta.cod_campo = %s 
            AND ((EXTRACT(YEAR FROM ta.fec_tarea) = %s AND EXTRACT(MONTH FROM ta.fec_tarea) > %s ) OR
            (EXTRACT(YEAR FROM ta.fec_tarea) = %s AND EXTRACT(MONTH FROM ta.fec_tarea) <= %s ))
            """,
            paramsTar,
        )

        row_salarios = cursor.fetchone()
        salarios = float(row_salarios["gastos_ter"] or 0) if row_salarios else 0.0

        paramsActivos = (
            anio_inicio,
            mes_cierre,
            anio_fin,
            mes_cierre,
            cod_cliente,
            anio_inicio,
            mes_cierre,
            anio_fin,
            mes_cierre,
            cod_campo,
        )

        cursor.execute(
            """
            SELECT COALESCE( SUM( (CAST(a.coste AS REAL) / NULLIF(a.vida_util, 0)) * ( CAST(ta.horas AS REAL) /
             NULLIF(( SELECT SUM(gt.horas) FROM Gastos_Tareas gt  WHERE gt.cod_activo = ta.cod_activo AND gt.cod_cliente = ta.cod_cliente
             AND ((EXTRACT(YEAR FROM gt.fec_tarea) = %s AND EXTRACT(MONTH FROM gt.fec_tarea) > %s ) OR
             (EXTRACT(YEAR FROM gt.fec_tarea) = %s AND EXTRACT(MONTH FROM gt.fec_tarea) <= %s ) ) ), 0 ))), 0 ) AS gasto_activo 
             FROM activos_clientes a, Gastos_Tareas ta WHERE a.cod_cliente = ta.cod_cliente AND a.cod_activo = ta.cod_activo AND a.cod_cliente = %s 
             AND ((EXTRACT(YEAR FROM ta.fec_tarea) = %s AND EXTRACT(MONTH FROM ta.fec_tarea) > %s ) OR
             (EXTRACT(YEAR FROM ta.fec_tarea) = %s AND EXTRACT(MONTH FROM ta.fec_tarea) <= %s )) AND ta.cod_campo = %s
            """,
            paramsActivos,
        )

        row_activos = cursor.fetchone()
        activos = float(row_activos["gasto_activo"] or 0) if row_activos else 0.0

        paramsProd = (
            cod_cliente,
            cod_campo,
            anio_inicio,
            mes_cierre,
            anio_fin,
            mes_cierre,
        )

        cursor.execute(
            """
            SELECT t.cod_campo, COALESCE(SUM(t.cant_trata * gp.imp_ud_prod)) AS gasto_productos FROM tratamientos t JOIN gastos_productos gp
            ON gp.cod_gasto_prod = t.cod_gasto WHERE t.cod_cliente = %s AND t.cod_campo = %s AND 
            ((EXTRACT(YEAR FROM t.fec_trata) = %s AND EXTRACT(MONTH FROM t.fec_trata) > %s ) OR 
            (EXTRACT(YEAR FROM t.fec_trata) = %s AND EXTRACT(MONTH FROM t.fec_trata) <= %s )) GROUP BY t.cod_campo
            """,
            paramsProd,
        )

        row_productos = cursor.fetchone()
        productos = (
            float(row_productos["gasto_productos"] or 0) if row_productos else 0.0
        )

        resultado[cod_campo] = {
            "codCampo": cod_campo,
            "nomCampo": nom_campo,
            "superficie": superficie,
            "kgIngreso": kg_ingreso,
            "ingresos": ingresos,
            "gastos": salarios + activos + productos,
        }

    cursor.close()
    conn.close()

    return resultado


def get_desglose_gastos_campo_servicio(cod_cliente, cod_campo):
    conn = get_db_connection()
    cursor = conn.cursor()

    resultado = {}

    mes_cierre = obtener_cierre_anual(cursor, cod_cliente)
    anio_inicio = datetime.now().year
    anio_fin = anio_inicio + 1

    paramsTar = (cod_cliente, cod_campo, anio_inicio, mes_cierre, anio_fin, mes_cierre)

    cursor.execute(
        """
        SELECT COALESCE( SUM( (CAST(te.salario_anual AS REAL) / NULLIF(te.horario_mes, 0)) * ta.horas ), 0 ) AS gastos_ter
        FROM Terceros te, Gastos_Tareas ta WHERE te.cod_cliente = ta.cod_cliente AND te.cod_cliente = %s AND ta.cod_campo = %s 
        AND ((EXTRACT(YEAR FROM ta.fec_tarea) = %s AND EXTRACT(MONTH FROM ta.fec_tarea) > %s ) OR
        (EXTRACT(YEAR FROM ta.fec_tarea) = %s AND EXTRACT(MONTH FROM ta.fec_tarea) <= %s ))
        """,
        paramsTar,
    )

    row_salarios = cursor.fetchone()
    salarios = float(row_salarios["gastos_ter"] or 0) if row_salarios else 0.0

    paramsActivos = (
        anio_inicio,
        mes_cierre,
        anio_fin,
        mes_cierre,
        cod_cliente,
        anio_inicio,
        mes_cierre,
        anio_fin,
        mes_cierre,
        cod_campo,
    )

    cursor.execute(
        """
        SELECT COALESCE( SUM( (CAST(a.coste AS REAL) / NULLIF(a.vida_util, 0)) * ( CAST(ta.horas AS REAL) /
        NULLIF(( SELECT SUM(gt.horas) FROM Gastos_Tareas gt  WHERE gt.cod_activo = ta.cod_activo AND gt.cod_cliente = ta.cod_cliente
        AND ((EXTRACT(YEAR FROM gt.fec_tarea) = %s AND EXTRACT(MONTH FROM gt.fec_tarea) > %s ) OR
        (EXTRACT(YEAR FROM gt.fec_tarea) = %s AND EXTRACT(MONTH FROM gt.fec_tarea) <= %s ) ) ), 0 ))), 0 ) AS gasto_activo 
        FROM activos_clientes a, Gastos_Tareas ta WHERE a.cod_cliente = ta.cod_cliente AND a.cod_activo = ta.cod_activo AND a.cod_cliente = %s 
        AND ((EXTRACT(YEAR FROM ta.fec_tarea) = %s AND EXTRACT(MONTH FROM ta.fec_tarea) > %s ) OR
        (EXTRACT(YEAR FROM ta.fec_tarea) = %s AND EXTRACT(MONTH FROM ta.fec_tarea) <= %s )) AND ta.cod_campo = %s
        """,
        paramsActivos,
    )

    row_activos = cursor.fetchone()
    activos = float(row_activos["gasto_activo"] or 0) if row_activos else 0.0

    paramsProd = (cod_cliente, cod_campo, anio_inicio, mes_cierre, anio_fin, mes_cierre)

    cursor.execute(
        """
        SELECT t.cod_campo, COALESCE(SUM(t.cant_trata * gp.imp_ud_prod)) AS gasto_productos FROM tratamientos t JOIN gastos_productos gp
        ON gp.cod_gasto_prod = t.cod_gasto WHERE t.cod_cliente = %s AND t.cod_campo = %s AND 
        ((EXTRACT(YEAR FROM t.fec_trata) = %s AND EXTRACT(MONTH FROM t.fec_trata) > %s ) OR 
        (EXTRACT(YEAR FROM t.fec_trata) = %s AND EXTRACT(MONTH FROM t.fec_trata) <= %s )) GROUP BY t.cod_campo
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
    }

    cursor.close()
    conn.close()

    return resultado


def get_desglose_gastos_cultivo_servicio(cod_cliente, cod_fruta):
    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        mes_cierre = obtener_cierre_anual(cursor, cod_cliente)
        anio_inicio = datetime.now().year
        anio_fin = anio_inicio + 1

        params = (anio_inicio, mes_cierre, anio_fin, mes_cierre)

        resultado = {
            "codFruta": cod_fruta,
            "salarios": 0.0,
            "activos": 0.0,
            "productos": 0.0
        }

        # 1. OBTENER CAMPOS QUE CONTIENEN ESTE CULTIVO
        # Y CALCULAR SU PORCENTAJE DE ÁRBOLES

        cursor.execute(
            """
            SELECT ec.cod_campo, SUM(ec.num_arboles) AS num_arboles, (SELECT COALESCE(SUM(ec2.num_arboles), 0) FROM explotaciones_cultivos ec2
            WHERE ec2.cod_campo = ec.cod_campo ) AS total_arboles FROM explotaciones_cultivos ec JOIN explotaciones e ON e.cod_campo = ec.cod_campo
            WHERE e.cod_cliente = %s AND ec.cod_fruta = %s GROUP BY ec.cod_campo
            """,
            (cod_cliente, cod_fruta)
        )

        campos = cursor.fetchall()

        # 2. RECORRER LOS CAMPOS DEL CULTIVO
        for campo in campos:
            cod_campo = campo["cod_campo"]
            num_arboles = float(campo["num_arboles"] or 0)

            total_arboles = float(campo["total_arboles"] or 0)

            if total_arboles <= 0:
                continue

            porcentaje = num_arboles / total_arboles

            # 3. GASTOS DE SALARIOS
            cursor.execute(
                """
                    SELECT COALESCE(SUM((CAST(te.salario_anual AS REAL) / NULLIF(te.horario_mes, 0)) * ta.horas), 0) AS gastos_ter
                    FROM Terceros te JOIN Gastos_Tareas ta ON te.cod_cliente = ta.cod_cliente WHERE te.cod_cliente = %s
                    AND ta.cod_campo = %s AND ((EXTRACT(YEAR FROM ta.fec_tarea) = %s AND EXTRACT(MONTH FROM ta.fec_tarea) > %s)
                    OR (EXTRACT(YEAR FROM ta.fec_tarea) = %s AND EXTRACT(MONTH FROM ta.fec_tarea) <= %s))
                """,
                (cod_cliente, cod_campo, *params)
            )

            row_salarios = cursor.fetchone()

            salarios = float(row_salarios["gastos_ter"] or 0) if row_salarios else 0.0

            # 4. GASTOS DE ACTIVOS
            cursor.execute(
                """
                    SELECT COALESCE(SUM((CAST(a.coste AS REAL) / NULLIF(a.vida_util, 0)) * (CAST(ta.horas AS REAL) /
                    NULLIF((SELECT SUM(gt.horas) FROM Gastos_Tareas gt WHERE gt.cod_activo = ta.cod_activo AND gt.cod_cliente = ta.cod_cliente
                    AND ((EXTRACT(YEAR FROM gt.fec_tarea) = %s AND EXTRACT(MONTH FROM gt.fec_tarea) > %s)
                    OR(EXTRACT(YEAR FROM gt.fec_tarea) = %s AND EXTRACT(MONTH FROM gt.fec_tarea) <= %s))), 0))), 0) AS gasto_activo
                    FROM activos_clientes a JOIN Gastos_Tareas ta ON a.cod_cliente = ta.cod_cliente AND a.cod_activo = ta.cod_activo
                    WHERE a.cod_cliente = %s AND ((EXTRACT(YEAR FROM ta.fec_tarea) = %s AND EXTRACT(MONTH FROM ta.fec_tarea) > %s)
                    OR (EXTRACT(YEAR FROM ta.fec_tarea) = %s AND EXTRACT(MONTH FROM ta.fec_tarea) <= %s)) AND ta.cod_campo = %s
                """,
                (*params, cod_cliente, *params, cod_campo)
            )

            row_activos = cursor.fetchone()

            activos = float(row_activos["gasto_activo"] or 0) if row_activos else 0.0

            # 5. GASTOS DE PRODUCTOS
            cursor.execute(
                """
                    SELECT COALESCE(SUM(t.cant_trata * gp.imp_ud_prod), 0) AS gasto_productos FROM tratamientos t
                    JOIN gastos_productos gp ON gp.cod_gasto_prod = t.cod_gasto WHERE t.cod_cliente = %s AND t.cod_campo = %s
                    AND ((EXTRACT(YEAR FROM t.fec_trata) = %s AND EXTRACT(MONTH FROM t.fec_trata) > %s)
                    OR (EXTRACT(YEAR FROM t.fec_trata) = %s AND EXTRACT(MONTH FROM t.fec_trata) <= %s))
                """,
                (cod_cliente, cod_campo, *params)
            )

            row_productos = cursor.fetchone()

            productos = float(row_productos["gasto_productos"] or 0) if row_productos else 0.0

            # 6. DISTRIBUIR Y ACUMULAR GASTOS POR CULTIVO
            resultado["salarios"] += salarios * porcentaje
            resultado["activos"] += activos * porcentaje
            resultado["productos"] += productos * porcentaje

        return resultado

    finally:
        cursor.close()
        conn.close()
