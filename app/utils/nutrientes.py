from decimal import Decimal

COLUMNAS = ("macro_ph", "macro_n", "macro_k", "macro_ca", "micro_fe", "micro_zn", "micro_mn", "micro_cu")


def unidad(valor):
    texto = (valor or "").strip().lower().replace("³", "3").replace(" ", "")
    return {
        "kilo": "kg", "kilos": "kg", "kilogramo": "kg", "kilogramos": "kg",
        "litro": "l", "litros": "l", "tonelada": "t", "toneladas": "t",
        "gramo": "g", "gramos": "g", "mililitros": "ml",
    }.get(texto, texto)


def aportes(producto, cantidad):
    """Fracciones en masa. None indica que no se puede determinar la masa."""
    fracciones = [Decimal(str(producto[c] or 0)) for c in COLUMNAS]
    if not any(fracciones) or not cantidad:
        return [Decimal(0)] * len(COLUMNAS)
    ud = unidad(producto["ud_med_p"])
    factor = {"kg": 1, "g": Decimal("0.001"), "t": 1000}.get(ud)
    if factor is None:
        litros = {"l": 1, "ml": Decimal("0.001"), "m3": 1000}.get(ud)
        densidad = Decimal(str(producto["densidad"] or 0))
        escala = {"kg/l": 1, "g/ml": 1, "g/cm3": 1, "t/m3": 1,
                  "kg/m3": Decimal("0.001"), "g/l": Decimal("0.001")}.get(
                      unidad(producto["unidad_densidad"]))
        if not litros or not escala or not densidad.is_finite() or densidad <= 0:
            return None
        factor = litros * densidad * escala
    masa = Decimal(str(cantidad)) * factor
    return [masa * fraccion for fraccion in fracciones]
