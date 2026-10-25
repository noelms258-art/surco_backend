from flask import Blueprint, jsonify
from app.services.cultivos_service import get_cultivos_service, get_varidades_service

cultivos_bp = Blueprint("cultivos", __name__, url_prefix="/surco")


@cultivos_bp.route("/cultivo", methods=["GET"])
def get_cultivos():
    result = get_cultivos_service()
    return jsonify(result)

@cultivos_bp.route("/<nom_cultivo>/variedades", methods=["GET"])
def get_variedades(nom_cultivo):
    result = get_varidades_service(nom_cultivo)
    return jsonify(result)