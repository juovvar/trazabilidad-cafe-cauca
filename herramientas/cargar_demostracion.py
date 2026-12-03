"""Carga los datos de demostración de Bitácora Cafetera (paso 8).

Uso, desde la raíz del proyecto (después de crear_colecciones):

    python -m herramientas.cargar_demostracion                        # base *_dev
    python -m herramientas.cargar_demostracion --reiniciar            # borra la demo y la vuelve a cargar
    python -m herramientas.cargar_demostracion --solo-datos           # reinicia fincas y lotes, sin tocar cuentas
    python -m herramientas.cargar_demostracion --cambiar-contrasena   # solo la contraseña de las cuentas demo
    python -m herramientas.cargar_demostracion --permitir-otra-base   # por ejemplo, Atlas

Carga 5 productores con su usuario, 7 fincas, 2 catadores y 30 lotes en los
cinco estados (base_de_datos/semillas/generar_datos.py), con los códigos fijos
CAU-2026-0002 a CAU-2026-0031. Cada usuario lleva `es_demo: true`, y ninguno
es administrador. Pide una contraseña para los 7 usuarios de demostración,
sin mostrarla, y no la guarda ni la imprime. Lee MONGODB_URI y NOMBRE_BD del
archivo .env y nunca imprime la URI.

--solo-datos corre el reinicio de los datos (aplicacion/servicios/demostracion.py):
borra y vuelve a cargar solo las fincas y los lotes de los productores demo y
ajusta los contadores. No pide contraseña ni toca usuarios ni productores, así
que las sesiones abiertas siguen valiendo. Si falla a mitad de camino, basta
con volver a correrlo.

--cambiar-contrasena pide una contraseña nueva y la pone en todas las cuentas
con `es_demo: true` (nunca en otras): conserva su `_id` y sus datos, sube
`version_sesion` (cierra las sesiones abiertas), deja `debe_cambiar_contrasena`
en false y limpia `intentos_fallidos` y `bloqueado_hasta`. Así también
desatasca una cuenta que quedó obligada a cambiar la contraseña. El bloqueo
por correo del login normal vive en la memoria de la app y no se limpia desde
aquí (no afecta a la entrada con un botón).

Protecciones:
- Solo corre contra una base cuyo nombre termina en `_dev`. Para otra base
  exige --permitir-otra-base y escribir el nombre de la base para confirmar.
- Si ya hay datos de demostración, se detiene sin escribir nada. Con
  --reiniciar (y la misma confirmación) borra solo esos datos y los vuelve a
  cargar. Nunca borra índices, validadores ni contadores, ni toca usuarios que
  no sean de demostración. --solo-datos y --cambiar-contrasena piden la
  misma confirmación.
- Si un lote que no es de la demo ya usa uno de los códigos fijos, se detiene.
- Todo pasa por los validadores $jsonSchema: nada se inserta saltándolos.
  Si el validador de la base no es el de la aplicación (por ejemplo, después
  de añadir `es_demo`), se niega a correr: primero va crear_colecciones.
"""

import argparse
import os
import re
import sys
from datetime import timedelta
from getpass import getpass
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import BulkWriteError, PyMongoError, WriteError

from aplicacion.catalogos import (
    CORREO_DEMO_CATADOR,
    CORREO_DEMO_PRODUCTOR,
    DOMINIO_DEMO,
    ESTADOS_LOTE,
    ROL_ADMINISTRADOR,
    ROL_CATADOR,
    ROL_PRODUCTOR,
)
from aplicacion.esquemas import VALIDADORES, _misma_validacion
from aplicacion.seguridad.contrasenas import LONGITUD_MINIMA, cifrar, error_contrasena_nueva
from aplicacion.seguridad.validacion import ErrorValidacion
from aplicacion.servicios import demostracion
from aplicacion.servicios import productores as servicio_productores
from aplicacion.servicios.demostracion import ErrorDemo
from aplicacion.servicios.usuarios import crear_usuario
from aplicacion.utilidades.errores import ErrorApi
from base_de_datos.semillas import generar_datos as datos

RAIZ = Path(__file__).resolve().parent.parent
SUFIJO_DESARROLLO = "_dev"
FILTRO_USUARIOS_DEMO = {"correo": {"$regex": f"@{re.escape(DOMINIO_DEMO)}$"}}


# ---------- Protecciones ----------


def verificar_destino(nombre_bd, permitir_otra, reiniciar, leer=None, solo_datos=False, cambiar_contrasena=False):
    """¿Se puede escribir en esta base? Pide confirmación escrita cuando hace falta.

    Se llama antes de pedir la contraseña y de conectarse. --solo-datos y
    --cambiar-contrasena piden la confirmación como --reiniciar, también en
    una base de desarrollo.
    """
    es_desarrollo = nombre_bd.endswith(SUFIJO_DESARROLLO)
    if not es_desarrollo and not permitir_otra:
        print(f"Por seguridad, solo se cargan datos en una base que termine en {SUFIJO_DESARROLLO}.")
        print("Para cargarlos en otra base, usa --permitir-otra-base.")
        return False
    if es_desarrollo and not reiniciar and not solo_datos and not cambiar_contrasena:
        return True

    if not es_desarrollo:
        print(f"Vas a cambiar datos de demostración en {nombre_bd}, que no es una base de desarrollo.")
    if cambiar_contrasena:
        print("Se cambiará la contraseña de las cuentas de demostración y se cerrarán sus sesiones "
              "(no se tocan datos).")
    elif solo_datos:
        print("Se borrarán las fincas y los lotes de los productores demo y se volverán a cargar "
              "(las cuentas no se tocan).")
    elif reiniciar:
        print("Se borrarán los datos de demostración que ya existan (solo esos) y se volverán a cargar.")
    try:
        respuesta = (leer or input)(f"Escribe el nombre de la base para confirmar ({nombre_bd}): ")
    except (KeyboardInterrupt, EOFError):
        respuesta = ""
    if respuesta.strip() != nombre_bd:
        print("El nombre no coincide. No se cambió nada.")
        return False
    return True


def pedir_contrasena():
    print(f"\nContraseña para los 7 usuarios de demostración (mínimo {LONGITUD_MINIMA} caracteres).")
    print("No se guarda ni se muestra: anótala para entrar en la demo.")
    while True:
        contrasena = getpass("Contraseña: ")
        error = error_contrasena_nueva(contrasena)
        if error:
            print(f"  {error}")
            continue
        if getpass("Repite la contraseña: ") != contrasena:
            print("  Las contraseñas no coinciden.")
            continue
        return contrasena


def colecciones_sin_validador(bd):
    """Colecciones que faltan o cuyo validador no es el de la aplicación."""
    existentes = {c["name"]: c.get("options", {}) for c in bd.list_collections()}
    return [
        nombre for nombre, validador in VALIDADORES.items()
        if nombre not in existentes or not _misma_validacion(existentes[nombre], validador)
    ]


# ---------- Datos de demostración ya existentes ----------


def buscar_datos_demo(bd):
    """Qué hay de la demo en la base.

    No se busca por `es_demo`, para encontrar también lo cargado antes de esa
    marca (y cualquier cuenta del dominio, la tenga o no):
    - Usuarios: correo del dominio DOMINIO_DEMO (`@bitacora.example`).
    - Productores: los vinculados a esos usuarios y con una cédula de la demo.
    - Fincas y lotes: los de esos productores.
    `cedulas_ocupadas` cuenta cualquier productor con una cédula de la demo,
    tenga o no usuario de demostración.
    """
    usuarios = list(bd.usuarios.find(FILTRO_USUARIOS_DEMO, {"productor_id": 1}))
    vinculados = [usuario["productor_id"] for usuario in usuarios if "productor_id" in usuario]
    productores = [
        productor["_id"]
        for productor in bd.productores.find(
            {"_id": {"$in": vinculados}, "documento": {"$in": list(datos.CEDULAS_DEMO)}}, {"_id": 1}
        )
    ]
    return {
        "usuarios": [usuario["_id"] for usuario in usuarios],
        "productores": productores,
        "cedulas_ocupadas": bd.productores.count_documents({"documento": {"$in": list(datos.CEDULAS_DEMO)}}),
    }


def hay_datos_demo(encontrados):
    return bool(encontrados["usuarios"] or encontrados["cedulas_ocupadas"])


def borrar_datos_demo(bd, encontrados):
    """Borra solo la demo: lotes y fincas de sus productores, sus usuarios y sus productores."""
    productores = encontrados["productores"]
    return {
        "lotes": bd.lotes.delete_many({"productor_id": {"$in": productores}}).deleted_count,
        "fincas": bd.fincas.delete_many({"productor_id": {"$in": productores}}).deleted_count,
        "usuarios": bd.usuarios.delete_many(
            {"_id": {"$in": encontrados["usuarios"]}, **FILTRO_USUARIOS_DEMO}
        ).deleted_count,
        "productores": bd.productores.delete_many(
            {"_id": {"$in": productores}, "documento": {"$in": list(datos.CEDULAS_DEMO)}}
        ).deleted_count,
    }


# ---------- Carga ----------


def cargar(bd, contrasena, referencia=None):
    """Crea los datos de demostración y devuelve los lotes por estado.

    `referencia` es el día de Colombia desde el que se cuentan las fechas
    (por defecto, hoy). Productores, usuarios y fincas se crean con los
    servicios de la aplicación, con su misma validación; los lotes se arman
    en generar_datos y pasan por el validador al insertarlos. Los códigos son
    los fijos de la demo, y el contador del año queda al menos en el último.
    """
    referencia = demostracion.validar_referencia(referencia)
    ocupados = demostracion.codigos_ocupados(bd, [])
    if ocupados:
        raise ErrorDemo(f"Lotes que no son de la demo usan códigos fijos de la demo ({', '.join(ocupados)})")
    alta = demostracion.alta(referencia)

    productores = {}
    for indice, productor in enumerate(datos.PRODUCTORES):
        creado = servicio_productores.crear(bd, {
            clave: productor[clave] for clave in ("nombre", "documento", "municipio", "telefono")
        })
        usuario_id = crear_usuario(
            bd, nombre=productor["nombre"], correo=productor["correo"], contrasena=contrasena,
            rol=ROL_PRODUCTOR, productor_id=creado["_id"], debe_cambiar=False, es_demo=True,
        )
        momento = alta + timedelta(minutes=10 * indice)
        bd.productores.update_one({"_id": creado["_id"]}, {"$set": {"creado_en": momento}})
        bd.usuarios.update_one({"_id": usuario_id}, {"$set": {"creado_en": momento + timedelta(minutes=5)}})
        productores[productor["clave"]] = creado["_id"]

    catadores = []
    for indice, catador in enumerate(datos.CATADORES):
        usuario_id = crear_usuario(
            bd, nombre=catador["nombre"], correo=catador["correo"], contrasena=contrasena,
            rol=ROL_CATADOR, debe_cambiar=False, es_demo=True,
        )
        bd.usuarios.update_one(
            {"_id": usuario_id}, {"$set": {"creado_en": alta + timedelta(hours=1, minutes=10 * indice)}}
        )
        # El nombre se lee de la base, como lo haría la sesión del catador.
        catadores.append(bd.usuarios.find_one({"_id": usuario_id}, {"nombre": 1}))

    fincas = demostracion.crear_fincas(bd, productores, alta)
    lotes = demostracion.armar_lotes(bd, fincas, catadores, referencia)
    por_estado = demostracion.insertar_lotes(bd, lotes)
    demostracion.asegurar_contador_demo(bd)
    return por_estado


# ---------- Cambiar solo la contraseña ----------

# Solo cuentas marcadas como demo, y nunca un administrador (no hay administrador demo,
# pero el filtro lo vuelve a exigir).
FILTRO_CUENTAS_DEMO = {"es_demo": True, "rol": {"$ne": ROL_ADMINISTRADOR}}


def cambiar_contrasena_demo(bd, contrasena):
    """Pone `contrasena` en todas las cuentas demo, sin recrearlas. Devuelve un resumen.

    Conserva el `_id` y los datos; sube `version_sesion` (cierra las sesiones
    abiertas), deja `debe_cambiar_contrasena` en false y limpia los intentos
    fallidos y el bloqueo anotado. Las cuentas que no son demo no se tocan.
    """
    desatascadas = bd.usuarios.count_documents({**FILTRO_CUENTAS_DEMO, "debe_cambiar_contrasena": True})
    inactivas = bd.usuarios.count_documents({**FILTRO_CUENTAS_DEMO, "activo": False})
    resultado = bd.usuarios.update_many(
        FILTRO_CUENTAS_DEMO,
        {
            "$set": {
                "hash_contrasena": cifrar(contrasena),
                "debe_cambiar_contrasena": False,
                "intentos_fallidos": 0,
                "bloqueado_hasta": None,
            },
            "$inc": {"version_sesion": 1},
        },
    )
    return {"cambiadas": resultado.modified_count, "desatascadas": desatascadas, "inactivas": inactivas}


def imprimir_resumen_contrasena(resumen):
    print(f"\nContraseña cambiada en {resumen['cambiadas']} cuentas de demostración "
          f"({resumen['desatascadas']} tenían que cambiarla). Sus sesiones se cerraron.")
    if resumen["inactivas"]:
        print(f"{resumen['inactivas']} están inactivas: actívalas desde «Usuarios».")


# ---------- Comando ----------


def imprimir_resumen(por_estado):
    print("\nLotes cargados:")
    for estado in ESTADOS_LOTE:
        print(f"  {estado:<16} {por_estado.get(estado, 0)}")
    print(f"  {'total':<16} {sum(por_estado.values())}")
    print("\nUsuarios (todos con la contraseña que escribiste):")
    publicas = {CORREO_DEMO_PRODUCTOR, CORREO_DEMO_CATADOR}
    for rol, personas in (("productor", datos.PRODUCTORES), ("catador", datos.CATADORES)):
        for persona in personas:
            marca = "  (cuenta pública)" if persona["correo"] in publicas else ""
            print(f"  {rol:<10} {persona['correo']}{marca}")
    print("\nEl administrador es el de crear_administrador.")


def imprimir_resumen_datos(resumen):
    """El resumen de demostracion.reiniciar_datos, en la consola."""
    fincas, lotes = resumen["fincas"], resumen["lotes"]
    print("\nDatos de demostración reiniciados (las cuentas no se tocaron):")
    print(f"  fincas: {fincas['borradas']} borradas, {fincas['cargadas']} cargadas")
    print(f"  lotes:  {lotes['borrados']} borrados, {lotes['cargados']} cargados")
    for estado in ESTADOS_LOTE:
        print(f"    {estado:<16} {lotes['por_estado'].get(estado, 0)}")
    print("  Contadores:")
    for fila in resumen["contadores"]:
        if fila["bajado"]:
            detalle = f"{fila['antes']} → {fila['despues']}"
        elif fila["antes"] is None:
            detalle = f"creado en {fila['despues']}"
        elif fila["antes"] != fila["despues"]:
            detalle = f"{fila['antes']} → {fila['despues']} (subido al último código de la demo)"
        else:
            detalle = f"{fila['despues']} (sin cambios)"
        motivo = f"; no se bajó: {fila['motivo']}" if fila["motivo"] else ""
        print(f"    lotes-{fila['anio']}: {detalle}{motivo}")


def _motivo(error):
    if isinstance(error, BulkWriteError):
        errores = error.details.get("writeErrors") or [{}]
        return f"MongoDB rechazó un documento (código {errores[0].get('code', error.code)})"
    if isinstance(error, WriteError):
        return f"MongoDB rechazó un documento (código {error.code})"
    if isinstance(error, ErrorValidacion):
        return "; ".join(error.campos.values())
    return str(error)


def _cargar_todo(bd, opciones, contrasena):
    """--reiniciar o la carga inicial. Devuelve los lotes por estado, o None si se detuvo."""
    encontrados = buscar_datos_demo(bd)
    if hay_datos_demo(encontrados):
        if not opciones.reiniciar:
            print("Ya hay datos de demostración en esta base. No se cambió nada.")
            print("Para borrarlos y volver a cargarlos, usa --reiniciar.")
            return None
        # Antes de borrar: un lote ajeno con un código fijo impediría volver a cargar.
        ocupados = demostracion.codigos_ocupados(bd, encontrados["productores"])
        if ocupados:
            print(f"Lotes que no son de la demo usan códigos fijos de la demo ({', '.join(ocupados)}). "
                  "No se cambió nada; revísalos en Compass.")
            return None
        borrados = borrar_datos_demo(bd, encontrados)
        print("\nBorrado: " + ", ".join(f"{cantidad} {nombre}" for nombre, cantidad in borrados.items()))
        if buscar_datos_demo(bd)["cedulas_ocupadas"]:
            print("Hay productores con cédulas de la demo que no son de demostración. Revísalos en Compass.")
            return None
    return cargar(bd, contrasena)


def main(argumentos=None):
    sys.stdout.reconfigure(encoding="utf-8")
    analizador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analizador.add_argument(
        "--permitir-otra-base", action="store_true",
        help=f"Permite una base que no termine en {SUFIJO_DESARROLLO} (pide escribir su nombre).",
    )
    excluyentes = analizador.add_mutually_exclusive_group()
    excluyentes.add_argument(
        "--reiniciar", action="store_true",
        help="Borra solo los datos de demostración y los vuelve a cargar (pide escribir el nombre de la base).",
    )
    excluyentes.add_argument(
        "--solo-datos", action="store_true",
        help="Reinicia solo las fincas, los lotes y los contadores de la demo, sin tocar cuentas ni pedir "
             "contraseña (pide escribir el nombre de la base).",
    )
    excluyentes.add_argument(
        "--cambiar-contrasena", action="store_true",
        help="Cambia solo la contraseña de las cuentas de demostración, sin recrearlas, y cierra sus "
             "sesiones (pide escribir el nombre de la base).",
    )
    opciones = analizador.parse_args(argumentos)

    load_dotenv(RAIZ / ".env")
    uri = os.environ.get("MONGODB_URI")
    nombre_bd = os.environ.get("NOMBRE_BD")
    if not uri or not nombre_bd:
        print("Faltan MONGODB_URI o NOMBRE_BD en las variables de entorno o en .env (ver .env.ejemplo).")
        return 1
    # Solo el nombre de la base, nunca la URI: sirve para confirmar el destino.
    print(f"Base de datos: {nombre_bd}")
    if not verificar_destino(
        nombre_bd, opciones.permitir_otra_base, opciones.reiniciar,
        solo_datos=opciones.solo_datos, cambiar_contrasena=opciones.cambiar_contrasena,
    ):
        return 1

    contrasena = None
    if not opciones.solo_datos:
        try:
            contrasena = pedir_contrasena()
        except (KeyboardInterrupt, EOFError):
            print("\nCancelado. No se cambió nada.")
            return 1
    if opciones.cambiar_contrasena:
        repetir = "--cambiar-contrasena"
    elif opciones.solo_datos:
        repetir = "--solo-datos"
    else:
        repetir = "--reiniciar"

    cliente = MongoClient(uri, serverSelectionTimeoutMS=5000)
    try:
        cliente.admin.command("ping")
        bd = cliente[nombre_bd]
        faltan = colecciones_sin_validador(bd)
        if faltan:
            print(f"Faltan colecciones o validadores al día ({', '.join(faltan)}). "
                  "Corre primero python -m herramientas.crear_colecciones.")
            return 1
        if opciones.cambiar_contrasena:
            resultado = cambiar_contrasena_demo(bd, contrasena)
            if not resultado["cambiadas"]:
                print("No hay cuentas de demostración en esta base. No se cambió nada.")
                print("Para cargarlas, corre el script sin opciones (o con --reiniciar).")
                return 1
        elif opciones.solo_datos:
            resultado = demostracion.reiniciar_datos(bd)
        else:
            resultado = _cargar_todo(bd, opciones, contrasena)
            if resultado is None:
                return 1
    except ErrorDemo as error:
        # Se lanza antes de borrar nada.
        print(f"No se cambió nada: {error}.")
        if opciones.solo_datos:
            print("Si falta una cuenta de demostración, recréalas con --reiniciar.")
        return 1
    except (ErrorValidacion, ErrorApi, WriteError, BulkWriteError) as error:
        print(f"La carga se detuvo: {_motivo(error)}.")
        print(f"Puede haber quedado a medias: vuelve a correrlo con {repetir}.")
        return 1
    except PyMongoError:
        # No se imprime la excepción: su texto podría incluir la cadena de conexión.
        print("No se pudo conectar a MongoDB con la MONGODB_URI configurada, o la operación falló.")
        print(f"Si la carga empezó, vuelve a correrlo con {repetir}.")
        return 1
    finally:
        cliente.close()

    if opciones.cambiar_contrasena:
        imprimir_resumen_contrasena(resultado)
    elif opciones.solo_datos:
        imprimir_resumen_datos(resultado)
    else:
        imprimir_resumen(resultado)
    return 0


if __name__ == "__main__":
    sys.exit(main())
