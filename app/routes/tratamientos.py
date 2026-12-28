from flask import Blueprint, jsonify, request
from app.services import tratamientos_service as servicios
from app.services.fertilizacion_service import insert_fertilizacion_service, insert_riego_service
from psycopg import IntegrityError
from app.services.tratamientos_service import opciones_fito, insert_tratamientos_service, get_problemas_service, get_tipo_problemas_service, get_justificaciones_service, get_eficacia_trat_service
from flask_jwt_extended import jwt_required, get_jwt_identity
import traceback

tratamientos_bp = Blueprint("tratamientos", __name__, url_prefix="/surco")


@tratamientos_bp.post("/tratamientos/riego")
@jwt_required()
def guardar_riego():
    return _guardar_actuacion(insert_riego_service)


@tratamientos_bp.post("/tratamientos/fertilizacion")
@jwt_required()
def guardar_fertilizacion():
    return _guardar_actuacion(insert_fertilizacion_service)


def _guardar_actuacion(guardar):
    try:
        resultado = guardar(request.get_json(silent=True), get_jwt_identity())
        return jsonify(resultado), 200 if resultado.get("repetida") else 201
    except ValueError as exc:
        return jsonify(ok=False, error=str(exc)), 400
    except IntegrityError:
        return jsonify(ok=False, error="Revisa los productos, cultivos y prácticas seleccionados."), 409
    except Exception:
        traceback.print_exc()
        return jsonify(ok=False, error="No se pudo guardar la actuación."), 500


@tratamientos_bp.get("/tratamientos/fertilizacion/opciones/<int:campo>")
@jwt_required()
def opciones_fertilizacion(campo):
    try:
        return jsonify(servicios.opciones_fertilizacion(campo, get_jwt_identity()))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400


@tratamientos_bp.get("/tratamientos/riego/opciones/<int:campo>")
@jwt_required()
def opciones_riego(campo):
    try:
        return jsonify(servicios.opciones_riego(campo, get_jwt_identity()))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400


@tratamientos_bp.route("/tratamientos/opciones/<int:campo>", methods=["GET"])
@jwt_required()
def opciones_tratamiento(campo):
    try:
        return jsonify(opciones_fito(campo, get_jwt_identity()))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400


@tratamientos_bp.route("/tratamientos", methods=["POST"])
@jwt_required()
def insert_tratamientos():
    cod_cliente = get_jwt_identity()
    data = request.get_json(silent=True) or {}

    if not isinstance(data, dict):
        return jsonify(error="Solicitud incorrecta"), 400
    tratamientos = data.get("tratamientos", [])
    campo = data.get("campo", "")
    try:
        result = insert_tratamientos_service(tratamientos, campo, cod_cliente)
        return jsonify(result), 201
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400
    except Exception as e:
        traceback.print_exc()
        return jsonify(error="No se pudieron guardar los tratamientos"), 500


@tratamientos_bp.route("/<cod_tipo_problema>/problemas", methods=["GET"])
@jwt_required()
def get_problemas(cod_tipo_problema):
    try:
        result = get_problemas_service(cod_tipo_problema)
        return jsonify(result), 200
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400
    except Exception as e:
        traceback.print_exc()
        return jsonify({"ok": False, "error": str(e)}), 500

@tratamientos_bp.route("/tipoProblemas", methods=["GET"])
@jwt_required()
def get_tipo_problemas():
    try:
        result = get_tipo_problemas_service()
        return jsonify(result), 201
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@tratamientos_bp.route("/justificaciones", methods=["GET"])
@jwt_required()
def get_justificaciones():
    try:
        result = get_justificaciones_service()
        return jsonify(result), 201
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500

@tratamientos_bp.route("/eficaciaTrat", methods=["GET"])
@jwt_required()
def get_eficacia_trat():
    try:
        result = get_eficacia_trat_service()
        return jsonify(result), 201
    except ValueError as e:
        return jsonify({"ok": False, "error": str(e)}), 400
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500

_CATALOGOS = {
    "sistemasRiego": servicios.get_sistemas_riego_service,
    "procedenciasAgua": servicios.get_procedencias_agua_service,
    "tiposEnergia": servicios.get_tipos_energia_service,
    "tiposFertilizacion": servicios.get_tipos_fertilizacion_service,
    "metodosAplicacionFertilizacion": servicios.get_metodos_aplicacion_fertilizacion_service,
    "materialesFertilizantes": servicios.get_materiales_fertilizantes_service,
    "tratamientosEstiercol": servicios.get_tratamientos_estiercol_service,
    "buenasPracticas": servicios.get_buenas_practicas_service,
}


@tratamientos_bp.route("/tratamientos/catalogos/<nombre>", methods=["GET"])
@jwt_required()
def get_catalogo_tratamientos(nombre):
    consultar = _CATALOGOS.get(nombre)
    if consultar is None:
        return jsonify(error="Catálogo desconocido"), 404
    try:
        if nombre == "buenasPracticas":
            return jsonify(consultar(request.args.get("ambito")))
        return jsonify(consultar())
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
