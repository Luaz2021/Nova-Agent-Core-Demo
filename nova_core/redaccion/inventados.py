# ruff: noqa: SIM905  (las listas de palabras se leen mejor como texto)
"""Control de DATOS INVENTADOS o de relleno (22/12/2026, Claude; T-99 y punto de las cifras de la Fase Redaccion).

Por que: en una autorizacion (15/12) el documento salio con relleno inventado y la revision de cifras no lo vio.
Dos causas: (1) el guion traia el texto en "contenido", clave que el redactor ignoraba en silencio, y Qwen escribio la
seccion a partir del titulo; (2) lo que escribe Nova en el guion contaba como dato bueno, y solo se miraban cifras.

Regla: un dato (importe, fecha, porcentaje, NIF, IBAN, correo, telefono, nombre, cifra) solo vale si esta en lo que ha
DADO el usuario: guion["dado"] = sus palabras tal cual y/o rutas de archivos suyos, o guion["datos"] con su fuente.
Lo que no este se cambia por [PENDIENTE: ...]; nunca se rellena.
"""

from __future__ import annotations

import datetime as dt
import re
import unicodedata
from decimal import Decimal, InvalidOperation
from pathlib import Path

from . import calidad

MESES = {m: n for n, m in enumerate(
    "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split(), 1)}
MESES["setiembre"] = 9
_M = "|".join(MESES)

RE_NIF = re.compile(r"\b(?:[XYZ][\s-]?\d{7}|\d{8})[\s-]?[A-Z]\b|\b[ABCDEFGHJNPQRSUVW][\s-]?\d{7}[\s-]?[0-9A-J]\b")
RE_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:[\s-]?[0-9A-Z]{4}){3,7}(?:[\s-]?[0-9A-Z]{1,3})?\b")
RE_CORREO = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")
RE_TEL = re.compile(r"(?<![\w.,/-])(?:\+\d{1,3}[\s.-]?)?(?:[6789]\d{2}[\s.-]?\d{3}[\s.-]?\d{3}|[6789]\d{2}(?:[\s.-]?\d{2}){3})(?![\w/-]|[.,]\d)")
RE_IP = re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?:/\d{1,2})?(?![\w.]\d)")
RE_FECHA_NUM = re.compile(r"\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{4}|\d{2})\b")
RE_FECHA_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
RE_FECHA_TXT = re.compile(rf"\b(?:(\d{{1,2}})(?:\s+de)?\s+)?({_M})(?:(?:\s+del?)?\s+(\d{{4}}))?\b", re.IGNORECASE)
_NUM = r"\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d+)?"
RE_IMPORTE = re.compile(rf"(?:(?:€|S/\.?|US\$|\$|USD|EUR)\s?(?:{_NUM})(?!\d)|(?<![\w.,])(?:{_NUM})\s?(?:€|euros?\b|EUR\b|USD\b|d[oó]lares\b|soles\b))",
                        re.IGNORECASE)
RE_PORC = re.compile(r"(?<![\w.,])\d+(?:[.,]\d+)?\s?(?:%|por\s+ciento\b)", re.IGNORECASE)

_CAP = r"[A-ZÁÉÍÓÚÑ][a-záéíóúñü]+"
_NOMBRES = (
    "Alejandro|Alberto|Alfonso|Alicia|Álvaro|Amparo|Ana|Andrea|Andrés|Ángel|Ángela|Antonio|Beatriz|Carla|Carlos|Carmen|"
    "Carolina|Cristina|Daniel|David|Diego|Eduardo|Elena|Emilio|Enrique|Esteban|Eva|Felipe|Fernando|Francisco|Gabriel|"
    "Gonzalo|Guillermo|Héctor|Hugo|Ignacio|Inés|Irene|Isabel|Iván|Jaime|Javier|Jesús|Joaquín|Jorge|José|Juan|Julia|"
    "Julián|Julio|Laura|Lucas|Lucía|Luis|Luisa|Manuel|Marcos|María|Mario|Marta|Martín|Miguel|Mónica|Natalia|Nuria|"
    "Óscar|Pablo|Patricia|Paula|Pedro|Pepe|Pilar|Rafael|Ramón|Raquel|Raúl|Ricardo|Roberto|Rocío|Rosa|Rubén|Salvador|"
    "Sandra|Santiago|Sara|Sergio|Silvia|Sofía|Sonia|Susana|Teresa|Tomás|Verónica|Vicente|Víctor|Yolanda|el usuario|John|Jane"
)
RE_PERSONA = re.compile(
    rf"\b(?:(?:D\.|D\.ª|Dña\.|Dª|[Dd]on|[Dd]oña|Sr\.|Sra\.)\s+{_CAP}(?:\s+(?:de\s+(?:la\s+|los\s+)?|del\s+)?{_CAP}){{0,3}}"
    rf"|(?:{_NOMBRES})(?:\s+(?:de\s+(?:la\s+|los\s+)?|del\s+)?{_CAP}){{1,3}})")
RE_EMPRESA = re.compile(
    r"\b(?:(?!S\.)[A-ZÁÉÍÓÚÑ][\wÁÉÍÓÚÑáéíóúñü&.-]*\s+(?:(?:y|e|de|del|la|&)\s+)?){1,5},?\s?"
    r"(?:S\.\s?L\.(?:\s?U\.)?|S\.\s?A\.(?:\s?[UC]\.)?|SLU?\b|SAC?\b|S\.\s?Coop\.|Ltd\b|GmbH\b)")

RELLENO = [
    (re.compile(p, re.IGNORECASE), q) for p, q in (
        (r"\b(?:12345678[\s-]?[A-Z]|[A-Z][\s-]?(?:12345678|1234567[0-9A-J])|0{7,8}[\s-]?[A-Z]|[A-Z][\s-]?0{7,8}|1{8}[\s-]?[A-Z]|X1234567[A-Z])\b",
         "NIF de relleno"),
        (r"\b[\w.+-]*@(?:example|ejemplo|test|correo|email|dominio|empresa|tuempresa|cliente)\.(?:com|es|org|net)\b", "correo de relleno"),
        (r"\b(?:www\.)?(?:example|ejemplo|tudominio|midominio)\.(?:com|es|org|net)\b", "dominio de relleno"),
        (r"\b(?:\+34\s?)?(?:600\s?000\s?000|600\s?123\s?456|666\s?666\s?666|612\s?345\s?678|91\d?\s?000\s?00\s?00|123\s?456\s?789)\b", "teléfono de relleno"),
        (r"\b(?:Juan Pérez|John Doe|Jane Doe|Fulan[oa]|Mengan[oa]|Zutan[oa]|Pepe Pérez)\b", "nombre de relleno"),
        (r"\b(?:Acme|(?:Mi |Tu )?Empresa(?: Ejemplo)?(?:,? S\.?\s?[LA]\.?)|Cliente(?: Ejemplo)?,? S\.?\s?[LA]\.?)\b", "empresa de relleno"),
        (r"\b(?:Calle|C/|Avda\.?|Avenida)\s+(?:Falsa|Ejemplo|Inventada|Principal,? 1(?:23)?)\b", "dirección de relleno"),
        (r"\blorem ipsum\b|\bX{3,}\b|\bES00(?:\s?0{4}){2,}|\b(?:TBD|TODO|por determinar)\b", "texto de relleno"),
    )
]

IDENTIDAD = {
    "nombre", "razon_social", "documento", "nif", "cif", "direccion", "domicilio", "contacto", "correo", "email", "telefono",
    "firmante", "representante", "cargo", "registro", "iban", "cuenta", "dpd", "numero", "serie", "referencia", "colegio",
    "presupuesto_ref", "contrato_ref", "jurisdiccion", "lugar", "responsable", "dominio", "url", "proveedor", "autor", "repositorio",
}
# Claves que no son datos del usuario: forma del documento o configuracion.
IGNORAR = {
    "tipo", "dado", "archivo", "estilo", "plantilla", "formatos", "moneda", "formato_numeros", "titulo_documento", "datos",
    "enunciado", "portada", "indices", "formato", "documento_software", "id", "n", "cubre", "referencias", "estado", "ley",
    "wstg", "cwe", "metodo", "ruta", "entorno_tipo",
}
_VACIAS = set("de del la el los las y e con en a por para un una calle avenida avda plaza paseo numero num piso puerta "
              "local sl sa slu sau sociedad limitada anonima don dona representante legal nif cif dni nie telefono correo "
              "tomo folio hoja registro mercantil www http https com es no aplica".split())
_UNI = {w: n for n, w in enumerate(
    "cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciseis diecisiete "
    "dieciocho diecinueve veinte veintiuno veintidos veintitres veinticuatro veinticinco veintiseis veintisiete "
    "veintiocho veintinueve".split())}
_UNI |= {"un": 1, "una": 1, "treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60, "setenta": 70, "ochenta": 80,
         "noventa": 90, "cien": 100, "ciento": 100}
_UNI |= {p + s: n * 100 for p, n in (("dosc", 2), ("tresc", 3), ("cuatroc", 4), ("quin", 5), ("seisc", 6), ("setec", 7),
                                     ("ochoc", 8), ("novec", 9)) for s in ("ientos", "ientas")}


def llano(texto: str) -> str:
    t = unicodedata.normalize("NFD", str(texto).lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def _compacto(texto: str) -> str:
    return re.sub(r"[^0-9a-z@]", "", llano(texto))


def _fichas(texto: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", llano(texto)))


def numero(texto) -> Decimal | None:
    """'2.400,00' == '2,400.00' == '2400'. Un separador seguido de 3 cifras es de miles."""
    m = re.search(_NUM, str(texto))
    if not m:
        return None
    t = m.group(0)
    if "." in t and "," in t:
        dec = max(t.rfind("."), t.rfind(","))
        t = re.sub(r"[.,]", "", t[:dec]) + "." + t[dec + 1:]
    elif re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", t):
        t = re.sub(r"[.,]", "", t)
    else:
        t = t.replace(",", ".")
    try:
        return Decimal(t).normalize()
    except InvalidOperation:
        return None


def _numeros_letra(texto: str) -> set[Decimal]:
    """'dos mil cuatrocientos' -> 2400; 'cuarenta y cinco' -> 45."""
    salida, total, parcial, visto = set(), 0, 0, False
    for p in re.findall(r"[a-z]+|\S", llano(texto)) + ["."]:
        if p in _UNI:
            parcial, visto = parcial + _UNI[p], True
        elif p == "mil":
            total, parcial, visto = total + (parcial or 1) * 1000, 0, True
        elif p == "y" and visto:
            continue
        elif visto:
            salida.add(Decimal(total + parcial).normalize())
            total, parcial, visto = 0, 0, False
    return salida


def _fechas(texto: str) -> list[tuple[str, tuple]]:
    """[(texto, (dia|None, mes, anio|None))]"""
    salida = [(m.group(0), (int(m[3]), int(m[2]), int(m[1]))) for m in RE_FECHA_ISO.finditer(texto)]
    resto = RE_FECHA_ISO.sub(" ", texto)
    for m in RE_FECHA_NUM.finditer(resto):
        if 1 <= int(m[2]) <= 12 and 1 <= int(m[1]) <= 31:
            salida.append((m.group(0), (int(m[1]), int(m[2]), int(m[3]) + (2000 if len(m[3]) == 2 else 0))))
    for m in RE_FECHA_TXT.finditer(resto):
        if m[1] or m[3]:
            salida.append((m.group(0), (int(m[1]) if m[1] else None, MESES[m[2].lower()], int(m[3]) if m[3] else None)))
    return salida


def nif_valido(doc: str) -> bool | None:
    """True/False si tiene forma de DNI, NIE o CIF espanol y el control cuadra o no; None si no tiene esa forma."""
    d = re.sub(r"[\s.-]", "", str(doc).upper()).removeprefix("ES")
    if m := re.fullmatch(r"([XYZ]?)(\d{7,8})([A-Z])", d):
        if len(m[2]) + len(m[1]) != 8:
            return None
        n = int(({"X": "0", "Y": "1", "Z": "2"}.get(m[1], "")) + m[2])
        return "TRWAGMYFPDXBNJZSQVHLCKE"[n % 23] == m[3]
    if m := re.fullmatch(r"([ABCDEFGHJNPQRSUVW])(\d{7})([0-9A-J])", d):
        pares = sum(int(c) for c in m[2][1::2])
        impares = sum(sum(divmod(int(c) * 2, 10)) for c in m[2][0::2])
        c = (10 - (pares + impares) % 10) % 10
        return m[3] in (str(c), "JABCDEFGHI"[c])
    return None


class Dado:
    """Lo que ha dado el usuario, preparado para preguntar si un dato consta."""

    def __init__(self, texto: str, hoy: dt.date | None = None):
        self.texto = texto or ""
        self.hoy = hoy or dt.date.today()
        self.fichas = _fichas(self.texto)
        self.compacto = _compacto(self.texto)
        self.fechas = [f for _, f in _fechas(self.texto)]
        limpio = self.texto
        for r in (RE_CORREO, RE_IBAN, RE_NIF, RE_TEL, RE_FECHA_ISO, RE_FECHA_NUM, RE_FECHA_TXT):
            limpio = r.sub(" ; ", limpio)
        self.porcentajes = {numero(m.group(0)) for m in RE_PORC.finditer(limpio)}
        for m in re.finditer(r"((?:[a-z]+\s+){1,3})por\s+ciento", llano(limpio)):
            self.porcentajes |= _numeros_letra(m[1])
        if re.search(r"\bmitad\b", llano(limpio)):
            self.porcentajes.add(Decimal(50).normalize())
        sin_porc = RE_PORC.sub(" ; ", limpio)
        self.numeros = {numero(n) for n in re.findall(_NUM, sin_porc)} | _numeros_letra(sin_porc)

    def __bool__(self) -> bool:
        return bool(self.texto.strip())

    def fecha(self, f: tuple) -> bool:
        d, m, a = f
        if (d, m, a) == (self.hoy.day, self.hoy.month, self.hoy.year) or (d is None and (m, a) == (self.hoy.month, self.hoy.year)):
            return True  # la fecha de hoy no es un invento
        for fd, fm, fa in self.fechas:
            if fm == m and (d is None or fd == d) and (fa == a or a is None or (fa is None and a in (self.hoy.year, self.hoy.year + 1))):
                return True
        return False

    def cantidad(self, n: Decimal | None, porcentaje: bool = False) -> bool:
        return n is None or n in (self.porcentajes if porcentaje else self.numeros)

    def literal(self, valor: str) -> bool:
        return bool(c := _compacto(valor)) and c in self.compacto

    def identidad(self, valor: str) -> bool:
        """Todas las palabras con peso del valor estan en lo dado."""
        pals = {p for p in _fichas(valor) if p not in _VACIAS and (len(p) > 2 or p.isdigit())}
        return self.literal(valor) or (bool(pals) and pals <= self.fichas)


def relleno(texto: str) -> list[tuple[str, str]]:
    return [(m.group(0), que) for r, que in RELLENO for m in r.finditer(texto)]


def buscar(texto: str, dado: Dado, cifras: bool = True) -> list[tuple[str, str]]:
    """[(dato, tipo)] que aparecen en el texto y no constan en lo dado, de mas especifico a menos."""
    malos: list[tuple[str, str]] = []
    resto = re.sub(r"\[(?:PENDIENTE|DUDA)[^\]]*\]", " ; ", texto)

    def pasa(patron, tipo, ok):
        nonlocal resto
        for m in patron.finditer(resto):
            if not ok(m.group(0)):
                malos.append((m.group(0).strip(), tipo))
        resto = patron.sub(" ; ", resto)

    pasa(RE_CORREO, "correo", dado.literal)
    pasa(RE_IP, "dirección IP", dado.literal)
    pasa(RE_IBAN, "cuenta bancaria", dado.literal)
    pasa(RE_NIF, "NIF", dado.literal)
    pasa(RE_TEL, "teléfono", lambda t: _compacto(t)[-9:] in dado.compacto)
    for t, f in _fechas(resto):
        if not dado.fecha(f):
            malos.append((t.strip(), "fecha"))
    for r in (RE_FECHA_ISO, RE_FECHA_NUM):
        resto = r.sub(" ; ", resto)
    resto = RE_FECHA_TXT.sub(lambda m: " ; " if m[1] or m[3] else m.group(0), resto)
    pasa(RE_IMPORTE, "importe", lambda t: dado.cantidad(numero(t)))
    pasa(RE_PORC, "porcentaje", lambda t: dado.cantidad(numero(t), True))
    pasa(RE_EMPRESA, "empresa", dado.identidad)
    pasa(RE_PERSONA, "nombre", dado.identidad)
    for t, que in relleno(texto):
        if not dado.literal(t) and not any(t in m or m in t for m, _ in malos):
            malos.append((t, que))
    if cifras:
        limpio = calidad._quitar_para_cifras(resto)
        for m in calidad.RE_CIFRA.finditer(limpio):
            if not dado.cantidad(numero(m.group(0))):
                malos.append((m.group(0).strip(), "cifra"))
        for m in calidad.RE_NUM_LETRA.finditer(limpio):
            if not dado.cantidad(Decimal(calidad.NUMEROS_LETRA[m.group(0).lower()]).normalize()):
                malos.append((m.group(0), "cifra"))
    return list(dict.fromkeys(malos))


def marcar_texto(texto: str, dado: Dado, cifras: bool = True) -> tuple[str, list[tuple[str, str]]]:
    """Cambia cada dato que no consta por [PENDIENTE: confirmar <tipo>]."""
    malos = buscar(texto, dado, cifras)
    for valor, tipo in sorted(malos, key=lambda x: -len(x[0])):
        patron = r"(?<![\w.,])" + re.escape(valor) + r"(?!\w)"
        trozos = re.split(r"(\[PENDIENTE[^\]]*\]|\[DUDA[^\]]*\])", texto)
        texto = "".join(t if t.startswith(("[PENDIENTE", "[DUDA")) else re.sub(patron, f"[PENDIENTE: confirmar {tipo}]", t)
                        for t in trozos)
    return texto, malos


# ------------------------------------------------------------------ guiones de datos


def _leer_archivo(ruta: Path) -> str:
    from . import enunciado

    if ruta.suffix.lower() in (".docx", ".pdf"):
        return "\n".join(t for _, t in enunciado.leer(ruta))
    return ruta.read_text(encoding="utf-8", errors="replace")


def texto_dado(guion: dict, carpeta: Path | None = None) -> str:
    """guion["dado"]: texto (las palabras del usuario) o lista de textos y rutas. Mas los "datos" con fuente."""
    crudo = guion.get("dado") or []
    partes = []
    for x in crudo if isinstance(crudo, list) else [crudo]:
        x = str(x).strip()
        ruta = None
        if len(x) < 400 and "\n" not in x and re.search(r"\.(?:docx|pdf|md|txt|json|csv)$", x, re.IGNORECASE):
            ruta = next((c for c in (Path(x), Path(carpeta or ".") / x) if c.is_file()), None)
            if ruta is None:
                print(f"[aviso] No encuentro el archivo dado: {x}")
                continue
            if ruta.name in ("guion.json", "borrador.md", ".env") or ruta.name.lower().startswith("secrets"):
                print(f"[aviso] {ruta.name} no vale como dato del usuario: se ignora.")
                continue
        partes.append(_leer_archivo(ruta) if ruta else x)
    partes.append(calidad.texto_datos(guion, solo_con_fuente=True))
    return "\n".join(p for p in partes if p.strip())


def falta_dado(guion: dict, ficha: dict) -> str | None:
    """Motivo por el que no se puede comprobar nada (o None)."""
    if not ficha.get("exige_dado"):
        return None
    if not guion.get("dado"):
        return ('Falta "dado" en el guion: copia TAL CUAL lo que ha escrito el usuario (y/o rutas de sus archivos), o usa '
                "--dado. Sin eso no se puede saber qué datos son suyos y cuáles inventados.")
    ejemplo = (ficha.get("ejemplo") or {}).get("dado")
    if ejemplo and _compacto(guion["dado"]) == _compacto(ejemplo):
        return 'El "dado" es el del ejemplo de la ficha: pon lo que ha escrito el usuario.'
    return None


def limpiar_guion(guion: dict, dado: Dado) -> tuple[dict, list[dict]]:
    """Copia del guion sin los datos que no constan en lo dado. El campo entero pasa a None (el documento pone
    [PENDIENTE: ...]); dentro de una frase se cambia solo el dato. Devuelve tambien que se ha quitado y de donde."""
    quitado: list[dict] = []

    def apunta(ruta, valor, tipo):
        quitado.append({"campo": ruta, "valor": str(valor), "tipo": tipo})

    def anda(v, ruta: str, clave: str):
        if clave in IGNORAR and ruta.count(".") + ruta.count("[") >= 0:
            return v
        if isinstance(v, dict):
            return {k: anda(x, f"{ruta}.{k}" if ruta else k, k) for k, x in v.items()}
        if isinstance(v, list):
            return [anda(x, f"{ruta}[{i + 1}]", clave) for i, x in enumerate(v)]
        if isinstance(v, bool) or v is None:
            return v
        if isinstance(v, (int, float)):
            n = Decimal(str(v)).normalize()
            if n in (0, 1) or dado.cantidad(n) or dado.cantidad(n, True):
                return v
            if clave in ("porcentaje", "iva") and ((n == 21 and "iva" in dado.fichas) or (n == 18 and "igv" in dado.fichas)):
                return v  # el usuario dijo "mas IVA": 21 % es el tipo general
            apunta(ruta, v, "cifra")
            return None
        texto = str(v)
        if not texto.strip() or texto.strip().startswith("[") or llano(texto.strip()) in ("no aplica", "no", "si"):
            return v
        if clave in IDENTIDAD:
            if dado.identidad(texto):
                return v
            apunta(ruta, texto, relleno(texto)[0][1] if relleno(texto) else clave)
            return None
        nuevo, malos = marcar_texto(texto, dado)
        for valor, tipo in malos:
            apunta(ruta, valor, tipo)
        return None if malos and re.fullmatch(r"\W*(?:\[PENDIENTE[^\]]*\]\W*)+", nuevo) else nuevo

    return {k: anda(v, k, k) for k, v in guion.items()}, quitado


def nifs_dudosos(guion: dict) -> list[str]:
    """NIF dados por el usuario cuyo digito de control no cuadra (posible errata)."""
    malos = []

    def anda(v, ruta):
        if isinstance(v, dict):
            for k, x in v.items():
                if k != "dado":
                    anda(x, f"{ruta}.{k}".strip("."))
        elif isinstance(v, list):
            for x in v:
                anda(x, ruta)
        elif isinstance(v, str) and ruta.rsplit(".", 1)[-1] in ("documento", "nif", "cif") and nif_valido(v) is False:
            malos.append(f"{ruta}: {v}")

    anda(guion, "")
    return malos
