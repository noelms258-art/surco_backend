from datetime import date


def obtener_mes_cierre(
    cursor,
    cod_campo,
):
    cursor.execute(
        """
        SELECT mes_cierre FROM explotaciones WHERE cod_campo = %s
    """,
        (cod_campo,),
    )

    row = cursor.fetchone()
    mes_cierre = row["mes_cierre"] if row else None
    if mes_cierre is None:
        raise ValueError(f"El campo {cod_campo} no tiene mes de cierre informado")

    return mes_cierre


def obtener_cierre_anual(cursor, cod_cliente):
    cursor.execute(
        "SELECT MAX(mes_cierre) AS mes_cierre FROM explotaciones WHERE cod_cliente = %s",
        (cod_cliente,),
    )
    mes = cursor.fetchone()["mes_cierre"]
    return int(mes) if mes is not None else 12


def ejercicios_vigentes(cierre, hoy):
    fin = hoy.year + int(hoy.month > cierre)
    return fin - int(cierre != 12), fin


def periodo_campana(cierre, anio_cierre):
    """Desde el primer día incluido hasta el primer día de la siguiente campaña."""
    if not 1 <= cierre <= 12:
        raise ValueError("Mes de cierre incorrecto")
    mes = cierre % 12 + 1
    inicio = anio_cierre - int(cierre != 12)
    return date(inicio, mes, 1), date(inicio + 1, mes, 1)
