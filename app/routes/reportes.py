from datetime import date
from flask import Blueprint, jsonify, request, g
from app.services.reportes_service import (campana_actual, get_ingresos_totales_service, get_gastos_totales_service, get_grafica_culotivo_services,
                                            get_grafica_campos_servicio, get_desglose_gastos_campo_servicio, get_desglose_gastos_cultivo_servicio)
from flask_jwt_extended import jwt_required, get_jwt_identity


reportes_eco_bp = Blueprint("reportes", __name__, url_prefix="/surco")


@reportes_eco_bp.before_request
def leer_campana():
    clave = "anioCierre" if "anioCierre" in request.args else "anioInicio"
    anio = request.args.get(clave, type=int) if clave in request.args else date.today().year
    if anio is None or not 2 <= anio <= 9998:
        return jsonify(error="Año de cierre no válido"), 400
    g.anio_cierre = anio


@reportes_eco_bp.route("/campanaActual", methods=["GET"])
@jwt_required()
def get_campana_actual():
    return jsonify(anioCierre=campana_actual(get_jwt_identity()))


@reportes_eco_bp.route("/ingresosTotales", methods=["GET"])
@jwt_required()
def get_ingresos_totales():
    cod_cliente = get_jwt_identity()
    result = get_ingresos_totales_service(cod_cliente, g.anio_cierre)
    return jsonify(result)

@reportes_eco_bp.route("/gastossTotales", methods=["GET"])
@jwt_required()
def get_gastos_totales():
    cod_cliente = get_jwt_identity()
    result = get_gastos_totales_service(cod_cliente, g.anio_cierre)
    return jsonify(result)

@reportes_eco_bp.route("/graficaCultivos", methods=["GET"])
@jwt_required()
def get_grafica_culotivos():
    cod_cliente = get_jwt_identity()
    result = get_grafica_culotivo_services(cod_cliente, g.anio_cierre)
    return jsonify(result)

@reportes_eco_bp.route("/graficaCampos", methods=["GET"])
@jwt_required()
def get_grafica_campos():
    cod_cliente = get_jwt_identity()
    result = get_grafica_campos_servicio(cod_cliente, g.anio_cierre)
    return jsonify(result)

@reportes_eco_bp.route("/desgloseGastosCampo", methods=["GET"])
@jwt_required()
def get_desglose_gastos_campo():
    cod_cliente = get_jwt_identity()
    campo = request.args.get("codCampo")
    if campo != "sin_campo" and not request.args.get("codCampo", type=int):
        return jsonify(error="Campo incorrecto"), 400
    result = get_desglose_gastos_campo_servicio(cod_cliente, campo, g.anio_cierre)
    return jsonify(result)

@reportes_eco_bp.route("/desgloseGastosCultivo", methods=["GET"])
@jwt_required()
def get_desglose_gastos_cultio():
    cod_cliente = get_jwt_identity()
    fruta = request.args.get("codFruta", type=int)
    if not fruta:
        return jsonify(error="Cultivo incorrecto"), 400
    result = get_desglose_gastos_cultivo_servicio(cod_cliente, fruta, g.anio_cierre)
    return jsonify(result)