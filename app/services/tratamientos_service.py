from app.db import get_db_connection
from datetime import datetime


def insert_tratamientos_service(tratamientos, campo, cod_cliente):
    if not isinstance(tratamientos, list) or len(tratamientos) == 0:
        raise ValueError("tratamientos debe ser una lista con al menos 1 elemento")

    conn = get_db_connection()
    try:
        cursor = conn.cursor()

        sql = """
            INSERT INTO Tratamientos
            (COD_GASTO, COD_PRODUCTO, cant_trata, COD_CAMPO, fec_trata, COD_CLIENTE)
            VALUES (%s, %s, %s, %s, %s, %s)
        """

        params = []

        for trat in tratamientos:
            print(trat)
            if trat.get("codProd") is None:
                raise ValueError("Cada tratamiento debe tener un producto")

            dt = datetime.fromisoformat(trat.get("fechaTrat").replace("Z", "+00:00"))
            fecha_formateada = dt.strftime("%d/%m/%Y")

            params.append(
                (
                    trat.get("codGasto"),
                    trat.get("codProd"),
                    float(trat.get("cantTrat")),
                    campo,
                    trat.get("fechaTrat"),
                    cod_cliente
                )
            )

        cursor.executemany(sql, params)
        conn.commit()

        return {
            "ok": True,
            "insertados": len(params),
        }

    except:
        conn.rollback()
        raise
    finally:
        conn.close()

def get_problemas_service(cod_tipo_problema):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            select COD_PROBLEMA, NOM_PROBLEMA, NOM_CIENTIFICO from problemas WHERE  
            cod_tipo_problema = %s AND activo = TRUE order by nom_problema ASC 
        """,  (cod_tipo_problema,))
        problemas = cursor.fetchall()
        return [{
            "codProblema": problema["cod_problema"],
            "nomProblema": problema["nom_problema"],
            "nomCientifico": problema["nom_cientifico"]
        }
        for problema in problemas]
    finally:
        conn.close()

def get_tipo_problemas_service():
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            SELECT cod_tipo_problema,
            nom_tipo_problema
            FROM public.tipos_problemas
            ORDER BY cod_tipo_problema ASC;       
        """)
        tipos_problemas = cursor.fetchall()
        return [{
            "codTipoProblema": problema["cod_tipo_problema"],
            "nomTipoProblema": problema["nom_tipo_problema"]
        }
        for problema in tipos_problemas]
    finally:
        conn.close()

def get_justificaciones_service():
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            SELECT cod_justificacion, nom_justificacion
            FROM public.justificaciones
            ORDER BY cod_justificacion      
        """)
        justificaciones = cursor.fetchall()
        return [{
            "codJustificacion": just["cod_justificacion"],
            "nomJustificacion": just["nom_justificacion"]
        }
        for just in justificaciones]
    finally:
        conn.close()