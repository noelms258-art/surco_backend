import json
from pathlib import Path
from datetime import datetime
from app.utils.fechas import convertir_fecha
from app.db import get_db_connection
from app.siex.cliente import consultar_rea
from app.siex.auth import obtener_token_simulado


def consultar_rea_simulado():
    ruta = (
        Path(__file__).resolve().parent
        / "mock"
        / "rea_ejemplo.json"
    )

    with open(ruta, "r", encoding="utf-8") as fichero:
        return json.load(fichero)

def importar_rea_service(cod_cliente, datos):
    #datos = consultar_rea_simulado()
    conn = get_db_connection()

    try:
        cursor = conn.cursor()
        for explotacion in datos["EXPLOTACION"]:
            # Guardamos la explotacion REA.
            cod_explotacion_rea = guardar_explotacion_rea(
                cursor,
                cod_cliente,
                explotacion
            )
            print("Explotacion guardada:", cod_explotacion_rea)

            # Guardamos los titulares.
            for titular in explotacion.get("titular", []):
                cod_titular_rea = guardar_titular_rea(
                    cursor,
                    cod_explotacion_rea,
                    titular
                )
                print("Titular guardado:", cod_titular_rea)

            # Guardamos las DGC.
            for dgc in explotacion.get("DGC", []):
                cod_dgc = guardar_dgc(
                    cursor,
                    cod_cliente,
                    cod_explotacion_rea,
                    dgc
                )
                print("DGC guardada:", cod_dgc)

                # Guardamos los cultivos de cada DGC.
                for cultivo in dgc.get("cultivos", []):
                    cod_dgc_cultivo = guardar_dgc_cultivo(
                        cursor,
                        cod_dgc,
                        cultivo
                    )
                    print("Cultivo guardado:", cod_dgc_cultivo)

        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def guardar_explotacion_rea(cursor, cod_cliente, explotacion):

    datos_generales = explotacion.get(
        "datosExplotacion", {}
    ).get("datosGeneralesExplotacion", {})

    cursor.execute(
        """
        INSERT INTO public.rea_explotaciones (
            cod_cliente,
            cod_rea,
            cod_siex,
            cod_ca,
            anyo_sigpac,
            fec_registro,
            fec_baja,
            causa_baja,
            joven_agricultor,
            inicio_actividad_agraria,
            autocontrol,
            venta_directa,
            ocio_autoconsumo,
            srid,
            cod_regepa,
            fec_sincronizacion
        )
        VALUES (
            %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s,
            CURRENT_TIMESTAMP
        )
        ON CONFLICT (cod_cliente, cod_rea)
        DO UPDATE SET
            cod_siex = EXCLUDED.cod_siex,
            cod_ca = EXCLUDED.cod_ca,
            anyo_sigpac = EXCLUDED.anyo_sigpac,
            fec_registro = EXCLUDED.fec_registro,
            fec_baja = EXCLUDED.fec_baja,
            causa_baja = EXCLUDED.causa_baja,
            joven_agricultor = EXCLUDED.joven_agricultor,
            inicio_actividad_agraria =
                EXCLUDED.inicio_actividad_agraria,
            autocontrol = EXCLUDED.autocontrol,
            venta_directa = EXCLUDED.venta_directa,
            ocio_autoconsumo = EXCLUDED.ocio_autoconsumo,
            srid = EXCLUDED.srid,
            cod_regepa = EXCLUDED.cod_regepa,
            fec_sincronizacion = CURRENT_TIMESTAMP
        RETURNING cod_explotacion_rea
        """,
        (
            cod_cliente,
            explotacion["codigoREA"],
            explotacion.get("codigoSIEX"),
            explotacion["coauExplotacion"],
            explotacion["cacheSIGPAC"],
            convertir_fecha(datos_generales.get("fechaRegistro")),
            convertir_fecha(datos_generales.get("fechaBaja")),
            datos_generales.get("causaBaja"),
            datos_generales.get("jovenAgricultor"),
            datos_generales.get("inicioActividadAgraria"),
            datos_generales.get("autocontrol"),
            datos_generales.get("ventaDirecta"),
            datos_generales.get("ocioAutoconsumo"),
            datos_generales.get("SRID"),
            datos_generales.get("codigoREGEPA")
        )
    )

    return cursor.fetchone()["cod_explotacion_rea"]

def guardar_titular_rea(cursor, cod_explotacion_rea, titular):
    datos_generales = titular.get("datosGeneralesTitular", {})

    cursor.execute(
        """
        INSERT INTO public.rea_titulares (
            cod_explotacion_rea,
            nif_titular,
            ind_extranjero,
            nom_titular,
            ape1_titular,
            ape2_titular,
            tipo_titular,
            fec_baja
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (cod_explotacion_rea, nif_titular)
        DO UPDATE SET
            ind_extranjero = EXCLUDED.ind_extranjero,
            nom_titular = EXCLUDED.nom_titular,
            ape1_titular = EXCLUDED.ape1_titular,
            ape2_titular = EXCLUDED.ape2_titular,
            tipo_titular = EXCLUDED.tipo_titular,
            fec_baja = EXCLUDED.fec_baja

        RETURNING cod_titular_rea
        """,
        (
            cod_explotacion_rea,
            titular["idTitular"],
            titular.get("identificadorExtranjero"),
            datos_generales["nombre"],
            datos_generales.get("primerApellido"),
            datos_generales.get("segundoApellido"),
            datos_generales.get("tipoTitular"),
            convertir_fecha(titular.get("fechaBajaTitular"))
        )
    )

    return cursor.fetchone()["cod_titular_rea"]

def guardar_dgc(cursor, cod_cliente, cod_explotacion_rea, dgc):
    datos_generales = dgc.get("datosGeneralesDGC", {})

    cursor.execute(
        """
        INSERT INTO public.dgc (
            cod_cliente,
            cod_explotacion_rea,
            cod_dgc_rea,
            provincia,
            municipio,
            agregado,
            zona,
            poligono,
            parcela,
            recinto,
            superficie,
            pequena_superficie,
            regimen_tenencia,
            fec_sincronizacion
        )
        VALUES (
            %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s,
            %s, %s, %s,
            CURRENT_TIMESTAMP
        )
        ON CONFLICT (cod_explotacion_rea, cod_dgc_rea)
        DO UPDATE SET
            provincia = EXCLUDED.provincia,
            municipio = EXCLUDED.municipio,
            agregado = EXCLUDED.agregado,
            zona = EXCLUDED.zona,
            poligono = EXCLUDED.poligono,
            parcela = EXCLUDED.parcela,
            recinto = EXCLUDED.recinto,
            superficie = EXCLUDED.superficie,
            pequena_superficie = EXCLUDED.pequena_superficie,
            regimen_tenencia = EXCLUDED.regimen_tenencia,
            fec_sincronizacion = CURRENT_TIMESTAMP
        RETURNING cod_dgc
        """,
        (
            cod_cliente,
            cod_explotacion_rea,
            dgc["codigoDGC"],
            dgc["provincia"],
            dgc["municipio"],
            dgc["agregado"],
            dgc["zona"],
            dgc["poligono"],
            dgc["parcela"],
            dgc["recinto"],
            datos_generales["superficieDGC"],
            datos_generales.get("pequeniaSup"),
            datos_generales.get("regimenTenencia")
        )
    )

    return cursor.fetchone()["cod_dgc"]

def guardar_dgc_cultivo(cursor, cod_dgc, cultivo):
    cod_cultivo_siex = cultivo["cultivo"]
    cod_variedad_siex = cultivo["variedad"]

    cod_fruta = obtener_cod_fruta(
        cursor,
        cod_cultivo_siex,
        cod_variedad_siex
    )

    cursor.execute(
        """
        INSERT INTO public.dgc_cultivos (
            cod_dgc,
            cod_fruta,
            id_cultivo_rea,
            cod_cultivo_siex,
            cod_variedad_siex,
            fec_inicio,
            fec_fin,
            sistema_explotacion,
            num_arboles,
            fec_sincronizacion
        )
        VALUES (
            %s, %s, %s, %s, %s,
            %s, %s, %s, %s,
            CURRENT_TIMESTAMP
        )
        ON CONFLICT (cod_dgc, id_cultivo_rea)
        DO UPDATE SET
            cod_fruta = CASE
                WHEN dgc_cultivos.cod_cultivo_siex =
                     EXCLUDED.cod_cultivo_siex
                 AND dgc_cultivos.cod_variedad_siex =
                     EXCLUDED.cod_variedad_siex
                THEN COALESCE(
                    dgc_cultivos.cod_fruta,
                    EXCLUDED.cod_fruta
                )
                ELSE EXCLUDED.cod_fruta
            END,
            cod_cultivo_siex = EXCLUDED.cod_cultivo_siex,
            cod_variedad_siex = EXCLUDED.cod_variedad_siex,
            fec_inicio = EXCLUDED.fec_inicio,
            fec_fin = EXCLUDED.fec_fin,
            sistema_explotacion = EXCLUDED.sistema_explotacion,
            num_arboles = EXCLUDED.num_arboles,
            fec_sincronizacion = CURRENT_TIMESTAMP
        RETURNING cod_dgc_cultivo
        """,
        (
            cod_dgc,
            cod_fruta,
            cultivo["identificadorCultivo"],
            cod_cultivo_siex,
            cod_variedad_siex,
            convertir_fecha(cultivo.get("fechaInicio")),
            convertir_fecha(cultivo.get("fechaFin")),
            cultivo.get("sistemaExplotacion"),
            cultivo.get("numeroArboles")
        )
    )

    return cursor.fetchone()["cod_dgc_cultivo"]

def obtener_cod_fruta(cursor, cod_cultivo_siex, cod_variedad_siex):
    cursor.execute(
        """
        SELECT cod_fruta
        FROM public.cultivo
        WHERE cod_cultivo_siex = %s
          AND cod_variedad_siex = %s
        """,
        (
            cod_cultivo_siex,
            cod_variedad_siex
        )
    )

    resultados = cursor.fetchall()

    if len(resultados) == 1:
        return resultados[0]["cod_fruta"]

    return None

def sincronizar_rea_service(cod_cliente, nif_titular, token):
    datos = consultar_rea(nif_titular, token)
    importar_rea_service(cod_cliente, datos)

if __name__ == "__main__":
    token = obtener_token_simulado()
    sincronizar_rea_service(1, "12345678Z", token)
