"""reel.mlt (kdenlive_mlt.py) -> reel.kdenlive: el mismo montaje con el formato propio de Kdenlive, para retocarlo a mano.

Un .mlt suelto lo reproduce melt, pero no es un proyecto de Kdenlive (le faltan bandeja, secuencia y pistas con nombre).
Que queda y donde: clips en 'Vídeo' (y 'Vídeo 2' si hay fundidos), 'Música', 'Voz' y 'Sonido de los clips' en pistas aparte, encuadre como
efecto de cada clip (Transformar / Pillar Echo), volumen como efecto de la pista, color (Aplicar LUT) en los efectos maestros y
los subtitulos en la pista de subtitulos (archivo NOMBRE.kdenlive.ass, al lado).
Comprobado con Kdenlive 26.08.3 (24/12/2026): se abre en ventana y carga los subtitulos. `kdenlive --render` (sin ventana) SE CAE si hay
subtitulos: para exportar por consola, el .mlt con melt. Y no lances kdenlive.exe si el usuario tiene uno abierto: le pasa el archivo a ese y lo tira.
  python proyecto_kdenlive.py reel.mlt reel.kdenlive [--ass subtitulos.ass]
"""
import argparse
import json
import sys
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _comun import melt, sonda  # noqa: E402

EXT_FOTO = (".jpg", ".jpeg", ".png", ".webp", ".bmp")
INTERNO = ("internal_added", 237)


def _props(el):
    return {p.get("name"): p.text or "" for p in el.findall("property")}


def _filtros(el):
    return [(f.get("mlt_service"), _props(f)) for f in el.findall("filter")]


def leer_pista(raiz, nombre):
    """Trozos de una lista: dict(prod, dentro, largo, ini, entra, sale). Los tractores de cruce se deshacen en dos trozos solapados."""
    pista = raiz.find("playlist[@id='%s']" % nombre)
    if pista is None:
        return [], []
    prods = {p.get("id"): p for p in raiz.findall("producer")}
    cruces = {t.get("id"): t for t in raiz.findall("tractor")}
    trozos, t, abierto = [], 0, False
    for e in pista:
        if e.tag == "blank":
            t += int(e.get("length"))
            abierto = False
        elif e.tag == "entry":
            a, n = int(e.get("in")), int(e.get("out")) - int(e.get("in")) + 1
            cruce = cruces.get(e.get("producer"))
            if cruce is not None:
                entra = cruce.findall("track")[1]
                trozos[-1]["largo"] += n
                trozos[-1]["sale"] = n
                trozos.append(dict(prod=prods[entra.get("producer")], dentro=int(entra.get("in")), largo=n, ini=t, entra=n, sale=0))
                abierto = True
            elif abierto:
                trozos[-1]["largo"] += n
                abierto = False
            else:
                trozos.append(dict(prod=prods[e.get("producer")], dentro=a, largo=n, ini=t, entra=0, sale=0))
            t += n
    return trozos, _filtros(pista)


def nombre_perfil(ancho, alto, fps):
    """Nombre del perfil que trae Kdenlive ('vertical_hd_30') o ''. Sin el, `kdenlive --render` exporta a 720x576."""
    m = melt()
    carpeta = Path(m).parent.parent / "share" / "mlt" / "profiles" if m else None
    quiero = {"width": ancho, "height": alto, "frame_rate_num": fps, "frame_rate_den": 1, "progressive": 1, "sample_aspect_num": 1,
              "sample_aspect_den": 1, "colorspace": 709}
    for f in sorted(carpeta.iterdir()) if carpeta and carpeta.is_dir() else []:
        d = dict(x.split("=", 1) for x in f.read_text(encoding="utf-8", errors="replace").split() if "=" in x)
        if all(d.get(a) == str(b) for a, b in quiero.items()):
            return f.name
    return ""


class _Proyecto:
    def __init__(self, nombre, ancho, alto, fps, total):
        self.nombre, self.ancho, self.alto, self.fps, self.total = nombre, ancho, alto, fps, total
        self.bandeja, self.prods, self.pistas, self.n = {}, [], [], 0
        self.uuid = "{%s}" % uuid.uuid4()  # el mismo para documento y secuencia: si no, Kdenlive no encuentra NOMBRE.kdenlive.ass

    def tc(self, f):
        s, r = divmod(int(f), self.fps)
        return "%02d:%02d:%02d.%03d" % (s // 3600, s // 60 % 60, s % 60, round(r * 1000.0 / self.fps))

    @staticmethod
    def props(pares):
        return "".join('<property name=%s>%s</property>' % (quoteattr(str(a)), escape(str(b))) for a, b in pares)

    def filtro(self, servicio, props, a=None, b=None, kid=None, interno=False):
        self.n += 1
        marca = [INTERNO] if interno else [("kdenlive_id", kid or servicio)]
        zona = "" if a is None else ' in="%s" out="%s"' % (self.tc(a), self.tc(b))
        return '<filter id="filter%d"%s>%s</filter>' % (self.n, zona, self.props([("mlt_service", servicio)] + marca + list(props.items())))

    def alta(self, ruta, largo):
        """Da de alta el archivo en la bandeja. Una foto puede salir con duraciones distintas: manda la mas larga."""
        ruta = str(ruta).replace("\\", "/")
        i, antes = self.bandeja.get(ruta, (len(self.bandeja) + 4, 0))
        self.bandeja[ruta] = (i, max(antes, largo))
        return ruta

    def productor(self, ruta, modo):
        """modo: 'video', 'audio' o 'bandeja'."""
        i, largo = self.bandeja[ruta]
        foto = ruta.lower().endswith(EXT_FOTO)
        self.n += 1
        p = [("resource", ruta), ("mlt_service", "qimage" if foto else "avformat-novalidate"), ("length", largo), ("eof", "pause")]
        if foto:
            p += [("ttl", 25), ("kdenlive:duration", self.tc(largo))]
        else:
            p += [("seekable", 1)]
            p += {"audio": [("set.test_image", 1), ("set.test_audio", 0), ("video_index", -1)],
                  "video": [("set.test_audio", 1), ("set.test_image", 0), ("audio_index", -1)]}.get(modo, [])
        p += [("kdenlive:id", i), ("kdenlive:clipname", Path(ruta).name), ("kdenlive:folderid", -1)]
        self.prods.append('<producer id="producer%d" in="%s" out="%s">%s</producer>' % (self.n, self.tc(0), self.tc(largo - 1), self.props(p)))
        return "producer%d" % self.n

    def pista(self, nombre, trozos, audio=False, filtros=()):
        """trozos: dict(ruta, dentro, largo, ini, fx=[xml]) sin solaparse. filtros: efectos de la pista entera."""
        cuerpo, t = "", 0
        for x in trozos:
            if x["ini"] > t:
                cuerpo += '<blank length="%s"/>' % self.tc(x["ini"] - t)
            a, b = x["dentro"], x["dentro"] + x["largo"] - 1
            cuerpo += '<entry producer="%s" in="%s" out="%s">%s%s</entry>' % (
                self.productor(x["ruta"], "audio" if audio else "video"), self.tc(a), self.tc(b),
                self.props([("kdenlive:id", self.bandeja[x["ruta"]][0])]), "".join(x["fx"]))
            t = x["ini"] + x["largo"]
        self.pistas.append((nombre, audio, cuerpo, "".join(filtros)))

    def guardar(self, destino, maestros, ass):
        tc, props, fin = self.tc, self.props, self.tc(self.total - 1)
        o = ['<producer id="black_track" in="%s" out="%s">%s</producer>' % (tc(0), fin, props([
            ("length", 2147483647), ("eof", "continue"), ("resource", "black"), ("mlt_service", "color"),
            ("kdenlive:playlistid", "black_track"), ("mlt_image_format", "rgba"), ("set.test_audio", 0)]))]
        mezcla = ""
        for j, (nombre, audio, cuerpo, fx) in enumerate(self.pistas):
            au = props([("kdenlive:audio_track", 1)]) if audio else ""
            oculta = "video" if audio else "audio"
            if audio:
                fx += self.filtro("volume", {"window": 75, "max_gain": "20dB", "disable": 1}, interno=True)
                fx += self.filtro("panner", {"channel": -1, "start": 0.5, "disable": 1}, interno=True)
            o.append('<playlist id="pl%da">%s%s</playlist><playlist id="pl%db">%s</playlist>' % (j, au, cuerpo, j, au))
            o.append('<tractor id="tr%d" in="%s" out="%s">%s%s<track hide="%s" producer="pl%da"/><track hide="%s" producer="pl%db"/>%s</tractor>'
                     % (j, tc(0), fin, au, props([("kdenlive:trackheight", 67), ("kdenlive:timeline_active", 1), ("kdenlive:track_name", nombre)]),
                        oculta, j, oculta, j, fx))
            pares = [("a_track", 0), ("b_track", j + 1)]
            pares += ([("mlt_service", "mix"), ("kdenlive_id", "mix"), INTERNO, ("always_active", 1), ("accepts_blanks", 1), ("sum", 1)] if audio else
                      [("compositing", 0), ("distort", 0), ("rotate_center", 0), ("mlt_service", "qtblend"), ("kdenlive_id", "qtblend"), INTERNO,
                       ("always_active", 1)])
            mezcla += '<transition id="mezcla%d">%s</transition>' % (j, props(pares))
        n_audio = sum(p[1] for p in self.pistas)
        sec = dict(hasAudio=int(n_audio > 0), hasVideo=1, activeTrack=n_audio, tracksCount=len(self.pistas), documentuuid=self.uuid, position=0,
                   scrollPos=0, zoom=5, verticalzoom=1, zonein=0, zoneout=self.total, guides="[]", groups="[]", disablepreview=0,
                   audioTarget=-1, videoTarget=-1)
        if ass:
            sec["subtitlesList"] = json.dumps([{"file": Path(ass).name, "id": 0, "name": "Subtítulos"}], ensure_ascii=False)
            sec["kdenlive:activeSubtitleIndex"] = 0
            maestros += self.filtro("avfilter.subtitles", {"av.filename": str(ass).replace("\\", "/"), "av.alpha": 1}, interno=True)
        o.append('<tractor id="%s" in="%s" out="%s">%s<track producer="black_track"/>%s%s%s</tractor>' % (
            self.uuid, tc(0), fin,
            props([("kdenlive:uuid", self.uuid), ("kdenlive:clipname", self.nombre), ("kdenlive:producer_type", 17), ("kdenlive:id", 3),
                   ("kdenlive:clip_type", 0), ("kdenlive:folderid", 2), ("kdenlive:duration", tc(self.total)), ("kdenlive:maxduration", self.total)]
                  + [("kdenlive:sequenceproperties." + a, b) for a, b in sec.items()]),
            "".join('<track producer="tr%d"/>' % j for j in range(len(self.pistas))), mezcla, maestros))
        entradas = '<entry producer="%s" in="%s" out="%s"/>' % (self.uuid, tc(0), fin)
        for ruta, (_, largo) in self.bandeja.items():
            entradas += '<entry producer="%s" in="%s" out="%s"/>' % (self.productor(ruta, "bandeja"), tc(0), tc(largo - 1))
        doc = dict(version="1.1", kdenliveversion="26.08.3", uuid=self.uuid, activetimeline=self.uuid, opensequences=self.uuid,
                   profile=nombre_perfil(self.ancho, self.alto, self.fps),
                   audioChannels=2, enableproxy=0, generateproxy=0, documentid=str(uuid.uuid4().int % 10 ** 13))
        o.append('<playlist id="main_bin">%s%s</playlist>' % (props(
            [("kdenlive:folder.-1.2", "Secuencias"), ("kdenlive:sequenceFolder", 2)]
            + [("kdenlive:docproperties." + a, b) for a, b in doc.items()] + [("xml_retain", 1)]), entradas))
        o.append('<tractor id="proyecto" in="%s" out="%s">%s<track producer="%s" in="%s" out="%s"/></tractor>'
                 % (tc(0), fin, props([("kdenlive:projectTractor", 1)]), self.uuid, tc(0), fin))
        return o


def convertir(mlt, destino, ass=None):
    """Escribe el .kdenlive del mismo montaje que `mlt`. ass: subtitulos (por defecto, los que lleve el .mlt). Devuelve la ruta."""
    raiz, destino = ET.parse(str(mlt)).getroot(), Path(destino).resolve()
    perfil = raiz.find("profile")
    fps = int(perfil.get("frame_rate_num"))
    linea = raiz.find("tractor[@id='linea_tiempo']")
    p = _Proyecto(destino.stem, int(perfil.get("width")), int(perfil.get("height")), fps, int(linea.get("out")) + 1)

    def pasar(trozos):
        for x in trozos:
            ruta = _props(x["prod"])["resource"]
            x["ruta"] = p.alta(ruta, max(int(x["prod"].get("out")) + 1, x["dentro"] + x["largo"]))
            x["filtros"], x["mudo"], x["fx"] = _filtros(x["prod"]), _props(x["prod"]).get("audio_index") == "-1", []
        return trozos

    def limites(x):
        return x["dentro"], x["dentro"] + x["largo"] - 1

    def alternar(trozos):
        """Si hay cruces, un trozo a cada lado (0 o 1): dos pistas que se solapan."""
        dobles = any(x["entra"] for x in trozos)
        for i, x in enumerate(trozos):
            x["lado"] = i % 2 if dobles else 0
        return trozos

    def poner_audio(nombre, trozos, filtros=()):
        """Una pista por lado, con fundido de entrada y salida en los cruces."""
        for x in trozos:
            a, b = limites(x)
            if x["entra"]:
                x["fx"].append(p.filtro("volume", {"gain": 0, "end": 1}, a, a + x["entra"] - 1, "fadein"))
            if x["sale"]:
                x["fx"].append(p.filtro("volume", {"gain": 1, "end": 0}, b - x["sale"] + 1, b, "fadeout"))
        for lado in (1, 0):
            grupo = [x for x in trozos if x["lado"] == lado]
            if grupo:
                p.pista(nombre + (" 2" if lado else ""), grupo, True, [p.filtro(s, v, 0, p.total - 1) for s, v in filtros])

    video, fx_video = leer_pista(raiz, "principal")
    alternar(pasar(video))
    poner_audio("Sonido de los clips", [
        dict(x, fx=[p.filtro(s, v, *limites(x)) for s, v in x["filtros"] if s == "volume"]) for x in video
        if not x["mudo"] and not x["ruta"].lower().endswith(EXT_FOTO) and sonda(x["ruta"])["tiene_audio"]])
    for pista, nombre in (("pista_voz", "Voz"), ("pista_musica", "Música")):
        trozos, fx = leer_pista(raiz, pista)
        if trozos:
            poner_audio(nombre, alternar(pasar(trozos)), fx)

    maestros = "".join(p.filtro(s, v) for s, v in fx_video if s == "avfilter.lut3d")
    negro = next((v["level"] for s, v in fx_video if s == "brightness"), None)
    for i, x in enumerate(video):
        a, b = limites(x)
        x["fx"] = [p.filtro(s, dict({"distort": 0, "rotate_center": 0} if s == "qtblend" else {}, **v), a, b) for s, v in x["filtros"] if s != "volume"]
        if x["lado"]:  # el de la pista de arriba aparece y desaparece sobre el de abajo
            if x["entra"]:
                x["fx"].append(p.filtro("brightness", {"level": 1, "alpha": "0=0;-1=1"}, a, a + x["entra"] - 1, "fade_from_black"))
            if x["sale"]:
                x["fx"].append(p.filtro("brightness", {"level": 1, "alpha": "0=1;-1=0"}, b - x["sale"] + 1, b, "fade_to_black"))
        if negro and i == len(video) - 1:
            n = min(x["largo"], p.total - int(negro.split("=")[0]))
            x["fx"].append(p.filtro("brightness", {"level": "0=1;-1=0", "alpha": 1}, b - n + 1, b, "fade_to_black"))
    for lado, nombre in enumerate(("Vídeo", "Vídeo 2")):
        grupo = [x for x in video if x["lado"] == lado]
        if grupo:
            p.pista(nombre, grupo)
    if ass is None:
        ass = next((v["av.filename"] for s, v in _filtros(linea) if s == "avfilter.subtitles"), None)
    if ass:
        propio = Path(str(destino) + ".ass")  # Kdenlive busca los subtitulos con este nombre
        if Path(ass).resolve() != propio:
            propio.write_bytes(Path(ass).read_bytes())
        ass = propio
    cuerpo = p.guardar(destino, maestros, ass)
    perfil_txt = ET.tostring(perfil, encoding="unicode").strip()
    destino.write_text('<?xml version="1.0" encoding="utf-8"?>\n<mlt LC_NUMERIC="C" producer="main_bin" version="7.43.0" root=%s>\n%s\n%s\n</mlt>\n'
                       % (quoteattr(str(destino.parent).replace("\\", "/")), perfil_txt, "\n".join(p.prods + cuerpo)), encoding="utf-8")
    return destino


if __name__ == "__main__":
    ap = argparse.ArgumentParser(prog="proyecto_kdenlive")
    ap.add_argument("mlt"), ap.add_argument("destino"), ap.add_argument("--ass")
    x = ap.parse_args()
    print("kdenlive: %s" % convertir(x.mlt, x.destino, x.ass))
