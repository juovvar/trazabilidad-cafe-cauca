"""Catálogos fijos del sistema.

Es la única fuente de estas listas: los validadores $jsonSchema de
`aplicacion/esquemas/` y el backend las importan desde aquí. Los valores
son los que se guardan en la base; las etiquetas para mostrar (con tildes
y mayúsculas) las pone el frontend.
"""

from datetime import timedelta

# Los 42 municipios del Cauca, con el nombre tal como se muestra (en NFC).
MUNICIPIOS_CAUCA = (
    "Almaguer",
    "Argelia",
    "Balboa",
    "Bolívar",
    "Buenos Aires",
    "Cajibío",
    "Caldono",
    "Caloto",
    "Corinto",
    "El Tambo",
    "Florencia",
    "Guachené",
    "Guapí",
    "Inzá",
    "Jambaló",
    "La Sierra",
    "La Vega",
    "López de Micay",
    "Mercaderes",
    "Miranda",
    "Morales",
    "Padilla",
    "Páez",
    "Patía",
    "Piamonte",
    "Piendamó",
    "Popayán",
    "Puerto Tejada",
    "Puracé",
    "Rosas",
    "San Sebastián",
    "Santa Rosa",
    "Santander de Quilichao",
    "Silvia",
    "Sotará",
    "Suárez",
    "Sucre",
    "Timbío",
    "Timbiquí",
    "Toribío",
    "Totoró",
    "Villa Rica",
)

VARIEDADES = ("castillo", "colombia", "caturra", "tabi", "cenicafe_1")

PROCESO_LAVADO = "lavado"
PROCESO_HONEY = "honey"
PROCESO_NATURAL = "natural"
PROCESOS = (PROCESO_LAVADO, PROCESO_HONEY, PROCESO_NATURAL)

NOTAS_SABOR = ("panela", "citrico", "caramelo", "chocolate", "frutos_rojos", "floral")

ROL_ADMINISTRADOR = "administrador"
ROL_PRODUCTOR = "productor"
ROL_CATADOR = "catador"
ROLES = (ROL_ADMINISTRADOR, ROL_PRODUCTOR, ROL_CATADOR)

# Datos de demostración (base_de_datos/semillas/generar_datos.py). `bitacora.example`
# es un dominio reservado (RFC 2606). Las dos cuentas públicas son una productora
# con lotes en los cinco estados y una catadora; no hay administrador de demostración.
DOMINIO_DEMO = "bitacora.example"
CORREO_DEMO_PRODUCTOR = f"rosa.chicangana@{DOMINIO_DEMO}"
CORREO_DEMO_CATADOR = f"claudia.munoz@{DOMINIO_DEMO}"
# Cuenta pública de cada rol para la entrada con un botón (POST /demo/entrar/<rol>).
CORREOS_DEMO_POR_ROL = {ROL_PRODUCTOR: CORREO_DEMO_PRODUCTOR, ROL_CATADOR: CORREO_DEMO_CATADOR}


def es_correo_demo(correo):
    """El correo es del dominio de la demostración, sin distinguir mayúsculas.

    `cargar_demostracion --reiniciar` borra los usuarios de ese dominio: la API y
    `crear_administrador` no lo aceptan (servicios/usuarios.py; flujos.md, 4.1 E11).
    """
    return correo.strip().lower().endswith(f"@{DOMINIO_DEMO}")


# Topes por productor de demostración (flujos.md, sección 10). Rosa empieza con
# 7 lotes y 2 fincas. Las fincas no se borran, por eso su tope es más bajo.
MAXIMO_LOTES_DEMO = 15
MAXIMO_FINCAS_DEMO = 4
# Reinicio automático de los datos demo al entrar con un botón (flujos.md, 10.3).
# Se reinicia si pasó el intervalo, si no queda ningún lote demo esperando cata o
# si el contador del año supera el umbral (la demo lo deja en 31 o en 0; llegar a
# 500 exige un ciclo sostenido de registrar y eliminar). El candado vence solo,
# para que un fallo no lo deje tomado: un reinicio normal tarda pocos segundos.
INTERVALO_REINICIO_DEMO = timedelta(hours=1)
VENCIMIENTO_CANDADO_DEMO = timedelta(minutes=5)
UMBRAL_CONTADOR_DEMO = 500
# Observaciones de la cata: en la demo, más cortas (el validador usa el máximo general).
MAXIMO_OBSERVACIONES = 1000
MAXIMO_OBSERVACIONES_DEMO = 200

ESTADO_EN_PROCESO = "en_proceso"
ESTADO_LISTO_PARA_CATA = "listo_para_cata"
ESTADO_CATADO = "catado"
ESTADO_EN_VENTA = "en_venta"
ESTADO_VENDIDO = "vendido"
ESTADOS_LOTE = (ESTADO_EN_PROCESO, ESTADO_LISTO_PARA_CATA, ESTADO_CATADO, ESTADO_EN_VENTA, ESTADO_VENDIDO)
# Filtro de las listas de lotes: todos los que todavía no se vendieron.
FILTRO_ACTIVOS = "activos"

# Etapas del lote, en su orden fijo.
ETAPAS = ("cosecha", "beneficio", "secado", "venta")

ETAPA_EN_CURSO = "en_curso"
ETAPA_COMPLETADA = "completada"
ESTADOS_ETAPA = (ETAPA_EN_CURSO, ETAPA_COMPLETADA)

# Etapas que se registran con «Registrar etapa» (pasos 4d y 6). La cosecha nace
# con el lote; la venta se registra después de la cata.
ETAPAS_REGISTRABLES = ("beneficio", "secado", "venta")
# «Guardar en curso» (datos parciales) o «Completar etapa» (todos los datos).
ACCION_GUARDAR = "guardar"
ACCION_COMPLETAR = "completar"
ACCIONES_ETAPA = (ACCION_GUARDAR, ACCION_COMPLETAR)

METODOS_SECADO = ("marquesina", "patio", "secador_mecanico")
METODOS_SECADO_CEREZA = ("camas_africanas", "marquesina", "patio")
TIPOS_TANQUE = ("baldosa", "plastico", "acero_inoxidable")
TIPOS_HONEY = ("amarillo", "rojo", "negro")

CLASIFICACIONES_CATA = ("no_especial", "muy_bueno", "excelente", "excepcional")

# ---------- Límites de fechas del lote (flujos.md, 6.1, 7 y 9) ----------
# Se validan al registrar el lote y al guardar o completar una etapa; lo ya
# guardado no se revalida. Lo relativo a «hoy» no cabe en $jsonSchema
# (modelo_de_datos.md, sección 5, «Límites de fechas del lote»).
# La cosecha se registra dentro de un ciclo (dos cosechas al año, unos seis meses).
ANTIGUEDAD_MAXIMA_COSECHA_DIAS = 180
# Un lote es un pase de recolección: mezclar cereza de muchos días la fermenta.
DURACION_MAXIMA_COSECHA_DIAS = 7
# Días máximos entre el fin de la etapa anterior y el inicio de esta: la cereza
# se despulpa enseguida y el pergamino húmedo se pone a secar el mismo día.
ESPERA_MAXIMA_DIAS = {"beneficio": 1, "secado": 2}
# Duración (mínima, máxima) en días entre fecha_inicio y fecha_fin.
DURACION_BENEFICIO_DIAS = {
    PROCESO_LAVADO: (0, 5),  # despulpado, fermentación (hasta 120 h) y lavado
    PROCESO_HONEY: (0, 2),  # despulpado y al secado con el mucílago
    PROCESO_NATURAL: (7, 60),  # secado en cereza
}
DURACION_SECADO_DIAS = (1, 60)
DURACION_VENTA_DIAS = (0, 90)
# Diferencia máxima entre los días escritos a mano (dias, dias_secado_cereza)
# y los días entre las fechas de la etapa completada.
TOLERANCIA_DIAS_ETAPA = 1


def duracion_dias(etapa, proceso):
    """(mínima, máxima) de días entre el inicio y el fin de una etapa registrable."""
    if etapa == "beneficio":
        return DURACION_BENEFICIO_DIAS[proceso]
    return DURACION_SECADO_DIAS if etapa == "secado" else DURACION_VENTA_DIAS


def limites_fechas():
    """Los límites en un dict serializable, para el `data-limites` de los formularios."""
    return {
        "antiguedad_cosecha": ANTIGUEDAD_MAXIMA_COSECHA_DIAS,
        "duracion_cosecha": DURACION_MAXIMA_COSECHA_DIAS,
        "espera": dict(ESPERA_MAXIMA_DIAS),
        "duracion": {
            "beneficio": {proceso: list(rango) for proceso, rango in DURACION_BENEFICIO_DIAS.items()},
            "secado": list(DURACION_SECADO_DIAS),
            "venta": list(DURACION_VENTA_DIAS),
        },
        "tolerancia_dias": TOLERANCIA_DIAS_ETAPA,
    }
