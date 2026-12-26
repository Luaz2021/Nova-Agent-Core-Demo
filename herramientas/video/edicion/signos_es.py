"""Signos de apertura del español (¿ ¡) que Whisper se come. Lo usa reel_rapido.py antes de trocear los subtitulos.

Regla: solo se abre lo que Whisper ya cerro ('?' o '!'). Si no hay cierre NO se toca el texto: no se inventan preguntas;
`dudas` devuelve las frases que lo parecen para que alguien las mire.
Donde se abre: al principio de la frase, o tras la ultima coma si lo de delante no es parte de la pregunta
("Oye, ¿vienes?", "Si te apetece, ¿por que no vienes?", "Esta bueno, ¿verdad?").
"""
import re

PAUSA = 1.0  # s: silencio largo + mayuscula = frase nueva aunque falte el punto
ABREVIATURAS = {"sr.", "sra.", "srta.", "dr.", "dra.", "d.", "dª.", "ud.", "uds.", "etc.", "av.", "avda.", "núm.", "pág.", "aprox."}
INTERROGA = {"qué", "cómo", "cuándo", "dónde", "adónde", "quién", "quiénes", "cuál", "cuáles", "cuánto", "cuánta", "cuántos", "cuántas"}
PREPOSICION = {"a", "con", "de", "desde", "en", "hacia", "hasta", "para", "por", "sobre", "y", "o", "pero", "entonces"}
COLETILLAS = {"no", "verdad", "vale", "eh", "sí", "ok", "sabes", "ves", "de acuerdo", "a que sí", "a que no", "no crees", "te parece", "o no",
              "no te parece", "qué te parece", "entiendes", "me explico"}
SALUDOS = {"oye", "oiga", "hola", "mira", "bueno", "pues", "a ver", "perdona", "perdón", "venga", "vale", "vamos", "hey", "eh", "sí", "no", "claro",
           "buenas", "buenos días", "buenas tardes", "buenas noches", "hola a todos", "hola a todas", "por cierto", "ahora bien", "entonces"}
PREVIAS = {"si", "cuando", "aunque", "como", "ya que", "ahora que", "no sé", "no sabía"}
PARECE = re.compile(r"^(te|os|le|les) (apetece|apetecería|apuntas|animas|gustaría|vienes|atreves|suena)\b|^(sabes|sabías|sabéis|sabíais) (qué|que|cómo|por|cuánt|dónde|quién)"
                    r"|^(quieres|queréis|quiere usted|necesitas|buscas|vienes|puedo|podemos) |^(por|para) qué |^cuánt[oa]s? |^(y )?(cómo|cuándo|dónde|quién|cuál) ", re.I)
ABRE_CITA = "\"'«“(["


def _limpia(ws):
    return " ".join(w["texto"] for w in ws).lower().strip(" ,.;:!?¡¿…\"'«»“”()[]")


def _fin(texto):
    t = texto.rstrip("\"'»”)]")
    return bool(re.search(r"[.!?…]$", t)) and t.lower() not in ABREVIATURAS


def frases(palabras):
    """Lista de (inicio, fin) de cada frase: acaba en . ! ? … o en una pausa larga seguida de mayuscula."""
    fuera, a = [], 0
    for i, w in enumerate(palabras):
        sig = palabras[i + 1] if i + 1 < len(palabras) else None
        corta = sig and sig["ini"] - w["fin"] > PAUSA and sig["texto"].lstrip("¿¡" + ABRE_CITA)[:1].isupper()
        if _fin(w["texto"]) or corta or not sig:
            fuera.append((a, i + 1))
            a = i + 1
    return fuera


def _pregunta(ws):
    """El trozo empieza como una pregunta o exclamacion: 'cómo...', 'por qué...', 'y a quién...'."""
    pal = [w["texto"].lower().strip(" ,.;:!?") for w in ws]
    while len(pal) > 1 and pal[0] in PREPOSICION:
        pal = pal[1:]
    return bool(pal) and pal[0] in INTERROGA


def _donde(f):
    """Indice de la palabra en la que se abre dentro de la frase."""
    if re.search(r"[?!][\"'»”]", f[-1]["texto"]):  # Me dijo: "¿Vienes?"
        cita = [i for i, w in enumerate(f) if w["texto"][0] in "\"'«“"]
        if cita:
            return cita[-1]
    cortes = [i + 1 for i, w in enumerate(f[:-1]) if w["texto"][-1] in ",;:"]
    if not cortes:
        return 0
    if _limpia(f[cortes[-1]:]) in COLETILLAS:
        return cortes[-1]
    ini = 0
    for c in cortes:  # se salta lo de delante mientras sea saludo o condicion
        antes = _limpia(f[ini:c])
        if antes in SALUDOS or re.match(r"(hola|oye|mira|perdona|gracias),? \w+$", antes) or any((antes + " ").startswith(p + " ") for p in PREVIAS):
            ini = c
        else:
            break
    if ini == 0 and not _pregunta(f):  # 'Tengo hambre, ¿qué hay?'
        ini = next((c for c in cortes if _pregunta(f[c:])), 0)
    return ini


def abrir_signos(palabras):
    """Copia de las palabras con ¿ y ¡ puestos donde faltan. Los tiempos no cambian."""
    fuera = [dict(w) for w in palabras]
    for a, b in frases(fuera):
        f = fuera[a:b]
        cierre = re.search(r"[?!]+(?=[\"'»”)\]]*$)", f[-1]["texto"])
        if not cierre or re.search("[¿¡]", "".join(w["texto"] for w in f)):
            continue
        abre = "".join(dict.fromkeys("¿" if c == "?" else "¡" for c in reversed(cierre.group())))
        w = f[_donde(f)]
        # la comilla va fuera del signo solo si tambien se cierra fuera: "¿Vienes?"
        n = len(w["texto"]) - len(w["texto"].lstrip(ABRE_CITA)) if f[-1]["texto"][cierre.end():] else 0
        w["texto"] = w["texto"][:n] + abre + w["texto"][n:]
    return fuera


def dudas(palabras):
    """Trozos que suenan a pregunta y Whisper no ha marcado. Solo para avisar: el texto no se cambia."""
    fuera = []
    for a, b in frases(palabras):
        if re.search("[?¿]", "".join(w["texto"] for w in palabras[a:b])):
            continue
        ini = a
        for i in range(a, b):
            if i == b - 1 or palabras[i]["texto"][-1] in ",;:":
                t = " ".join(w["texto"] for w in palabras[ini:i + 1]).strip(" ,.;:")
                if PARECE.search(t):
                    fuera.append(t)
                ini = i + 1
    return fuera
