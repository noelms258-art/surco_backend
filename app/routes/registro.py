from flask import Blueprint, jsonify, request
from psycopg import IntegrityError, DataError
from psycopg.errors import UniqueViolation
from app.services.alta_service import crear_cuenta
from flask_jwt_extended import get_jwt_identity, jwt_required

from app.services import registro_service, tratamientos_service

registro_bp = Blueprint("registro", __name__, url_prefix="/surco/datos")


@registro_bp.after_request
def evitar_cache(response):
    response.cache_control.no_store = True
    return response


@registro_bp.get("/usuario")
@jwt_required()
def usuario():
    datos = registro_service.get_usuario(get_jwt_identity())
    if datos is None:
        return jsonify(error="Usuario no disponible"), 404
    return jsonify(datos)


@registro_bp.get("/explotaciones")
@jwt_required()
def explotaciones():
    return jsonify(registro_service.get_explotaciones(get_jwt_identity()))


@registro_bp.get("/activos")
@jwt_required()
def activos():
    return jsonify(registro_service.get_activos(get_jwt_identity()))


@registro_bp.get("/terceros")
@jwt_required()
def terceros():
    return jsonify(registro_service.get_terceros(get_jwt_identity()))


@registro_bp.post("/registro")
def registrar():
    try:
        crear_cuenta(request.get_json(silent=True))
    except UniqueViolation:
        return jsonify(error="Ya existe una cuenta con ese correo o documento."), 409
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    except (IntegrityError, DataError):
        return jsonify(error="Revisa los datos y las opciones de catálogo seleccionadas."), 400
    return jsonify(creada=True), 201


@registro_bp.get("/sistemasRiego")
def sistemas_riego():
    return jsonify(tratamientos_service.get_sistemas_riego_service())
