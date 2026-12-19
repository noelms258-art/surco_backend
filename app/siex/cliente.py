import requests
from app.siex.config import (SIE_X_BASE_URL, SIE_X_TIMEOUT)
from app.siex.auth import obtener_token_simulado
import json
from pathlib import Path

def consultar_version():
    if not SIE_X_BASE_URL:
        raise ValueError("URL del SIEX no configurada")

    url = f"{SIE_X_BASE_URL.rstrip('/')}/IUWS/api/version"

    respuesta = requests.get(
        url,
        timeout=SIE_X_TIMEOUT
    )

    respuesta.raise_for_status()
    return respuesta.text

def consultar_rea(nif_titular, token, cif_gestora=""):
    if not SIE_X_BASE_URL:
        raise ValueError("URL del SIEX no configurada")

    url = (
        f"{SIE_X_BASE_URL.rstrip('/')}"
        f"/IUWS/api/exportarREA/"
        f"{nif_titular}_{cif_gestora}"
    )

    headers = {
        "Authorization": f"Bearer {token}"
    }

    respuesta = requests.get(
        url,
        headers=headers,
        timeout=SIE_X_TIMEOUT
    )

    respuesta.raise_for_status()
    resultado = respuesta.json()["resultado"]

    if resultado["codigoResultado"] != "OK":
        raise RuntimeError(
            resultado.get("detalleOperacion")
        )
    
    return resultado["explotacionREA"]

def consultar_cue(cod_rea, token, cif_gestora=""):
    if not SIE_X_BASE_URL:
        raise ValueError("URL del SIEX no configurada")

    url = (
        f"{SIE_X_BASE_URL.rstrip('/')}"
        f"/IUWS/api/exportar/"
        f"{cod_rea}_{cif_gestora}"
    )

    headers = {
        "Authorization": f"Bearer {token}"
    }

    respuesta = requests.get(
        url,
        headers=headers,
        timeout=SIE_X_TIMEOUT
    )

    respuesta.raise_for_status()
    resultado = respuesta.json()["resultado"]

    if resultado["codigoResultado"].strip() != "OK":
        raise RuntimeError(
            resultado.get("detalleOperacion")
        )

    return resultado["CUADERNO"]

def enviar_cue(datos, token):
    if not SIE_X_BASE_URL:
        raise ValueError("URL del SIEX no configurada")

    url = (
        f"{SIE_X_BASE_URL.rstrip('/')}"
        f"/IUWS/api/crear/"
    )

    headers = {
        "Authorization": f"Bearer {token}"
    }

    respuesta = requests.post(
        url,
        headers=headers,
        json=datos,
        timeout=SIE_X_TIMEOUT
    )

    respuesta.raise_for_status()

    resultado = respuesta.json()["resultado"]

    if resultado["codigoResultado"].strip() != "OK":

        raise RuntimeError(
            resultado.get("detalleImportacion")
        )

    return resultado["detalleImportacion"][0]["codigo"]

def comprobar_estado_cue(id_peticion, token):
    if not SIE_X_BASE_URL:
        raise ValueError("URL del SIEX no configurada")

    url = (
        f"{SIE_X_BASE_URL.rstrip('/')}"
        f"/IUWS/api/comprobarEstado/{id_peticion}"
    )

    headers = {
        "Authorization": f"Bearer {token}"
    }

    respuesta = requests.get(
        url,
        headers=headers,
        timeout=SIE_X_TIMEOUT
    )

    respuesta.raise_for_status()
    return respuesta.json()["resultado"]

if __name__ == "__main__":
    token = obtener_token_simulado()
    print("Token obtenido correctamente")

    # Consultamos el CUE antes del envio.
    cue = consultar_cue("ES100000000001", token)
    print("\nCUE antes del envio:")
    print(json.dumps(cue, indent=4))

    ruta = (
        Path(__file__).resolve().parent
        / "mock"
        / "cue_envio_ejemplo.json"
    )

    with open(ruta, "r", encoding="utf-8") as fichero:
        datos = json.load(fichero)

    # Enviamos la fertilizacion.
    id_peticion = enviar_cue(datos, token)
    print("\nPeticion recibida:", id_peticion)

    # Primera consulta: pendiente.
    resultado = comprobar_estado_cue(id_peticion, token)
    print("\nPrimera consulta:")
    print(json.dumps(resultado, indent=4))

    # Segunda consulta: procesada.
    resultado = comprobar_estado_cue(id_peticion, token)
    print("\nSegunda consulta:")
    print(json.dumps(resultado, indent=4))

    # Volvemos a descargar el CUE.
    cue = consultar_cue("ES100000000001", token)
    print("\nCUE despues del envio:")
    print(json.dumps(cue, indent=4))