from app.db import get_db_connection
from datetime import datetime

def get_campos_by_user(cod_cliente):
    conn = get_db_connection()
    hoy = datetime.now()
    params = (hoy.year, hoy.month, cod_cliente)
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT t.COD_CAMPO, t.NOM_CAMPO, t.superficie, sum(ec.NUM_ARBOLES) as num_arboles, STRING_AGG(f.nom_fruta, ' - ' ORDER BY f.nom_fruta) AS nom_fruta,
            JSON_AGG(JSON_BUILD_OBJECT('codFruta', f.cod_fruta, 'nomFruta', f.nom_fruta,
                     'variedad', f.variedad) ORDER BY f.nom_fruta, f.variedad)
                FILTER (WHERE f.cod_fruta IS NOT NULL) AS frutas,
            CASE 
            WHEN EXISTS (
                SELECT 1
                FROM Plan_abonado pl
                WHERE pl.cod_campo = t.cod_campo
              AND pl.ejercicio + CASE WHEN pl.mes > t.mes_cierre THEN 1 ELSE 0 END
                  = %s + CASE WHEN %s > t.mes_cierre THEN 1 ELSE 0 END
            ) THEN 1
            ELSE 0
            END AS TIENE_PLAN, t.mes_cierre
            FROM explotaciones t
            LEFT JOIN explotaciones_cultivos ec ON t.cod_campo = ec.cod_campo
            LEFT JOIN cultivo f ON f.cod_fruta = ec.cod_fruta
            WHERE t.cod_cliente = %s
            GROUP BY t.cod_campo, t.nom_campo, t.superficie, t.mes_cierre
            """,
            (params),
        )
        rows = cursor.fetchall()

        return [
            {"codCampo": row["cod_campo"], "nomCampo": row["nom_campo"], "tamaño": row["superficie"],
            "frutas": row["frutas"] or [], "numArboles": row["num_arboles"] or 0, "nomFruta": row["nom_fruta"] or "", "tienePlan": row["tiene_plan"], "mesCierre": row["mes_cierre"]} for row in rows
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

def get_campo_service(cod_campo, cod_cliente):
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
                SELECT e.cod_campo, e.nom_campo, e.superficie, e.mes_cierre, e.alquilado, e.coste_alq,
                COALESCE(NULLIF(TRIM(e.ref_cat), ''), d.referencias) AS referencia_catastral,
                d.sigpac,
                e.mes_cierre = (SELECT MAX(x.mes_cierre) FROM explotaciones x WHERE x.cod_cliente=e.cod_cliente) AS ultimo_cierre,
                COALESCE(JSON_AGG(JSON_BUILD_OBJECT('codFruta', c.cod_fruta, 'variedad', c.variedad, 'numArboles', ec.num_arboles, 'nomFruta', c.nom_fruta))
                FILTER(WHERE c.cod_fruta IS NOT NULL), '[]'::json) AS frutas
                FROM explotaciones e
                LEFT JOIN LATERAL (
                    SELECT STRING_AGG(DISTINCT NULLIF(TRIM(ref_cat), ''), ', ' ORDER BY NULLIF(TRIM(ref_cat), '')) AS referencias,
                           STRING_AGG(DISTINCT codigo, ', ' ORDER BY codigo) AS sigpac
                    FROM (
                        SELECT ref_cat, CONCAT_WS('-', provincia, municipio, agregado, zona, poligono, parcela, recinto) AS codigo
                        FROM dgc
                        WHERE cod_campo = e.cod_campo AND cod_cliente = e.cod_cliente
                          AND (fec_baja IS NULL OR fec_baja > CURRENT_DATE)
                    ) recintos
                ) d ON TRUE
                LEFT JOIN explotaciones_cultivos ec ON ec.cod_campo = e.cod_campo
                LEFT JOIN cultivo c ON c.cod_fruta = ec.cod_fruta WHERE e.cod_campo = %s AND e.cod_cliente = %s
                GROUP BY e.cod_campo, e.nom_campo, e.superficie, e.mes_cierre, e.alquilado, e.coste_alq, e.cod_cliente, e.ref_cat, d.referencias, d.sigpac
            """, (cod_campo, cod_cliente),
        )
        resultado = cursor.fetchone()

        if not resultado:
            return None
        
        return {"codCampo": resultado["cod_campo"], "nomCampo": resultado["nom_campo"], "superficie": resultado["superficie"], "mesCierre": resultado["mes_cierre"],
                "referenciaCatastral": resultado["referencia_catastral"], "sigpac": resultado["sigpac"],
                "alquilado": resultado["alquilado"], "costeAlq": resultado["coste_alq"], "ultimoCierre": resultado["ultimo_cierre"], "frutas": resultado["frutas"]}
    finally:
        conn.close()

def get_activos_service(cod_cliente):
    return None