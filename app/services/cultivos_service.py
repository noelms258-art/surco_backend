from app.db import get_db_connection


def get_cultivos_service():
    conn = get_db_connection()
    try:
        cursor = conn.cursor()

        query = "SELECT DISTINCT nom_fruta FROM cultivo "

        cursor.execute(query)
        rows = cursor.fetchall()

        return [{"nomFruta": row["nom_fruta"]} for row in rows]
    finally:
        conn.close()


def get_varidades_service(nom_cultivo):
    conn = get_db_connection()
    try:
        cursor = conn.cursor()

        query = "SELECT variedad, cod_fruta FROM cultivo "
        params = []

        if nom_cultivo != "none":
            query += " WHERE nom_fruta like %s"
            params.append(f"{nom_cultivo}%")

        cursor.execute(query, params)
        rows = cursor.fetchall()

        return [{"nomVar": row["variedad"], "codFruta": row["cod_fruta"]} for row in rows]
    finally:
        conn.close()
