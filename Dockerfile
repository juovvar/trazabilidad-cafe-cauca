# Imagen de la app para correrla en local con Docker Compose (paso 8).
# Render no la usa: despliega con su runtime nativo de Python
# (documentacion/despliegue.md, «Docker Compose (local)»).
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PORT=8000

WORKDIR /app

# Solo las dependencias de la app (sin requirements-dev.txt).
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Usuario sin privilegios. /credenciales es el punto de montaje del volumen con
# las credenciales locales: al crearlo aquí, el volumen hereda su dueño.
RUN useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin bitacora \
    && mkdir /credenciales \
    && chown bitacora:bitacora /credenciales \
    && chmod 700 /credenciales

COPY --chown=bitacora:bitacora . .

USER bitacora
EXPOSE 8000

# Gunicorn con la misma configuración que Render (1 proceso, 4 hilos).
CMD ["python", "-m", "herramientas.arrancar_docker"]
