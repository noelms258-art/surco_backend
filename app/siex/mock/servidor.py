import json
from pathlib import Path
from flask import Flask, jsonify
import jwt
import secrets
from datetime import datetime, timedelta, timezone
from flask import request
from copy import deepcopy

app = Flask(__name__)

MOCK_JWT_SECRET = secrets.token_hex(32)
MOCK_JWT_ALGORITHM = "HS256"
MOCK_JWT_DURACION = 30

MOCK_NIF = "12345678Z"
MOCK_APP = "SURCO"

peticiones_cue = {}
ruta_cue = (
    Path(__file__).resolve().parent
    / "cue_ejemplo.json"
)
with open(ruta_cue, "r", encoding="utf-8") as fichero:
    cuadernos_cue = json.load(fichero)["CUADERNO"]

@app.route("/IUWS/api/version", methods=["GET"])
def consultar_version():
    return jsonify({
        "version": "SIMULACION-1.0"
    })

@app.route("/IUWS/api/exportarREA/<identificador>", methods=["GET"])
def exportar_rea(identificador):
    # Validamos el token recibido.
    payload = validar_token()

    if payload is None:
        return jsonify({
            "error": "Token inexistente o invalido"
        }), 401

    # Comprobamos que el token corresponde al titular.
    if identificador != f"{payload['cif']}_":
        return jsonify({
            "error": "Acceso no autorizado"
        }), 403

    # Recuperamos los datos del REA simulado.
    ruta = (
        Path(__file__).resolve().parent
        / "rea_ejemplo.json"
    )

    with open(ruta, "r", encoding="utf-8") as fichero:
        datos = json.load(fichero)

    return jsonify({
        "resultado": {
            "codigoResultado": "OK",
            "detalleOperacion": [],
            "explotacionREA": datos
        }
    })

@app.route("/mock/token", methods=["POST"])
def generar_token():
    payload = {
        "sub": MOCK_APP,
        "cif": MOCK_NIF,
        "exp": datetime.now(timezone.utc) + timedelta(
            minutes=MOCK_JWT_DURACION
        )
    }

    token = jwt.encode(
        payload,
        MOCK_JWT_SECRET,
        algorithm=MOCK_JWT_ALGORITHM
    )

    return jsonify({ "token": token })

def validar_token():
    authorization = request.headers.get(
        "Authorization", ""
    )

    if not authorization.startswith("Bearer "):
        return None

    token = authorization[7:]

    try:
        payload = jwt.decode(
            token,
            MOCK_JWT_SECRET,
            algorithms=[MOCK_JWT_ALGORITHM],
            options={
                "require": ["sub", "cif", "exp"]
            }
        )

        if payload["sub"] != MOCK_APP:
            return None

        return payload
    except jwt.InvalidTokenError:
        return None

@app.route("/IUWS/api/exportar/<identificador>", methods=["GET"])
def exportar_cue(identificador):
    payload = validar_token()

    if payload is None:
        return jsonify({
            "error": "Token inexistente o invalido"
        }), 401

    if payload["cif"] != MOCK_NIF:
        return jsonify({
            "error": "Acceso no autorizado"
        }), 403

    if identificador != "ES100000000001_":
        return jsonify({
            "error": "Explotacion no autorizada"
        }), 403

    ruta = (
        Path(__file__).resolve().parent
        / "cue_ejemplo.json"
    )

    with open(ruta, "r", encoding="utf-8") as fichero:
        datos = json.load(fichero)

    return jsonify({
        "resultado": {
            "codigoResultado": "OK",
            "detalleOperacion": [],
            "CUADERNO": cuadernos_cue
        }
    })

@app.route("/IUWS/api/crear/", methods=["POST"])
def crear_cue():
    # Validamos el JWT.
    payload = validar_token()

    if payload is None:
        return jsonify({
            "error": "Token inexistente o invalido"
        }), 401

    # Recuperamos el JSON enviado por SURCO.
    datos = request.get_json()

    if not datos or not datos.get("CUADERNO"):
        return jsonify({
            "error": "Cuaderno incorrecto"
        }), 400

    # Comprobamos la autorizacion del agricultor.
    for cuaderno in datos["CUADERNO"]:
        if (
            cuaderno.get("IdTitular") != payload["cif"]
            or cuaderno.get("UnidadGestora") != payload["cif"]
            or cuaderno.get("CodigoRea") != "ES100000000001"
        ):
            return jsonify({
                "error": "Explotacion no autorizada"
            }), 403

    # Generamos el identificador de peticion.
    id_peticion = len(peticiones_cue) + 1

    # Almacenamos temporalmente la peticion.
    peticiones_cue[id_peticion] = {
        "titular": payload["cif"],
        "datos": datos,
        "consultas": 0
    }

    return jsonify({
        "resultado": {
            "codigoResultado": "OK",
            "detalleImportacion": [
                {
                    "codigo": id_peticion,
                    "descripcion": "Peticion recibida correctamente"
                }
            ]
        }
    })

@app.route("/IUWS/api/comprobarEstado/<int:id_peticion>", methods=["GET"])
def comprobar_estado(id_peticion):
    payload = validar_token()

    if payload is None:
        return jsonify({
            "error": "Token inexistente o invalido"
        }), 401

    # Recuperamos la peticion enviada anteriormente.
    peticion = peticiones_cue.get(id_peticion)

    if peticion is None:
        return jsonify({
            "error": "Peticion inexistente"
        }), 404

    # Comprobamos que pertenece al agricultor.
    if peticion["titular"] != payload["cif"]:
        return jsonify({
            "error": "Acceso no autorizado"
        }), 403

    # Si ya se ha procesado, devolvemos su resultado.
    if "resultado" in peticion:
        return jsonify(peticion["resultado"])

    peticion["consultas"] += 1

    # Primera consulta: pendiente de procesamiento.
    if peticion["consultas"] == 1:
        return jsonify({
            "resultado": {
                "codigoResultado": "OK",
                "detalleOperacion": {
                    "codigo": 3,
                    "descripcion": "Pendiente de procesamiento"
                }
            }
        })

    # Simulamos que la peticion se ha procesado.
    datos = deepcopy(peticion["datos"])
    for cuaderno in datos["CUADERNO"]:
        actividades = cuaderno["ActividadesExplotacion"]

        for fertilizacion in actividades.get("Fertilizacion", []):  
            fertilizacion["esValida"] = True
            fertilizacion["IdCuaderno"] = 89
            # Incorporamos la fertilizacion al CUE.
            guardar_fertilizacion_mock(fertilizacion)

    # Conservamos el resultado del procesamiento.
    peticion["resultado"] = {
        "resultado": {
            "codigoResultado": "OK",
            "detalleImportacion": [],
            "CUADERNO": datos["CUADERNO"]
        }
    }

    return jsonify(peticion["resultado"])

def guardar_fertilizacion_mock(fertilizacion):
    actividades = cuadernos_cue[0]["ActividadesExplotacion"]
    fertilizaciones = actividades.setdefault("Fertilizacion", [])
    id_ajeno = fertilizacion["IdAjenaFerti"]

    # Buscamos si la fertilizacion ya existe.
    for indice, existente in enumerate(fertilizaciones):
        if existente["IdAjenaFerti"] == id_ajeno:
            # Eliminacion.
            if fertilizacion.get("Borrar", False):
                fertilizaciones.pop(indice)
            # Modificacion.
            else:
                fertilizaciones[indice] = deepcopy(fertilizacion)

            return True

    # Si queremos eliminar una fertilizacion inexistente.
    if fertilizacion.get("Borrar", False):
        return False

    # Alta de una nueva fertilizacion.
    fertilizaciones.append(deepcopy(fertilizacion))
    return True

if __name__ == "__main__":

    app.run(
        host="127.0.0.1",
        port=5001
    )