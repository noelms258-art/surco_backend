from datetime import datetime


def iso_to_ddmmyyyy(fecha_iso):
    dt = datetime.fromisoformat(fecha_iso.replace("Z", "+00:00"))
    return dt.strftime("%d/%m/%Y")

def convertir_fecha(fecha):
    if not fecha:
        return None
    return datetime.strptime(fecha, "%d/%m/%Y").date()


def fecha_movimiento(valor):
    if not isinstance(valor, str):
        raise ValueError("Indica la fecha del movimiento")
    try:
        return datetime.strptime(valor, "%Y-%m-%d").date()
    except ValueError:
        raise ValueError("Fecha de movimiento incorrecta") from None
