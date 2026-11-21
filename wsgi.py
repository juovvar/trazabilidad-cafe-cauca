"""Punto de entrada.

Producción (Render):  gunicorn wsgi:app --workers 1 --threads 4
Local:                flask --app wsgi run --debug
"""

from aplicacion import crear_app

app = crear_app()
