from app.db import get_db_connection


def get_usuario(cod_cliente):
    with get_db_connection() as conn:
        return conn.execute("""
            SELECT COALESCE(nom_cliente, '') AS nombre,
                   COALESCE(ape_cliente, '') AS apellidos,
                   COALESCE(dni_cliente, '') AS dni,
                   COALESCE(email, '') AS correo,
                   COALESCE(telefono, '') AS telefono,
                   COALESCE(cod_ropo, '') AS ropo
            FROM usuarios WHERE cod_cliente = %s
        """, (cod_cliente,)).fetchone()


def get_explotaciones(cod_cliente):
    with get_db_connection() as conn:
        campos = conn.execute("""
            SELECT e.cod_campo AS "codCampo", COALESCE(e.nom_campo, '') AS "nomCampo",
                   COALESCE(e.superficie::text, '') AS superficie,
                   COALESCE(e.mes_cierre::text, '') AS "mesCierre",
                   COALESCE(e.mes_cierre = MAX(e.mes_cierre) OVER (), false) AS "ultimoCierre",
                   e.cod_sistema_riego AS "codSistemaRiego", sr.nom_sistema_riego AS "nomSistemaRiego",
                   e.alquilado, COALESCE(e.coste_alq::text, '') AS "impAlq",
                   COALESCE(json_agg(json_build_object(
                       'codFruta', ec.cod_fruta, 'nomFruta', c.nom_fruta,
                       'nomVar', c.variedad, 'numArboles', COALESCE(ec.num_arboles::text, '')
                   ) ORDER BY c.nom_fruta, c.variedad, ec.cod_fruta)
                   FILTER (WHERE ec.cod_fruta IS NOT NULL), '[]'::json) AS cultivos
            FROM explotaciones e
            LEFT JOIN sistemas_riego sr ON sr.cod_sistema_riego = e.cod_sistema_riego
            LEFT JOIN explotaciones_cultivos ec ON ec.cod_campo = e.cod_campo
            LEFT JOIN cultivo c ON c.cod_fruta = ec.cod_fruta
            WHERE e.cod_cliente = %s
            GROUP BY e.cod_campo, sr.nom_sistema_riego, e.nom_campo, e.superficie, e.mes_cierre, e.alquilado, e.coste_alq
            ORDER BY e.nom_campo, e.cod_campo
        """, (cod_cliente,)).fetchall()

    # Compatibilidad con las vistas de una sola variedad.
    for campo in campos:
        if len(campo["cultivos"]) == 1:
            campo.update(campo["cultivos"][0])
    return campos


def get_activos(cod_cliente):
    with get_db_connection() as conn:
        return conn.execute("""
            SELECT cod_activo AS "codActivo", cod_tipo_activo AS "codTipActivo",
                   COALESCE(nom_activo, '') AS "nomActivo",
                   cod_roma AS "codRoma",
                   COALESCE(coste::text, '') AS "txtImp",
                   COALESCE(vida_util::text, '') AS "txtVidaUtil",
                   to_char(fec_compra, 'YYYY-MM-DD') AS "fechaActivo"
            FROM activos_clientes WHERE cod_cliente = %s
            ORDER BY nom_activo, cod_activo
        """, (cod_cliente,)).fetchall()


def get_terceros(cod_cliente):
    with get_db_connection() as conn:
        return conn.execute("""
            SELECT t.cod_tercero AS "codTercero",
                   COALESCE(u.nom_cliente, '') AS "nomTercero",
                   COALESCE(u.ape_cliente, '') AS "apellTercero",
                   COALESCE(u.email, '') AS "correoTercero",
                   COALESCE(u.dni_cliente, '') AS "dniTercero",
                   (t.salario_anual IS NOT NULL OR t.horario_mes IS NOT NULL) AS asalariado,
                   COALESCE(t.salario_anual::text, '') AS salario,
                   COALESCE(t.horario_mes::text, '') AS horario
            FROM terceros t
            JOIN usuarios u ON u.cod_cliente = t.cod_tercero
            WHERE t.cod_cliente = %s
            ORDER BY u.nom_cliente, u.ape_cliente, t.cod_tercero
        """, (cod_cliente,)).fetchall()
