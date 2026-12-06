"""Prueba de humo del entorno Docker Compose (paso 8). Solo para uso local y el CI.

Se corre dentro del contenedor de la app, con la app ya levantada:

    docker compose exec -T app python -m herramientas.comprobar_docker

Comprueba /salud, el inicio de sesión del administrador local (con la
contraseña de las credenciales locales) y la entrada demo como productor,
cada una con su CSRF y su propia cookie, y que /api/panel responda con
cada sesión. Sale con 0 si todo pasa y con 1 en el primer fallo.
"""

import http.cookiejar
import json
import os
import re
import sys
import urllib.error
import urllib.request

from herramientas.inicializar_docker import ADMIN_LOCAL_CORREO, RUTA_CREDENCIALES

BASE = os.environ.get("URL_COMPROBACION", "http://localhost:8000")
PATRON_CSRF = re.compile(r'<meta name="csrf-token" content="([^"]+)"')


class FalloComprobacion(Exception):
    pass


def _cliente():
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def _pedir(cliente, metodo, ruta, cuerpo=None, csrf=None):
    """Devuelve (código, texto). Los 4xx y 5xx también se devuelven, no se lanzan."""
    cabeceras = {"Accept": "application/json"}
    datos = None
    if cuerpo is not None:
        datos = json.dumps(cuerpo).encode("utf-8")
        cabeceras["Content-Type"] = "application/json"
    if csrf:
        cabeceras["X-CSRFToken"] = csrf
    peticion = urllib.request.Request(BASE + ruta, data=datos, headers=cabeceras, method=metodo)  # noqa: S310 - BASE es una URL http fija a 127.0.0.1
    try:
        with cliente.open(peticion, timeout=30) as respuesta:
            return respuesta.status, respuesta.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode("utf-8")


def _esperar(condicion, mensaje):
    if not condicion:
        raise FalloComprobacion(mensaje)


def _csrf(cliente):
    codigo, html = _pedir(cliente, "GET", "/iniciar-sesion")
    _esperar(codigo == 200, f"/iniciar-sesion respondió {codigo}")
    encontrado = PATRON_CSRF.search(html)
    _esperar(encontrado, "No se encontró el token CSRF en /iniciar-sesion")
    return encontrado.group(1)


def comprobar_salud():
    codigo, texto = _pedir(_cliente(), "GET", "/salud")
    _esperar(codigo == 200 and json.loads(texto).get("estado") == "ok", f"/salud respondió {codigo}: {texto}")


def comprobar_panel(cliente, quien):
    codigo, _ = _pedir(cliente, "GET", "/api/panel")
    _esperar(codigo == 200, f"/api/panel como {quien} respondió {codigo}")


def comprobar_administrador(contrasena):
    cliente = _cliente()
    csrf = _csrf(cliente)
    codigo, texto = _pedir(
        cliente, "POST", "/api/sesion/iniciar", {"correo": ADMIN_LOCAL_CORREO, "contrasena": contrasena}, csrf
    )
    _esperar(codigo == 200, f"El inicio de sesión del administrador respondió {codigo}: {texto}")
    comprobar_panel(cliente, "administrador")


def comprobar_demo():
    cliente = _cliente()
    csrf = _csrf(cliente)
    codigo, texto = _pedir(cliente, "POST", "/demo/entrar/productor", csrf=csrf)
    _esperar(codigo == 200, f"La entrada demo como productor respondió {codigo}: {texto}")
    comprobar_panel(cliente, "productor demo")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        credenciales = json.loads(RUTA_CREDENCIALES.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        print("No hay credenciales locales: ¿terminó el servicio `inicializacion`?")
        return 1
    pasos = (
        ("Salud", comprobar_salud),
        ("Administrador", lambda: comprobar_administrador(credenciales["contrasena_admin"])),
        ("Demo productor", comprobar_demo),
    )
    for nombre, paso in pasos:
        try:
            paso()
        except (FalloComprobacion, OSError, ValueError) as error:
            print(f"FALLO  {nombre}: {error}")
            return 1
        print(f"OK     {nombre}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
