from app.db import get_db_connection
from datetime import datetime

def get_campos_by_user(cod_cliente):
    conn = get_db_connection()
    params = (datetime.now().year, cod_cliente)
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT t.COD_CAMPO, t.NOM_CAMPO, t.superficie, sum(ec.NUM_ARBOLES) as num_arboles, STRING_AGG(f.nom_fruta, ' - ' ORDER BY f.nom_fruta) AS nom_fruta,
            JSON_AGG(JSON_BUILD_OBJECT('codFruta', f.cod_fruta, 'nomFruta', f.nom_fruta,
                     'variedad', f.variedad) ORDER BY f.nom_fruta, f.variedad) AS frutas,
            CASE 
            WHEN EXISTS (
                SELECT 1
                FROM Plan_abonado pl
                WHERE pl.cod_campo = t.cod_campo
              AND pl.ejercicio = %s
            ) THEN 1
            ELSE 0
            END AS TIENE_PLAN, t.mes_cierre
            FROM explotaciones t, cultivo f, explotaciones_cultivos ec
            WHERE f.cod_fruta = ec.cod_fruta and t.cod_campo = ec.cod_campo and t.cod_cliente = %s
            GROUP BY t.cod_campo, t.nom_campo, t.superficie
            """,
            (params),
        )
        rows = cursor.fetchall()

        return [
            {"codCampo": row["cod_campo"], "nomCampo": row["nom_campo"], "tamaño": row["superficie"],
            "frutas": row["frutas"], "numArboles": row["num_arboles"], "nomFruta": row["nom_fruta"], "tienePlan": row["tiene_plan"], "mesCierre": row["mes_cierre"]} for row in rows
        ]
    finally:
        conn.close()


def get_empleados_by_user(cod_cliente):
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT
                t.COD_TERCERO,
                (
                    SELECT us.NOM_CLIENTE || ' ' || us.APE_CLIENTE
                    FROM Usuarios us
                    WHERE t.COD_TERCERO = us.cod_cliente
                ) AS NOM_CLIENTE
            FROM Terceros t WHERE t.cod_cliente = %s
            """,
            (cod_cliente,),
        )
        rows = cursor.fetchall()

        return [
            {"codTercero": row["cod_tercero"], "nomTercero": row["nom_cliente"]}
            for row in rows
        ]
    finally:
        conn.close()

def get_campo_service(cod_campo):
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
                SELECT e.cod_campo, e.nom_campo, e.superficie, e.mes_cierre, e.alquilado, e.coste_alq, e.ultimo_cierre,
                COALESCE(JSON_AGG(JSON_BUILD_OBJECT('codFruta', c.cod_fruta, 'variedad', c.variedad, 'numArboles', ec.num_arboles, 'nomFruta', c.nom_fruta))
                FILTER(WHERE c.cod_fruta IS NOT NULL), '[]'::json) AS frutas
                FROM explotaciones e LEFT JOIN explotaciones_cultivos ec ON ec.cod_campo = e.cod_campo
                LEFT JOIN cultivo c ON c.cod_fruta = ec.cod_fruta WHERE e.cod_campo = %s 
                GROUP BY e.cod_campo, e.nom_campo, e.superficie, e.mes_cierre, e.alquilado, e.coste_alq, e.ultimo_cierre
            """, (cod_campo,),
        )
        resultado = cursor.fetchone()

        if not resultado:
            return None
        
        return {"codCampo": resultado["cod_campo"], "nomCampo": resultado["nom_campo"], "superficie": resultado["superficie"], "mesCierre": resultado["mes_cierre"],
                "alquilado": resultado["alquilado"], "costeAlq": resultado["coste_alq"], "ultimoCierre": resultado["ultimo_cierre"], "frutas": resultado["frutas"]}
    finally:
        conn.close()

def get_activos_service(cod_cliente):
    return None