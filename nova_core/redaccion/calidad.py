"""Control de calidad de los textos ANTES de exportar (12/11/2026, Claude).

Por que: el 12/11 Nova entrego la actividad de IPE II sin una sola tilde (lo copia de sus reglas, escritas sin
tildes), con cifras inventadas ("40 % del tiempo", "x3 probado") y jerga de folleto. Las reglas escritas no bastan:
lo comprueba el codigo.

- TILDES  (bloquea): texto en espanol sin tildes ni enes.
- CIFRAS  (bloquea): porcentajes, multiplicadores, numeros (tambien de 1 cifra y escritos con letra: "tres"),
                     anos y fechas que no aparecen en los datos dados. Si la cifra es real, se anade a "datos" del
                     guion CON SU FUENTE (17/12: en una memoria Nova metio "semaforo de 4 niveles", "catalogo del 50 %"
                     y sprints con fechas que no salian de ninguna fuente; antes se eximian todos los anos y las cifras
                     de 1 digito).
- APA 7   (bloquea): "Obtenido de"/"Retrieved from" (es APA 6, lo mete el campo BIBLIOGRAPHY de Word) y webs sin
                     fecha sin "(s.f.)" + "Recuperado el <fecha>, de <URL>".
- JERGA   (aviso):  palabras de folleto que hacen que el texto no parezca escrito por una persona.
Saltarse los bloqueos: redactar.py exportar --forzar (solo si el usuario lo dice).
"""

import re

# Palabras que en espanol SIEMPRE llevan tilde o ene (sin ambiguedad: "esta", "mas", "solo"... no estan).
SIN_TILDE = re.compile(
    r"\b(\w+cion|tecnic[oa]s?|analisis|codigo|pagina|metodo|ultim[oa]s?|unic[oa]s?|rapid[oa]s?|facil|"
    r"numero|public[oa]s?|economic[oa]s?|tambien|despues|segun|ademas|aqui|asi|basic[oa]s?|logic[oa]|"
    r"automatic[oa]s?|electronic[oa]|practic[oa]s|academic[oa]s?|estrategic[oa]s?|grafic[oa]s?|dinamic[oa]s?|"
    r"especific[oa]s?|tecnologic[oa]s?|caracteristicas?|politicas?|metricas?|catalogo|modulo|telefono|"
    r"espanol|espana|pequen[oa]s?|disen[oa]|ninera|compania|senal|ano|anos|tambien|dia|dias|mas alla)\b",
    re.IGNORECASE,
)
TILDES = re.compile(r"[áéíóúñÁÉÍÓÚÑ]")

JERGA = [
    "sinergi",
    "hipertrófic",
    "hipertrofic",
    "paradigma",
    "disrupt",
    "holístic",
    "holistic",
    "sin precedentes",
    "cabe destacar",
    "en el mundo actual",
    "es imperativo",
    "de alto impacto",
    "de excelencia",
    "360°",
    "360º",
    "revolucion",
    "revolución",
    "potenciar",
    "apalancar",
    "ecosistema agéntico",
    "ecosistema agentico",
    "de forma concluyente",
    "erradicación",
    "erradicacion",
    "terminantemente",
    "ultra-",
    "game changer",
    "next level",
    "vanguardia",
    "de clase mundial",
    "atómico",
    "atomico",
]

RE_CIFRA = re.compile(
    r"(?<![\w/.-])(x\s?\d+(?:[.,]\d+)?|\d+(?:[.,]\d+)?\s?x\b|\d{1,3}(?:[.,]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?\s?%|\d+(?:[.,]\d+)?)",
    re.IGNORECASE,
)
RE_FECHA = re.compile(r"\b\d{1,2}/\d{1,2}/\d{2,4}\b")
# Numeros con letra que Nova usa para colar cifras ("semaforo de cuatro niveles"). "uno" y "dos" no: son demasiado comunes.
NUMEROS_LETRA = {
    "tres": "3", "cuatro": "4", "cinco": "5", "seis": "6", "siete": "7", "ocho": "8", "nueve": "9", "diez": "10",
    "once": "11", "doce": "12", "quince": "15", "veinte": "20", "treinta": "30", "cuarenta": "40",
    "cincuenta": "50", "cien": "100", "mil": "1000",
}
RE_NUM_LETRA = re.compile(r"\b(" + "|".join(NUMEROS_LETRA) + r")\b", re.IGNORECASE)


def _normal(cifra: str) -> str:
    """'1.414' == '1414' == '1,414'; '70 %' == '70%'; 'x3' == '3x'. Un % o un multiplicador solo casa con
    otro % o multiplicador (el '3' de 'Qwen 3.5' no respalda un 'x3')."""
    bajo = cifra.lower()
    marca = "x" if "x" in bajo else ("%" if "%" in bajo else "")
    return marca + re.sub(r"\D", "", bajo)


def _quitar_codigo(texto: str) -> str:
    texto = re.sub(r"```.*?```", " ", texto, flags=re.DOTALL)
    texto = re.sub(r"`[^`]*`", " ", texto)
    texto = re.sub(r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b", " ", texto)  # fechas 12/11/2026
    texto = re.sub(r"\bpp?\.\s*\d+(?:[–-]\d+)?\b", " ", texto)  # páginas de citas APA 7
    texto = re.sub(
        r"\b[A-Z]{2,}[\s-]?\d+\w*", " ", texto
    )  # modelos: RTX 5060, APA 7, RGPD
    return re.sub(
        r"https?://\S+|\b[\w.-]+\.(?:com|org|es|io|py|md|json|docx|pdf)\b\S*",
        " ",
        texto,
    )


def tildes(texto: str) -> str | None:
    limpio = _quitar_codigo(texto)
    palabras = len(limpio.split())
    if palabras < 40:
        return None
    malas = sorted({m.group(0).lower() for m in SIN_TILDE.finditer(limpio)})
    buenas = len(TILDES.findall(limpio))
    if len(malas) >= 4 and buenas < palabras * 0.02:
        return f"texto sin tildes ni eñes ({buenas} tildes en {palabras} palabras). Ejemplos: {', '.join(malas[:6])}"
    return None


def _quitar_para_cifras(texto: str) -> str:
    """Como _quitar_codigo pero SIN borrar fechas (17/12: las fechas tambien se comprueban) y quitando la
    numeracion de titulos y listas ("2.1. Objetivos", "3. Crear...") y las citas (Autor, 2016) / (Autor, s.f.)."""
    texto = re.sub(r"```.*?```", " ", texto, flags=re.DOTALL)
    texto = re.sub(r"`[^`]*`", " ", texto)
    texto = re.sub(r"(?m)^\s*(?:#+\s*)?\d+(?:\.\d+)*[.)]?\s", " ", texto)  # 2.1. Titulo / 1) punto
    texto = re.sub(r"\bpp?\.\s*\d+(?:[–-]\d+)?\b", " ", texto)
    texto = re.sub(r"\b(?:Tabla|Figura|Anexo)\s+\d+\b", " ", texto)  # numeracion APA de tablas y figuras
    texto = re.sub(r"\b[A-Z]{2,}[\s-]?\d+\w*", " ", texto)  # RTX 5060, APA 7, ISO 3779: modelos y normas
    return re.sub(r"https?://\S+|\b[\w.-]+\.(?:com|org|es|io|py|md|json|docx|pdf)\b\S*", " ", texto)


def _cifras(texto: str, fuentes: str) -> list[str]:
    """Cifras, numeros con letra, anos y fechas del texto que no salen de las fuentes (datos con fuente,
    literales, enunciado, referencias). 17/12: ya no se eximen los anos ni las cifras de 1 digito."""
    fuentes_bajo = fuentes.lower()
    conocidas = {_normal(m.group(0)) for m in RE_CIFRA.finditer(fuentes)}
    conocidas |= {_normal(n) for n in re.findall(r"\d+", fuentes)}
    conocidas |= {NUMEROS_LETRA[w.lower()] for w in RE_NUM_LETRA.findall(fuentes)}
    limpio = _quitar_para_cifras(texto)
    raras = []
    for m in RE_FECHA.finditer(limpio):
        fecha = m.group(0)
        if fecha not in fuentes and fecha not in raras:
            raras.append(fecha)
    limpio = RE_FECHA.sub(" ", limpio)
    for m in RE_CIFRA.finditer(limpio):
        cifra = m.group(0).strip()
        if _normal(cifra) not in conocidas and cifra not in raras:
            raras.append(cifra)
    for m in RE_NUM_LETRA.finditer(limpio):
        palabra = m.group(0).lower()
        if palabra not in fuentes_bajo and NUMEROS_LETRA[palabra] not in conocidas and m.group(0) not in raras:
            raras.append(m.group(0))
    return raras


# ------------------------------------------------------------- APA 7 (17/12, Claude)
# El campo BIBLIOGRAPHY de Word solo trae APA 6 en espanol y escribe "Obtenido de": NO se usa. Las referencias se
# escriben a mano en APA 7. Webs sin fecha: "Autor. (s.f.). *Titulo*. Recuperado el 17 de diciembre de 2026, de URL".
MESES = "enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre|octubre|noviembre|diciembre"
RE_RECUPERADO = re.compile(rf"Recuperado el \d{{1,2}} de (?:{MESES}) de \d{{4}}, de https?://", re.IGNORECASE)
RE_ANIO_APA = re.compile(r"\((?:\d{4}[a-z]?|s\.\s?f\.|en prensa)(?:,[^)]*)?\)", re.IGNORECASE)


def apa(referencias: list[str], cursiva: bool = True) -> tuple[list[str], list[str]]:
    """(bloqueos, avisos) de una lista de referencias en APA 7. cursiva=False si el texto viene de un .docx/.pdf
    (ahi los asteriscos ya no existen y la cursiva no se ve)."""
    bloqueos, avisos = [], []
    for ref in referencias:
        ref = re.sub(r"^\s*(?:[-•]|\d+[.)])\s+", "", ref.strip())
        if not ref:
            continue
        corta = ref.replace("*", "")[:70]
        if re.search(r"\b(obtenido de|retrieved from|disponible en)\b", ref, re.IGNORECASE):
            bloqueos.append(
                f"[APA 7] «{corta}...»: «Obtenido de» es APA 6 (lo mete el campo BIBLIOGRAPHY de Word). En APA 7: "
                "solo la URL, o si no tiene fecha «(s.f.). ... Recuperado el <día> de <mes> de <año>, de <URL>»."
            )
            continue
        tiene_url = re.search(r"https?://|doi\.org", ref, re.IGNORECASE)
        if not RE_ANIO_APA.search(ref):
            bloqueos.append(f"[APA 7] «{corta}...»: falta el año entre paréntesis, o «(s.f.)» si no tiene fecha.")
        elif tiene_url and re.search(r"\(s\.\s?f\.\)", ref, re.IGNORECASE) and not RE_RECUPERADO.search(ref):
            bloqueos.append(
                f"[APA 7] «{corta}...»: web sin fecha: tras «(s.f.)» va «Recuperado el <día> de <mes> de <año>, de <URL>»."
            )
        if cursiva and "*" not in ref:
            avisos.append(f"[APA 7] «{corta}...»: sin cursiva (*título* de la obra o de la revista).")
    return bloqueos, avisos


def jerga(texto: str) -> list[str]:
    bajo = texto.lower()
    return [j for j in JERGA if j in bajo]


# Huellas de IA en espanol (catalogo de la skill gemini-humanizer-prose + lo visto en Nova el 12/11)
HUELLAS_IA = [
    "es crucial destacar",
    "es importante señalar",
    "es importante destacar",
    "vale la pena mencionar",
    "desempeña un papel fundamental",
    "juega un papel",
    "aprovechar al máximo",
    "en el vertiginoso mundo",
    "un tapiz de",
    "sirve como testimonio",
    "hito transformador",
    "huella indeleble",
    "en conclusión",
    "a medida que avanzamos",
    "no solo",
    "en definitiva",
    "cabe mencionar",
    "de manera integral",
    "de forma integral",
    "robusto",
    "robusta",
    "fomentar",
    "potente y versátil",
    "sin lugar a dudas",
    # 17/12 (el usuario): muletillas de Nova en la Entrega Parcial 1
    "a nivel ",
    "como valor diferencial",
    "este enfoque facilita",
    "este enfoque permite",
    "de manera eficiente",
]
MAX_PALABRAS_FRASE = 45


def _humanize_check():
    """El escaner que ya tenia Nova (antigravity/scripts/humanize_check.py): ritmo y paralelismos."""
    import importlib.util
    from pathlib import Path

    ruta = Path.home() / ".gemini" / "antigravity" / "scripts" / "humanize_check.py"
    if not ruta.exists():
        return None
    spec = importlib.util.spec_from_file_location("humanize_check", ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def humano(
    texto: str, perfil: str = "academico", es_literal: bool = False
) -> tuple[str | None, list[str]]:
    """(bloqueo, avisos) sobre si el texto suena a persona."""
    limpio = _quitar_codigo(
        re.sub(r"(?m)^\s*\|.*$|^:::.*$", " ", texto)
    )  # sin tablas ni bloques
    frases = [f for f in re.split(r"(?<=[.!?])\s+|\n+", limpio) if f.strip()]
    largas = [len(f.split()) for f in frases if len(f.split()) > MAX_PALABRAS_FRASE]
    bajo = limpio.lower()
    huellas = [h for h in HUELLAS_IA if h in bajo] + jerga(limpio)
    avisos = []
    if hc := _humanize_check():
        for f in hc.analyze_text(limpio, perfil=perfil).get("flags", []):
            if f.get("severidad") in ("CRÍTICA", "ALTA", "MEDIA"):
                avisos.append(f"{f['tipo']}: {f['detalle'][:140]}")
    problemas = []
    if largas:
        msg_larga = (
            f"{len(largas)} frase(s) de más de {MAX_PALABRAS_FRASE} palabras "
            f"(la mayor: {max(largas)})"
        )
        if es_literal:
            avisos.append(msg_larga)
        else:
            problemas.append(msg_larga)
    if len(huellas) >= 3:
        problemas.append(f"suena a IA: {', '.join(huellas[:6])}")
    elif huellas:
        avisos.append(f"frases de IA: {', '.join(huellas)}")
    return ("; ".join(problemas) or None), avisos


def revisar(
    secciones: list[dict], fuentes: str, cifras: bool = True
) -> tuple[list[str], list[str]]:
    """secciones: [{'titulo', 'cuerpo', 'estado'?}]. Devuelve (bloqueos, avisos)."""
    bloqueos, avisos = [], []
    for s in secciones:
        nombre = s["titulo"][:50]
        bajo = nombre.strip().lower()
        es_abstract = bajo.startswith("abstract")
        es_refs = bajo.startswith(("referencias", "bibliograf"))
        es_literal = s.get("estado") == "bloqueada"
        texto = f"{s['titulo']}\n{s['cuerpo']}"
        if not es_abstract and (problema := tildes(texto)):
            bloqueos.append(
                f"[TILDES] '{nombre}': {problema}. Reescríbela en español correcto."
            )
        if cifras and not es_refs and (raras := _cifras(texto, fuentes)):
            bloqueos.append(
                f"[CIFRAS] '{nombre}': {', '.join(raras[:8])} no aparecen en los datos con fuente. "
                "Quítalas, o si son reales ponlas en 'datos' del guion con su 'fuente' (archivo del equipo u oficial)."
            )
        if es_refs:
            b_apa, a_apa = apa(s["cuerpo"].splitlines(), cursiva=s.get("md", True))
            bloqueos += b_apa
            avisos += a_apa
            continue
        bloqueo, notas = humano(s["cuerpo"], perfil="academico", es_literal=es_literal)
        if bloqueo:
            bloqueos.append(
                f"[HUMANO] '{nombre}': {bloqueo}. Parte las frases y dilo como lo diría una persona."
            )
        avisos += [f"[HUMANO] '{nombre}': {n}" for n in notas]
    return bloqueos, avisos


# ------------------------------------------------------------- datos con fuente (17/12, Claude)


def lista_datos(guion: dict) -> list[dict]:
    """'datos' del guion como lista de {'dato', 'fuente'}. Acepta:
    [{"dato": "semáforo de 3 colores", "fuente": "Requerimientos.docx"}]  o
    {"colores_semaforo": {"valor": 3, "fuente": "Requerimientos.docx"}}. Un texto suelto queda SIN fuente."""
    crudo = guion.get("datos") or []
    salida = []
    if isinstance(crudo, dict):
        for clave, v in crudo.items():
            if isinstance(v, dict):
                salida.append({"dato": f"{clave}: {v.get('valor', v.get('dato', ''))}", "fuente": str(v.get("fuente", "")).strip()})
            else:
                salida.append({"dato": f"{clave}: {v}", "fuente": ""})
    elif isinstance(crudo, list):
        for v in crudo:
            if isinstance(v, dict):
                salida.append({"dato": str(v.get("dato", v.get("valor", ""))), "fuente": str(v.get("fuente", "")).strip()})
            else:
                salida.append({"dato": str(v), "fuente": ""})
    else:
        salida.append({"dato": str(crudo), "fuente": ""})
    return salida


def datos_sin_fuente(guion: dict, carpeta=None) -> tuple[list[str], list[str]]:
    """(bloqueos, avisos): cada dato necesita 'fuente' (archivo del equipo u oficial: ruta, URL o norma)."""
    from pathlib import Path

    bloqueos, avisos = [], []
    for d in lista_datos(guion):
        if not d["fuente"]:
            bloqueos.append(
                f"[DATOS] «{d['dato'][:70]}» no tiene 'fuente'. Cada dato lleva la suya (archivo del equipo, "
                "web o norma oficial); si no la hay, el dato no entra en el documento."
            )
            continue
        f = d["fuente"]
        parece_ruta = re.search(r"\.(docx?|pdf|xlsx?|md|txt|json|csv|pptx)\b", f, re.IGNORECASE) and not f.lower().startswith("http")
        if parece_ruta:
            candidatos = [Path(f)] + ([Path(carpeta) / f] if carpeta else [])
            if not any(c.exists() for c in candidatos):
                avisos.append(f"[DATOS] La fuente «{f}» de «{d['dato'][:50]}» no se encuentra: compruébala.")
    return bloqueos, avisos


def texto_datos(guion: dict, solo_con_fuente: bool = True) -> str:
    return "\n".join(
        f"{d['dato']} (fuente: {d['fuente']})" if d["fuente"] else d["dato"]
        for d in lista_datos(guion)
        if d["fuente"] or not solo_con_fuente
    )
