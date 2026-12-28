from app.utils.fechas import fecha_movimiento
from app.services.importes import positivo
from decimal import Decimal
from app.db import get_db_connection

def get_tipo_ingresos():
    conn = get_db_connection()
    try:
        cursor = conn.cursor()

        query = "SELECT COD_TIP_INGRESO, NOM_INGRESO, forma_ingreso, iva FROM ingresos"
       
        cursor.execute(query)
        rows = cursor.fetchall()

        return [{"codTipIngreso": row["cod_tip_ingreso"], "nomIngreso": row["nom_ingreso"], "fromIngreso": row["forma_ingreso"], "iva": row["iva"]} for row in rows]
    finally:
        conn.close()


def insert_ingresos_service(data, cod_cliente):
    ingresos = data.get("ingresos", [])

    if not isinstance(ingresos, list) or len(ingresos) == 0:
        raise ValueError("ingresos debe ser una lista con al menos 1 elemento")

    conn = get_db_connection()
    try:
        cursor = conn.cursor()

        sql = """
            INSERT INTO ingresos_clientes
            (cod_tip_ingreso, cod_campo, kg_ingreso, imp_ingreso, total_bruto, iva, total_neto, fec_ingreso, estimado, cod_fruta, cod_cliente)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """

        params = []
        for ingreso in ingresos:
            if ingreso.get("codTipIngreso") is None:
                raise ValueError("Falta el tipo de ingreso")

            cursor.execute("SELECT forma_ingreso, iva FROM ingresos WHERE cod_tip_ingreso=%s",
                           (ingreso["codTipIngreso"],))
            tipo = cursor.fetchone()
            if not tipo:
                raise ValueError("Tipo de ingreso desconocido")
            forma = tipo["forma_ingreso"] or ""
            cod_campo = cod_fruta = kg_ingreso = imp_ingreso = None
            if "C" in forma:
                cod_campo = ingreso.get("codCampo")
                cod_fruta = ingreso.get("codFruta")
                cursor.execute("""
                    SELECT 1 FROM explotaciones e JOIN explotaciones_cultivos ec USING (cod_campo)
                    WHERE e.cod_cliente=%s AND e.cod_campo=%s AND ec.cod_fruta=%s
                """, (cod_cliente, cod_campo, cod_fruta))
                if not cursor.fetchone():
                    raise ValueError("Seleccione un cultivo del campo indicado")

            if "H" in forma:
                total_bruto = positivo(ingreso.get("txtHoras")) * positivo(ingreso.get("txtImpHoras"))
            elif "K" in forma and "I" not in forma:
                kg_ingreso = positivo(ingreso.get("txtKgs"))
                imp_ingreso = positivo(ingreso.get("txtImpKgs"))
                total_bruto = kg_ingreso * imp_ingreso
            else:
                total_bruto = positivo(ingreso.get("txtImporte"))

            imp_iva = total_bruto * Decimal(str(tipo["iva"] or 0).replace(",", ".")) / 100
            total_neto = total_bruto - imp_iva
            
            params.append(
                (
                    ingreso.get("codTipIngreso"),
                    cod_campo,
                    kg_ingreso,
                    imp_ingreso if imp_ingreso is not None else total_bruto,
                    total_bruto,
                    imp_iva,
                    total_neto,
                    fecha_movimiento(ingreso.get("fecIngreso")),
                    None,
                    cod_fruta,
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