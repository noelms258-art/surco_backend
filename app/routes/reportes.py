from datetime import date
from flask import Blueprint, jsonify, request, g
from app.services.reportes_service import (get_ingresos_totales_service, get_gastos_totales_service, get_grafica_culotivo_services,
                                            get_grafica_campos_servicio, get_desglose_gastos_campo_servicio, get_desglose_gastos_cultivo_servicio)
from flask_jwt_extended import jwt_required, get_jwt_identity


reportes_eco_bp = Blueprint("reportes", __name__, url_prefix="/surco")


@reportes_eco_bp.before_request
def leer_campana():
    # Compatibilidad con versiones de la app sin selector.
    anio = request.args.get("anioInicio", type=int) if "anioInicio" in request.args else date.today().year
    if anio is None or not 1 <= anio <= 9997:
        return jsonify(error="Año de campaña no válido"), 400
    g.anio_inicio = anio


@reportes_eco_bp.route("/ingresosTotales", methods=["GET"])
@jwt_required()
def get_ingresos_totales():
    cod_cliente = get_jwt_identity()
    result = get_ingresos_totales_service(cod_cliente, g.anio_inicio)
    return jsonify(result)

@reportes_eco_bp.route("/gastossTotales", methods=["GET"])
@jwt_required()
def get_gastos_totales():
    cod_cliente = get_jwt_identity()
    result = get_gastos_totales_service(cod_cliente, g.anio_inicio)
    return jsonify(result)

@reportes_eco_bp.route("/graficaCultivos", methods=["GET"])
@jwt_required()
def get_grafica_culotivos():
    cod_cliente = get_jwt_identity()
    result = get_grafica_culotivo_services(cod_cliente, g.anio_inicio)
    return jsonify(result)

@reportes_eco_bp.route("/graficaCampos", methods=["GET"])
@jwt_required()
def get_grafica_campos():
    cod_cliente = get_jwt_identity()
    result = get_grafica_campos_servicio(cod_cliente, g.anio_inicio)
    return jsonify(result)

@reportes_eco_bp.route("/desgloseGastosCampo", methods=["GET"])
@jwt_required()
def get_desglose_gastos_campo():
    cod_cliente = get_jwt_identity()
    result = get_desglose_gastos_campo_servicio(cod_cliente, request.args.get("codCampo"), g.anio_inicio)
    return jsonify(result)

@reportes_eco_bp.route("/desgloseGastosCultivo", methods=["GET"])
@jwt_required()
def get_desglose_gastos_cultio():
    cod_cliente = get_jwt_identity()
    result = get_desglose_gastos_cultivo_servicio(cod_cliente, request.args.get("codFruta"), g.anio_inicio)
    return jsonify(result)