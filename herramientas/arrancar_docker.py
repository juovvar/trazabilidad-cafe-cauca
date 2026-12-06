"""Arranca la app en el contenedor de Docker Compose (paso 8). Solo para uso local.

Lee la SECRET_KEY de las credenciales locales (volumen `credenciales`, las
genera inicializar_docker) y reemplaza este proceso por Gunicorn con la misma
configuración que Render: un proceso (los contadores del rate limit viven en
su memoria) y 4 hilos. Gunicorn escucha en 0.0.0.0:$PORT (8000 en la imagen).
"""

import json
import os
import sys

from herramientas.inicializar_docker import RUTA_CREDENCIALES

COMANDO = ["gunicorn", "wsgi:app", "--workers", "1", "--threads", "4"]


def main():
    try:
        credenciales = json.loads(RUTA_CREDENCIALES.read_text(encoding="utf-8"))
        os.environ["SECRET_KEY"] = credenciales["secret_key"]
    except (OSError, ValueError, KeyError):
        print("No hay credenciales locales: el servicio `inicializacion` debe terminar antes.", file=sys.stderr)
        return 1
    os.execvp(COMANDO[0], COMANDO)  # noqa: S606 - comando fijo de esta herramienta, sin entrada externa


if __name__ == "__main__":
    sys.exit(main())
