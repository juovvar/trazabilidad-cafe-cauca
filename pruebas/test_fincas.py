"""API y pantallas de fincas.

Productor: solo sus fincas (ver, registrar y editar). Administrador: todas,
solo en lectura, con filtro por productor. Catador: sin acceso.
"""

import re
from pathlib import Path

import pytest
from bson import ObjectId

from aplicacion.catalogos import VARIEDADES
from pruebas import datos_ejemplo
from pruebas.conftest import (
    crear_cuenta_de_productor,
    crear_productor_prueba,
    crear_usuario_prueba,
    enviar,
    iniciar,
    nuevo_cliente,
)

NUEVA = {
    "nombre": "El Mirador",
    "vereda": "La Venta",
    "municipio": "Cajibío",
    "altura_msnm": 1920,
    "hectareas_cafe": 2.0,
    "variedades": ["tabi", "cenicafe_1"],
}
ID_FALSO = str(ObjectId())
FORMATO_JS = Path(__file__).resolve().parent.parent / "aplicacion" / "estaticos" / "js" / "formato.js"

RUTAS_API = [
    ("GET", "/api/fincas"),
    ("GET", f"/api/fincas/{ID_FALSO}"),
    ("POST", "/api/fincas"),
    ("PUT", f"/api/fincas/{ID_FALSO}"),
]
ESCRITURAS = [("POST", "/api/fincas"), ("PUT", f"/api/fincas/{ID_FALSO}")]


def _pedir(cliente, metodo, ruta, datos=None):
    if metodo == "GET":
        return cliente.get(ruta)
    return enviar(cliente, ruta, datos, metodo=metodo)


def _entrar(cliente, bd, rol):
    usuario_id = crear_usuario_prueba(bd, rol)
    assert iniciar(cliente, f"{rol}@ejemplo.co").status_code == 200
    return usuario_id


@pytest.fixture
def productor(cliente, bd_limpia):
    """El productor Aurelio con la sesión iniciada en `cliente`."""
    return _entrar(cliente, bd_limpia, "productor")


@pytest.fixture
def otro(app, bd_limpia):
    """Un segundo productor (Rosa), con su propio cliente y sesión."""
    productor_id = crear_productor_prueba(bd_limpia)
    crear_cuenta_de_productor(bd_limpia, productor_id, "rosa@ejemplo.co")
    cliente_b = nuevo_cliente(app, ip="10.90.0.2")
    assert iniciar(cliente_b, "rosa@ejemplo.co").status_code == 200
    return cliente_b, productor_id


def _finca_de(bd, productor_id, **cambios):
    documento = {**datos_ejemplo.finca_la_esperanza(), "_id": ObjectId(), "productor_id": productor_id, **cambios}
    return bd.fincas.insert_one(documento).inserted_id


def _crear(cliente, **cambios):
    return enviar(cliente, "/api/fincas", {**NUEVA, **cambios})


# ---------- Permisos ----------


@pytest.mark.parametrize("metodo,ruta", RUTAS_API)
def test_sin_sesion_responde_401(cliente, bd_limpia, metodo, ruta):
    assert _pedir(cliente, metodo, ruta, NUEVA).status_code == 401


@pytest.mark.parametrize("metodo,ruta", RUTAS_API)
def test_el_catador_recibe_403(cliente, bd_limpia, metodo, ruta):
    _entrar(cliente, bd_limpia, "catador")
    assert _pedir(cliente, metodo, ruta, NUEVA).status_code == 403


@pytest.mark.parametrize("metodo,ruta", ESCRITURAS)
def test_el_administrador_no_escribe(cliente, admin, bd_limpia, metodo, ruta):
    assert _pedir(cliente, metodo, ruta, NUEVA).status_code == 403
    assert bd_limpia.fincas.count_documents({}) == 0


@pytest.mark.parametrize("ruta", ["/fincas", "/fincas/registrar", f"/fincas/{ID_FALSO}/editar"])
def test_el_catador_no_ve_las_paginas(cliente, bd_limpia, ruta):
    _entrar(cliente, bd_limpia, "catador")
    assert cliente.get(ruta).status_code == 403


def test_el_administrador_no_ve_los_formularios(cliente, admin, bd_limpia):
    finca_id = _finca_de(bd_limpia, crear_productor_prueba(bd_limpia))
    assert cliente.get("/fincas/registrar").status_code == 403
    assert cliente.get(f"/fincas/{finca_id}/editar").status_code == 403


def test_pagina_del_productor(cliente, productor):
    texto = cliente.get("/fincas").get_data(as_text=True)
    assert "Mis fincas" in texto
    assert "Próximamente" not in texto
    assert 'href="/fincas/registrar"' in texto
    assert 'id="filtro-productor"' not in texto


def test_pagina_del_administrador(cliente, admin):
    respuesta = cliente.get("/fincas")
    assert respuesta.status_code == 200
    texto = respuesta.get_data(as_text=True)
    assert "Próximamente" not in texto
    assert 'id="filtro-productor"' in texto
    assert 'href="/fincas/registrar"' not in texto


def test_formulario_de_registro(cliente, productor):
    texto = cliente.get("/fincas/registrar").get_data(as_text=True)
    assert "Registrar finca" in texto
    assert '<option value="Cajibío">' in texto
    assert "data-finca-id" not in texto


@pytest.mark.parametrize("ruta", ["/fincas/registrar", f"/fincas/{datos_ejemplo.ID_FINCA_LA_ESPERANZA}/editar"])
def test_el_menu_marca_mis_fincas_en_los_formularios(cliente, productor, bd_limpia, ruta):
    bd_limpia.fincas.insert_one(datos_ejemplo.finca_la_esperanza())
    texto = cliente.get(ruta).get_data(as_text=True)
    assert re.search(r'href="/fincas"[^>]*aria-current="page"', texto)


def test_sesion_invalidada_responde_401(cliente, productor, bd_limpia):
    bd_limpia.usuarios.update_one({"_id": productor}, {"$inc": {"version_sesion": 1}})
    respuesta = cliente.get("/api/fincas")
    assert respuesta.status_code == 401
    assert respuesta.get_json()["codigo"] == "sesion_expirada"


@pytest.mark.parametrize("metodo,ruta", ESCRITURAS)
@pytest.mark.parametrize("token", [None, "token-inventado"], ids=["sin token", "token falso"])
def test_escrituras_exigen_csrf(cliente, productor, bd_limpia, metodo, ruta, token):
    cabeceras = {"X-CSRFToken": token} if token else {}
    respuesta = cliente.open(ruta, method=metodo, json=NUEVA, headers=cabeceras)
    assert respuesta.status_code == 400
    assert respuesta.get_json()["codigo"] == "csrf"
    assert bd_limpia.fincas.count_documents({}) == 0


# ---------- Registrar y editar (productor) ----------


def test_registrar_finca(cliente, productor, bd_limpia):
    respuesta = _crear(cliente)
    assert respuesta.status_code == 201
    finca = respuesta.get_json()["finca"]
    assert set(finca) == {"_id", "productor_id", "nombre", "vereda", "municipio", "altura_msnm", "hectareas_cafe", "variedades"}
    guardada = bd_limpia.fincas.find_one({"_id": ObjectId(finca["_id"])})
    assert guardada["productor_id"] == datos_ejemplo.ID_PRODUCTOR_AURELIO
    assert guardada["creado_en"] is not None
    assert guardada["variedades"] == ["tabi", "cenicafe_1"]


def test_listar_mis_fincas(cliente, productor, bd_limpia):
    bd_limpia.fincas.insert_one(datos_ejemplo.finca_la_esperanza())
    _crear(cliente)
    datos = cliente.get("/api/fincas").get_json()
    assert [f["nombre"] for f in datos["fincas"]] == ["El Mirador", "La Esperanza"]
    assert (datos["total"], datos["hectareas"]) == (2, 5.5)
    assert "productor" not in datos["fincas"][0]


def test_productor_sin_fincas(cliente, productor):
    assert cliente.get("/api/fincas").get_json() == {"fincas": [], "total": 0, "hectareas": 0}


def test_editar_finca(cliente, productor, bd_limpia):
    bd_limpia.fincas.insert_one(datos_ejemplo.finca_la_esperanza())
    finca_id = datos_ejemplo.ID_FINCA_LA_ESPERANZA
    antes = bd_limpia.fincas.find_one({"_id": finca_id})
    cambios = {**NUEVA, "nombre": "La Esperanza", "altura_msnm": 1790}

    respuesta = enviar(cliente, f"/api/fincas/{finca_id}", cambios, metodo="PUT")
    assert respuesta.status_code == 200
    assert respuesta.get_json()["finca"]["altura_msnm"] == 1790

    despues = bd_limpia.fincas.find_one({"_id": finca_id})
    assert despues["productor_id"] == antes["productor_id"]
    assert despues["creado_en"] == antes["creado_en"]
    assert set(despues) == set(antes)
    assert despues["vereda"] == "La Venta"


def test_pagina_de_edicion_de_mi_finca(cliente, productor, bd_limpia):
    bd_limpia.fincas.insert_one(datos_ejemplo.finca_la_esperanza())
    texto = cliente.get(f"/fincas/{datos_ejemplo.ID_FINCA_LA_ESPERANZA}/editar").get_data(as_text=True)
    assert f'data-finca-id="{datos_ejemplo.ID_FINCA_LA_ESPERANZA}"' in texto
    assert "Editar finca" in texto


def test_editar_la_finca_no_cambia_los_lotes(cliente, productor, bd_limpia):
    bd_limpia.fincas.insert_one(datos_ejemplo.finca_la_esperanza())
    bd_limpia.lotes.insert_one(datos_ejemplo.lote_0147_en_venta())
    cambios = {**NUEVA, "nombre": "La Esperanza Alta", "altura_msnm": 1850, "municipio": "Timbío"}
    assert enviar(cliente, f"/api/fincas/{datos_ejemplo.ID_FINCA_LA_ESPERANZA}", cambios, metodo="PUT").status_code == 200
    origen = bd_limpia.lotes.find_one({"codigo": "CAU-2026-0147"})["origen"]
    assert (origen["finca"], origen["altura_msnm"], origen["municipio"]) == ("La Esperanza", 1780, "Cajibío")


def test_se_normalizan_los_espacios(cliente, productor, bd_limpia):
    respuesta = _crear(cliente, nombre="  La   Esperanza  ", vereda=" Alto   de  la Cruz ")
    assert respuesta.status_code == 201
    guardada = bd_limpia.fincas.find_one({"_id": ObjectId(respuesta.get_json()["finca"]["_id"])})
    assert (guardada["nombre"], guardada["vereda"]) == ("La Esperanza", "Alto de la Cruz")


def test_hectareas_enteras_se_guardan_como_double(cliente, productor, bd_limpia):
    respuesta = _crear(cliente, hectareas_cafe=3)
    assert respuesta.status_code == 201
    finca_id = ObjectId(respuesta.get_json()["finca"]["_id"])
    assert bd_limpia.fincas.count_documents({"_id": finca_id, "hectareas_cafe": {"$type": "double"}}) == 1

    assert enviar(cliente, f"/api/fincas/{finca_id}", {**NUEVA, "hectareas_cafe": 4}, metodo="PUT").status_code == 200
    assert bd_limpia.fincas.count_documents({"_id": finca_id, "hectareas_cafe": {"$type": "double"}}) == 1


@pytest.mark.parametrize("valor", [1.15, 2.35, 50, 0.1])
def test_hectareas_con_hasta_dos_decimales(cliente, productor, bd_limpia, valor):
    respuesta = _crear(cliente, hectareas_cafe=valor)
    assert respuesta.status_code == 201
    assert bd_limpia.fincas.find_one({})["hectareas_cafe"] == float(valor)


def test_hectareas_con_tres_decimales_se_rechazan(cliente, productor, bd_limpia):
    respuesta = _crear(cliente, hectareas_cafe=1.234)
    assert respuesta.status_code == 400
    assert respuesta.get_json()["campos"] == {"hectareas_cafe": "Puede tener como máximo 2 decimales."}


# ---------- Duplicados ----------


@pytest.mark.parametrize("nombre", ["El Mirador", "el mirador", "EL MIRADÓR", " El  Mirador "])
def test_nombre_repetido_responde_409(cliente, productor, bd_limpia, nombre):
    assert _crear(cliente).status_code == 201
    respuesta = _crear(cliente, nombre=nombre)
    assert respuesta.status_code == 409
    cuerpo = respuesta.get_json()
    assert cuerpo["codigo"] == "duplicado"
    assert cuerpo["campos"] == {"nombre": "Ya tienes una finca con ese nombre."}
    assert bd_limpia.fincas.count_documents({}) == 1


def test_pena_y_pena_con_enie_no_chocan(cliente, productor, bd_limpia):
    assert _crear(cliente, nombre="Peña").status_code == 201
    assert _crear(cliente, nombre="Pena").status_code == 201


def test_los_espacios_internos_si_cuentan(cliente, productor, bd_limpia):
    assert _crear(cliente, nombre="Finca 1").status_code == 201
    assert _crear(cliente, nombre="Finca1").status_code == 201
    assert bd_limpia.fincas.count_documents({}) == 2


def test_editar_hacia_un_nombre_repetido_responde_409(cliente, productor, bd_limpia):
    bd_limpia.fincas.insert_one(datos_ejemplo.finca_la_esperanza())
    _crear(cliente)
    respuesta = enviar(
        cliente, f"/api/fincas/{datos_ejemplo.ID_FINCA_LA_ESPERANZA}", {**NUEVA, "nombre": "el mirador"}, metodo="PUT"
    )
    assert respuesta.status_code == 409
    assert bd_limpia.fincas.find_one({"_id": datos_ejemplo.ID_FINCA_LA_ESPERANZA})["nombre"] == "La Esperanza"


def test_dos_productores_pueden_usar_el_mismo_nombre(cliente, productor, otro):
    cliente_b, _ = otro
    assert _crear(cliente).status_code == 201
    assert _crear(cliente_b).status_code == 201


# ---------- Validación ----------


@pytest.mark.parametrize("campo", list(NUEVA))
def test_cada_campo_es_obligatorio(cliente, productor, bd_limpia, campo):
    datos = {clave: valor for clave, valor in NUEVA.items() if clave != campo}
    respuesta = enviar(cliente, "/api/fincas", datos)
    assert respuesta.status_code == 400
    assert campo in respuesta.get_json()["campos"]


@pytest.mark.parametrize(
    "cambio",
    [
        {"nombre": ""},
        {"nombre": "   "},
        {"nombre": "A"},
        {"nombre": "x" * 81},
        {"nombre": 123},
        {"vereda": "B"},
        {"vereda": "x" * 81},
        {"vereda": ["Siberia"]},
        {"municipio": "Cali"},
        {"municipio": 7},
        {"altura_msnm": 1199},
        {"altura_msnm": 2301},
        {"altura_msnm": 1780.0},
        {"altura_msnm": "1780"},
        {"altura_msnm": True},
        {"hectareas_cafe": 0.09},
        {"hectareas_cafe": 50.01},
        {"hectareas_cafe": "2,0"},
        {"hectareas_cafe": None},
        {"variedades": []},
        {"variedades": "castillo"},
        {"variedades": ["castillo", "castillo"]},
        {"variedades": ["castillo", "colombia", "caturra", "tabi", "cenicafe_1", "geisha"]},
        {"variedades": ["geisha"]},
        {"variedades": [1]},
    ],
)
def test_tipos_y_rangos(cliente, productor, bd_limpia, cambio):
    respuesta = _crear(cliente, **cambio)
    assert respuesta.status_code == 400
    assert next(iter(cambio)) in respuesta.get_json()["campos"]
    assert bd_limpia.fincas.count_documents({}) == 0


@pytest.mark.parametrize(
    "extra",
    [
        {"productor_id": str(ObjectId())},
        {"creado_en": "2026-01-01"},
        {"_id": str(ObjectId())},
        {"es_admin": True},
    ],
)
def test_campos_extra_se_rechazan(cliente, productor, bd_limpia, extra):
    respuesta = _crear(cliente, **extra)
    assert respuesta.status_code == 400
    assert respuesta.get_json()["campos"] == {next(iter(extra)): "Campo no permitido."}
    assert bd_limpia.fincas.count_documents({}) == 0


@pytest.mark.parametrize("datos", [{"nombre": {"$ne": None}}, {"$set": {"productor_id": "x"}}])
def test_claves_peligrosas_se_rechazan(cliente, productor, bd_limpia, datos):
    assert _crear(cliente, **datos).status_code == 400
    assert bd_limpia.fincas.count_documents({}) == 0


def test_productor_id_en_el_cuerpo_al_editar_no_cambia_el_duenio(cliente, productor, otro, bd_limpia):
    _, id_rosa = otro
    bd_limpia.fincas.insert_one(datos_ejemplo.finca_la_esperanza())
    respuesta = enviar(
        cliente,
        f"/api/fincas/{datos_ejemplo.ID_FINCA_LA_ESPERANZA}",
        {**NUEVA, "productor_id": str(id_rosa)},
        metodo="PUT",
    )
    assert respuesta.status_code == 400
    finca = bd_limpia.fincas.find_one({"_id": datos_ejemplo.ID_FINCA_LA_ESPERANZA})
    assert finca == datos_ejemplo.finca_la_esperanza() | {"creado_en": finca["creado_en"]}
    assert finca["productor_id"] == datos_ejemplo.ID_PRODUCTOR_AURELIO


def test_el_productor_no_filtra_por_productor(cliente, productor, otro, bd_limpia):
    _, id_rosa = otro
    _finca_de(bd_limpia, id_rosa)
    respuesta = cliente.get(f"/api/fincas?productor_id={id_rosa}")
    assert respuesta.status_code == 400
    assert "La Esperanza" not in respuesta.get_data(as_text=True)


def test_id_invalido_responde_400(cliente, productor):
    assert cliente.get("/api/fincas/no-es-un-id").status_code == 400
    assert enviar(cliente, "/api/fincas/no-es-un-id", NUEVA, metodo="PUT").status_code == 400


# ---------- Aislamiento entre productores ----------


def test_un_productor_no_ve_las_fincas_de_otro(cliente, productor, otro, bd_limpia):
    _, id_rosa = otro
    _finca_de(bd_limpia, id_rosa, nombre="Finca de Rosa")
    _crear(cliente)
    nombres = [f["nombre"] for f in cliente.get("/api/fincas").get_json()["fincas"]]
    assert nombres == ["El Mirador"]


def test_finca_ajena_responde_igual_que_una_inexistente(cliente, productor, otro, bd_limpia):
    _, id_rosa = otro
    ajena = _finca_de(bd_limpia, id_rosa, nombre="Finca de Rosa")
    antes = bd_limpia.fincas.find_one({"_id": ajena})

    for ruta in (f"/api/fincas/{ajena}", f"/api/fincas/{ID_FALSO}"):
        consulta = cliente.get(ruta)
        edicion = enviar(cliente, ruta, NUEVA, metodo="PUT")
        assert (consulta.status_code, edicion.status_code) == (404, 404)
        assert consulta.get_json() == edicion.get_json() == {"error": "No se encontró la finca."}

    assert bd_limpia.fincas.find_one({"_id": ajena}) == antes


@pytest.mark.parametrize("ruta", ["ajena", "inexistente", "mal-formada"])
def test_pagina_de_edicion_ajena_da_404(cliente, productor, otro, bd_limpia, ruta):
    _, id_rosa = otro
    ids = {"ajena": _finca_de(bd_limpia, id_rosa), "inexistente": ID_FALSO, "mal-formada": "no-es-un-id"}
    respuesta = cliente.get(f"/fincas/{ids[ruta]}/editar")
    assert respuesta.status_code == 404
    texto = respuesta.get_data(as_text=True)
    assert "Puede que el enlace esté mal escrito." in texto
    assert "que el lote ya no esté registrado" not in texto
    assert "La Esperanza" not in texto


# ---------- Administrador (solo lectura) ----------


def test_el_administrador_ve_todas_con_su_productor(cliente, admin, bd_limpia):
    bd_limpia.productores.insert_one(datos_ejemplo.productor_aurelio())
    bd_limpia.fincas.insert_one(datos_ejemplo.finca_la_esperanza())
    id_rosa = crear_productor_prueba(bd_limpia)
    _finca_de(bd_limpia, id_rosa, nombre="Altamira", hectareas_cafe=1.25)

    datos = cliente.get("/api/fincas").get_json()
    assert [(f["nombre"], f["productor"]) for f in datos["fincas"]] == [
        ("Altamira", "Rosa Elvira Chicangana"),
        ("La Esperanza", "Aurelio Muñoz Daza"),
    ]
    assert (datos["total"], datos["hectareas"]) == (2, 4.75)


def test_filtro_del_administrador_por_productor(cliente, admin, bd_limpia):
    bd_limpia.productores.insert_one(datos_ejemplo.productor_aurelio())
    bd_limpia.fincas.insert_one(datos_ejemplo.finca_la_esperanza())
    id_rosa = crear_productor_prueba(bd_limpia, activo=False)
    _finca_de(bd_limpia, id_rosa, nombre="Altamira")

    datos = cliente.get(f"/api/fincas?productor_id={id_rosa}").get_json()
    assert [f["nombre"] for f in datos["fincas"]] == ["Altamira"]

    # El select del filtro usa GET /api/productores, que no pagina e incluye a los inactivos.
    productores = cliente.get("/api/productores").get_json()["productores"]
    assert str(id_rosa) in {p["_id"] for p in productores}


def test_filtro_del_administrador_sin_resultados(cliente, admin, bd_limpia):
    bd_limpia.fincas.insert_one(datos_ejemplo.finca_la_esperanza())
    sin_fincas = crear_productor_prueba(bd_limpia)
    respuesta = cliente.get(f"/api/fincas?productor_id={sin_fincas}")
    assert respuesta.status_code == 200
    assert respuesta.get_json() == {"fincas": [], "total": 0, "hectareas": 0}


@pytest.mark.parametrize("consulta", ["productor_id=no-es-un-id", "productor_id[$ne]=x", "otro=1"])
def test_filtro_del_administrador_invalido(cliente, admin, consulta):
    assert cliente.get(f"/api/fincas?{consulta}").status_code == 400


def test_el_administrador_consulta_cualquier_finca(cliente, admin, bd_limpia):
    bd_limpia.fincas.insert_one(datos_ejemplo.finca_la_esperanza())
    respuesta = cliente.get(f"/api/fincas/{datos_ejemplo.ID_FINCA_LA_ESPERANZA}")
    assert respuesta.status_code == 200
    assert respuesta.get_json()["finca"]["nombre"] == "La Esperanza"


# ---------- Frontend ----------


def test_cada_variedad_tiene_etiqueta_en_el_frontend():
    texto = FORMATO_JS.read_text(encoding="utf-8")
    bloque = re.search(r"ETIQUETAS_VARIEDAD = \{(.*?)\};", texto, re.DOTALL).group(1)
    codigos = re.findall(r"^\s*(\w+):", bloque, re.MULTILINE)
    assert codigos == list(VARIEDADES)
