"""Inicializa la base del entorno Docker Compose (paso 8). Solo para uso local.

Lo corre el servicio `inicializacion` de docker-compose.yml en cada
`docker compose up`, sin preguntas:

    python -m herramientas.inicializar_docker

1. Lee las credenciales locales de /credenciales/locales.json (volumen
   `credenciales`) o, la primera vez, las genera al azar y las guarda ahí:
   SECRET_KEY de la app, contraseña del administrador local y contraseña
   de las cuentas de demostración. Nunca están en el repositorio.
2. Crea o actualiza colecciones, validadores e índices (preparar_base).
3. Carga los datos de demostración si no están (cargar_demostracion.cargar).
4. Crea el administrador local (ADMIN_LOCAL_CORREO) si no existe.
5. Imprime las credenciales locales, nunca la URI.

Es idempotente: un segundo arranque no duplica nada. Se niega a correr fuera
de Docker Compose (sin BITACORA_DOCKER=1), con ENTORNO distinto de desarrollo,
con una base que no termine en _dev o con una URI mongodb+srv:// (Atlas).
Para la carga normal siguen crear_colecciones, cargar_demostracion y
crear_administrador, que piden las contraseñas con getpass.
"""

import json
import os
import secrets
import sys
from pathlib import Path

from pymongo import MongoClient
from pymongo.errors import PyMongoError

from aplicacion.catalogos import CORREO_DEMO_CATADOR, CORREO_DEMO_PRODUCTOR, ROL_ADMINISTRADOR
from aplicacion.configuracion import ENTORNO_DESARROLLO
from aplicacion.esquemas import preparar_base
from aplicacion.seguridad.contrasenas import error_contrasena_nueva
from aplicacion.servicios.usuarios import crear_usuario
from herramientas.cargar_demostracion import SUFIJO_DESARROLLO, buscar_datos_demo, cargar, hay_datos_demo

RUTA_CREDENCIALES = Path("/credenciales/locales.json")
ADMIN_LOCAL_CORREO = "admin@bitacora.test"
ADMIN_LOCAL_NOMBRE = "Administración local"
CLAVES_CREDENCIALES = ("secret_key", "contrasena_admin", "contrasena_demo")


# ---------- Protecciones ----------


def verificar_entorno(entorno):
    """Devuelve el motivo para no correr, o None si el entorno es el de Docker Compose."""
    if entorno.get("BITACORA_DOCKER") != "1":
        return "Este comando solo corre dentro de Docker Compose (falta BITACORA_DOCKER=1)."
    if entorno.get("ENTORNO") != ENTORNO_DESARROLLO:
        return f"Este comando solo corre con ENTORNO={ENTORNO_DESARROLLO}."
    if not entorno.get("NOMBRE_BD", "").endswith(SUFIJO_DESARROLLO):
        return f"Este comando solo corre contra una base que termine en {SUFIJO_DESARROLLO}."
    uri = entorno.get("MONGODB_URI", "")
    if not uri.startswith("mongodb://"):
        return "Este comando solo corre contra el MongoDB de Docker Compose (mongodb://, no mongodb+srv://)."
    return None


# ---------- Credenciales locales ----------


def generar_contrasena():
    """Contraseña aleatoria de 20 caracteres (más que LONGITUD_MINIMA)."""
    while True:
        contrasena = secrets.token_urlsafe(15)
        if error_contrasena_nueva(contrasena) is None:
            return contrasena


def cargar_o_generar_credenciales(ruta=RUTA_CREDENCIALES):
    """Lee las credenciales del archivo o, si no existe, las genera y las guarda (permisos 600).

    Devuelve (credenciales, generadas).
    """
    ruta = Path(ruta)
    if ruta.exists():
        credenciales = json.loads(ruta.read_text(encoding="utf-8"))
        if all(isinstance(credenciales.get(clave), str) and credenciales[clave] for clave in CLAVES_CREDENCIALES):
            return credenciales, False
        raise ValueError(f"El archivo de credenciales {ruta} está incompleto. Bórralo con docker compose down -v.")
    credenciales = {
        "secret_key": secrets.token_hex(32),
        "contrasena_admin": generar_contrasena(),
        "contrasena_demo": generar_contrasena(),
    }
    descriptor = os.open(ruta, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as archivo:
        json.dump(credenciales, archivo)
    return credenciales, True


# ---------- Inicialización ----------


def inicializar(bd, credenciales, referencia=None):
    """Prepara la base, carga la demo y crea el administrador local si faltan. Devuelve un resumen."""
    resumen = {"base": preparar_base(bd)}

    if hay_datos_demo(buscar_datos_demo(bd)):
        resumen["demo"] = None
    else:
        resumen["demo"] = cargar(bd, credenciales["contrasena_demo"], referencia)

    if bd.usuarios.find_one({"correo": ADMIN_LOCAL_CORREO}, {"_id": 1}):
        resumen["admin_creado"] = False
    else:
        crear_usuario(
            bd, nombre=ADMIN_LOCAL_NOMBRE, correo=ADMIN_LOCAL_CORREO,
            contrasena=credenciales["contrasena_admin"], rol=ROL_ADMINISTRADOR, debe_cambiar=False,
        )
        resumen["admin_creado"] = True
    return resumen


def imprimir_resumen(resumen):
    cambios = [f"{nombre} {accion}" for nombre, accion in resumen["base"]["colecciones"] if accion != "sin cambios"]
    print("Colecciones e índices preparados" + (f" ({', '.join(cambios)})." if cambios else " (sin cambios)."))
    if resumen["demo"] is None:
        print("Demostración: ya cargada (los botones la restablecen cada hora).")
    else:
        print(f"Demostración cargada: {sum(resumen['demo'].values())} lotes.")
    print("Administrador local: " + ("creado." if resumen["admin_creado"] else "ya existe."))


def imprimir_credenciales(credenciales):
    print("\n==================== Credenciales locales (solo para este equipo) ====================")
    print("Aplicación: http://localhost:8000")
    print(f"Administrador:   {ADMIN_LOCAL_CORREO}  /  {credenciales['contrasena_admin']}")
    print(f"Demostración:    {CORREO_DEMO_PRODUCTOR} o {CORREO_DEMO_CATADOR}  /  {credenciales['contrasena_demo']}")
    print("                 (o los botones «Probar como productor» y «Probar como catador»)")
    print("Se generaron al azar en el volumen `credenciales`; docker compose down -v las borra.")
    print("======================================================================================\n")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    motivo = verificar_entorno(os.environ)
    if motivo:
        print(motivo)
        return 1

    try:
        credenciales, generadas = cargar_o_generar_credenciales()
    except (OSError, ValueError) as error:
        print(f"No se pudieron leer ni crear las credenciales locales: {error}")
        return 1
    print("Credenciales locales " + ("generadas." if generadas else "leídas del volumen."))

    nombre_bd = os.environ["NOMBRE_BD"]
    print(f"Base de datos: {nombre_bd}")
    cliente = MongoClient(os.environ["MONGODB_URI"], serverSelectionTimeoutMS=30000)
    try:
        cliente.admin.command("ping")
        resumen = inicializar(cliente[nombre_bd], credenciales)
    except PyMongoError:
        # No se imprime la excepción: su texto podría incluir la cadena de conexión.
        print("No se pudo conectar a MongoDB o la operación falló.")
        print("Si la carga empezó, empieza desde cero con docker compose down -v.")
        return 1
    except Exception as error:  # noqa: BLE001 - cualquier fallo de la carga se informa igual
        print(f"La inicialización se detuvo: {error}")
        print("Puede haber quedado a medias: empieza desde cero con docker compose down -v.")
        return 1
    finally:
        cliente.close()

    imprimir_resumen(resumen)
    imprimir_credenciales(credenciales)
    return 0


if __name__ == "__main__":
    sys.exit(main())
