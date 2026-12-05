"""Inicialización del entorno Docker Compose (paso 8): herramientas/inicializar_docker.py.

Se comprueba, sin Docker y contra la base de pruebas, que:
- la guardia solo deja correr el comando con la marca de Docker Compose,
  ENTORNO=desarrollo, una base *_dev y una URI mongodb:// (nunca Atlas);
- las credenciales locales se generan válidas, con permisos 600, y se
  reutilizan en el siguiente arranque;
- correr la inicialización dos veces no falla ni duplica nada.
"""

import json
import os
from datetime import date

import pytest

from aplicacion.catalogos import ROL_ADMINISTRADOR
from aplicacion.seguridad.contrasenas import error_contrasena_nueva, verificar
from aplicacion.utilidades import fechas
from herramientas import inicializar_docker as inicializador

REFERENCIA = date(2026, 11, 20)
ENTORNO_DOCKER = {
    "BITACORA_DOCKER": "1",
    "ENTORNO": "desarrollo",
    "NOMBRE_BD": "bitacora_cafetera_dev",
    "MONGODB_URI": "mongodb://mongo:27017/?replicaSet=rs0",
}


# ---------- Guardia ----------


def test_la_guardia_acepta_el_entorno_de_docker():
    assert inicializador.verificar_entorno(ENTORNO_DOCKER) is None


@pytest.mark.parametrize("cambio", [
    {"BITACORA_DOCKER": None},
    {"BITACORA_DOCKER": "0"},
    {"ENTORNO": "produccion"},
    {"NOMBRE_BD": "bitacora_cafetera"},
    {"NOMBRE_BD": None},
    {"MONGODB_URI": "mongodb+srv://cluster.ejemplo.net/"},
    {"MONGODB_URI": None},
])
def test_la_guardia_rechaza_otro_entorno(cambio):
    entorno = {**ENTORNO_DOCKER, **cambio}
    entorno = {clave: valor for clave, valor in entorno.items() if valor is not None}
    assert inicializador.verificar_entorno(entorno)


# ---------- Credenciales locales ----------


def test_genera_credenciales_validas_y_las_reutiliza(tmp_path):
    ruta = tmp_path / "locales.json"
    credenciales, generadas = inicializador.cargar_o_generar_credenciales(ruta)
    assert generadas
    assert set(credenciales) == set(inicializador.CLAVES_CREDENCIALES)
    assert error_contrasena_nueva(credenciales["contrasena_admin"]) is None
    assert error_contrasena_nueva(credenciales["contrasena_demo"]) is None
    assert credenciales["contrasena_admin"] != credenciales["contrasena_demo"]
    assert len(credenciales["secret_key"]) >= 32
    if os.name == "posix":
        assert ruta.stat().st_mode & 0o777 == 0o600

    otra_vez, generadas = inicializador.cargar_o_generar_credenciales(ruta)
    assert not generadas
    assert otra_vez == credenciales


def test_rechaza_un_archivo_de_credenciales_incompleto(tmp_path):
    ruta = tmp_path / "locales.json"
    ruta.write_text(json.dumps({"secret_key": "x"}), encoding="utf-8")
    with pytest.raises(ValueError):
        inicializador.cargar_o_generar_credenciales(ruta)


# ---------- Inicialización ----------


@pytest.fixture
def hoy_fijo(monkeypatch):
    monkeypatch.setattr(fechas, "hoy_colombia", lambda: REFERENCIA)


def _conteos(bd):
    return {nombre: bd[nombre].count_documents({}) for nombre in ("usuarios", "productores", "fincas", "lotes")}


def test_inicializar_dos_veces_no_duplica(bd_limpia, hoy_fijo, tmp_path):
    credenciales, _ = inicializador.cargar_o_generar_credenciales(tmp_path / "locales.json")

    primera = inicializador.inicializar(bd_limpia, credenciales, REFERENCIA)
    assert sum(primera["demo"].values()) == 30
    assert primera["admin_creado"]
    conteos = _conteos(bd_limpia)
    assert conteos == {"usuarios": 8, "productores": 5, "fincas": 7, "lotes": 30}

    segunda = inicializador.inicializar(bd_limpia, credenciales, REFERENCIA)
    assert segunda["demo"] is None
    assert not segunda["admin_creado"]
    assert _conteos(bd_limpia) == conteos

    admin = bd_limpia.usuarios.find_one({"correo": inicializador.ADMIN_LOCAL_CORREO})
    assert admin["rol"] == ROL_ADMINISTRADOR
    assert admin["debe_cambiar_contrasena"] is False
    assert "es_demo" not in admin
    assert verificar(admin["hash_contrasena"], credenciales["contrasena_admin"])
    demo = bd_limpia.usuarios.find_one({"es_demo": True})
    assert verificar(demo["hash_contrasena"], credenciales["contrasena_demo"])
