import re

from werkzeug.security import generate_password_hash

from app.db import get_db_connection
from app.services.activos_service import codigo_roma
from app.services.importes import positivo
from app.utils.fechas import fecha_movimiento


def documento_valido(doc):
    if re.fullmatch(r"(?:[0-9]{8}|[XYZKLM][0-9]{7})[A-Z]", doc):
        numero = doc[:8].translate(str.maketrans("XYZKLM", "012000"))
        return "TRWAGMYFPDXBNJZSQVHLCKE"[int(numero) % 23] == doc[-1]
    if not re.fullmatch(r"[ABCDEFGHJNPQRSUVW][0-9]{7}[0-9A-J]", doc):
        return False
    valores = [int(c) * (2 if i % 2 == 0 else 1) for i, c in enumerate(doc[1:8])]
    control = -sum(n // 10 + n % 10 for n in valores) % 10
    return ((doc[0] not in "PQRSW" and doc[-1] == str(control)) or
            (doc[0] not in "ABEH" and doc[-1] == "JABCDEFGHI"[control]))


def texto(datos, clave, opcional=False, limite=255):
    valor = datos.get(clave, "")
    if not isinstance(valor, str) or len(valor) > limite or "\0" in valor:
        raise ValueError(f"Revisa el campo {clave}")
    if not opcional and not valor.strip():
        raise ValueError(f"Falta el campo {clave}")
    return valor.strip()


def lista(datos, clave, requerida=False):
    items = datos.get(clave, [])
    if not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
        raise ValueError(f"Revisa {clave}")
    if requerida and not items:
        raise ValueError(f"Faltan datos de {clave}")
    return items


def entero(valor):
    if not re.fullmatch(r"[0-9]{1,18}", str(valor)) or int(valor) < 1:
        raise ValueError("Se esperaba un número entero positivo")
    return int(valor)


def identidad(datos, tercero=False):
    doc = texto(datos, "dniTercero" if tercero else "dni").upper()
    correo = texto(datos, "correoTercero" if tercero else "correo").lower()
    if not documento_valido(doc):
        raise ValueError("Documento incorrecto")
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", correo):
        raise ValueError("Correo incorrecto")
    return (doc, correo, texto(datos, "nomTercero" if tercero else "nombre"),
            texto(datos, "apellTercero" if tercero else "apellidos", tercero))


def insertar_persona(conn, unidad, persona, clave=None, telefono=None, ropo=None):
    fila = conn.execute("""
        INSERT INTO usuarios (dni_cliente,email,nom_cliente,ape_cliente,cod_ud_med,
                              contra,telefono,cod_ropo,fec_alta)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,CURRENT_DATE) RETURNING cod_cliente
    """, (*persona, unidad, clave, telefono, ropo)).fetchone()
    return fila["cod_cliente"]


def guardar_campos(conn, cliente, campos):
    meses = [entero(c.get("mesCierre")) for c in campos]
    cierre = max(meses)
    if cierre > 12:
        raise ValueError("Mes de cierre incorrecto")
    for campo, mes in zip(campos, meses):
        alquiler = campo.get("alquilado")
        if alquiler is not None and not isinstance(alquiler, bool):
            raise ValueError("Alquiler incorrecto")
        sistema = campo.get("codSistemaRiego")
        if sistema is not None:
            sistema = texto(campo, "codSistemaRiego")
            if not conn.execute("""
                SELECT 1 FROM sistemas_riego WHERE cod_sistema_riego = %s
                AND (fecha_alta IS NULL OR fecha_alta <= CURRENT_DATE)
                AND (fecha_baja IS NULL OR fecha_baja > CURRENT_DATE)
            """, (sistema,)).fetchone():
                raise ValueError("Sistema de riego no disponible")
        fila = conn.execute("""
            INSERT INTO explotaciones (cod_cliente,nom_campo,superficie,mes_cierre,
                                       alquilado,coste_alq,ultimo_cierre,cod_sistema_riego)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING cod_campo
        """, (cliente, texto(campo, "nomCampo"), positivo(campo.get("superficie")),
              mes, bool(alquiler), positivo(campo.get("impAlq")) if alquiler else None,
              mes == cierre, sistema)).fetchone()
        vistos = set()
        for cultivo in lista(campo, "cultivos", True):
            fruta = entero(cultivo.get("codFruta"))
            if fruta in vistos:
                raise ValueError("Variedad repetida en el campo")
            vistos.add(fruta)
            conn.execute("""
                INSERT INTO explotaciones_cultivos (cod_campo,cod_fruta,num_arboles)
                VALUES (%s,%s,%s)
            """, (fila["cod_campo"], fruta, entero(cultivo.get("numArboles"))))


def crear_cuenta(datos):
    if not isinstance(datos, dict):
        raise ValueError("Registro incorrecto")
    titular = identidad(datos)
    campos = lista(datos, "explotaciones", True)
    telefono = texto(datos, "telefono", True, 20).replace(" ", "")
    if telefono and not re.fullmatch(r"[6789][0-9]{8}", telefono):
        raise ValueError("Teléfono incorrecto")
    ropo = texto(datos, "ropo", True, 50)
    clave = datos.get("contra")
    if (not isinstance(clave, str) or not 8 <= len(clave) <= 512 or
            not all(re.search(p, clave) for p in ("[a-z]", "[A-Z]", "[0-9]"))):
        raise ValueError("Revisa los requisitos de la contraseña")
    hash_clave = generate_password_hash(clave)
    with get_db_connection() as conn:
        unidad = conn.execute("""
            SELECT cod_ud_med FROM medidas WHERE lower(trim(ud_medida)) = 'ha'
            OR lower(trim(ud_medida_ext)) IN ('hectárea','hectáreas','hectarea','hectareas')
            ORDER BY cod_ud_med LIMIT 1
        """).fetchone()
        if not unidad:
            raise ValueError("Falta la unidad hectárea en el catálogo de medidas")
        ha = unidad["cod_ud_med"]
        cliente = insertar_persona(conn, ha, titular, hash_clave, telefono or None, ropo or None)
        guardar_campos(conn, cliente, campos)
        for activo in lista(datos, "activos"):
            conn.execute("""
                INSERT INTO activos_clientes
                (cod_cliente,nom_activo,cod_tipo_activo,coste,vida_util,fec_compra,cod_roma)
                VALUES (%s,%s,%s,%s,%s,%s,%s)
            """, (cliente, texto(activo, "nomActivo"), entero(activo.get("codTipActivo")),
                  positivo(activo.get("txtImp")), entero(activo.get("txtVidaUtil")),
                  fecha_movimiento(activo.get("fechaActivo")), codigo_roma(activo)))
        documentos = {titular[0]}
        for tercero in lista(datos, "terceros"):
            persona = identidad(tercero, True)
            if persona[0] in documentos:
                raise ValueError("Documento repetido en el registro")
            documentos.add(persona[0])
            asalariado = tercero.get("asalariado")
            if not isinstance(asalariado, bool):
                raise ValueError("Indica si el tercero es asalariado")
            contacto = insertar_persona(conn, ha, persona)
            conn.execute("""
                INSERT INTO terceros (cod_cliente,cod_tercero,salario_anual,horario_mes,fecha_inicio)
                VALUES (%s,%s,%s,%s,CURRENT_DATE)
            """, (cliente, contacto, positivo(tercero.get("salario")) if asalariado else None,
                  positivo(tercero.get("horario")) if asalariado else None))
