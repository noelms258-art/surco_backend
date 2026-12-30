"""Registro conjunto de la actuación, el consumo y el cumplimiento interno."""
from datetime import date
from decimal import Decimal
import re
import hashlib
import json

from app.db import get_db_connection
from app.utils.nutrientes import unidad as normalizar_unidad
from app.services.tratamientos_service import _codigo, _cultivos


def _numero(valor, escala=4, admite_cero=False):
    texto = str(valor).replace(",", ".")
    if not re.fullmatch(r"[0-9]{1,10}(?:\.[0-9]{1,%d})?" % escala, texto):
        raise ValueError("Revisa las cantidades, superficies y concentraciones")
    n = Decimal(texto)
    if not n and not admite_cero:
        raise ValueError("Las cantidades y superficies deben ser positivas")
    return n


def _texto(valor):
    if valor is None:
        return None
    if not isinstance(valor, str):
        raise ValueError("Se esperaba un campo de texto")
    return valor.strip() or None


def _catalogo(cur, tabla, columna, valor):
    # Los identificadores son constantes internas. Solo el código viene del móvil.
    codigo = _texto(valor)
    cur.execute(f"""SELECT 1 FROM {tabla} WHERE {columna} = %s
                    AND (fecha_alta IS NULL OR fecha_alta <= CURRENT_DATE)
                    AND (fecha_baja IS NULL OR fecha_baja > CURRENT_DATE)""", (codigo,))
    if not cur.fetchone():
        raise ValueError(f"Código no válido en {tabla}")
    return codigo


def _medidas(cur):
    cur.execute("SELECT cod_ud_med, ud_medida FROM medidas")
    resultado = {}
    for row in cur.fetchall():
        simbolo = (row["ud_medida"] or "").strip().lower().replace("³", "3")
        resultado[simbolo] = row["cod_ud_med"] if simbolo not in resultado else None
    return resultado


def _unidad(medidas, simbolo):
    if not medidas.get(simbolo):
        raise ValueError(f"Falta una unidad única para {simbolo} en medidas")
    return medidas[simbolo]


def _producto(cur, item, fertilizacion, campo, cliente, inicio, fin, total, medidas):
    compra = _codigo(item.get("codGasto"))
    producto = _codigo(item.get("codProd"))
    cantidad = _numero(item.get("cantidad"))
    material = _catalogo(cur, "materiales_fertilizantes", "cod_material_fertilizante", item.get("material"))
    estiercol = material in {"1", "2", "3", "4", "5", "6", "7", "8", "10"}
    residuo = material in {"18", "19", "20", "21", "22", "23"}
    empresa = nif = rega = nima = tratamiento = None
    if estiercol or residuo or material == "13":
        empresa = _texto(item.get("empresa"))
        ident = _texto(item.get("identificador"))
        if not empresa or not ident:
            raise ValueError("Falta identificar al suministrador")
        tipo = item.get("tipoId", "NIF")
        if tipo == "NIF":
            nif = ident
        elif tipo == "REGA" and estiercol:
            rega = ident
        elif tipo == "NIMA" and residuo:
            nima = ident
        else:
            raise ValueError("Identificación incompatible con el material")
    if estiercol and item.get("tratamiento"):
        tratamiento = _catalogo(cur, "tratamientos_estiercol", "cod_tratamiento_estiercol", item["tratamiento"])

    # La condición del UPDATE protege el saldo también entre peticiones concurrentes.
    cur.execute("""
        UPDATE gastos_productos SET uds_consumido = COALESCE(uds_consumido, 0) + %s
        WHERE cod_gasto_prod = %s AND cod_cliente = %s AND cod_producto = %s
          AND unidades_prod - COALESCE(uds_consumido, 0) >= %s
    """, (cantidad, compra, cliente, producto, cantidad))
    if cur.rowcount != 1:
        raise ValueError(f"Compra #{compra} no disponible o con existencias insuficientes")
    cur.execute("""SELECT nom_producto, ud_med_p FROM productos
                   WHERE cod_producto = %s AND upper(trim(sub_tip_producto)) = 'ABONO - FERTILIZANTE'""",
                (producto,))
    p = cur.fetchone()
    if not p:
        raise ValueError("El producto no es un fertilizante")
    unidad = normalizar_unidad(p["ud_med_p"])
    ud = _unidad(medidas, unidad)
    ud_dosis = _unidad(medidas, unidad + "/ha")
    dosis = cantidad / total
    cur.execute("""
        INSERT INTO fertilizaciones_productos
          (cod_fertilizacion, cod_gasto_prod, cod_producto, cod_material_fertilizante,
           cantidad, cod_ud_med, dosis, cod_ud_dosis, empresa_suministradora,
           nif_suministrador, cod_rega, cod_nima, cod_tratamiento_estiercol)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        RETURNING cod_fertilizacion_producto
    """, (fertilizacion, compra, producto, material, cantidad, ud, dosis, ud_dosis,
          empresa, nif, rega, nima, tratamiento))
    linea = cur.fetchone()["cod_fertilizacion_producto"]
    # Cumplimiento lee cant_trata por campo y fecha. No repetir por cultivo.
    cur.execute("""
        INSERT INTO tratamientos
          (cod_fertilizacion_producto, cod_producto, cod_gasto, cant_trata, cod_campo,
           fec_trata, fec_fin_trata, mes, ejercicio, cod_cliente, dosis, cod_ud_med, nombre_comercial)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
    """, (linea, producto, compra, cantidad, campo, inicio, fin, inicio.month, inicio.year,
          cliente, dosis, ud, p["nom_producto"]))


def _aplicacion(cur, form, actuacion, practicas, productos, medidas, cliente):
    verde = "20" in practicas
    tipo = metodo = sistema = agua = ud = nitrico = fosforo = documento = regfer = None
    if not verde:
        tipo = _catalogo(cur, "tipos_fertilizacion", "cod_tipo_fertilizacion", form.get("tipo"))
        metodo = _catalogo(cur, "metodos_aplicacion_fertilizacion", "cod_metodo_aplicacion", form.get("metodo"))
        regfer = _texto(form.get("regfer"))
        for item in productos:
            if _texto(item.get("material")) == "22":
                dato = item.get("documento")
                if not isinstance(dato, bool) or (documento is not None and dato != documento):
                    raise ValueError("Revisa el documento de aplicación de lodos de la fertilización")
                documento = dato

    fertirriego = metodo in ("5", "6")
    if not verde and (fertirriego or form.get("regadio")):
        sistema, agua, ud = _agua(cur, form, medidas, cliente, fertirriego)
        nitrico = _numero(form.get("nitrico"), 6, True)
        fosforo = _numero(form.get("fosforo"), 6, True)
        if fertirriego:
            _guardar_agua(cur, actuacion, sistema, agua, ud)
            sistema = agua = ud = None

    cur.execute("""
        INSERT INTO fertilizaciones
          (cod_actuacion, cod_tipo_fertilizacion, cod_metodo_aplicacion, gestion_sostenible,
           cod_regfer, documento_lodos, nitrogeno_nitrico_mg_l, p2o5_soluble_mg_l,
           cod_sistema_riego, cantidad_agua, cod_ud_agua)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING cod_fertilizacion
    """, (actuacion, tipo, metodo, form["gestion"], regfer, documento, nitrico, fosforo, sistema, agua, ud))
    codigo = cur.fetchone()["cod_fertilizacion"]
    for practica in practicas:
        _catalogo(cur, "buenas_practicas", "cod_buena_practica", practica)
        cur.execute("""INSERT INTO fertilizaciones_buenas_practicas (cod_fertilizacion, cod_buena_practica)
                       VALUES (%s,%s)""", (codigo, practica))
    return codigo


def insert_fertilizacion_service(form, cliente):
    with get_db_connection() as conn, conn.cursor() as cur:
        if not isinstance(form, dict) or "fertilizaciones" not in form:
            return _insertar(cur, form, cliente)

        pendientes = form["fertilizaciones"]
        if not isinstance(pendientes, list) or not pendientes:
            raise ValueError("Añade al menos una fertilización")
        resultados = []
        solicitudes = set()
        for i, datos in enumerate(pendientes, 1):
            if not isinstance(datos, dict):
                raise ValueError("Fertilización incorrecta")
            solicitud = _texto(datos.get("idSolicitud"))
            if solicitud in solicitudes:
                raise ValueError("Fertilización repetida en la lista")
            solicitudes.add(solicitud)
            try:
                resultados.append(_insertar(cur, dict(datos, campo=form.get("campo")), cliente))
            except ValueError as exc:
                raise ValueError(f"Fertilización {i}: {exc}") from exc
        return {"ok": True, "resultados": resultados,
                "repetida": all(r.get("repetida") for r in resultados)}



def _agua(cur, form, medidas, cliente, guardar_sistema):
    campo = _codigo(form.get("campo"))
    cur.execute("""SELECT cod_sistema_riego FROM explotaciones
                   WHERE cod_campo=%s AND cod_cliente=%s""", (campo, cliente))
    configurado = cur.fetchone()["cod_sistema_riego"]
    sistema = _catalogo(cur, "sistemas_riego", "cod_sistema_riego", configurado or form.get("sistema"))
    if guardar_sistema and not configurado:
        # Primera actuación de riego en un campo sin sistema. No sobrescribir otra alta concurrente.
        cur.execute("""UPDATE explotaciones SET cod_sistema_riego=%s
                       WHERE cod_campo=%s AND cod_cliente=%s AND cod_sistema_riego IS NULL""",
                    (sistema, campo, cliente))
        if not cur.rowcount:
            raise ValueError("El sistema de riego ha cambiado. Vuelve a abrir el campo.")
    agua = _numero(form.get("agua"), 3)
    if form.get("unidad") not in ("m³", "L"):
        raise ValueError("Elige litros o metros cúbicos")
    ud = _unidad(medidas, "l" if form["unidad"] == "L" else "m3")
    return sistema, agua, ud


def _guardar_agua(cur, actuacion, sistema, agua, ud):
    cur.execute("""INSERT INTO riegos (cod_actuacion, cod_sistema_riego, cantidad_agua, cod_ud_med)
                   VALUES (%s,%s,%s,%s)""", (actuacion, sistema, agua, ud))


def _actuacion(cur, form, cliente, modalidad):
    if not isinstance(form, dict):
        raise ValueError("Formulario incorrecto")
    campo = _codigo(form.get("campo"))
    solicitud = _texto(form.get("idSolicitud"))
    if not solicitud or not re.fullmatch(r"[a-zA-Z0-9_-]{10,100}", solicitud):
        raise ValueError("Falta el identificador de la solicitud")
    try:
        inicio = date.fromisoformat(form["inicio"])
        fin = date.fromisoformat(form["fin"])
    except (TypeError, KeyError, ValueError):
        raise ValueError("Fechas incorrectas") from None
    if fin < inicio:
        raise ValueError("La fecha final es anterior al inicio")
    areas = form.get("areas")
    if not isinstance(areas, dict) or not areas:
        raise ValueError("Selecciona al menos un cultivo")
    detalle = {_codigo(k): _numero(v) for k, v in areas.items()}
    total = sum(detalle.values())
    if len(detalle) != len(areas) or total >= 10**8:
        raise ValueError("Revisa las superficies de los cultivos")
    huella = hashlib.sha256(json.dumps(form, sort_keys=True).encode()).hexdigest()
    rows = _cultivos(cur, campo, cliente)
    if not detalle.keys() <= {r["cod_fruta"] for r in rows} or total > (rows[0]["superficie"] or 0):
        raise ValueError("Cultivos o superficie no válidos para el campo")
    cur.execute("""
        INSERT INTO actuaciones (cod_campo, fecha_inicio, fecha_fin, superficie, tipo_actuacion, id_solicitud, huella_solicitud)
        VALUES (%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT (cod_campo, id_solicitud) DO NOTHING RETURNING cod_actuacion
    """, (campo, inicio, fin, total, modalidad, solicitud, huella))
    fila = cur.fetchone()
    if not fila:
        cur.execute("SELECT cod_actuacion, huella_solicitud FROM actuaciones WHERE cod_campo=%s AND id_solicitud=%s",
                    (campo, solicitud))
        previa = cur.fetchone()
        if previa["huella_solicitud"] != huella:
            raise ValueError("Ya se registró este formulario con otros datos. Revisa la actuación antes de empezar otra.")
        return previa["cod_actuacion"], None
    actuacion = fila["cod_actuacion"]
    cur.executemany("""
        INSERT INTO actuaciones_cultivos (cod_actuacion, cod_campo, cod_fruta, superficie)
        VALUES (%s,%s,%s,%s)
    """, [(actuacion, campo, fruta, ha) for fruta, ha in detalle.items()])
    return actuacion, (campo, inicio, fin, total)


def insert_riego_service(form, cliente):
    if not isinstance(form, dict) or form.get("productos") or form.get("metodo"):
        raise ValueError("Para aplicar productos utiliza el registro de fertirrigación")
    with get_db_connection() as conn, conn.cursor() as cur:
        actuacion, datos = _actuacion(cur, form, cliente, "RIEGO")
        if datos is not None:
            _guardar_agua(cur, actuacion, *_agua(cur, form, _medidas(cur), cliente, True))
        return {"ok": True, "codActuacion": actuacion, "repetida": datos is None}


def _insertar(cur, form, cliente):
    if not isinstance(form, dict):
        raise ValueError("Formulario incorrecto")
    practicas = form.get("practicas", [])
    if (not isinstance(form.get("gestion"), bool) or not isinstance(practicas, list)
            or not all(isinstance(p, str) and p.isdigit() and p != "0" for p in practicas)
            or len(set(practicas)) != len(practicas) or form.get("declara") is not bool(practicas)):
        raise ValueError("Revisa la gestión y las buenas prácticas")
    verde = "20" in practicas
    productos = form.get("productos", [])
    if (not isinstance(productos, list) or not all(isinstance(p, dict) for p in productos)
            or verde == bool(productos)):
        raise ValueError("Se requieren productos salvo en abonado en verde, que no los admite")
    # Orden fijo de bloqueo para compras compartidas entre operaciones simultáneas.
    compras = {_codigo(p.get("codGasto")): p for p in productos}
    if len(compras) != len(productos):
        raise ValueError("Compra repetida en la fertilización")
    fertirriego = not verde and _texto(form.get("metodo")) in ("5", "6")
    modalidad = "FERTIRRIGACION" if fertirriego else "FERTILIZACION"
    actuacion, datos = _actuacion(cur, form, cliente, modalidad)
    if datos is None:
        return {"ok": True, "codActuacion": actuacion, "repetida": True}
    campo, inicio, fin, total = datos
    medidas = _medidas(cur) if not verde else {}
    fertilizacion = _aplicacion(cur, form, actuacion, practicas, productos, medidas, cliente)
    for compra in sorted(compras):
        _producto(cur, compras[compra], fertilizacion, campo, cliente, inicio, fin, total, medidas)
    return {"ok": True, "codActuacion": actuacion, "codFertilizacion": fertilizacion,
            "tratamientos": len(productos)}
