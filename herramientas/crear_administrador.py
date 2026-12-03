"""Crea el primer administrador de Bitácora Cafetera.

Uso, desde la raíz del proyecto:

    python -m herramientas.crear_administrador

Pide el nombre y el correo, y la contraseña dos veces sin mostrarla en pantalla.
El administrador queda con `debe_cambiar_contrasena` en falso, porque la
contraseña la elige él mismo. Nunca imprime la contraseña ni la MONGODB_URI.
"""

import os
import sys
from getpass import getpass
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError, PyMongoError, WriteError

from aplicacion.catalogos import ROL_ADMINISTRADOR, es_correo_demo
from aplicacion.seguridad.contrasenas import LONGITUD_MINIMA, error_contrasena_nueva
from aplicacion.seguridad.validacion import ErrorValidacion
from aplicacion.servicios.usuarios import MENSAJE_DOMINIO_DEMO, correo_valido, crear_usuario

RAIZ = Path(__file__).resolve().parent.parent


def pedir_texto(pregunta, validar):
    while True:
        valor = input(pregunta).strip()
        error = validar(valor)
        if not error:
            return valor
        print(f"  {error}")


def error_nombre(nombre):
    if not 3 <= len(nombre) <= 80:
        return "El nombre debe tener entre 3 y 80 caracteres."
    return None


def error_correo(correo):
    if not correo_valido(correo.lower()):
        return "Escribe un correo válido."
    if es_correo_demo(correo):
        # `cargar_demostracion --reiniciar` borraría a este administrador.
        return MENSAJE_DOMINIO_DEMO
    return None


def pedir_contrasena():
    while True:
        contrasena = getpass(f"Contraseña (mínimo {LONGITUD_MINIMA} caracteres): ")
        error = error_contrasena_nueva(contrasena)
        if error:
            print(f"  {error}")
            continue
        if getpass("Repite la contraseña: ") != contrasena:
            print("  Las contraseñas no coinciden.")
            continue
        return contrasena


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    load_dotenv(RAIZ / ".env")
    uri = os.environ.get("MONGODB_URI")
    nombre_bd = os.environ.get("NOMBRE_BD")
    if not uri or not nombre_bd:
        print("Faltan MONGODB_URI o NOMBRE_BD en las variables de entorno o en .env (ver .env.ejemplo).")
        return 1

    # Solo el nombre de la base, nunca la URI: sirve para confirmar el destino.
    print(f"Crear el primer administrador en la base {nombre_bd}\n")
    try:
        nombre = pedir_texto("Nombre completo: ", error_nombre)
        correo = pedir_texto("Correo: ", error_correo)
        contrasena = pedir_contrasena()
    except (KeyboardInterrupt, EOFError):
        print("\nCancelado.")
        return 1

    cliente = MongoClient(uri, serverSelectionTimeoutMS=5000)
    try:
        cliente.admin.command("ping")
        crear_usuario(
            cliente[nombre_bd],
            nombre=nombre,
            correo=correo,
            contrasena=contrasena,
            rol=ROL_ADMINISTRADOR,
            debe_cambiar=False,
        )
    except DuplicateKeyError:
        print("Ya existe un usuario con ese correo.")
        return 1
    except ErrorValidacion as error:
        for mensaje in error.campos.values():
            print(f"  {mensaje}")
        return 1
    except WriteError as error:
        print(f"MongoDB rechazó el documento (código {error.code}). ¿Corriste crear_colecciones?")
        return 1
    except PyMongoError:
        # No se imprime la excepción: su texto podría incluir la cadena de conexión.
        print("No se pudo conectar a MongoDB con la MONGODB_URI configurada.")
        return 1
    finally:
        cliente.close()

    print(f"\nAdministrador creado: {correo.lower()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
