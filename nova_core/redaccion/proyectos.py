"""Documentos de PROYECTO y TECNICOS sin IA (22/12/2026, Claude): acta de aceptacion, requisitos, SLA, SOW, orden de cambio,
informe de pentest, plan de pruebas, runbook, changelog, API y ADR. Lo que falta sale [PENDIENTE: ...].

Las estructuras de acta, SLA, SOW, orden de cambio y runbook son practica habitual, no una norma. Fuentes de las demas:
Keep a Changelog 1.1.0, ADR de M. Nygard, OpenAPI 3.1, ISO/IEC/IEEE 29148 y 29119-3 (de pago: solo su esquema publico).
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from .campos import AVISO_PROFESIONAL, Campos, firmas, sec

MATRIZ = (Path(__file__).resolve().parents[2] / "antigravity" / "almacen" / "skills" / "gemini-owasp-sentinel" / "MATRIZ_OWASP.md")
AMBIGUAS = re.compile(r"\b(r[aá]pid[oa]s?|f[aá]cil(?:es|mente)?|intuitiv[oa]s?|amigables?|sencill[oa]s?|modern[oa]s?|robust[oa]s?|"
                      r"eficientes?|adecuad[oa]s?|etc)\b", re.IGNORECASE)
SECRETO = re.compile(r"(?i)\b((?:password|passwd|contraseña|clave|secret|token|api[_-]?key)\s*[=:]\s*)(?!\[|<|\*{3}|\$)(\S+)"
                     r"|\b(?:sk|ghp|gho|xox[bp])[-_][\w-]{12,}\b|\bAKIA[0-9A-Z]{16}\b")


def tapar_secretos(texto: str) -> str:
    return SECRETO.sub(lambda m: (m.group(1) or "") + "[SECRETO QUITADO]", texto)


def acta(guion: dict) -> tuple[list[dict], list[str]]:
    c = Campos(guion)
    res = {"aceptado": "ACEPTADO", "aceptado_con_observaciones": "ACEPTADO CON OBSERVACIONES", "rechazado": "RECHAZADO"}.get(
        guion.get("resultado")) or c.falta("resultado", "aceptado, aceptado con observaciones o rechazado")
    secs = [
        sec("Datos de la entrega", AVISO_PROFESIONAL, [
            f"- Proyecto: {c.txt('proyecto', 'nombre del proyecto')}",
            f"- Contrato o presupuesto: {c.txt('contrato_ref', 'referencia del contrato')}",
            f"- Fecha de entrega: {c.txt('fecha_entrega', 'fecha de entrega')}",
            f"- Prestador: {c.txt('prestador.nombre', 'prestador')} (NIF {c.txt('prestador.documento', 'NIF del prestador')})",
            f"- Cliente: {c.txt('cliente.nombre', 'cliente')} (NIF {c.txt('cliente.documento', 'NIF del cliente')})"]),
        sec("Entregables", c.tabla("entregables", [("nombre", "Entregable"), ("version", "Versión"), ("ubicacion", "Dónde se entrega")])),
        sec("Criterios revisados", c.tabla("criterios", [("criterio", "Criterio de aceptación"), ("resultado", "Resultado"),
                                                         ("evidencia", "Evidencia")])),
        sec("Resultado", f"El cliente declara la entrega: **{res}**."),
    ]
    if guion.get("resultado") != "aceptado":
        secs.append(sec("Observaciones y correcciones", c.tabla("observaciones", [
            ("descripcion", "Observación"), ("responsable", "Responsable"), ("fecha", "Fecha límite")])))
    if guion.get("resultado") != "rechazado":
        secs.append(sec("Garantía", f"La garantía dura {c.txt('garantia_dias', 'días de garantía')} días y empieza el "
                        f"{c.txt('garantia_inicio', 'fecha de inicio de la garantía')}."))
    secs.append(sec("Firmas", f"En {c.txt('lugar', 'lugar')}, a {c.txt('fecha', 'fecha')}.",
                    firmas(c, ("prestador", "EL PRESTADOR"), ("cliente", "EL CLIENTE"))))
    return secs, c.faltan


def requisitos(guion: dict) -> tuple[list[dict], list[str]]:
    """SRS ligero (funcionales / no_funcionales) y, si las hay, historias con criterios Gherkin."""
    c = Campos(guion)

    def bloque(clave: str, prefijo: str) -> list[str]:
        filas = []
        for i, r in enumerate(guion.get(clave) or [{}], 1):
            r = r if isinstance(r, dict) else {"texto": r}
            ident = r.get("id") or f"{prefijo}-{i:02d}"
            texto = c.valor(r.get("texto"), f"{clave}[{i}].texto", "requisito")
            if not r.get("criterio") and (m := AMBIGUAS.search(texto)):
                crit = c.falta(f"{clave}[{i}].criterio", f"cómo se mide «{m.group(0)}»")
            else:
                crit = c.valor(r.get("criterio"), f"{clave}[{i}].criterio", "cómo se comprueba")
            filas.append(f"| {ident} | {texto} | {c.valor(r.get('prioridad'), f'{clave}[{i}].prioridad', 'prioridad')} | {crit} |")
        return ["| Id | Requisito | Prioridad | Cómo se comprueba |", "|---|---|---|---|", *filas, ""]

    secs = [
        sec("Propósito y alcance", c.txt("proposito", "qué problema resuelve y para quién"), "Incluye:",
            c.lista("alcance.incluye", "qué incluye"), "", "No incluye:", c.lista("alcance.no_incluye", "qué queda fuera")),
        sec("Usuarios", c.tabla("usuarios", [("rol", "Rol"), ("necesita", "Qué necesita")])),
    ]
    if guion.get("funcionales") or not guion.get("historias"):
        secs.append(sec("Requisitos funcionales", bloque("funcionales", "RF")))
    if guion.get("historias"):
        lineas = []
        for i, h in enumerate(guion["historias"], 1):
            k = f"historias[{i}]"
            lineas += [f"### {h.get('id') or f'HU-{i:02d}'}. {c.valor(h.get('titulo'), k + '.titulo', 'título')}",
                       f"Como {c.valor(h.get('como'), k + '.como', 'rol')}, quiero {c.valor(h.get('quiero'), k + '.quiero', 'acción')} "
                       f"para {c.valor(h.get('para'), k + '.para', 'beneficio')}. Prioridad: "
                       f"{c.valor(h.get('prioridad'), k + '.prioridad', 'prioridad')}.", ""]
            for j, e in enumerate(h.get("escenarios") or [{}], 1):
                q = f"{k}.escenarios[{j}]"
                lineas += [f"Escenario: {c.valor(e.get('nombre'), q + '.nombre', 'escenario')}", "", "```gherkin",
                           f"Dado {c.valor(e.get('dado_que'), q + '.dado_que', 'situación de partida')}",
                           f"Cuando {c.valor(e.get('cuando'), q + '.cuando', 'acción')}",
                           f"Entonces {c.valor(e.get('entonces'), q + '.entonces', 'resultado que se comprueba')}", "```", ""]
        secs.append(sec("Historias de usuario", lineas))
    secs += [
        sec("Requisitos no funcionales", bloque("no_funcionales", "RNF")),
        sec("Restricciones y supuestos", c.lista("restricciones", "restricciones, dependencias y supuestos")),
        sec("Aprobación", c.tabla("aprobacion", [("nombre", "Quién aprueba"), ("cargo", "Cargo"), ("fecha", "Fecha")])),
    ]
    return secs, c.faltan


def sla(guion: dict) -> tuple[list[dict], list[str]]:
    c = Campos(guion)
    credito = guion.get("credito")
    return [
        sec("Partes y objeto", AVISO_PROFESIONAL, f"PRESTADOR: {c.parte('prestador', 'prestador')}.",
            f"CLIENTE: {c.parte('cliente', 'cliente')}.",
            f"El prestador dará mantenimiento y soporte a {c.txt('sistema', 'sistema o web')}."),
        sec("Qué incluye", c.lista("incluye", "tareas incluidas")),
        sec("Qué no incluye", c.lista("no_incluye", "exclusiones: cambios nuevos, terceros, hosting...")),
        sec("Niveles de servicio", "Respuesta es la primera contestación de una persona. Resolución es dejar el servicio "
            "funcionando, aunque sea con una solución provisional.",
            c.tabla("niveles", [("prioridad", "Prioridad"), ("ejemplo", "Ejemplo"), ("respuesta", "Respuesta"), ("resolucion", "Resolución")]),
            f"Los plazos cuentan dentro del horario de servicio: {c.txt('horario', 'horario y zona horaria')}."),
        sec("Canales", c.lista("canales", "canal para avisar de incidencias")),
        sec("Copias y seguridad", c.txt("copias", "quién hace las copias, cada cuánto y cuándo se prueba la restauración")),
        sec("Precio", f"Cuota: {c.txt('cuota', 'cuota y periodicidad')} ({c.txt('impuestos', 'si incluye impuestos')}). "
            f"Pago: {c.txt('pago', 'forma y plazo de pago')}. Revisión del precio: {c.txt('revision_precio', 'cómo se revisa')}."),
        sec("Si no se cumplen los plazos", "No hay compensación económica pactada." if credito is False else
            c.txt("credito", "compensación por incumplimiento, o que no la hay")),
        sec("Duración y final", f"Empieza el {c.txt('inicio', 'fecha de inicio')} y dura {c.txt('duracion', 'duración')}. Para no "
            f"renovarlo se avisará con {c.txt('preaviso_dias', 'días de preaviso')} días. Al terminar, el prestador entregará "
            "accesos, copias y documentación."),
        sec("Datos personales", "Si el prestador accede a datos personales del cliente, se firmará un encargo de tratamiento "
            "(artículo 28 del RGPD)."),
        sec("Firmas", f"En {c.txt('lugar', 'lugar')}, a {c.txt('fecha', 'fecha')}.",
            firmas(c, ("prestador", "EL PRESTADOR"), ("cliente", "EL CLIENTE"))),
    ], c.faltan


def sow(guion: dict) -> tuple[list[dict], list[str]]:
    c = Campos(guion)
    return [
        sec("Partes y referencia", AVISO_PROFESIONAL, f"PRESTADOR: {c.parte('prestador', 'prestador')}.",
            f"CLIENTE: {c.parte('cliente', 'cliente')}.",
            f"Este alcance es anexo del contrato {c.txt('contrato_ref', 'referencia del contrato')}."),
        sec("Antecedentes y objetivos", c.txt("antecedentes", "situación de partida"), c.lista("objetivos", "objetivo medible")),
        sec("Alcance", "Incluye:", c.lista("alcance.incluye", "qué incluye"), "", "No incluye:", c.lista("alcance.no_incluye", "qué queda fuera")),
        sec("Entregables", c.tabla("entregables", [("nombre", "Entregable"), ("criterio", "Criterio de aceptación"), ("fecha", "Fecha")])),
        sec("Hitos y pagos", c.tabla("hitos", [("nombre", "Hito"), ("fecha", "Fecha"), ("pago", "Pago")])),
        sec("Responsables", c.tabla("responsables", [("rol", "Rol"), ("nombre", "Persona"), ("tarea", "De qué responde")])),
        sec("Supuestos y dependencias", c.lista("supuestos", "supuestos y lo que debe aportar el cliente")),
        sec("Riesgos", c.tabla("riesgos", [("riesgo", "Riesgo"), ("impacto", "Impacto"), ("medida", "Qué se hará")])),
        sec("Cambios", "Todo cambio de alcance, plazo o precio se hará con una orden de cambio firmada por las dos partes antes de "
            "empezarlo."),
        sec("Firmas", f"En {c.txt('lugar', 'lugar')}, a {c.txt('fecha', 'fecha')}.",
            firmas(c, ("prestador", "EL PRESTADOR"), ("cliente", "EL CLIENTE"))),
    ], c.faltan


def orden_cambio(guion: dict) -> tuple[list[dict], list[str]]:
    c = Campos(guion)
    return [
        sec("Referencia", AVISO_PROFESIONAL, [
            f"- Orden de cambio: {c.txt('numero', 'número de la orden')}", f"- Contrato o alcance: {c.txt('contrato_ref', 'referencia')}",
            f"- Pedido por: {c.txt('solicitante', 'quién lo pide')}", f"- Fecha de la petición: {c.txt('fecha_peticion', 'fecha')}"]),
        sec("Cambio", c.txt("descripcion", "qué cambia"), f"Motivo: {c.txt('motivo', 'motivo del cambio')}."),
        sec("Impacto", ["| Aspecto | Antes | Después |", "|---|---|---|"] + [
            f"| {n} | {c.txt(f'impacto.{k}.antes', f'{n.lower()} actual')} | {c.txt(f'impacto.{k}.despues', f'{n.lower()} nuevo')} |"
            for k, n in (("alcance", "Alcance"), ("plazo", "Plazo"), ("precio", "Precio"))]),
        sec("Condiciones", "El resto del contrato sigue igual. El trabajo de este cambio no empieza hasta que firmen las dos partes."),
        sec("Aprobación", f"En {c.txt('lugar', 'lugar')}, a {c.txt('fecha', 'fecha')}.",
            firmas(c, ("prestador", "EL PRESTADOR"), ("cliente", "EL CLIENTE"))),
    ], c.faltan


@lru_cache(maxsize=1)
def _codigos_matriz() -> frozenset:
    if not MATRIZ.exists():
        return frozenset()
    lineas = [x for x in MATRIZ.read_text(encoding="utf-8").splitlines() if x.startswith("|")]
    return frozenset(re.findall(r"WSTG-[A-Z]+-\d+|CWE-\d+", "\n".join(lineas)))


def informe_pentest(guion: dict) -> tuple[list[dict], list[str]]:
    """Los codigos WSTG/CWE se comprueban contra MATRIZ_OWASP.md: uno que no este alli sale como pendiente."""
    c = Campos(guion)
    orden = ["critica", "alta", "media", "baja", "informativa"]
    nombres = dict(zip(orden, ["Crítica", "Alta", "Media", "Baja", "Informativa"], strict=True))

    def grav(h):
        g = str(h.get("gravedad") or "").lower().replace("í", "i")
        return g if g in orden else None

    hs = sorted(guion.get("hallazgos") or [], key=lambda h: orden.index(grav(h)) if grav(h) else -1)
    # [] = se probo y no salio nada (lo dice el usuario); sin la clave = no se sabe
    sin = c.falta("hallazgos", "hallazgos, o lista vacía si no los hubo") if guion.get("hallazgos") is None else "No hay hallazgos."
    detalle, tabla = [], ["| Id | Hallazgo | Gravedad | Estado |", "|---|---|---|---|"]
    for i, h in enumerate(hs, 1):
        k, ident = f"hallazgos[{i}]", h.get("id") or f"H-{i:02d}"
        tit = c.valor(h.get("titulo"), k + ".titulo", "título")
        g = nombres.get(grav(h)) or c.falta(k + ".gravedad", "gravedad")
        est = c.valor(h.get("situacion"), k + ".situacion", "situación: abierto, corregido, aceptado")
        tabla.append(f"| {ident} | {tit} | {g} | {est} |")
        cods = []
        for cod in [x for v in (h.get("wstg"), h.get("cwe")) if v for x in (v if isinstance(v, list) else [v])]:
            cods.append(cod if cod in _codigos_matriz() else c.falta(f"{k}.{cod}", f"verificar el código {cod} en MATRIZ_OWASP"))
        detalle += [f"### {ident}. {tit}", f"- Gravedad: {g}. Criterio: {c.valor(h.get('criterio'), k + '.criterio', 'por qué esa gravedad')}",
                    f"- Referencias: {', '.join(cods) or 'sin código asignado'}",
                    f"- Dónde: {c.valor(h.get('activo'), k + '.activo', 'activo afectado')}",
                    f"- Qué pasa: {c.valor(h.get('descripcion'), k + '.descripcion', 'descripción')}",
                    f"- Evidencia: {tapar_secretos(c.valor(h.get('evidencia'), k + '.evidencia', 'evidencia reproducible'))}",
                    f"- Impacto: {c.valor(h.get('impacto'), k + '.impacto', 'impacto')}",
                    f"- Cómo se corrige: {c.valor(h.get('recomendacion'), k + '.recomendacion', 'recomendación')}",
                    f"- Repetición de la prueba: {c.valor(h.get('retest'), k + '.retest', 'resultado del retest')}", ""]
    cuenta = [f"{sum(grav(h) == g for h in hs)} de gravedad {nombres[g].lower()}" for g in orden if any(grav(h) == g for h in hs)]
    return [
        sec("Resultado general", c.txt("resumen", "conclusión en lenguaje claro"),
            f"Hallazgos: {len(hs)}" + (f" ({', '.join(cuenta)})." if cuenta else ".") if hs else sin,
            "Este informe muestra lo encontrado con el alcance y el tiempo acordados. No certifica que el sistema sea seguro."),
        sec("Alcance y método", [f"- Autorización: {c.txt('autorizacion_ref', 'referencia de la autorización firmada')}",
                                 f"- Fechas de las pruebas: {c.txt('fechas', 'fechas')}",
                                 f"- Entorno: {c.txt('entorno', 'local, staging o producción')}",
                                 f"- Método: {c.txt('metodologia', 'guía y herramientas usadas')}"],
            "", "Probado:", c.lista("alcance.dentro", "activos probados"), "", "No probado:", c.lista("alcance.fuera", "qué no se probó")),
        sec("Tabla de hallazgos", tabla if hs else sin),
        *([sec("Detalle", detalle)] if hs else []),
        sec("Prioridades", c.lista("prioridades", "qué corregir primero")),
        sec("Evidencias y datos", c.txt("custodia", "dónde se guardan las evidencias y cuándo se borran")),
    ], c.faltan


def plan_pruebas(guion: dict) -> tuple[list[dict], list[str]]:
    c = Campos(guion)
    return [
        sec("Objetivo y alcance", c.txt("objetivo", "qué se quiere comprobar"), "Se prueba:", c.lista("alcance.incluye", "qué se prueba"),
            "", "No se prueba:", c.lista("alcance.no_incluye", "qué no se prueba")),
        sec("Casos de prueba", c.tabla("casos", [("id", "Id"), ("requisito", "Requisito"), ("prueba", "Prueba"),
                                               ("esperado", "Resultado esperado"), ("nivel", "Nivel")])),
        sec("Entorno y datos", [f"- Entorno: {c.txt('entorno', 'entorno de pruebas')}",
                                f"- Datos de prueba: {c.txt('datos_prueba', 'datos ficticios que se usarán')}",
                                f"- Herramientas: {c.txt('herramientas', 'herramientas')}"]),
        sec("Cuándo empezar y cuándo parar", "Para empezar:", c.lista("criterios_entrada", "criterio de entrada"), "",
            "Para dar por buenas las pruebas:", c.lista("criterios_salida", "criterio de salida medible")),
        sec("Riesgos", c.tabla("riesgos", [("riesgo", "Riesgo"), ("medida", "Qué se hará")])),
        sec("Calendario y responsables", c.tabla("calendario", [("fase", "Fase"), ("fecha", "Fecha"), ("responsable", "Responsable")])),
    ], c.faltan


def _pasos(c: Campos, clave: str, etiqueta: str) -> list[str]:
    v = c.crudo(clave)
    if not v:
        return [c.falta(clave, etiqueta)]
    salida = []
    for i, x in enumerate(v, 1):
        x = x if isinstance(x, dict) else {"paso": x}
        salida.append(f"**Paso {i}.** {c.valor(x.get('paso'), f'{clave}[{i}]', 'paso')}")
        salida += ["", "```", tapar_secretos(str(x["comando"])), "```", ""] if x.get("comando") else [""]
    return salida


def runbook(guion: dict) -> tuple[list[dict], list[str]]:
    c = Campos(guion)
    probada = c.txt("restauracion_probada", "fecha de la última restauración probada")
    return [
        sec("Sistema", c.txt("sistema", "qué es y dónde corre"), c.tabla("contactos", [("rol", "Rol"), ("nombre", "Quién"), ("contacto", "Contacto")])),
        sec("Configuración", "Solo nombres de variables. Los valores van en el cofre, nunca aquí.",
            c.tabla("variables", [("nombre", "Variable"), ("uso", "Para qué sirve"), ("donde", "Dónde está el valor")])),
        sec("Despliegue", _pasos(c, "despliegue", "pasos de despliegue")),
        sec("Comprobación", _pasos(c, "comprobacion", "cómo se sabe que funciona")),
        sec("Vuelta atrás", _pasos(c, "vuelta_atras", "pasos para volver a la versión anterior")),
        sec("Copias y restauración", _pasos(c, "restauracion", "pasos de restauración"), f"Última restauración probada: {probada}."),
        sec("Alertas", c.tabla("alertas", [("senal", "Señal"), ("umbral", "Umbral"), ("accion", "Qué hacer")])),
        sec("Problemas frecuentes", c.tabla("problemas", [("sintoma", "Síntoma"), ("causa", "Causa"), ("solucion", "Solución")])),
    ], c.faltan


CAMBIOS = (("anadido", "Añadido"), ("cambiado", "Cambiado"), ("obsoleto", "Obsoleto"), ("eliminado", "Eliminado"),
           ("corregido", "Corregido"), ("seguridad", "Seguridad"))


def changelog(guion: dict) -> tuple[list[dict], list[str]]:
    c = Campos(guion)
    secs = [sec("Formato", "Sigue Keep a Changelog 1.1.0: versiones de la más nueva a la más antigua, con fecha AAAA-MM-DD."
                + (" Las versiones siguen SemVer." if guion.get("semver") else ""))]
    for i, v in enumerate(guion.get("versiones") or [{}], 1):
        k, lineas = f"versiones[{i}]", []
        for clave, nombre in CAMBIOS:
            if v.get(clave):
                lineas += [f"### {nombre}", *[f"- {c.valor(x, f'{k}.{clave}', 'cambio')}" for x in v[clave]], ""]
        num = c.valor(v.get("version"), k + ".version", "versión")
        fecha = "" if num.lower() == "sin publicar" else f" - {c.valor(v.get('fecha'), k + '.fecha', 'fecha')}"
        secs.append(sec(f"{num}{fecha}", lineas or [c.falta(k + ".cambios", "cambios de esta versión")]))
    return secs, c.faltan


def api(guion: dict) -> tuple[list[dict], list[str]]:
    c = Campos(guion)
    secs = [sec("General", c.txt("descripcion", "qué ofrece la API"), [
        f"- URL base: {c.txt('url', 'URL base')}", f"- Versión: {c.txt('version', 'versión')}",
        f"- Autenticación: {c.txt('autenticacion', 'cómo se autentica')}", f"- Límites de uso: {c.txt('limites', 'límites, o que no hay')}"])]
    for i, e in enumerate(guion.get("endpoints") or [{}], 1):
        k, sub = f"endpoints[{i}]", Campos(e)
        lineas = [c.valor(e.get("descripcion"), k + ".descripcion", "qué hace"), ""]
        if e.get("parametros"):
            lineas += ["### Parámetros", *sub.tabla("parametros", [("nombre", "Nombre"), ("en", "Dónde"), ("tipo_dato", "Tipo"),
                                                                  ("obligatorio", "Obligatorio"), ("descripcion", "Descripción")])]
        for clave, nombre in (("ejemplo_peticion", "Ejemplo de petición"), ("ejemplo_respuesta", "Ejemplo de respuesta")):
            if e.get(clave):
                lineas += [f"### {nombre}", "```", tapar_secretos(str(e[clave])), "```", ""]
        lineas += ["### Respuestas", *sub.tabla("respuestas", [("codigo", "Código"), ("significado", "Significado")])]
        if not any(str(r.get("codigo", "")).startswith(("4", "5")) for r in e.get("respuestas") or []):
            lineas.append(c.falta(k + ".errores", "respuestas de error (4xx y 5xx)"))
        c.faltan += [f"{k}.{f}" for f in sub.faltan]
        secs.append(sec(f"{c.valor(e.get('metodo'), k + '.metodo', 'método')} {c.valor(e.get('ruta'), k + '.ruta', 'ruta')}", lineas))
    return secs, c.faltan


def adr(guion: dict) -> tuple[list[dict], list[str]]:
    c = Campos(guion)
    return [
        sec("Estado", f"{c.txt('situacion', 'propuesta, aceptada, obsoleta o sustituida')}, {c.txt('fecha', 'fecha')}."
            + (f" Sustituye a {guion['sustituye']}." if guion.get("sustituye") else "")),
        sec("Contexto", c.txt("contexto", "qué obliga a decidir")),
        sec("Decisión", c.txt("decision", "qué se decide")),
        sec("Alternativas", c.tabla("alternativas", [("opcion", "Opción"), ("motivo", "Por qué no")])),
        sec("Consecuencias", "A favor:", c.lista("consecuencias.buenas", "ventaja"), "", "En contra:",
            c.lista("consecuencias.malas", "coste o riesgo que se acepta")),
    ], c.faltan
