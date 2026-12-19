from decimal import Decimal, InvalidOperation


def positivo(valor):
    try:
        numero = Decimal(str(valor).strip().replace(",", "."))
    except InvalidOperation:
        raise ValueError("Cantidad o importe incorrecto") from None
    if not numero.is_finite() or numero <= 0:
        raise ValueError("La cantidad o importe debe ser positivo")
    return numero


def validar_campo(cursor, cliente, campo):
    cursor.execute("SELECT 1 FROM explotaciones WHERE cod_cliente=%s AND cod_campo=%s",
                   (cliente, campo))
    if not cursor.fetchone():
        raise ValueError("Campo no disponible")
