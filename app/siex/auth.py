import requests

from app.siex.config import (
    SIE_X_BASE_URL,
    SIE_X_TIMEOUT
)

def obtener_token_simulado():
    base_url = SIE_X_BASE_URL.rstrip("/")
    # Solo permitimos esta autenticacion en local.
    if base_url != "http://127.0.0.1:5001":
        raise ValueError(
            "La autenticacion simulada solo permite acceso local"
        )

    url = f"{base_url}/mock/token"
    respuesta = requests.post(
        url,
        timeout=SIE_X_TIMEOUT
    )

    respuesta.raise_for_status()
    return respuesta.json()["token"]