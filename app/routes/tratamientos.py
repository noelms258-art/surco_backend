from flask import Blueprint, jsonify, request
from app.services.tratamientos_service import opciones_fito, insert_tratamientos_service, get_problemas_service, get_tipo_problemas_service, get_justificaciones_service, get_eficacia_trat_service
from flask_jwt_extended import jwt_required, get_jwt_identity
import traceback

tratamientos_bp = Blueprint("tratamientos", __name__, url_prefix="/surco")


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