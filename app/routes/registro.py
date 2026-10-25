from flask import Blueprint, jsonify

productos_bp = Blueprint("registro", __name__, url_prefix="/surco")


@productos_bp.route("/registro", methods=["GET"])
def get_productos(clas_prod):
    return jsonify('')
