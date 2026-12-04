"""Fixtures compartidas de las pruebas.

Las pruebas de base de datos usan una base aparte, `bitacora_cafetera_pruebas`,
que se crea al iniciar y se borra al terminar. Nunca tocan la base de NOMBRE_BD.

Antes de recolectar, `pytest_configure` detiene la sesión si MONGODB_URI no
apunta a un MongoDB local (por ejemplo, una terminal con la URI de Atlas).
"""

import os
import re
from pathlib import Path

import pytest
from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import PyMongoError
from pymongo.uri_parser import parse_uri

from aplicacion import crear_app
from aplicacion.esquemas import VALIDADORES, preparar_base
from aplicacion.servicios.usuarios import crear_usuario
from pruebas import datos_ejemplo

RAIZ = Path(__file__).resolve().parent.parent
NOMBRE_BD_PRUEBAS = "bitacora_cafetera_pruebas"


# ---------- Guardia: solo MongoDB local ----------

# Con Docker Compose (paso 8) el host será el nombre del servicio: habrá que
# agregarlo aquí de forma explícita (ver despliegue.md, «7. Correr las pruebas»).
HOSTS_LOCALES = frozenset({"localhost", "127.0.0.1", "::1"})


def motivo_uri_no_local(uri):
    """Motivo por el que la URI no es de un MongoDB local, o None si lo es.

    El motivo nunca incluye la URI ni sus credenciales. El esquema se revisa como
    texto, así que mongodb+srv nunca llega a resolver DNS.
    """
    texto = (uri or "").strip()
    esquema = texto.lower()
    if esquema.startswith("mongodb+srv://"):
        return "MONGODB_URI usa mongodb+srv:// (Atlas u otro servidor remoto)."
    if not esquema.startswith("mongodb://"):
        return "MONGODB_URI está mal formada: debe empezar por mongodb://."
    try:
        hosts = [host for host, _puerto in parse_uri(texto)["nodelist"]]
    except Exception:  # El texto de la excepción podría contener la URI: no se usa.
        return "MONGODB_URI está mal formada."
    if not hosts:
        return "MONGODB_URI está mal formada: no tiene host."
    if any(host.lower() not in HOSTS_LOCALES for host in hosts):
        return "MONGODB_URI apunta a un servidor que no es local."
    return None


def pytest_configure(config):
    """Detiene la sesión antes de cualquier conexión si MONGODB_URI no es local."""
    load_dotenv(RAIZ / ".env")
    uri = os.environ.get("MONGODB_URI")
    if not uri:
        return  # El fixture bd informa que falta.
    motivo = motivo_uri_no_local(uri)
    if motivo:
        raise pytest.UsageError(
            f"{motivo} Las pruebas solo corren contra un MongoDB local (localhost, 127.0.0.1 o ::1), "
            "porque crean y borran la base bitacora_cafetera_pruebas. Si esta terminal tiene la "
            "MONGODB_URI de Atlas, ciérrala y abre una nueva, o define "
            "MONGODB_URI=mongodb://localhost:27017/?replicaSet=rs0 en ella."
        )


@pytest.fixture(scope="session")
def bd():
    load_dotenv(RAIZ / ".env")
    uri = os.environ.get("MONGODB_URI")
    if not uri:
        pytest.fail("Falta MONGODB_URI en el archivo .env (ver .env.ejemplo).", pytrace=False)

    # Protección: nunca borrar una base que no sea de pruebas.
    if not NOMBRE_BD_PRUEBAS.endswith("_pruebas") or NOMBRE_BD_PRUEBAS == os.environ.get("NOMBRE_BD"):
        pytest.fail("La base de pruebas debe terminar en _pruebas y ser distinta de NOMBRE_BD.", pytrace=False)

    cliente = MongoClient(uri, serverSelectionTimeoutMS=5000)
    try:
        cliente.admin.command("ping")
    except PyMongoError:
        cliente.close()
        pytest.fail("No se pudo conectar a MongoDB. ¿Está encendido el servidor?", pytrace=False)

    # Sin replica set no hay transacciones: mejor un aviso claro que decenas de 503.
    if "setName" not in cliente.admin.command("hello"):
        cliente.close()
        pytest.fail(
            "El MongoDB local no es replica set, y las transacciones lo necesitan. Configúralo como "
            "replica set de un nodo (documentacion/despliegue.md, «MongoDB como replica set de un nodo») "
            "y usa MONGODB_URI=mongodb://localhost:27017/?replicaSet=rs0.",
            pytrace=False,
        )

    cliente.drop_database(NOMBRE_BD_PRUEBAS)
    base = cliente[NOMBRE_BD_PRUEBAS]
    preparar_base(base)
    yield base
    cliente.drop_database(NOMBRE_BD_PRUEBAS)
    cliente.close()


@pytest.fixture
def bd_limpia(bd):
    """La base de pruebas, vaciada después de cada prueba (conserva validadores e índices)."""
    yield bd
    for nombre in VALIDADORES:
        bd[nombre].delete_many({})


# ---------- Aplicación ----------

CONTRASENA_PRUEBA = "cafe-del-cauca-2026"
IP_POR_DEFECTO = "10.0.0.1"
PATRON_TOKEN = re.compile(r'<meta name="csrf-token" content="([^"]+)"')


@pytest.fixture
def app(bd_limpia):
    """App de pruebas sobre la base de pruebas, con CSRF y rate limit activos.

    Cada app nueva arranca el limitador con la memoria vacía. Sin administrador
    principal ni entrada a la demostración, aunque el .env los defina; las pruebas
    que los necesitan los fijan.
    """
    aplicacion = crear_app(
        {"NOMBRE_BD": NOMBRE_BD_PRUEBAS, "TESTING": True, "ADMIN_PRINCIPAL_CORREO": None, "DEMO_HABILITADA": False}
    )
    yield aplicacion
    aplicacion.extensions["mongo"].close()


@pytest.fixture
def cliente(app):
    return nuevo_cliente(app)


def nuevo_cliente(app, ip=IP_POR_DEFECTO):
    cliente = app.test_client()
    cliente.environ_base["REMOTE_ADDR"] = ip
    return cliente


def token_csrf(cliente):
    """Lee el token CSRF de la meta de una página (con sesión, el login redirige al panel)."""
    pagina = cliente.get("/iniciar-sesion", follow_redirects=True).get_data(as_text=True)
    coincidencia = PATRON_TOKEN.search(pagina)
    assert coincidencia, "La página no tiene la meta csrf-token"
    return coincidencia.group(1)


def enviar(cliente, ruta, datos=None, token=None, ip=None, metodo="POST"):
    """Petición JSON (POST por defecto) con el token CSRF en X-CSRFToken (lo obtiene si no se da)."""
    extra = {"environ_base": {"REMOTE_ADDR": ip}} if ip else {}
    cabeceras = {"X-CSRFToken": token or token_csrf(cliente)}
    return cliente.open(
        ruta, method=metodo, json=datos if datos is not None else {}, headers=cabeceras, **extra
    )


def iniciar(cliente, correo, contrasena=CONTRASENA_PRUEBA, ip=None):
    return enviar(cliente, "/api/sesion/iniciar", {"correo": correo, "contrasena": contrasena}, ip=ip)


def crear_usuario_prueba(bd, rol="catador", correo=None, contrasena=CONTRASENA_PRUEBA, activo=True, debe_cambiar=False):
    """Crea un usuario con el servicio real y devuelve su _id."""
    productor_id = None
    if rol == "productor":
        productor_id = bd.productores.insert_one(datos_ejemplo.productor_aurelio()).inserted_id
    usuario_id = crear_usuario(
        bd,
        nombre=f"Persona {rol}",
        correo=correo or f"{rol}@ejemplo.co",
        contrasena=contrasena,
        rol=rol,
        productor_id=productor_id,
        debe_cambiar=debe_cambiar,
    )
    if not activo:
        bd.usuarios.update_one({"_id": usuario_id}, {"$set": {"activo": False}})
    return usuario_id


def crear_productor_prueba(bd, nombre="Rosa Elvira Chicangana", documento="34563307", municipio="Inzá",
                           telefono="3216042285", activo=True):
    """Inserta un productor y devuelve su _id."""
    return bd.productores.insert_one(
        {
            "nombre": nombre,
            "documento": documento,
            "municipio": municipio,
            "telefono": telefono,
            "activo": activo,
            "creado_en": datos_ejemplo.utc(2026, 6, 2),
        }
    ).inserted_id


def crear_cuenta_de_productor(bd, productor_id, correo):
    """Crea el usuario de un productor ya existente y devuelve su _id."""
    return crear_usuario(
        bd, nombre="Cuenta de productor", correo=correo, contrasena=CONTRASENA_PRUEBA,
        rol="productor", productor_id=productor_id, debe_cambiar=False,
    )


@pytest.fixture
def admin(cliente, bd_limpia):
    """Un administrador con la sesión iniciada en `cliente`. Devuelve su _id."""
    usuario_id = crear_usuario_prueba(bd_limpia, "administrador")
    assert iniciar(cliente, "administrador@ejemplo.co").status_code == 200
    return usuario_id
