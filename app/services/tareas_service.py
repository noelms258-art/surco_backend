from app.services.importes import positivo, validar_campo
from app.db import get_db_connection


def get_tareas_service():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("select COD_TAREA, NOM_TAREA, activo from Tareas")
    rows = cursor.fetchall()

    return [
        {
            "codTarea": row["cod_tarea"],
            "nomTarea": row["nom_tarea"],
            "usaActivo": row["activo"],
        }
        for row in rows
    ]


def insert_tareas_service(data, cod_cliente):
    tareas = data.get("tareas", [])
    if not isinstance(tareas, list) or not tareas:
        raise ValueError("Faltan tareas")
    conn = get_db_connection()
    cursor = conn.cursor()
    sql = """
                INSERT INTO gastos_tareas
                (cod_tarea, cod_campo, cod_cliente, horas, fec_tarea, cod_activo, cod_tercero)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """
    try:
        params = []
        for tarea in tareas:
            if tarea.get("codTarea") is None:
                raise ValueError("Cada compra debe llevar una tarea")
    
            validar_campo(cursor, cod_cliente, tarea.get("codCampo"))
            cursor.execute("""
                SELECT 1 FROM terceros WHERE cod_cliente=%s AND cod_tercero=%s
            """, (cod_cliente, tarea.get("codTercero")))
            if not cursor.fetchone():
                raise ValueError("Tercero no disponible")
            if tarea.get("codActivo") is not None:
                cursor.execute("SELECT 1 FROM activos_clientes WHERE cod_cliente=%s AND cod_activo=%s",
                               (cod_cliente, tarea["codActivo"]))
                if not cursor.fetchone():
                    raise ValueError("Activo no disponible")
            params.append(
                (
                    tarea.get("codTarea"),
                    tarea.get("codCampo"),
                    cod_cliente,
                    positivo(tarea.get("txtHoras")),
                    tarea.get("fechaTarea"),
                    tarea.get("codActivo"), tarea["codTercero"]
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
