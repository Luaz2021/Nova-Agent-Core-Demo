"""AUTORIZACION y reglas de enfrentamiento para pruebas de seguridad internas (15/12/2026, Claude, pedido por el usuario).

Documento de DATOS, sin IA: el texto es fijo (plantilla aprobada) y los datos salen del guion. Lo que falte sale como
[corchete a rellenar] y se apunta en la lista `faltan`; el codigo nunca inventa hechos.

- Los niveles (0-10) salen de la fuente unica `NIVELES` de nova_seguridad.py (campo `resumen`): no hay copia a mano.
- El equipo se nombra siempre como "el equipo de <proyecto>, formado por personal de <titular>": nunca nombres de personas.
- Lenguaje interno: quien prueba es personal de la empresa titular, nunca un proveedor externo ni un cliente.

Funciones: autorizacion_secciones(guion) -> (secciones, faltan) · autorizacion_md(guion) -> str ·
autorizacion_docx(guion, ruta) -> faltan (escribe tambien un borrador.md de solo lectura al lado).
"""

from __future__ import annotations

import re
import sys
from functools import lru_cache
from pathlib import Path

from . import base, borrador

RAIZ_GEMINI = Path(__file__).resolve().parents[2]
DIR_SEGURIDAD = RAIZ_GEMINI / "antigravity" / "herramientas" / "seguridad"
TITULO_DEFECTO = "Autorización y Reglas de Enfrentamiento para Pruebas de Seguridad"
DONDE_ENTORNO = {"equipo": "equipo", "local": "local", "staging": "copia de staging"}
CLAVES_EQUIPO_IGNORADAS = ("equipo", "miembros")


class NivelesNoDisponibles(RuntimeError):
    pass


@lru_cache(maxsize=1)
def _niveles():
    """Modulo nova_seguridad (NIVELES, NIVEL_MAX, NIVEL_STAGING_DESDE). Sin respaldo inventado: si no carga, error claro."""
    try:
        if str(DIR_SEGURIDAD) not in sys.path:
            sys.path.insert(0, str(DIR_SEGURIDAD))
        import nova_seguridad as ns
    except Exception as e:  # noqa: BLE001
        raise NivelesNoDisponibles(
            f"No se pueden cargar los niveles de seguridad desde {DIR_SEGURIDAD / 'nova_seguridad.py'} ({e}). "
            "El documento de autorizacion toma los niveles de NIVELES y no tiene copia propia."
        ) from e
    for n in range(ns.NIVEL_MAX + 1):
        if not getattr(ns.NIVELES.get(n), "resumen", ""):
            raise NivelesNoDisponibles(f"NIVELES[{n}] no tiene 'resumen' en {DIR_SEGURIDAD / 'nova_seguridad.py'}.")
    return ns


# ------------------------------------------------------------------ utilidades


def _lista_y(nums: list[int]) -> str:
    t = [str(n) for n in nums]
    return t[0] if len(t) == 1 else ", ".join(t[:-1]) + " y " + t[-1]


def _lista_o(nums: list[int]) -> str:
    t = [str(n) for n in nums]
    return t[0] if len(t) == 1 else ", ".join(t[:-1]) + " o " + t[-1]


def _cod(s: str) -> str:
    """Dominios, URL y rutas van en codigo (`...`); el resto, tal cual."""
    return f"`{s}`" if re.fullmatch(r"\S+", s) and re.search(r"[./:]", s) and not s.startswith("`") else s


def _frase(s: str) -> str:
    """Texto libre que va seguido de un punto: sin punto propio al final."""
    s = s.strip()
    return s if s.endswith("etc.") else s.rstrip(".").strip()


def _parse_autorizados(v, maximo: int) -> set[int]:
    """Lista de enteros o cadena '0-10' / '0-8,10'. ValueError si no es valida."""
    if isinstance(v, (list, tuple, set)):
        res = {int(x) for x in v}
    else:
        res = set()
        for trozo in str(v).replace(" ", "").split(","):
            if not trozo:
                continue
            a, sep, b = trozo.partition("-")
            res |= set(range(int(a), int(b) + 1)) if sep else {int(a)}
    if any(n < 0 or n > maximo for n in res):
        raise ValueError(f"niveles fuera de 0-{maximo}")
    return res


class _Ctx:
    """Guion + lista de lo que falta. txt(): valor del guion o marcador entre corchetes (y se apunta)."""

    def __init__(self, guion: dict):
        self.g = guion
        self.faltan: list[str] = []

    def raw(self, clave: str):
        v = self.g
        for parte in clave.split("."):
            v = v.get(parte) if isinstance(v, dict) else None
        return v

    def falta(self, clave: str) -> None:
        if clave not in self.faltan:
            self.faltan.append(clave)

    def txt(self, clave: str, marcador: str, registrar: bool = True) -> str:
        v = self.raw(clave)
        if isinstance(v, (list, tuple)):
            v = ", ".join(str(x) for x in v)
        if v is None or v is False or str(v).strip() == "":
            if registrar:
                self.falta(clave)
            return marcador
        return str(v).strip()

    def num(self, clave: str, defecto: int) -> str:
        """Numero de la plantilla: el del guion, o el de la plantilla entre corchetes."""
        v = self.raw(clave)
        if v is None or str(v).strip() == "":
            self.falta(clave)
            return f"[{defecto}]"
        return str(v).strip()


# ------------------------------------------------------------------ secciones


def _agentes(c: _Ctx, proyecto: str, dest: str, con_si: str) -> tuple[str, list[str]]:
    ag = c.raw("agentes_ia")
    if ag is False:
        return "Pruebas ejecutadas con agentes de IA: No.", []
    if isinstance(ag, dict):
        intro = "Pruebas ejecutadas con agentes de IA: Sí. Se aplica lo siguiente:"
        equipo_op = f"operado por el equipo de {proyecto}"
        at = c.txt("agentes_ia.atacante", "[agente atacante]")
        pa = c.txt("agentes_ia.parcheador", "[agente de corrección]")
        aisl = _frase(str(ag.get("aislamiento") or "contenedor o máquina virtual con red controlada"))
        cambios = _frase(str(ag.get("cambios_en") or "una rama o copia local"))
        claves = ag.get("claves_protegidas") or []
        extra_claves = f" (en particular: {', '.join(map(str, claves))})" if claves else ""
    else:
        c.falta("agentes_ia")
        intro = ("Pruebas ejecutadas con agentes de IA: [Sí / No]. Si parte de las pruebas las ejecutan agentes de IA, "
                 "se aplica lo siguiente:")
        equipo_op = f"operado por el equipo de {proyecto}"
        at, pa = "[agente atacante]", "[agente de corrección]"
        aisl, cambios, extra_claves = "contenedor o máquina virtual con red controlada", "una rama o copia local", ""
    puntos = [
        f"- Agente atacante (equipo rojo): {at}, {equipo_op}. Busca y demuestra los fallos dentro del alcance y de los "
        "niveles autorizados. No modifica el código ni la configuración del titular.",
        f"- Agente de corrección (equipo azul): {pa}, {equipo_op}. Corrige los fallos que el atacante ha informado. "
        f"No ejecuta pruebas de ataque. Sus cambios se hacen en {cambios}, se revisan por una persona y no llegan a "
        'producción sin el "sí" del titular.',
        "- Ciclo: después de cada corrección, el agente atacante repite la prueba para confirmar que el fallo está "
        "cerrado (retest).",
        "- Responsable humano: el miembro del equipo que lanza cada sesión de pruebas. Responde de lo que hagan los "
        "agentes en esa sesión y es quien les da cada encargo. Los agentes son herramientas del equipo: no firman ni "
        "deciden.",
        "- Los agentes reciben una copia de este documento firmado y solo actúan sobre los activos y niveles que "
        "figuran en él. Ante cualquier duda sobre si algo entra en el alcance, el agente no lo prueba y pregunta al "
        "responsable humano.",
        f"- Aislamiento: las herramientas de ataque se ejecutan solo dentro de un entorno aislado ({aisl}) y nunca "
        "desde el equipo de trabajo habitual ni desde un navegador con sesiones personales abiertas.",
        f"- Credenciales: los agentes no ven ni escriben contraseñas o claves reales{extra_claves}. Usan solo las "
        "cuentas de prueba, cargadas en el entorno aislado por el responsable humano.",
        f'- Acciones que siempre necesitan el "sí" del responsable humano en el momento: pasar de local a {dest}, '
        f"cualquier prueba de los niveles {con_si}, y repetir una prueba que haya provocado un error o una caída.",
        "- Registro: se guarda un registro de lo que ejecuta cada agente (comandos, peticiones y hora), que se entrega "
        "con el informe si el titular lo pide.",
    ]
    return intro, puntos


def _s1(c: _Ctx, ctx: dict) -> str:
    proyecto = c.txt("proyecto", "[nombre del proyecto]")
    titular = c.txt("titular.nombre", "[nombre de la empresa o del proyecto propio]")
    doc_id = c.txt("titular.documento", '[________, o "No aplica" en un proyecto personal]')
    rep = c.txt("titular.representante.nombre", "[nombre y apellidos]")
    cargo = c.txt("titular.representante.cargo", "[________]")
    detalle = c.raw("titular.detalle")
    ref = c.txt("referencia", "[REF-AAAA-NNN]")
    version = str(c.raw("version") or "1.0").strip()
    fecha = c.txt("fecha", "[DD/MM/AAAA]")
    tec = c.txt("contactos.tecnico", "[nombre, teléfono, correo]")
    emer = c.txt("contactos.emergencia", "[nombre, teléfono]")
    det_em = c.raw("emergencia_detalle")
    eq = c.txt("contactos.equipo", "[correo o canal del equipo]")
    canal = c.txt("contactos.canal", "[correo cifrado, chat privado, etc.]")
    emer_par = "para paradas e incidentes" + (f", {_frase(str(det_em))}" if det_em else "")
    intro, puntos = _agentes(c, proyecto, ctx["dest"], ctx["con_si"])
    L = [
        f"Referencia: {ref} · Versión: {version} · Fecha: {fecha}",
        "",
        f"Titular de los sistemas (quien autoriza): {titular}, con NIF/CIF {doc_id}"
        + (f", {_frase(str(detalle))}" if detalle else "")
        + f", representada por {rep}, con cargo {cargo}.",
        "",
        f"Equipo de pruebas (quien ejecuta): el equipo de {proyecto}, formado por personal de {titular}{'' if titular.endswith('.') else '.'} Son pruebas "
        "internas sobre código propio: no es una auditoría externa ni certificada, ni un servicio a terceros. Solo "
        "pueden realizar pruebas los miembros del equipo que firman la sección 13; para añadir a alguien, firma esa "
        "sección antes de empezar.",
        "",
        f"Contacto técnico del titular (disponible durante las pruebas): {tec}.",
        f"Contacto de emergencia del titular ({emer_par}): {emer}.",
        f"Contacto del equipo de pruebas: {eq}.",
        f"Canal de comunicación acordado: {_frase(canal)}. No se envían credenciales ni hallazgos por canales abiertos.",
        "",
        intro,
        "",
        *puntos,
    ]
    return "\n".join(L)


def _s2(c: _Ctx, ctx: dict) -> str:
    pruebas = c.raw("objeto.pruebas") or "testing y pentesting"
    sistemas = c.raw("objeto.sistemas")
    finalidad = _frase(str(c.raw("objeto.finalidad") or
                           "encontrar fallos de seguridad para corregirlos antes de que los aproveche un tercero"))
    if sistemas:
        cuerpo = (f"sobre {_frase(str(sistemas))}, con el alcance de la sección 3, los niveles de la sección 5 y las "
                  "fechas de la sección 6")
    else:
        cuerpo = ("sobre los sistemas indicados en la sección 3, con los niveles de la sección 5 y en las fechas de la "
                  "sección 6")
    return (
        f"El titular autoriza al equipo de pruebas a realizar pruebas de seguridad ({pruebas}) {cuerpo}. "
        f"La finalidad es {finalidad}.\n\n"
        "El titular declara que es propietario de esos sistemas o que tiene capacidad legal para autorizar pruebas "
        "sobre ellos. Sin esta autorización, varias de estas actividades podrían constituir delito (en España, entre "
        "otros, los artículos 197 bis, 197 ter y 264 y siguientes del Código Penal). Por eso la autorización se "
        "interpreta de forma estricta: lo que no está permitido expresamente en este documento no está autorizado.\n\n"
        "Estas pruebas no certifican que un sistema sea seguro. Muestran los fallos encontrados con los medios, el "
        "tiempo y el alcance acordados."
    )


FUERA_FIJO = [
    ("no figure en la lista", "Cualquier sistema que no figure en la lista anterior, aunque esté en la misma red o servidor."),
    ("mismo servidor", "Otros sitios alojados en el mismo servidor o plataforma."),
    ("cuentas, correos y datos de personas reales",
     "Cuentas, correos y datos de personas reales que no sean las cuentas de prueba."),
]


def _s3(c: _Ctx, ctx: dict) -> str:
    dentro = [str(x).strip() for x in (c.raw("alcance.dentro") or []) if str(x).strip()]
    fuera = [str(x).strip() for x in (c.raw("alcance.fuera") or []) if str(x).strip()]
    cuentas = c.raw("alcance.cuentas_prueba")
    L: list[str] = []
    if dentro:
        L.append("Dentro del alcance:")
        L.append("")
        L += [f"- {d}" for d in dentro]
    else:
        c.falta("alcance.dentro")
        L += [
            "Dentro del alcance (rellenar una línea por activo):",
            "",
            "- Activo 1: [nombre] · Tipo: [web, API, app móvil, servidor, red, repositorio] · Dirección: [URL, IP o "
            "rango, o ruta del repositorio] · Entorno: [local, pruebas, preproducción, producción] · Niveles "
            "autorizados: [p. ej. 0-8].",
            "- Activo 2: [...]",
        ]
    if cuentas:
        L.append(f"- Cuentas de prueba: {str(cuentas).strip()}")
    else:
        c.falta("alcance.cuentas_prueba")
        L.append("- Cuentas de prueba facilitadas por el titular: [usuario y rol de cada una; las contraseñas se "
                 "entregan por el canal acordado, nunca en este documento].")
    L += ["", "Fuera del alcance (no se toca aunque sea accesible):", ""]
    if fuera:
        L += [f"- {f}" for f in fuera]
    else:
        c.falta("alcance.fuera")
        L.append("- [Sistemas, subdominios, IP o servicios excluidos].")
    bajo = " ".join(fuera).lower()
    for clave, linea in FUERA_FIJO:
        if clave not in bajo:
            L.append(f"- {linea}")
    L += ["", "Si durante las pruebas aparece un sistema que podría estar relacionado pero no figura en la lista, el "
          "equipo de pruebas no lo prueba: lo anota y pregunta al titular."]
    return "\n".join(L)


def _s4(c: _Ctx, ctx: dict) -> str:
    t = c.raw("terceros")
    if not isinstance(t, dict):
        c.falta("terceros")
        t = {}
    desc = t.get("descripcion")
    p1 = (str(desc).strip() if desc else
          "Muchos sistemas se alojan en infraestructura de otro: hosting o panel compartido (Plesk, cPanel), nube "
          "(AWS, Azure, Google Cloud), CDN, pasarelas de pago o APIs externas. El titular puede autorizar pruebas "
          "sobre lo suyo, pero no sobre la infraestructura del proveedor.")
    prov = c.txt("terceros.proveedor", '[nombre del proveedor y servicio que presta, o "No aplica"]',
                 registrar="terceros" not in c.faltan)
    permite = c.txt("terceros.permite_pruebas", "[Sí / No / No aplica]", registrar="terceros" not in c.faltan)
    nunca = [str(x).strip() for x in (t.get("nunca") or []) if str(x).strip()]
    ejemplos = (", ".join(nunca) if nunca else
                "pasarela de pago, proveedor de correo, servicios de inicio de sesión de Google, Microsoft, etc.")
    L = [
        p1,
        "",
        f"Proveedores implicados: {_frase(prov)}.",
        "",
        "El titular confirma que ha revisado las condiciones de uso de cada proveedor y que permiten este tipo de "
        "pruebas, o que ha avisado o pedido permiso al proveedor cuando sus condiciones lo exigen: "
        f'{_frase(permite)}. Si la respuesta es "No", las pruebas en ese entorno no empiezan hasta tenerlo resuelto.',
        "",
        f"Nunca se prueban servicios de terceros como tales ({_frase(ejemplos)}). En esos casos se usan sus entornos de "
        "prueba (sandbox) si existen.",
    ]
    if t.get("nota"):
        L += ["", str(t["nota"]).strip()]
    return "\n".join(L)


def _s5(c: _Ctx, ctx: dict) -> str:
    ns = _niveles()
    NIV, MAXN, DESDE = ns.NIVELES, ns.NIVEL_MAX, ns.NIVEL_STAGING_DESDE
    stg = ctx["stg"]
    auth = None
    v = c.raw("niveles.autorizados")
    if v not in (None, "", []):
        try:
            auth = _parse_autorizados(v, MAXN)
        except (ValueError, TypeError):
            c.falta("niveles.autorizados")
            ctx["avisos"].append("niveles.autorizados no tiene un formato válido (usa una lista o '0-8,10')")
    else:
        c.falta("niveles.autorizados")
    detalles = c.raw("niveles.detalle") or {}
    entornos = c.raw("niveles.entornos") or {}
    regla = c.raw("niveles.regla")
    intro = (f"Se sigue la escala de {len(NIV)} niveles del equipo (0 a {MAXN}), de menos a más intrusiva. Para cada "
             "nivel se marca si está autorizado y en qué entorno.")
    if regla:
        intro += " " + str(regla).strip()
    else:
        intro += (f" Regla general: del 0 al {DESDE - 1} se trabaja en local o en un laboratorio aislado (Docker); "
                  f"el {_lista_y(stg).replace(' y ', ' y el ')} se hacen sobre una copia de staging, nunca sobre producción con usuarios "
                  "reales, salvo que el titular lo autorice expresamente en esta sección.")
    L = [intro, ""]
    for n in range(MAXN + 1):
        niv = NIV[n]
        det = str(detalles.get(str(n)) or detalles.get(n) or "").strip() if isinstance(detalles, dict) else ""
        if det and not det.endswith((".", "!", "?")):
            det += "."
        ent = ""
        if isinstance(entornos, dict):
            ent = str(entornos.get(str(n)) or entornos.get(n) or "").strip()
        ent = ent or DONDE_ENTORNO.get(niv.donde, niv.donde)
        aut = "[Sí/No]" if auth is None else ("Sí" if n in auth else "No")
        extra = ""
        if n == MAXN and aut != "No":
            dur = c.txt("niveles.duracion", "[__ días]")
            extra = f" Duración: {_frase(dur)}."
        L.append(f"- Nivel {n}. {niv.resumen}{' ' + det if det else ''} Entorno: {_frase(ent)}.{extra} ¿Autorizado? {aut}.")
    L.append("")
    prod = c.raw("niveles.produccion")
    if prod is not False:
        rell = str(prod).strip() if isinstance(prod, str) and prod.strip() else "[________]"
        L += [f"Si se autoriza el nivel {_lista_o(stg)} en producción, el titular indica qué pruebas concretas, en qué "
              f"horario y con qué cuentas: {rell}. En producción nunca se hacen pruebas de carga sin tope ni de "
              "denegación de servicio.", ""]
    L += [
        "Las pruebas descritas en cada nivel son orientativas, no una lista cerrada. Durante el testing se pueden usar "
        "otras técnicas o herramientas del mismo nivel si encajan en el alcance (sección 3), el entorno autorizado y "
        "las reglas de la sección 7; se anotan en el registro y se incluyen en el informe. Subir de nivel o cambiar de "
        'entorno no entra en esta flexibilidad: necesita el "sí" del responsable humano y, si no estaba autorizado '
        'aquí, del titular.',
        "",
        "Quedan fuera de este documento, y necesitan un documento aparte: ingeniería social (phishing, llamadas), "
        "pruebas físicas y pentest externo por una empresa certificada.",
    ]
    return "\n".join(L)


def _s6(c: _Ctx, ctx: dict) -> str:
    zona = str(c.raw("calendario.zona") or "Europe/Madrid").strip()
    ini = c.txt("calendario.inicio", "[DD/MM/AAAA]")
    fin = c.txt("calendario.fin", "[DD/MM/AAAA]")
    h_loc = c.txt("calendario.horario_local", "[libre / de HH:MM a HH:MM]")
    h_pro = c.txt("calendario.horario_produccion", "[días y horas, preferiblemente de baja actividad]")
    ip = c.txt("origen_ip", "[IP públicas o rangos desde los que se probará]")
    aviso = c.txt("calendario.aviso_previo", "[al empezar y al terminar cada sesión / cada día]")
    cab = c.raw("cabecera_trafico")
    ref = str(c.raw("referencia") or "REF-AAAA-NNN").strip()
    loc = ctx["ent_local"] or "local o pruebas"
    pro = ctx["ent_prod_txt"] or "producción"
    if cab:
        trafico = f'Identificación del tráfico: cabecera "{str(cab).strip()}" en las peticiones, cuando la herramienta lo permita.'
    else:
        trafico = (f'Identificación del tráfico (opcional): [cabecera o agente de usuario propio, p. ej. '
                   f'"X-Prueba-Seguridad: {ref}"].')
    return "\n".join([
        f"Inicio: {ini} · Fin: {fin} · Zona horaria: {zona}.",
        f"Horario permitido en {loc}: {_frase(h_loc)}.",
        f"Horario permitido en {pro}: {_frase(h_pro)}.",
        "Pruebas fuera de esas fechas u horarios: no autorizadas salvo acuerdo por escrito.",
        "",
        f"Origen de las pruebas: {_frase(ip)}. El titular puede usarlas para reconocer el tráfico de las pruebas y no "
        "bloquearlo ni confundirlo con un ataque real.",
        trafico,
        f"Aviso previo: el equipo avisa al contacto técnico {_frase(aviso)} cuando las pruebas sean en producción.",
    ])


def _s7(c: _Ctx, ctx: dict) -> str:
    return "\n".join([
        "Permitido, dentro del alcance y de los niveles autorizados:",
        "",
        "- Usar herramientas de análisis y escaneo habituales, a un ritmo que no degrade el servicio.",
        "- Usar las cuentas de prueba facilitadas y crear datos de prueba claramente identificables, que se borran al "
        "terminar.",
        "- Confirmar un fallo con la prueba mínima necesaria y parar ahí.",
        "",
        "Prohibido en todo caso:",
        "",
        "- Denegación de servicio, pruebas de carga o cualquier acción que pueda tumbar o ralentizar el sistema.",
        "- Borrar, modificar o cifrar datos reales; dejar puertas traseras, usuarios ocultos o programas persistentes.",
        "- Descargar datos personales o confidenciales más allá de la mínima evidencia necesaria (ver sección 9).",
        "- Saltar desde un sistema del alcance a otro que no lo está (movimiento lateral), aunque sea posible.",
        "- Desactivar o borrar registros (logs), antivirus, cortafuegos u otras defensas.",
        "- Usar credenciales reales de empleados o usuarios, aunque se encuentren durante las pruebas: se informa de "
        "ellas y no se usan.",
        "- Ingeniería social, pruebas físicas o contactar con usuarios, empleados o proveedores del titular.",
        "- Publicar o comentar los hallazgos con terceros.",
        "",
        f"Staging y producción: solo los niveles {_lista_y(ctx['stg'])} si están autorizados en la sección 5, dentro de "
        "su horario, con las cuentas de prueba y sin escáneres agresivos.",
    ])


def _s8(c: _Ctx, ctx: dict) -> str:
    horas = c.num("plazos.criticos_horas", 24)
    corr = ("" if c.raw("agentes_ia") is False else
            " Si se usa un agente de corrección (sección 1), solo él corrige, y lo hace por el procedimiento descrito allí.")
    return "\n".join([
        "El equipo de pruebas para de inmediato y avisa al contacto de emergencia si:",
        "",
        "- el sistema se degrada, se cae o se comporta de forma imprevista;",
        "- encuentra señales de un ataque real o de que otra persona ya ha entrado (en ese caso no toca nada más, para "
        "no borrar pruebas);",
        "- accede por error a datos o sistemas fuera del alcance;",
        "- el titular se lo pide, por cualquier canal y sin necesidad de justificarlo.",
        "",
        f"Hallazgos críticos (permiten acceder a datos o tomar el control): se comunican al contacto técnico en un "
        f"plazo de {horas} horas desde que se confirman, por el canal acordado, sin esperar al informe final.",
        "Resto de hallazgos: van en el informe final.",
        "",
        "El equipo de pruebas no corrige los fallos en los sistemas del titular salvo que se haya acordado por escrito. "
        "Informa de ellos y propone la solución." + corr,
    ])


def _s9(c: _Ctx, ctx: dict) -> str:
    titular = c.txt("titular.nombre", "la empresa titular", registrar=False)
    extra = c.raw("datos_personales")
    dias = c.num("plazos.borrado_dias", 30)
    ubic = c.txt("plazos.ubicacion_evidencias", "[ubicación]")
    return "\n".join([
        "Todo lo que el equipo de pruebas vea o consiga (credenciales, datos, configuración, hallazgos) es "
        "confidencial. Solo se usa para estas pruebas y no se comparte con nadie fuera de las personas listadas en la "
        "sección 1.",
        "",
        f"Datos personales: el equipo de pruebas es personal de {titular} y trata los datos bajo la autoridad de la "
        "empresa, como responsable del tratamiento, y con su deber de confidencialidad (no hace falta contrato de "
        "encargo de tratamiento). Siempre se prefieren datos ficticios y entornos sin datos reales."
        + (f" {str(extra).strip()}" if extra else ""),
        "",
        "Evidencias: se guardan las mínimas necesarias para demostrar cada fallo (capturas, peticiones), con los datos "
        f"personales tapados. Se guardan cifradas en {_frase(ubic)} y se borran {dias} días después de entregar el "
        "informe final, o cuando lo pida el titular. El equipo confirma el borrado por escrito.",
    ])


def _s10(c: _Ctx, ctx: dict) -> str:
    req = c.raw("requisitos_niveles_altos")
    if req:
        p1 = (f"Antes de los niveles {_lista_y(ctx['stg'])}, el titular confirma que {_frase(str(req))}: [Sí / No]. "
              'Si la respuesta es "No", no se hacen pruebas en producción.')
    else:
        p1 = ("Antes de empezar, el titular confirma que tiene copias de seguridad recientes y probadas de los "
              "sistemas del alcance, en especial los de producción: [Sí / No]. Si la respuesta es \"No\", no se "
              "hacen pruebas en producción.")
    riesgo = c.raw("riesgo_extra")
    lim = c.raw("responsabilidad_limite")
    if lim is False:
        limite = ""
    elif lim:
        limite = f" Límite económico y seguro de responsabilidad civil: {_frase(str(lim))}."
    else:
        c.falta("responsabilidad_limite")
        limite = (' [Límite económico y seguro de responsabilidad civil, si los hay: ________, o "según el contrato '
                  'principal"].')
    return "\n".join([
        p1,
        "",
        "Riesgo residual: aunque se sigan estas reglas, cualquier prueba de seguridad puede causar efectos imprevistos "
        "(lentitud, errores o datos de prueba sobrantes)."
        + (f" {str(riesgo).strip()}" if riesgo else "")
        + " El titular lo acepta al firmar. El equipo de pruebas se compromete a actuar con diligencia y a minimizar "
        "ese riesgo.",
        "",
        "Responsabilidad: los miembros del equipo actúan por encargo de la empresa y dentro de su trabajo. Responden "
        "de salirse del alcance o de incumplir estas reglas a sabiendas. No responden de los efectos normales de una "
        "prueba autorizada y hecha según estas reglas, ni de los fallos que ya existían en los sistemas." + limite,
    ])


def _s11(c: _Ctx, ctx: dict) -> str:
    dias = c.num("plazos.informe_dias", 10)
    retest = c.txt("plazos.retest", "[incluida una vez / no incluida / a acordar]")
    return "\n".join([
        f"Al terminar, el equipo de pruebas entrega en {dias} días un informe con:",
        "",
        "- un resumen para dirección, sin tecnicismos;",
        "- cada hallazgo con su gravedad (crítica, alta, media, baja, informativa; puede usarse CVSS), cómo se "
        "reproduce, qué impacto tiene y cómo se corrige;",
        "- la lista de lo que se probó y lo que no se pudo probar, y por qué;",
        "- la confirmación de que se han borrado los datos y usuarios de prueba creados.",
        "",
        f"Repetición de pruebas (retest): {_frase(retest)} para comprobar que los fallos se han corregido.",
    ])


def _s12(c: _Ctx, ctx: dict) -> str:
    ref = c.txt("contrato_ref", '[referencia del contrato o "No aplica"]')
    return "\n".join([
        "Esta autorización vale solo para las fechas y el alcance de este documento. Cualquier cambio (nuevos "
        "activos, niveles, fechas o personas) se apunta en el Anexo B y lo firman ambas partes antes de aplicarlo.",
        "",
        "El titular puede suspender o revocar la autorización en cualquier momento, por cualquier canal. Desde ese "
        "momento el equipo de pruebas para y confirma por escrito que ha parado.",
        "",
        f"Este documento complementa el contrato o encargo principal, si existe: {_frase(ref)}. Si hay contradicción, "
        "prevalece lo más restrictivo para las pruebas.",
    ])


def _s13(c: _Ctx, ctx: dict) -> str:
    proyecto = c.txt("proyecto", "[nombre del proyecto]", registrar=False)
    return "\n".join([
        "Ambas partes firman antes de iniciar cualquier prueba. Vale la firma manuscrita o la firma electrónica.",
        "",
        "Por el titular de los sistemas:",
        "Nombre y apellidos: _______________________   Cargo: _______________________",
        "Firma: _______________________   Fecha: ___ / ___ / ______",
        "",
        "Por el equipo de pruebas:",
        "Nombre y apellidos: _______________________   Cargo: _______________________",
        "Firma: _______________________   Fecha: ___ / ___ / ______",
        "",
        f"Cada miembro del equipo de {proyecto} que vaya a hacer pruebas firma que ha leído y acepta estas reglas:",
        "Nombre: _______________________   Firma: _______________________",
        "Nombre: _______________________   Firma: _______________________",
    ])


def _anexo_a(c: _Ctx, ctx: dict) -> str:
    L = [
        "- ☐ Documento firmado por ambas partes (sección 13).",
        "- ☐ Lista de activos dentro y fuera del alcance completa (sección 3).",
        "- ☐ Permiso o condiciones de los proveedores revisados (sección 4).",
        "- ☐ Niveles autorizados marcados por entorno (sección 5).",
        "- ☐ Fechas, horarios e IP de origen comunicados (sección 6).",
        "- ☐ Cuentas de prueba entregadas por el canal seguro.",
    ]
    if c.raw("agentes_ia") is not False:
        L.append("- ☐ Si hay agentes de IA: responsable humano designado, entorno aislado montado y copia del "
                 "documento entregada al agente (sección 1).")
    L += [
        "- ☐ Contacto de emergencia probado (se ha llamado o escrito y ha respondido).",
        "- ☐ Copias de seguridad confirmadas (sección 10).",
        "- ☐ Cuentas y datos de prueba simulados, sin datos personales reales (sección 9).",
    ]
    L += [f"- ☐ {str(x).strip()}" for x in (c.raw("lista_comprobacion_extra") or []) if str(x).strip()]
    return "\n".join(L)


def _anexo_b(c: _Ctx, ctx: dict) -> str:
    return "\n".join(
        f"- Cambio {i}: Fecha [__/__/____] · Qué cambia [________] · Firma titular [____] · Firma equipo [____]"
        for i in (1, 2, 3)
    )


SECCIONES = [
    ("Partes y contactos", _s1),
    ("Objeto de la autorización", _s2),
    ("Alcance: qué se prueba y qué no", _s3),
    ("Sistemas de terceros (hosting, nube, APIs)", _s4),
    ("Niveles de prueba autorizados", _s5),
    ("Calendario, ventanas y origen de las pruebas", _s6),
    ("Reglas de enfrentamiento", _s7),
    ("Parada de emergencia y comunicación de hallazgos", _s8),
    ("Datos, confidencialidad y evidencias", _s9),
    ("Copias de seguridad, riesgos y responsabilidad", _s10),
    ("Entregables y cierre", _s11),
    ("Vigencia, cambios y revocación", _s12),
    ("Firmas", _s13),
    ("Anexo A. Lista de comprobación antes de empezar", _anexo_a),
    ("Anexo B. Registro de cambios de alcance", _anexo_b),
]


# ------------------------------------------------------------------ API publica


def autorizacion_secciones(guion: dict) -> tuple[list[dict], list[str]]:
    """(secciones [{titulo, cuerpo}], faltan). Sin IA; lo que falta sale entre corchetes y se apunta."""
    ns = _niveles()
    c = _Ctx(guion)
    ctx: dict = {"avisos": []}
    ctx["stg"] = sorted(n for n, v in ns.NIVELES.items() if v.donde == "staging")
    n_destruccion = [n for n, v in ns.NIVELES.items() if v.titulo.lower().startswith("destruc")]
    if not n_destruccion or not ctx["stg"]:
        raise NivelesNoDisponibles("NIVELES no tiene el nivel de 'Destruccion' o niveles de staging; no se puede "
                                   "calcular a qué niveles exige el 'sí' del responsable.")
    ctx["con_si"] = _lista_y(sorted(set(n_destruccion) | set(ctx["stg"])))
    ents = c.raw("entornos") if isinstance(c.raw("entornos"), dict) else {}
    if not ents:
        c.falta("entornos")
    destinos = [_cod(str(ents[k]).strip()) for k in ("staging", "produccion") if ents.get(k)]
    ctx["dest"] = " o ".join(destinos) if destinos else "staging o producción"
    ctx["ent_prod_txt"] = ", ".join(destinos)
    ctx["ent_local"] = _cod(str(ents["local"]).strip()) if ents.get("local") else ""
    secciones = [{"titulo": t, "cuerpo": f(c, ctx)} for t, f in SECCIONES]
    for k in CLAVES_EQUIPO_IGNORADAS:
        if k in guion:
            c.faltan.append(f"AVISO: '{k}' del guion ignorado: el documento no lleva nombres de personas del equipo "
                            "(se nombra «el equipo de <proyecto>»)")
    c.faltan += [f"AVISO: {a}" for a in ctx["avisos"]]
    return secciones, c.faltan


def _guion_word(guion: dict, ficha: dict) -> dict:
    titulo = str(guion.get("titulo") or TITULO_DEFECTO).strip()
    if guion.get("subtitulo"):
        titulo = f"{titulo} — {str(guion['subtitulo']).strip()}"
    g = {**guion, "titulo": titulo}
    g.setdefault("estilo", ficha.get("estilo", "formal"))
    return g


def autorizacion_md(guion: dict) -> str:
    """Texto completo (titulos numerados como en el Word) para revisarlo."""
    ficha = base.cargar_ficha("autorizacion")
    secs, faltan = autorizacion_secciones(guion)
    g = _guion_word(guion, ficha)
    out = [f"# {g['titulo']}", ""]
    for n, s in enumerate(secs, start=1):
        out += [f"## {borrador._encabezado(n, s['titulo'], ficha.get('numerar_secciones', False))}", "", s["cuerpo"], ""]
    if faltan:
        out += ["---", "Pendiente de rellenar: " + "; ".join(faltan)]
    return "\n".join(out).rstrip() + "\n"


def autorizacion_docx(guion: dict, ruta: Path) -> list[str]:
    """Word con la numeracion de borrador.a_word + borrador.md de solo lectura al lado. Devuelve `faltan`."""
    ruta = Path(ruta)
    ficha = base.cargar_ficha("autorizacion")
    secs, faltan = autorizacion_secciones(guion)
    g = _guion_word(guion, ficha)
    borrador.a_word(g, ficha, secs, ruta)
    numerar = ficha.get("numerar_secciones", False)
    leibles = [
        {"id": n, "estado": "bloqueada", "titulo": borrador._encabezado(n, s["titulo"], numerar), "cuerpo": s["cuerpo"]}
        for n, s in enumerate(secs, start=1)
    ]
    borrador.escribir(ruta.with_name("borrador.md"), g, leibles)
    return faltan
