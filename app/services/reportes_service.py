from collections import defaultdict
from decimal import Decimal
from app.db import get_db_connection
from datetime import date, timedelta

from app.utils.utils import obtener_cierre_anual, periodo_campana, ejercicios_vigentes



CATEGORIAS = ("salarios", "activos", "productos", "operativos", "administrativos", "iva")


def total_campo(desglose):
    return sum(desglose[k] for k in CATEGORIAS)


def campanas_disponibles(cursor, cliente):
    cursor.execute("""
        SELECT MAX(mes_cierre) AS cierre_global, MIN(mes_cierre) AS primer_cierre
        FROM explotaciones WHERE cod_cliente = %s
    """, (cliente,))
    fila = cursor.fetchone()
    hoy = _hoy()
    # El primer campo que cierra abre la siguiente campaña antes que el resto.
    actual = ejercicios_vigentes(int(fila["cierre_global"] or 12), hoy)[1]
    ultima = ejercicios_vigentes(int(fila["primer_cierre"] or 12), hoy)[1]
    return {"anioCierre": actual, "ultimoAnioDisponible": ultima}


def campana_actual(cliente):
    with get_db_connection() as conn, conn.cursor() as cursor:
        return campanas_disponibles(cursor, cliente)


SIN_CAMPO = "sin_campo"


def _fecha(valor):
    return date.fromisoformat(str(valor)[:10]) if valor else None


def _mes(fecha):
    return fecha.year * 12 + fecha.month - 1


def _numero(valor):
    return Decimal(str(valor or 0))


def _hoy():
    return date.today()


def _costes_mensuales(cursor, cliente, periodos, gastos, hoy):
    """Distribuir por mes natural antes de filtrar las campañas de cada campo."""
    inicio = min(i for i, _ in periodos.values())
    fin = min(max(f for _, f in periodos.values()), hoy + timedelta(days=1))
    horas = defaultdict(lambda: defaultdict(Decimal))
    cursor.execute("""
        SELECT cod_campo, cod_tercero, cod_activo, fec_tarea, horas
        FROM gastos_tareas WHERE cod_cliente=%s AND fec_tarea >= %s AND fec_tarea < %s
    """, (cliente, inicio, fin))
    for tarea in cursor.fetchall():
        campo = tarea["cod_campo"] if tarea["cod_campo"] is not None else SIN_CAMPO
        if campo not in periodos or _numero(tarea["horas"]) <= 0:
            continue
        for categoria, clave in (("salarios", "cod_tercero"), ("activos", "cod_activo")):
            if tarea[clave] is not None:
                horas[categoria, tarea[clave], _mes(_fecha(tarea["fec_tarea"]))][campo] += _numero(tarea["horas"])

    def repartir(categoria, codigo, anual, alta, baja):
        desde = max(_mes(inicio), alta if alta is not None else _mes(inicio))
        hasta = min(_mes(fin) + 1, _mes(hoy) + 1, baja if baja is not None else _mes(hoy) + 1)
        for mes in range(desde, hasta):
            reparto = horas.get((categoria, codigo, mes)) or {SIN_CAMPO: Decimal(1)}
            total = sum(reparto.values())
            for campo, peso in reparto.items():
                primero, limite = periodos[campo]
                if _mes(primero) <= mes < _mes(limite):
                    gastos[campo][categoria] += anual * peso / (12 * total)

    cursor.execute("""SELECT cod_tercero, salario_anual, fecha_inicio, fecha_baja
                      FROM terceros WHERE cod_cliente=%s AND salario_anual > 0""", (cliente,))
    for empleado in cursor.fetchall():
        alta, baja = _fecha(empleado["fecha_inicio"]), _fecha(empleado["fecha_baja"])
        repartir("salarios", empleado["cod_tercero"], _numero(empleado["salario_anual"]),
                 _mes(alta) if alta else None, _mes(baja) + 1 if baja else None)

    cursor.execute("""SELECT cod_activo, coste, vida_util, fec_compra FROM activos_clientes
                      WHERE cod_cliente=%s AND vida_util > 0 AND fec_compra IS NOT NULL""", (cliente,))
    for activo in cursor.fetchall():
        alta = _mes(_fecha(activo["fec_compra"]))
        vida = _numero(activo["vida_util"])
        repartir("activos", activo["cod_activo"], _numero(activo["coste"]) / vida,
                 alta, alta + int(vida * 12))


def _informe(cursor, cliente, anio):
    cursor.execute("""SELECT cod_campo, nom_campo, superficie, mes_cierre
                      FROM explotaciones WHERE cod_cliente=%s""", (cliente,))
    campos = {c["cod_campo"]: c for c in cursor.fetchall()}
    periodos = {k: periodo_campana(int(c["mes_cierre"]), anio) for k, c in campos.items()}
    cierre = max((int(c["mes_cierre"]) for c in campos.values()), default=12)
    periodos[SIN_CAMPO] = periodo_campana(cierre, anio)
    gastos = {k: dict.fromkeys(CATEGORIAS, Decimal(0)) for k in periodos}
    hoy = _hoy()
    _costes_mensuales(cursor, cliente, periodos, gastos, hoy)
    resumen, ventas = {}, []
    for campo, (inicio, fin) in periodos.items():
        sin_campo = campo == SIN_CAMPO
        filtro = "cod_campo IS NULL" if sin_campo else "cod_campo = %s"
        params = (cliente, inicio, min(fin, hoy + timedelta(days=1)))
        if not sin_campo:
            params += (campo,)
        cursor.execute(f"""
            SELECT cod_fruta, SUM(total_bruto) AS bruto, SUM(iva) AS iva, SUM(kg_ingreso) AS kg
            FROM ingresos_clientes WHERE cod_cliente=%s AND fec_ingreso >= %s AND fec_ingreso < %s
            AND {filtro} GROUP BY cod_fruta
        """, params)
        ingresos = kg = Decimal(0)
        for venta in cursor.fetchall():
            ingresos += _numero(venta["bruto"])
            kg += _numero(venta["kg"])
            gastos[campo]["iva"] += _numero(venta["iva"])
            if not sin_campo and venta["cod_fruta"] is not None:
                ventas.append(venta)

        cursor.execute(f"""
            SELECT g.tip_gasto, SUM(gc.imp_gasto) AS importe
            FROM gastos_cliente gc JOIN gastos g USING (cod_tip_gasto)
            WHERE gc.cod_cliente=%s AND gc.fec_gasto >= %s AND gc.fec_gasto < %s
            AND gc.{filtro} GROUP BY g.tip_gasto
        """, params)
        for fila in cursor.fetchall():
            categoria = "operativos" if (fila["tip_gasto"] or "").strip().upper() == "OPERATIVOS" else "administrativos"
            gastos[campo][categoria] += _numero(fila["importe"])
        if not sin_campo:
            cursor.execute("""
                SELECT SUM(t.cant_trata * gp.imp_ud_prod) AS importe
                FROM tratamientos t JOIN gastos_productos gp ON gp.cod_gasto_prod=t.cod_gasto
                  AND gp.cod_cliente=t.cod_cliente
                WHERE t.cod_cliente=%s AND t.fec_trata >= %s AND t.fec_trata < %s AND t.cod_campo=%s
            """, params)
            gastos[campo]["productos"] = _numero(cursor.fetchone()["importe"])
        coste = total_campo(gastos[campo])
        if not sin_campo or ingresos or coste:
            resumen[campo] = dict(codCampo=campo, nomCampo="Sin campo" if sin_campo else campos[campo]["nom_campo"],
                                  superficie=0 if sin_campo else campos[campo]["superficie"],
                                  ingresos=float(ingresos), kgIngreso=float(kg), gastos=float(coste))
    return resumen, gastos, ventas


def _consultar(cliente, anio, por_cultivo=False):
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        resumen, gastos, ventas = _informe(cursor, cliente, anio)
        if not por_cultivo:
            return resumen, gastos
        cursor.execute("""
            SELECT ec.cod_campo, ec.cod_fruta, c.variedad, SUM(ec.num_arboles) AS arboles
            FROM explotaciones_cultivos ec JOIN explotaciones e ON e.cod_campo=ec.cod_campo
            JOIN cultivo c ON c.cod_fruta=ec.cod_fruta
            WHERE e.cod_cliente=%s GROUP BY ec.cod_campo, ec.cod_fruta, c.variedad
        """, (cliente,))
        filas = cursor.fetchall()
        arboles = defaultdict(Decimal)
        cultivos, detalle = {}, {}
        for fila in filas:
            fruta = fila["cod_fruta"]
            arboles[fila["cod_campo"]] += _numero(fila["arboles"])
            cultivos[fruta] = dict(codFruta=fruta, nomFruta=fila["variedad"], ingresos=0,
                                   kgIngreso=0, superficie=0, gastos=0)
            detalle[fruta] = dict.fromkeys(CATEGORIAS, Decimal(0))
        for fila in filas:
            campo, fruta = fila["cod_campo"], fila["cod_fruta"]
            if arboles[campo] <= 0:
                continue
            peso = _numero(fila["arboles"]) / arboles[campo]
            cultivos[fruta]["superficie"] += float(_numero(resumen[campo]["superficie"]) * peso)
            for categoria in CATEGORIAS:
                detalle[fruta][categoria] += gastos[campo][categoria] * peso
            cultivos[fruta]["gastos"] = float(total_campo(detalle[fruta]))
        for venta in ventas:
            fruta = venta["cod_fruta"]
            if fruta not in cultivos:
                cursor.execute("SELECT variedad FROM cultivo WHERE cod_fruta=%s", (fruta,))
                nombre = cursor.fetchone()
                cultivos[fruta] = dict(codFruta=fruta, nomFruta=nombre["variedad"] if nombre else "",
                                       ingresos=0, kgIngreso=0, superficie=0, gastos=0)
                detalle[fruta] = dict.fromkeys(CATEGORIAS, Decimal(0))
            cultivos[fruta]["ingresos"] += float(venta["bruto"] or 0)
            cultivos[fruta]["kgIngreso"] += float(venta["kg"] or 0)
        return cultivos, detalle
    finally:
        conn.close()


def get_ingresos_totales_service(cod_cliente, anio_cierre):
    campos, _ = _consultar(cod_cliente, anio_cierre)
    return [{"ingresoTotal": sum(c["ingresos"] for c in campos.values())}]


def get_gastos_totales_service(cod_cliente, anio_cierre):
    campos, _ = _consultar(cod_cliente, anio_cierre)
    return [{"gastosTotales": sum(c["gastos"] for c in campos.values())}]


def get_grafica_campos_servicio(cod_cliente, anio_cierre):
    campos, _ = _consultar(cod_cliente, anio_cierre)
    return {str(k): v for k, v in campos.items()}


def get_grafica_culotivo_services(cod_cliente, anio_cierre):
    return list(_consultar(cod_cliente, anio_cierre, True)[0].values())


def get_desglose_gastos_campo_servicio(cod_cliente, cod_campo, anio_cierre):
    _, gastos = _consultar(cod_cliente, anio_cierre)
    if cod_campo != SIN_CAMPO and not str(cod_campo).isdecimal():
        return {}
    clave = SIN_CAMPO if cod_campo == SIN_CAMPO else int(cod_campo)
    if clave not in gastos:
        return {}
    return {cod_campo: dict(codCampo=clave, **{k: float(v) for k, v in gastos[clave].items()})}


def get_desglose_gastos_cultivo_servicio(cod_cliente, cod_fruta, anio_cierre):
    _, gastos = _consultar(cod_cliente, anio_cierre, True)
    detalle = gastos.get(int(cod_fruta), dict.fromkeys(CATEGORIAS, 0))
    return dict(codFruta=cod_fruta, **{k: float(v) for k, v in detalle.items()})


def obtener_periodo_campana_campo(
    cursor, cod_cliente, cod_campo, anio_cierre
):
    # Mes de cierre del campo solicitado
    cursor.execute(
        """
        SELECT mes_cierre
        FROM explotaciones
        WHERE cod_cliente = %s
          AND cod_campo = %s
        """,
        (cod_cliente, cod_campo)
    )

    row = cursor.fetchone()

    if not row:
        raise ValueError("No se ha encontrado el campo")

    mes_cierre_campo = int(row["mes_cierre"])

    return periodo_campana(mes_cierre_campo, anio_cierre)
