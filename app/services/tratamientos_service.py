from datetime import date
from decimal import Decimal, InvalidOperation

from app.db import get_db_connection


# Una opción por compra para mantener el precio que utilizan los informes.
_COMPRAS = """
    SELECT gp.cod_gasto_prod, gp.cod_producto, gp.fec_compra, p.nom_producto,
           p.ud_med_p, m.cod_ud_med,
           gp.unidades_prod - COALESCE(gp.uds_consumido, 0) AS disponible
    FROM gastos_productos gp JOIN productos p USING (cod_producto)
    LEFT JOIN LATERAL (
        SELECT min(cod_ud_med) AS cod_ud_med FROM medidas
        WHERE lower(trim(ud_medida_ext)) = lower(trim(p.ud_med_p))
           OR lower(trim(ud_medida)) = CASE lower(trim(p.ud_med_p))
                WHEN 'litros' THEN 'l' WHEN 'kilos' THEN 'kg'
                ELSE lower(trim(p.ud_med_p)) END
        HAVING count(*) = 1
    ) m ON true
    WHERE gp.cod_cliente = %s AND gp.unidades_prod > 0
      AND upper(trim(p.sub_tip_producto)) IN ('FUNGICIDA','HERBICIDA','INSECTICIDA','MOJANTE')
"""


def _cultivos(cursor, campo, cliente):
    cursor.execute("""
        SELECT e.superficie, c.cod_fruta, c.nom_fruta, c.variedad
        FROM explotaciones e
        LEFT JOIN explotaciones_cultivos ec USING (cod_campo)
        LEFT JOIN cultivo c USING (cod_fruta)
        WHERE e.cod_campo = %s AND e.cod_cliente = %s
        ORDER BY c.nom_fruta, c.variedad
    """, (campo, cliente))
    rows = cursor.fetchall()
    if not rows:
        raise ValueError("Campo no disponible")
    return rows


def opciones_fito(campo, cliente):
    with get_db_connection() as conn:
        cur = conn.cursor()
        rows = _cultivos(cur, campo, cliente)
        cur.execute(_COMPRAS + """
            AND gp.unidades_prod > COALESCE(gp.uds_consumido, 0)
            ORDER BY p.nom_producto, gp.fec_compra DESC
        """, (cliente,))
        return {
            "cultivos": [{"codFruta": r["cod_fruta"], "nombre": " · ".join(
                filter(None, [r["nom_fruta"], r["variedad"]]))} for r in rows if r["cod_fruta"] is not None],
            "compras": [{"codGasto": r["cod_gasto_prod"], "codProd": r["cod_producto"],
                         "nomProd": r["nom_producto"], "unidad": r["ud_med_p"],
                         "disponible": str(r["disponible"]),
                         "fecha": r["fec_compra"].isoformat() if r["fec_compra"] else ""}
                        for r in cur.fetchall()]
        }


def _codigo(valor):
    if not str(valor).isascii() or not str(valor).isdigit() or len(str(valor)) > 19 or int(valor) > 2**63 - 1:
        raise ValueError("Falta un código válido en el tratamiento")
    return int(valor)


def _positivo(valor):
    try:
        n = Decimal(str(valor).replace(",", "."))
    except InvalidOperation:
        raise ValueError("Revisa la cantidad y la superficie") from None
    if not n.is_finite() or n <= 0 or n >= 10**10:
        raise ValueError("La cantidad y la superficie deben ser positivas y válidas")
    return n


def _guardar_fito(cur, t, campo, cliente, frutas):
    if not isinstance(t, dict):
        raise ValueError("Tratamiento incorrecto")
    try:
        inicio = date.fromisoformat(t["fechaTrat"])
        fin = date.fromisoformat(t["fechaFin"])
    except (KeyError, TypeError, ValueError):
        raise ValueError("Revisa las fechas del tratamiento") from None
    if fin < inicio:
        raise ValueError("La fecha final es anterior al inicio")
    compra = _codigo(t.get("codGasto"))
    cur.execute(_COMPRAS + " AND gp.cod_gasto_prod = %s AND gp.cod_producto = %s",
                (cliente, compra, _codigo(t.get("codProd"))))
    producto = cur.fetchone()
    if not producto:
        raise ValueError("La compra seleccionada no corresponde al producto o al usuario")
    manual = t.get("aplicacionManual")
    if not isinstance(manual, bool):
        raise ValueError("Indica cómo se aplicó el tratamiento")
    activo = None if manual else _codigo(t.get("codActivo"))
    if activo is not None:
        cur.execute("SELECT 1 FROM activos_clientes WHERE cod_activo=%s AND cod_cliente=%s", (activo, cliente))
        if not cur.fetchone():
            raise ValueError("Activo no disponible")
    problema = _codigo(t.get("codProblema"))
    motivo = _codigo(t.get("codJustificacion"))
    eficacia = _codigo(t.get("codEficacia"))
    cur.execute("""
        SELECT 1 FROM problemas p WHERE p.cod_problema=%s AND p.cod_tipo_problema=%s AND p.activo
          AND EXISTS (SELECT 1 FROM justificaciones WHERE cod_justificacion=%s AND activo)
          AND EXISTS (SELECT 1 FROM eficacias_tratamiento WHERE cod_eficacia=%s AND activo)
    """, (problema, _codigo(t.get("codTipoProblema")), motivo, eficacia))
    if not cur.fetchone():
        raise ValueError("Revisa el problema, la justificación y la eficacia")
    superficies = t.get("superficies")
    if not isinstance(superficies, dict) or not superficies:
        raise ValueError("Indica la superficie tratada por cultivo")
    detalle = {}
    for clave, valor in superficies.items():
        fruta, ha = _codigo(clave), _positivo(valor)
        if fruta not in frutas or fruta in detalle or ha != ha.quantize(Decimal("0.01")):
            raise ValueError("Revisa el cultivo y la superficie en hectáreas (máximo dos decimales)")
        detalle[fruta] = ha
    notas = t.get("observaciones") or ""
    if not isinstance(notas, str):
        raise ValueError("Observaciones incorrectas")
    cantidad = _positivo(t.get("cantTrat"))
    if cantidad != cantidad.quantize(Decimal("0.0001")):
        raise ValueError("La cantidad admite hasta cuatro decimales")

    # PostgreSQL vuelve a comprobar el saldo si otra transacción modifica la compra.
    cur.execute("""
        UPDATE gastos_productos
        SET uds_consumido = COALESCE(uds_consumido, 0) + %s
        WHERE cod_gasto_prod = %s AND cod_cliente = %s AND cod_producto = %s
          AND unidades_prod - COALESCE(uds_consumido, 0) >= %s
    """, (cantidad, compra, cliente, producto["cod_producto"], cantidad))
    if cur.rowcount != 1:
        raise ValueError(f"Existencias insuficientes para {producto['nom_producto']} (compra #{compra})")

    cur.execute("""
        INSERT INTO tratamientos
            (cod_gasto, cod_producto, cant_trata, cod_campo, fec_trata, cod_cliente,
             fec_fin_trata, cod_problema, cod_justificacion, cod_eficacia, aplicacion_manual,
             cod_activo, cod_ud_med, nombre_comercial, observaciones)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING cod_trata
    """, (compra, producto["cod_producto"], cantidad, campo, inicio, cliente,
          fin, problema, motivo, eficacia, manual, activo, producto["cod_ud_med"],
          producto["nom_producto"], notas.strip() or None))
    codigo = cur.fetchone()["cod_trata"]
    cur.executemany("""
        INSERT INTO tratamientos_cultivos (cod_trata, cod_fruta, superficie_ha) VALUES (%s,%s,%s)
    """, [(codigo, fruta, ha) for fruta, ha in detalle.items()])


def insert_tratamientos_service(tratamientos, campo, cod_cliente):
    if not isinstance(tratamientos, list) or not tratamientos:
        raise ValueError("Añade al menos un tratamiento")
    campo = _codigo(campo)
    with get_db_connection() as conn:
        cur = conn.cursor()
        frutas = {r["cod_fruta"] for r in _cultivos(cur, campo, cod_cliente)}
        for t in tratamientos:
            _guardar_fito(cur, t, campo, cod_cliente, frutas)
    return {"ok": True, "insertados": len(tratamientos)}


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
            FROM justificaciones WHERE activo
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

def get_eficacia_trat_service():
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            SELECT cod_eficacia, nom_eficacia
            FROM eficacias_tratamiento
            WHERE activo = TRUE
        """)
        eficacias = cursor.fetchall()
        return [{
            "codEficacia": efi["cod_eficacia"],
            "nomEficacia": efi["nom_eficacia"]
        }
        for efi in eficacias]
    finally:
        conn.close()
