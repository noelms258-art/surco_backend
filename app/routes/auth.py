from flask import Blueprint, request, jsonify
from app.services.auth_service import login_usuario
from flask_jwt_extended import create_access_token, get_jwt, get_jwt_identity, jwt_required
from app.db import get_db_connection

auth_bp = Blueprint("auth", __name__, url_prefix="/surco")


@auth_bp.route('/auth/login', methods=['POST'])
def login():
    datos = request.get_json(silent=True) or {}

    email = datos.get('email')
    password = datos.get('password')

    if not email or not password:
        return jsonify({
            'mensaje': 'Debe indicar email y contraseña'
        }), 400

    resultado = login_usuario(
        email,
        password
    )

    if resultado is None:
        return jsonify({
            'mensaje': 'Usuario o contraseña incorrectos'
        }), 401

    return jsonify(resultado), 200

@auth_bp.post('/auth/refresh')
@jwt_required(refresh=True)
def renovar():
    with get_db_connection() as conexion:
        revocado = conexion.execute(
            "SELECT 1 FROM sesiones_revocadas WHERE jti = %s",
            (get_jwt()['jti'],)
        ).fetchone()
    if revocado:
        return jsonify(mensaje='Sesión cerrada'), 401
    return jsonify(token=create_access_token(identity=get_jwt_identity()))


@auth_bp.post('/auth/logout')
@jwt_required(refresh=True)
def cerrar_sesion():
    token = get_jwt()
    with get_db_connection() as conexion:
        conexion.execute("DELETE FROM sesiones_revocadas WHERE expira <= NOW()")
        conexion.execute(
            '''INSERT INTO sesiones_revocadas (jti, expira)
               VALUES (%s, to_timestamp(%s)) ON CONFLICT DO NOTHING''',
            (token['jti'], token['exp'])
        )
    return '', 204
