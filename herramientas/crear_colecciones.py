"""Crea o actualiza las colecciones de MongoDB con sus validadores e índices.

Uso, desde la raíz del proyecto:

    python -m herramientas.crear_colecciones                 # exporta y aplica en la base
    python -m herramientas.crear_colecciones --solo-exportar # solo regenera los archivos

Se puede correr varias veces: lo que ya está al día queda «sin cambios».
Lee MONGODB_URI y NOMBRE_BD del archivo .env y nunca los imprime.
"""

import argparse
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import OperationFailure, PyMongoError

from aplicacion.esquemas import INDICES, VALIDADORES, preparar_base
from herramientas.exportar_consultas import exportar_consultas

RAIZ = Path(__file__).resolve().parent.parent
CARPETA_VALIDADORES = RAIZ / "base_de_datos" / "validadores"
ARCHIVO_INDICES = RAIZ / "base_de_datos" / "indices" / "crear_indices.js"


def texto_validador(validador):
    """JSON del validador, tal como se exporta (listo para pegar en Compass)."""
    return json.dumps(validador, ensure_ascii=False, indent=2) + "\n"


def texto_indices_js():
    """Versión en mongosh de los índices, generada desde INDICES."""
    lineas = [
        "// Generado por herramientas/crear_colecciones.py; no editar a mano.",
        "// Crea los índices de Bitácora Cafetera (modelo de datos, sección 7).",
        "// Uso en mongosh: use <nombre_de_la_base>  y luego  load(\"crear_indices.js\")",
        "",
    ]
    coleccion_anterior = None
    for coleccion, nombre, claves, opciones in INDICES:
        if coleccion != coleccion_anterior:
            if coleccion_anterior is not None:
                lineas.append("")
            lineas.append(f"// {coleccion}")
            coleccion_anterior = coleccion
        claves_js = json.dumps(dict(claves), ensure_ascii=False)
        opciones_js = json.dumps({"name": nombre, **opciones}, ensure_ascii=False)
        lineas.append(f"db.{coleccion}.createIndex({claves_js}, {opciones_js});")
    return "\n".join(lineas) + "\n"


def exportar_archivos():
    CARPETA_VALIDADORES.mkdir(parents=True, exist_ok=True)
    ARCHIVO_INDICES.parent.mkdir(parents=True, exist_ok=True)
    escritos = []
    for nombre, validador in VALIDADORES.items():
        ruta = CARPETA_VALIDADORES / f"{nombre}.json"
        ruta.write_text(texto_validador(validador), encoding="utf-8", newline="\n")
        escritos.append(ruta)
    ARCHIVO_INDICES.write_text(texto_indices_js(), encoding="utf-8", newline="\n")
    escritos.append(ARCHIVO_INDICES)
    escritos += exportar_consultas()
    return escritos


def imprimir_resumen(resumen):
    print("\nColecciones:")
    for nombre, accion in resumen["colecciones"]:
        print(f"  {nombre:<13} {accion}")
    print("\nÍndices:")
    for coleccion, nombre, accion in resumen["indices"]:
        print(f"  {coleccion:<13} {nombre:<32} {accion}")


def main(argumentos=None):
    # En Windows, si la salida se redirige, Python usaría cp1252 y dañaría las tildes.
    sys.stdout.reconfigure(encoding="utf-8")
    analizador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analizador.add_argument(
        "--solo-exportar",
        action="store_true",
        help="Regenera base_de_datos/validadores, crear_indices.js y consultas/*.js sin conectarse a MongoDB.",
    )
    opciones = analizador.parse_args(argumentos)

    print("Archivos exportados:")
    for ruta in exportar_archivos():
        print(f"  {ruta.relative_to(RAIZ).as_posix()}")
    if opciones.solo_exportar:
        return 0

    load_dotenv(RAIZ / ".env")
    uri = os.environ.get("MONGODB_URI")
    nombre_bd = os.environ.get("NOMBRE_BD")
    if not uri or not nombre_bd:
        print("Faltan MONGODB_URI o NOMBRE_BD en las variables de entorno o en .env (ver .env.ejemplo).")
        return 1
    # Solo el nombre de la base, nunca la URI: sirve para confirmar el destino.
    print(f"\nBase de datos: {nombre_bd}")

    cliente = MongoClient(uri, serverSelectionTimeoutMS=5000)
    try:
        cliente.admin.command("ping")
    except PyMongoError:
        # No se imprime la excepción: su texto podría incluir la cadena de conexión.
        print("No se pudo conectar a MongoDB con la MONGODB_URI configurada.")
        cliente.close()
        return 1

    try:
        resumen = preparar_base(cliente[nombre_bd])
    except OperationFailure as error:
        print(f"MongoDB rechazó la operación (código {error.code}): {(error.details or {}).get('errmsg')}")
        return 1
    finally:
        cliente.close()

    imprimir_resumen(resumen)
    return 0


if __name__ == "__main__":
    sys.exit(main())
