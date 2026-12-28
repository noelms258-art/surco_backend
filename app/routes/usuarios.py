from flask import Blueprint, jsonify
from app.services.usuarios_service import get_campos_by_user, get_empleados_by_user, get_campo_service, get_activos_service
from flask_jwt_extended import jwt_required, get_jwt_identity


usuarios_bp = Blueprint("usuarios", __name__, url_prefix="/surco")


@usuarios_bp.route("/usuarios/campos", methods=["GET"])
@jwt_required()
def get_user_campos():
    cod_cliente = get_jwt_identity()

    campos = get_campos_by_user(cod_cliente)
    return jsonify(campos)


@usuarios_bp.route("/terceros", methods=["GET"])
@jwt_required()
def get_empleados():
    cod_cliente = get_jwt_identity()
    terceros = get_empleados_by_user(cod_cliente)
    return jsonify(terceros)

@usuarios_bp.route("/usuario/<cod_campo>/campo", methods=["GET"])
@jwt_required()
def get_campo(cod_campo):
    campo = get_campo_service(cod_campo, get_jwt_identity())
    if campo is None:
        return jsonify(error="Campo no disponible"), 404
    return jsonify(campo)

@usuarios_bp.route("/usuario/activos", methods=["GET"])
@jwt_required()
def get_activos():
    cod_cliente = get_jwt_identity()
    activos = get_activos_service(cod_cliente)
    return jsonify(activos)