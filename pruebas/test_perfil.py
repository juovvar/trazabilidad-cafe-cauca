"""Perfil (flujos.md, caso 12): ver los datos propios y cambiar el nombre de la cuenta.

Los tres roles lo usan sobre su propia cuenta. El administrador principal
también corrige aquí su nombre. Las cuentas de demostración lo ven en solo
lectura y el POST les responde 403 `demo_no_permitido` (guardia de
requiere_sesion); el filtro del servicio las excluye otra vez (`cuenta_demo`).
Solo cambia `usuarios.nombre`: el registro de productores no se toca.
"""

import re

import pytest

from aplicacion.catalogos import ROL_CATADOR, ROL_PRODUCTOR
from aplicacion.servicios.usuarios import crear_usuario, editar_nombre_propio
from aplicacion.utilidades.errores import ErrorApi
from pruebas import datos_ejemplo
from pruebas.conftest import CONTRASENA_PRUEBA, crear_usuario_prueba, enviar, iniciar, nuevo_cliente

ROLES = ("administrador", "productor", "catador")
RUTA = "/api/perfil/nombre"
NOTA_REGISTRO = "El nombre en el registro de productores lo actualiza el administrador."
CORREO_PRODUCTOR_DEMO = "productor.demo@bitacora.example"
CORREO_CATADOR_DEMO = "catador.demo@bitacora.example"


def _entrar(app, bd, rol, ip="10.90.0.1"):
    """(cliente con sesión, _id del usuario) de una cuenta normal del rol."""
    usuario_id = crear_usuario_prueba(bd, rol)
    cliente = nuevo_cliente(app, ip)
    assert iniciar(cliente, f"{rol}@ejemplo.co").status_code == 200
    return cliente, usuario_id


def _crear_demo(bd, rol):
    if rol == ROL_PRODUCTOR:
        bd.productores.insert_one(datos_ejemplo.productor_aurelio())
        return crear_usuario(
            bd, nombre="Productora demo", correo=CORREO_PRODUCTOR_DEMO, contrasena=CONTRASENA_PRUEBA,
            rol=ROL_PRODUCTOR, productor_id=datos_ejemplo.ID_PRODUCTOR_AURELIO, debe_cambiar=False, es_demo=True,
        )
    return crear_usuario(
        bd, nombre="Catadora demo", correo=CORREO_CATADOR_DEMO, contrasena=CONTRASENA_PRUEBA,
        rol=ROL_CATADOR, debe_cambiar=False, es_demo=True,
    )


def _entrar_demo(app, bd, rol):
    usuario_id = _crear_demo(bd, rol)
    cliente = nuevo_cliente(app, "10.90.1.1")
    correo = CORREO_PRODUCTOR_DEMO if rol == ROL_PRODUCTOR else CORREO_CATADOR_DEMO
    assert iniciar(cliente, correo).status_code == 200
    return cliente, usuario_id


def _etiqueta(html, id_):
    coincidencia = re.search(rf'<[a-z]+\b[^>]*\bid="{id_}"[^>]*>', html)
    assert coincidencia, f"No está #{id_}"
    return coincidencia.group(0)


# ---------- Ver el perfil ----------


@pytest.mark.parametrize("rol", ROLES)
def test_cada_rol_ve_su_perfil(app, bd_limpia, rol):
    cliente, _ = _entrar(app, bd_limpia, rol)
    respuesta = cliente.get("/perfil")
    assert respuesta.status_code == 200
    html = respuesta.get_data(as_text=True)

    assert "Próximamente" not in html
    assert f"Persona {rol}" in html
    assert f"{rol}@ejemplo.co" in html
    assert rol.capitalize() in html
    assert "Ver guía" in html
    assert 'id="form-nombre"' in html
    assert 'href="/cambiar-contrasena"' in html
    assert "js/paginas/perfil.js" in html
    assert 'data-pantalla="paginas.perfil"' in html
    # La nota del registro de productores solo la ve el productor.
    assert (NOTA_REGISTRO in html) == (rol == ROL_PRODUCTOR)


def test_el_aviso_de_exito_es_de_estado_y_se_cierra_solo(app, bd_limpia):
    cliente, _ = _entrar(app, bd_limpia, "catador")
    etiqueta = _etiqueta(cliente.get("/perfil").get_data(as_text=True), "alerta-ok")
    assert 'role="status"' in etiqueta
    assert "data-autocierre" in etiqueta
    assert "alerta--ok" in etiqueta


def test_sin_sesion_lleva_al_inicio_de_sesion(cliente, bd_limpia):
    respuesta = cliente.get("/perfil")
    assert respuesta.status_code == 302
    assert respuesta.headers["Location"].endswith("/iniciar-sesion")


# ---------- Editar el nombre ----------


@pytest.mark.parametrize("rol", ROLES)
def test_cambia_el_nombre_sin_cerrar_la_sesion(app, bd_limpia, rol):
    cliente, usuario_id = _entrar(app, bd_limpia, rol)
    antes = bd_limpia.usuarios.find_one({"_id": usuario_id})

    respuesta = enviar(cliente, RUTA, {"nombre": "  Ana Lucía Muñoz  "})

    assert respuesta.status_code == 200
    assert respuesta.get_json() == {"nombre": "Ana Lucía Muñoz", "iniciales": "AM"}
    despues = bd_limpia.usuarios.find_one({"_id": usuario_id})
    assert despues["nombre"] == "Ana Lucía Muñoz"
    # Solo el nombre: ni el correo, ni el rol, ni la versión de la sesión.
    assert {k: v for k, v in despues.items() if k != "nombre"} == {k: v for k, v in antes.items() if k != "nombre"}
    pagina = cliente.get("/panel")
    assert pagina.status_code == 200
    assert "Ana Lucía Muñoz" in pagina.get_data(as_text=True)


def test_guardar_el_mismo_nombre_responde_200(app, bd_limpia):
    cliente, usuario_id = _entrar(app, bd_limpia, "catador")
    respuesta = enviar(cliente, RUTA, {"nombre": "Persona catador"})
    assert respuesta.status_code == 200
    assert respuesta.get_json()["nombre"] == "Persona catador"
    assert bd_limpia.usuarios.find_one({"_id": usuario_id})["nombre"] == "Persona catador"


@pytest.mark.parametrize(
    ("datos", "campo"),
    [
        ({"nombre": "Al"}, "nombre"),
        ({"nombre": "   "}, "nombre"),
        ({"nombre": "x" * 81}, "nombre"),
        ({"nombre": 12345}, "nombre"),
        ({}, "nombre"),
        ({"nombre": "Ana Lucía", "correo": "otro@ejemplo.co"}, "correo"),
        ({"nombre": "Ana Lucía", "rol": "administrador"}, "rol"),
        ({"nombre": "Ana Lucía", "_id": "x"}, "_id"),
    ],
)
def test_nombre_invalido_responde_400_por_campo(app, bd_limpia, datos, campo):
    cliente, usuario_id = _entrar(app, bd_limpia, "productor")
    respuesta = enviar(cliente, RUTA, datos)
    assert respuesta.status_code == 400
    assert campo in respuesta.get_json()["campos"]
    assert bd_limpia.usuarios.find_one({"_id": usuario_id})["nombre"] == "Persona productor"


@pytest.mark.parametrize("datos", [{"$set": {"rol": "administrador"}}, {"nombre.x": "a"}, ["Ana Lucía"], "Ana"])
def test_claves_peligrosas_o_cuerpo_no_objeto_responden_400(app, bd_limpia, datos):
    cliente, usuario_id = _entrar(app, bd_limpia, "catador")
    respuesta = enviar(cliente, RUTA, datos)
    assert respuesta.status_code == 400
    assert bd_limpia.usuarios.find_one({"_id": usuario_id})["nombre"] == "Persona catador"


@pytest.mark.parametrize("token", [None, "token-falso"])
def test_sin_csrf_responde_400(app, bd_limpia, token):
    cliente, usuario_id = _entrar(app, bd_limpia, "administrador")
    cabeceras = {"X-CSRFToken": token} if token else {}
    respuesta = cliente.post(RUTA, json={"nombre": "Ana Lucía"}, headers=cabeceras)
    assert respuesta.status_code == 400
    assert respuesta.get_json()["codigo"] == "csrf"
    assert bd_limpia.usuarios.find_one({"_id": usuario_id})["nombre"] == "Persona administrador"


def test_sin_sesion_responde_401(cliente, bd_limpia):
    respuesta = enviar(cliente, RUTA, {"nombre": "Ana Lucía"})
    assert respuesta.status_code == 401


def test_el_administrador_principal_edita_su_propio_nombre(app, bd_limpia):
    # Desde «Usuarios» nadie lo modifica (403 cuenta_protegida); aquí sí cambia su nombre.
    app.config["ADMIN_PRINCIPAL_CORREO"] = "administrador@ejemplo.co"
    cliente, usuario_id = _entrar(app, bd_limpia, "administrador")

    protegida = enviar(cliente, f"/api/usuarios/{usuario_id}", {"nombre": "Ana Principal", "correo": "administrador@ejemplo.co"}, metodo="PUT")
    assert protegida.status_code == 403

    respuesta = enviar(cliente, RUTA, {"nombre": "Ana Principal"})
    assert respuesta.status_code == 200
    usuario = bd_limpia.usuarios.find_one({"_id": usuario_id})
    assert usuario["nombre"] == "Ana Principal"
    assert usuario["correo"] == "administrador@ejemplo.co"
    assert usuario["version_sesion"] == 0


def test_el_productor_no_cambia_el_nombre_del_registro(app, bd_limpia):
    cliente, usuario_id = _entrar(app, bd_limpia, "productor")
    productor_id = bd_limpia.usuarios.find_one({"_id": usuario_id})["productor_id"]
    registro = bd_limpia.productores.find_one({"_id": productor_id})

    assert enviar(cliente, RUTA, {"nombre": "Aurelio M."}).status_code == 200

    assert bd_limpia.usuarios.find_one({"_id": usuario_id})["nombre"] == "Aurelio M."
    assert bd_limpia.productores.find_one({"_id": productor_id}) == registro


# ---------- Cuentas de demostración ----------


@pytest.mark.parametrize("rol", [ROL_PRODUCTOR, ROL_CATADOR])
def test_la_demo_ve_el_perfil_en_solo_lectura(app, bd_limpia, rol):
    cliente, _ = _entrar_demo(app, bd_limpia, rol)
    html = cliente.get("/perfil").get_data(as_text=True)

    assert 'id="aviso-demo-perfil"' in html
    assert "En la cuenta de demostración el perfil no se edita." in html
    assert "Ver guía" in html
    assert "demo@bitacora.example" in html
    assert 'id="form-nombre"' not in html
    assert "/cambiar-contrasena" not in html
    assert "js/paginas/perfil.js" not in html
    assert NOTA_REGISTRO not in html
    # El aviso es fijo: no se cierra solo.
    assert "data-autocierre" not in _etiqueta(html, "aviso-demo-perfil")


@pytest.mark.parametrize("rol", [ROL_PRODUCTOR, ROL_CATADOR])
def test_la_demo_no_cambia_el_nombre(app, bd_limpia, rol):
    cliente, usuario_id = _entrar_demo(app, bd_limpia, rol)
    antes = bd_limpia.usuarios.find_one({"_id": usuario_id})

    respuesta = enviar(cliente, RUTA, {"nombre": "Otro nombre"})

    assert respuesta.status_code == 403
    assert respuesta.get_json()["codigo"] == "demo_no_permitido"
    assert bd_limpia.usuarios.find_one({"_id": usuario_id}) == antes


def test_el_filtro_del_servicio_excluye_a_la_demo(bd_limpia):
    # Segunda defensa: si la guardia de requiere_sesion faltara, el filtro no coincide.
    usuario_id = _crear_demo(bd_limpia, ROL_CATADOR)
    with pytest.raises(ErrorApi) as error:
        editar_nombre_propio(bd_limpia, usuario_id, {"nombre": "Otro nombre"})
    assert error.value.estado == 403
    assert error.value.codigo == "cuenta_demo"
    assert bd_limpia.usuarios.find_one({"_id": usuario_id})["nombre"] == "Catadora demo"


def test_el_servicio_responde_404_a_una_cuenta_inactiva(bd_limpia):
    usuario_id = crear_usuario_prueba(bd_limpia, "catador", activo=False)
    with pytest.raises(ErrorApi) as error:
        editar_nombre_propio(bd_limpia, usuario_id, {"nombre": "Otro nombre"})
    assert error.value.estado == 404
