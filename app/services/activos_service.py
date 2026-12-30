from app.utils.fechas import fecha_movimiento
from app.services.importes import positivo
from app.db import get_db_connection


def codigo_roma(activo):
    valor = activo.get("codRoma")
    if valor is None:
        return None
    if not isinstance(valor, str):
        raise ValueError("El código ROMA debe ser texto")
    return valor.strip() or None


def get_tipo_activos_servcice():
    conn = get_db_connection()
    try:
        cursor = conn.cursor()

        query = "SELECT COD_TIPO_ACTIVO, tipo_activo FROM activos"

        cursor.execute(query)
        rows = cursor.fetchall()

        return [
            {"codTipActivo": row["cod_tipo_activo"], "nomActivo": row["tipo_activo"]}
            for row in rows
        ]
    finally:
        conn.close()


def insert_activos_servicio(data, cod_cliente):
    activos = data.get("activos", [])

    if not isinstance(activos, list) or len(activos) == 0:
        raise ValueError("activos debe ser una lista con al menos 1 elemento")

    conn = get_db_connection()
    try:
        cursor = conn.cursor()


        sql = """
            INSERT INTO activos_clientes
            (cod_cliente, nom_activo, cod_tipo_activo, coste, vida_util, fec_compra, cod_roma)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """

        params = []
        for activo in activos:
            if activo.get("codTipActivo") is None:
                raise ValueError("Cada compra debe llevar un activo")

            if not str(activo.get("txtVidaUtil", "")).isdigit():
                raise ValueError("Vida util incorrecta")
            params.append(
                (
                    cod_cliente,
                    activo.get("nomActivo"),
                    activo.get("codTipActivo"),
                    positivo(activo.get("txtImp")),
                    int(positivo(activo.get("txtVidaUtil"))),
                    fecha_movimiento(activo.get("fechaActivo")),
                    codigo_roma(activo),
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


def get_activos_cliente(cod_cliente):
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
                SELECT COD_ACTIVO, nom_activo FROM activos_clientes WHERE cod_cliente = %s
            """,
            (cod_cliente,)
        )
        rows = cursor.fetchall()
    
        return [
            {"codActivo": row["cod_activo"], "nomActivo": row["nom_activo"]}
            for row in rows
        ]
    finally:
        conn.close()