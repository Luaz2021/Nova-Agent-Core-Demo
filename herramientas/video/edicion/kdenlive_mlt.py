"""Proyecto de linea de tiempo (MLT XML) para Kdenlive/melt + EDL.

  python kdenlive_mlt.py PROYECTO.mlt CLIP1 CLIP2 ... [--foto-dur S] [--fundido S] [--edl SALIDA.edl] [--render SALIDA.mp4]
Cada CLIP puede ser "ruta" o "ruta@desde-hasta" (segundos). Admite VIDEOS y FOTOS (jpg/jpeg/png/webp/bmp):
una foto dura --foto-dur segundos (por defecto 3) o lo que diga "foto.jpg@0-2.5" (hasta-desde = 2.5 s).
--fundido S (por defecto 0 = corte directo) hace un fundido encadenado (transicion MLT luma + mezcla de audio) de S segundos
entre cada par de clips; el fundido SOLAPA los clips, asi que duracion total = suma de clips - (n-1)*S.
--relleno auto|recorte|medio|desenfoque|bandas: que hacer cuando el clip no tiene la forma del video. auto (por defecto): en vertical
rellena solo (recorta si se pierde poco, si no fondo desenfocado); en horizontal deja bandas. Por clip: "ruta@2-8#recorte=30"
(medio = agrandado recortando lados + fondo desenfocado; 30 = donde esta lo importante, en % del ancho; 50 = centro), "ruta#desenfoque", "ruta#bandas".
--bpm N ajusta los cortes al pulso de la musica; --foto-zoom P mueve las fotos (zoom lento de P %);
--audio-clips si|no|DB trata el sonido original; la musica se une con cruce al repetirse y se apaga al final.
Nova escribe el .mlt; `melt` renderiza sin ventana; el usuario abre el .mlt en Kdenlive y retoca.
Sin melt instalado, solo se escribe el proyecto.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _comun import ejecutar, ffprobe, melt, sonda  # noqa: E402

EXT_FOTO = (".jpg", ".jpeg", ".png", ".webp", ".bmp")
FOTO_DUR = 3.0
RELLENOS = ("auto", "recorte", "medio", "desenfoque", "bandas")
MEDIO = 1.65  # "medio": el clip se ve este factor mas grande que entero, con fondo desenfocado detras
PERDIDA_MAX_RECORTE = 0.35  # "auto" recorta si se pierde como mucho esta parte de la imagen; si no, desenfoque
MUSICA_CRUCE = 1.0
MUSICA_SALIDA = 2.0


def _frames(seg, fps):
    return int(round(seg * fps))


def es_foto(ruta):
    return Path(str(ruta)).suffix.lower() in EXT_FOTO


def parsear_clip(texto):
    """'ruta' o 'ruta@2.5-8' -> (ruta, desde|None, hasta|None). Admite 'C:\\...' en la ruta."""
    if "@" in texto:
        ruta, _, tr = texto.rpartition("@")
        d, _, h = tr.partition("-")
        return ruta, float(d), float(h)
    return texto, None, None


def separar_relleno(texto):
    """'ruta@2-8#recorte=30' -> ('ruta@2-8', 'recorte', 30.0). Sin sufijo -> (texto, None, 50.0)."""
    m = re.search(r"#(recorte|medio|desenfoque|bandas)(?:=(\d+(?:\.\d+)?))?$", texto)
    if not m:
        return texto, None, 50.0
    foco = float(m.group(2)) if m.group(2) else 50.0
    if not 0 <= foco <= 100:
        raise ValueError("el foco del recorte va de 0 a 100: %s" % texto)
    return texto[:m.start()], m.group(1), foco


def medidas(ruta):
    """(ancho, alto) tal como SE VE: cuenta el giro de los videos de movil y el EXIF de las fotos."""
    if es_foto(ruta):
        from PIL import Image
        with Image.open(str(ruta)) as im:
            w, h = im.size
            return (h, w) if im.getexif().get(274) in (5, 6, 7, 8) else (w, h)
    d = json.loads(ejecutar([ffprobe(), "-v", "error", "-select_streams", "v:0", "-print_format", "json",
                             "-show_streams", ruta]).stdout)["streams"][0]
    w, h = int(d["width"]), int(d["height"])
    n, _, m = str(d.get("sample_aspect_ratio", "1:1")).partition(":")
    if n.isdigit() and m.isdigit() and int(n) and int(m):
        w = int(round(w * int(n) / float(m)))
    giro = next((s["rotation"] for s in d.get("side_data_list", []) if "rotation" in s), 0)
    return (h, w) if int(round(abs(float(giro)))) % 180 == 90 else (w, h)


def elegir_relleno(modo, w, h, ancho, alto):
    """Modo real para un clip de w x h. Devuelve 'recorte', 'medio', 'desenfoque', 'bandas' o None (ya encaja)."""
    if modo not in RELLENOS:
        raise ValueError("relleno desconocido: %s (usa %s)" % (modo, ", ".join(RELLENOS)))
    a, b = w / float(h), ancho / float(alto)
    perdida = 1 - min(a, b) / max(a, b)
    if perdida < 0.005:
        return None
    if modo != "auto":
        return modo
    if alto <= ancho:
        return "bandas"
    return "recorte" if perdida <= PERDIDA_MAX_RECORTE else "desenfoque"


def _filtro(servicio, **props):
    return ('\n    <filter mlt_service="%s">%s</filter>'
            % (servicio, "".join('<property name="%s">%s</property>' % kv for kv in props.items())))


def _rect(cx, cy, w, h, ancho, alto):
    """Rectangulo w x h con el punto (cx, cy) % de la imagen llevado al centro, sin dejar huecos si w,h >= pantalla."""
    x, y = ancho / 2.0 - w * cx / 100.0, alto / 2.0 - h * cy / 100.0
    if w >= ancho:
        x = min(0, max(ancho - w, x))
    if h >= alto:
        y = min(0, max(alto - h, y))
    return "%.2f %.2f %.2f %.2f 1" % (x, y, w, h)


def _area(w, h, ancho, alto):
    """Zona que ocupa el clip en pantalla (centrado), 2 px hacia dentro: su borde suavizado deja una linea negra."""
    w, h = min(w, ancho), min(h, alto)
    mx, my = 2 if w < ancho - 4 else 0, 2 if h < alto - 4 else 0
    return "%d %d %d %d" % (round((ancho - w) / 2.0) + mx, round((alto - h) / 2.0) + my, round(w) - 2 * mx, round(h) - 2 * my)


def filtros_encuadre(modo, foco, w, h, ancho, alto, zoom=0.0, ultimo=0):
    """Filtros MLT de un clip: zoom lento de `zoom` % y relleno (recorte = qtblend, desenfoque = pillar_echo).
    El zoom va ANTES del relleno: al reves qtblend trabaja en el tamano del original y descoloca el fondo."""
    k = (max if modo == "recorte" else min)(ancho / float(w), alto / float(h))
    if modo == "medio":
        k = min(k * MEDIO, max(ancho / float(w), alto / float(h)))
    fw, fh = w * k, h * k
    z = 1 + zoom / 100.0 if ultimo > 0 else 1.0

    def anima(f):
        return f(fw, fh) if z == 1 else "0=%s;%d=%s" % (f(fw, fh), ultimo, f(fw * z, fh * z))

    fuera = ""
    if modo in ("recorte", "medio") or z != 1:
        fuera += _filtro("qtblend", rect=anima(lambda a, b: _rect(foco, 50, a, b, ancho, alto)))
    if modo in ("desenfoque", "medio"):
        fuera += _filtro("pillar_echo", rect=anima(lambda a, b: _area(a, b, ancho, alto)), blur=4)
    return fuera


def ajustar_al_pulso(duraciones, topes, bpm, fundido=0.0):
    """Duraciones (s) para que cada corte (o el centro de cada fundido) caiga en un pulso.
    topes: maximo de cada clip (None en fotos). Nunca pasa del tope ni baja de un pulso."""
    pulso, n, fuera = 60.0 / bpm, len(duraciones), []
    for i, (dur, tope) in enumerate(zip(duraciones, topes)):
        extra = fundido * ((i > 0) + (i < n - 1)) / 2.0
        k = max(1, int(round((dur - extra) / pulso)))
        while tope is not None and k > 1 and k * pulso + extra > tope + 1e-6:
            k -= 1
        nueva = k * pulso + extra
        fuera.append(nueva if tope is None or nueva <= tope + 1e-6 else dur)
    return fuera


def _tramo(ruta, d, h, foto_dur=FOTO_DUR):
    """(desde, hasta, duracion_fuente|None) en segundos. Una foto no tiene duracion propia: dura foto_dur
    (o hasta-desde si se dio 'foto.jpg@0-2.5')."""
    if es_foto(ruta):
        d = 0.0 if d is None else d
        h = d + foto_dur if h is None else h
        return d, h, None
    dur = sonda(str(ruta))["duracion"]
    d = 0.0 if d is None else d
    h = dur if h is None else min(h, dur)
    return d, h, dur


def escribir_mlt(destino, clips, ancho=1280, alto=720, fps=30, foto_dur=FOTO_DUR, fundido=0.0,
                 musica=None, musica_db=-6.0, relleno="auto", foto_zoom=0.0, audio_clips="si",
                 musica_cruce=MUSICA_CRUCE, musica_salida=MUSICA_SALIDA, bpm=None, avisos=None,
                 voz=None, voz_db=0.0, voz_desde=0.0, musica_baja=None, musica_baja_db=-10.0, negro_final=0.0,
                 cube=None, subtitulos=None):
    """Escribe el proyecto MLT. clips = [(ruta, desde|None, hasta|None)]. Devuelve duracion total (s).
    foto_dur: segundos de una foto sin tramo. fundido: segundos de fundido encadenado entre clips (0 = corte).
    musica: pista de audio de fondo opcional (se repite si es mas corta que el video), atenuada musica_db dB; al repetirse
    cruza musica_cruce s y se apaga en los ultimos musica_salida s (0 = en seco).
    Un clip puede llevar un 4o valor (modo de relleno) y un 5o (foco 0-100) que mandan sobre `relleno`.
    y un 6o ('si', 'no' o dB) que manda sobre audio_clips.
    voz: locucion en su propia pista (empieza en voz_desde s). musica_baja: tramos [(ini, fin)] en los que hay voz: ahi la
    musica baja musica_baja_db. negro_final: segundos de fundido a negro al acabar.
    cube: color (.cube) para todo el montaje. subtitulos: .ass o .srt que se pinta encima; van como efectos del proyecto, no quemados.
    audio_clips: 'si', 'no' o dB para el sonido original. avisos: lista donde se apunta lo que conviene mirar."""
    avisos = [] if avisos is None else avisos
    if not clips:
        raise ValueError("sin clips")
    if fundido < 0 or foto_dur <= 0:
        raise ValueError("fundido y foto_dur deben ser positivos")
    f = _frames(fundido, fps)
    n = len(clips)
    if relleno not in RELLENOS:
        raise ValueError("relleno desconocido: %s" % relleno)
    if min(foto_zoom, musica_cruce, musica_salida) < 0 or (bpm is not None and bpm <= 0):
        raise ValueError("foto_zoom, musica_cruce, musica_salida y bpm deben ser positivos")
    if bpm:
        clips = clips_al_pulso(clips, bpm, fundido, foto_dur)
    info, filtros = [], []  # info por clip: (ruta absoluta, foto?, a, b, fin_fuente)
    for i, clip in enumerate(clips):
        ruta, d, h = clip[:3]
        p = Path(ruta).resolve()
        if not p.exists():
            raise FileNotFoundError(str(p))
        foto = es_foto(p)
        d, h, dur = _tramo(p, d, h, foto_dur)
        if h <= d:
            raise ValueError("tramo vacio en %s" % ruta)
        if foto:
            a, b = 0, max(0, _frames(h - d, fps) - 1)
            fin = b
        else:
            fin = _frames(dur, fps) - 1
            a, b = _frames(d, fps), max(_frames(d, fps), _frames(h, fps) - 1)
        info.append((p, foto, a, b, fin))
        w0, h0 = medidas(p)
        foco = clip[4] if len(clip) > 4 else 50.0
        modo = elegir_relleno((clip[3] if len(clip) > 3 else None) or relleno, w0, h0, ancho, alto)
        filtros.append(filtros_encuadre(modo, foco, w0, h0, ancho, alto, foto_zoom if foto else 0.0, b))
        if modo:
            avisos.append("%s (%dx%d) -> %s%s" % (p.name, w0, h0, modo, " (quedan bandas negras)" if modo == "bandas" else ""))
    for i, (p, foto, a, b, fin) in enumerate(info):
        largo, necesita = b - a + 1, f * ((i > 0) + (i < n - 1))
        if f and largo < necesita + 1:
            raise ValueError("el fundido (%.2f s) es demasiado largo para %s (%.2f s)" % (fundido, p.name, largo / float(fps)))

    sonidos = [str(c[5]) if len(c) > 5 and c[5] is not None else str(audio_clips) for c in clips]
    prods, entradas, total = [], [], 0

    def producer(pid, i):
        p, foto, a, b, fin = info[i]
        extra = '\n    <property name="length">%d</property>' % (b + 1) if foto else ""
        if not foto and sonidos[i] == "no":
            extra += '\n    <property name="audio_index">-1</property>'
        elif not foto and sonidos[i] != "si":
            extra += _filtro("volume", level="%.1f" % float(sonidos[i]))
        extra += filtros[i]
        return ('  <producer id="%s" in="0" out="%d">\n    <property name="resource">%s</property>%s\n  </producer>'
                % (pid, fin, escape(str(p)), extra))

    for i, (p, foto, a, b, fin) in enumerate(info):
        prods.append(producer("clip%d" % i, i))
        ini = a + (f if i > 0 else 0)
        fin_cuerpo = b - (f if i < n - 1 else 0)
        entradas.append('    <entry producer="clip%d" in="%d" out="%d"/>' % (i, ini, fin_cuerpo))
        total += fin_cuerpo - ini + 1
        if f and i < n - 1:  # fundido entre el clip i (sus ultimos f fotogramas) y el i+1 (sus primeros f)
            q = info[i + 1]
            prods.append(producer("clip%d_sale" % i, i))
            prods.append(producer("clip%d_entra" % (i + 1), i + 1))
            prods.append(
                '  <tractor id="mezcla%d" in="0" out="%d">\n'
                '    <track producer="clip%d_sale" in="%d" out="%d"/>\n'
                '    <track producer="clip%d_entra" in="%d" out="%d"/>\n'
                '    <transition mlt_service="luma" in="0" out="%d" a_track="0" b_track="1"/>\n'
                '    <transition mlt_service="mix" in="0" out="%d" a_track="0" b_track="1">'
                '<property name="start">0</property><property name="end">1</property></transition>\n'
                '  </tractor>' % (i, f - 1, i, b - f + 1, b, i + 1, q[2], q[2] + f - 1, f - 1, f - 1))
            entradas.append('    <entry producer="mezcla%d" in="0" out="%d"/>' % (i, f - 1))
            total += f
    extra_pistas, extra_tracks = "", ""
    if musica:
        mp = Path(musica).resolve()
        if not mp.exists():
            raise FileNotFoundError(str(mp))
        mdur = sonda(str(mp))["duracion"]
        mlen = max(1, _frames(mdur, fps))
        xml_musica = ('  <producer id="%%s" in="0" out="%d">\n    <property name="resource">%s</property>\n  </producer>'
                      % (mlen - 1, escape(str(mp))))
        prods.append(xml_musica % "musica_src")
        cruce = musica_cruce
        if bpm and cruce:  # cruce de pulsos enteros: la repeticion no pierde el ritmo
            cruce = max(1, round(cruce * bpm / 60.0)) * 60.0 / bpm
        c = min(_frames(cruce, fps), (mlen - 1) // 2)
        m_ent, puesto, vuelta = [], 0, 0
        while puesto < total:
            ini = c if vuelta else 0
            ultima = total - puesto <= mlen - ini
            fin_m = ini + total - puesto - 1 if ultima else mlen - 1 - c
            m_ent.append('    <entry producer="musica_src" in="%d" out="%d"/>' % (ini, fin_m))
            puesto += fin_m - ini + 1
            if ultima or puesto >= total:
                break
            if c:
                largo = min(c, total - puesto)
                prods.append(xml_musica % ("musica_sale%d" % vuelta))
                prods.append(xml_musica % ("musica_entra%d" % vuelta))
                prods.append('  <tractor id="musica_cruce%d" in="0" out="%d">\n'
                             '    <track producer="musica_sale%d" in="%d" out="%d"/>\n'
                             '    <track producer="musica_entra%d" in="0" out="%d"/>\n'
                             '    <transition mlt_service="mix" in="0" out="%d" a_track="0" b_track="1">'
                             '<property name="start">0</property><property name="end">1</property></transition>\n'
                             '  </tractor>' % (vuelta, c - 1, vuelta, mlen - c, mlen - 1, vuelta, c - 1, c - 1))
                m_ent.append('    <entry producer="musica_cruce%d" in="0" out="%d"/>' % (vuelta, largo - 1))
                puesto += largo
            vuelta += 1
        filtro_vol = ('\n    <filter mlt_service="volume"><property name="level">%.1f</property></filter>' % musica_db
                      if musica_db else "")
        s_f = min(_frames(musica_salida, fps), total - 1)
        if s_f > 0:  # rampa lineal de amplitud escrita en dB
            t0 = total - 1 - s_f
            # in/out obligatorios: sin ellos melt no anima el nivel en una playlist
            filtro_vol += _filtro('volume" in="0" out="%d' % (total - 1), level=";".join(
                "%d=%s" % (t0 + round(s_f * q), db) for q, db in ((0, 0), (.25, -2.5), (.5, -6), (.75, -12), (.9, -20), (1, -60))))
        if musica_baja:
            filtro_vol += _filtro('volume" in="0" out="%d' % (total - 1),
                                  level=nivel_bajo_voz(musica_baja, total, fps, musica_baja_db, apagado=s_f))
        con_audio = [x[0].name for x, son in zip(info, sonidos) if not x[1] and son == "si" and sonda(str(x[0]))["tiene_audio"]]
        if con_audio:
            avisos.append("suena el audio original de %s ENCIMA de la musica: si no es voz o ambiente util, --audio-clips no (o -18)"
                          % ", ".join(sorted(set(con_audio))))
        extra_pistas = '\n  <playlist id="pista_musica">\n%s%s\n  </playlist>' % ("\n".join(m_ent), filtro_vol)
        extra_tracks = ('\n    <track producer="pista_musica" hide="video"/>'
                        '\n    <transition mlt_service="mix" in="0" out="%d" a_track="0" b_track="1" sum="1"/>' % (total - 1))
    if voz:
        vp = Path(voz).resolve()
        if not vp.exists():
            raise FileNotFoundError(str(vp))
        v0 = _frames(voz_desde, fps)
        vlen = min(_frames(sonda(str(vp))["duracion"], fps), total - v0)
        if vlen < 1:
            raise ValueError("la voz empieza despues del final del video")
        prods.append('  <producer id="voz_src" in="0" out="%d">\n    <property name="resource">%s</property>\n  </producer>'
                     % (vlen - 1, escape(str(vp))))
        extra_pistas += ('\n  <playlist id="pista_voz">%s\n    <entry producer="voz_src" in="0" out="%d"/>%s\n  </playlist>'
                         % ('\n    <blank length="%d"/>' % v0 if v0 else "", vlen - 1,
                            _filtro("volume", level="%.1f" % voz_db) if voz_db else ""))
        extra_tracks += ('\n    <track producer="pista_voz" hide="video"/>'
                         '\n    <transition mlt_service="mix" in="0" out="%d" a_track="0" b_track="%d" sum="1"/>'
                         % (total - 1, 2 if musica else 1))
    for q in (cube, subtitulos):
        if q and not Path(q).exists():
            raise FileNotFoundError(str(q))
    if cube:  # antes del fundido a negro: si no, el color ensucia el negro
        entradas.append(_filtro("avfilter.lut3d", **{"av.file": escape(Path(cube).resolve().as_posix())}).lstrip("\n"))
    if subtitulos:  # en la linea de tiempo entera: por encima de todo
        extra_tracks += _filtro("avfilter.subtitles", **{"av.filename": escape(Path(subtitulos).resolve().as_posix())})
    if negro_final:
        nf = min(_frames(negro_final, fps), total - 1)
        entradas.append(_filtro('brightness" in="0" out="%d' % (total - 1),
                                level="%d=1;%d=0" % (total - 1 - nf, total - 1)).lstrip("\n"))
    xml = ('<?xml version="1.0" encoding="utf-8"?>\n<mlt LC_NUMERIC="C" version="7.0.0">\n'
           '  <profile description=%s width="%d" height="%d" progressive="1" sample_aspect_num="1" '
           'sample_aspect_den="1" display_aspect_num="%d" display_aspect_den="%d" frame_rate_num="%d" '
           'frame_rate_den="1" colorspace="709"/>\n%s\n  <playlist id="principal">\n%s\n  </playlist>%s\n'
           '  <tractor id="linea_tiempo" in="0" out="%d">\n    <track producer="principal"/>%s\n  </tractor>\n</mlt>\n'
           % (quoteattr("nova %dx%d %dfps" % (ancho, alto, fps)), ancho, alto, ancho // _mcd(ancho, alto),
              alto // _mcd(ancho, alto), fps, "\n".join(prods), "\n".join(entradas), extra_pistas, total - 1, extra_tracks))
    Path(destino).write_text(xml, encoding="utf-8")
    return total / float(fps)


def nivel_bajo_voz(tramos, total, fps, db, rampa=0.3, hueco=0.8, apagado=0):
    """Nivel animado de la musica: `db` mientras hay voz, 0 el resto, con rampas. Junta tramos separados menos de `hueco` s.
    Si la voz acaba durante el apagado final (ultimos `apagado` fotogramas) la musica ya no vuelve a subir: se oiria un bulto."""
    juntos = []
    for a, b in sorted(tramos):
        if juntos and a - juntos[-1][1] < hueco:
            juntos[-1][1] = max(juntos[-1][1], b)
        else:
            juntos.append([a, b])
    puntos = {}
    for a, b in juntos:
        se_apaga = apagado and _frames(b + rampa, fps) > total - 1 - apagado
        for t, v in ((a - rampa, 0), (a, db), (b, db)) + (() if se_apaga else ((b + rampa, 0),)):
            f = max(0, min(total - 1, _frames(t, fps)))
            puntos[f] = min(v, puntos.get(f, 0))
    return ";".join("%d=%g" % kv for kv in sorted(puntos.items()))


def clips_al_pulso(clips, bpm, fundido=0.0, foto_dur=FOTO_DUR):
    """Los mismos clips con el final movido para que los cortes caigan en el pulso (ver ajustar_al_pulso)."""
    tramos = [_tramo(c[0], c[1], c[2], foto_dur) for c in clips]
    nuevas = ajustar_al_pulso([h - d for d, h, _ in tramos], [None if f is None else f - d for d, _, f in tramos], bpm, fundido)
    return [(c[0], d, d + n) + tuple(c[3:]) for c, (d, _, _), n in zip(clips, tramos, nuevas)]


def _mcd(a, b):
    while b:
        a, b = b, a % b
    return a


def _tc(seg, fps):
    f = _frames(seg, fps)
    return "%02d:%02d:%02d:%02d" % (f // (fps * 3600), f // (fps * 60) % 60, f // fps % 60, f % fps)


def escribir_edl(destino, clips, fps=30, titulo="NOVA", foto_dur=FOTO_DUR):
    """Lista de cortes CMX3600 (la abren DaVinci, Premiere, Kdenlive...). Sin fundidos (la EDL va a corte)."""
    lin, t = ["TITLE: %s" % titulo, "FCM: NON-DROP FRAME", ""], 0.0
    for i, clip in enumerate(clips, start=1):
        ruta, d, h = clip[:3]
        d, h, _ = _tramo(ruta, d, h, foto_dur)
        lin.append("%03d  AX       V     C        %s %s %s %s" % (i, _tc(d, fps), _tc(h, fps), _tc(t, fps), _tc(t + h - d, fps)))
        lin.append("* FROM CLIP NAME: %s" % Path(ruta).name)
        t += h - d
    Path(destino).write_text("\n".join(lin) + "\n", encoding="utf-8")
    return destino


def renderizar(mlt, salida, crf=20):
    """Renderiza con melt sin ventana. Devuelve ruta o lanza RuntimeError si no hay melt."""
    m = melt()
    if not m:
        raise RuntimeError("melt no esta instalado (winget install --id KDE.Kdenlive -e)")
    p = subprocess.run([m, str(mlt), "-consumer", "avformat:%s" % salida, "vcodec=libx264", "acodec=aac",
                        "crf=%d" % crf, "preset=fast", "pix_fmt=yuv420p"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if p.returncode != 0 or not Path(salida).exists():
        raise RuntimeError("melt fallo: %s" % (p.stderr or p.stdout)[-1500:])
    return salida


def main(argv):
    ap = argparse.ArgumentParser(prog="kdenlive_mlt")
    ap.add_argument("proyecto"), ap.add_argument("clips", nargs="+")
    ap.add_argument("--edl"), ap.add_argument("--render")
    ap.add_argument("--foto-dur", type=float, default=FOTO_DUR, help="segundos por foto (3 por defecto)")
    ap.add_argument("--fundido", type=float, default=0.0, help="segundos de fundido entre clips (0 = corte)")
    ap.add_argument("--res", default="1280x720", help="resolucion WxH (ej. 1080x1920)")
    ap.add_argument("--fps", type=int, default=30, help="fotogramas por segundo (30 por defecto)")
    ap.add_argument("--musica", help="pista de audio de fondo opcional (se repite si hace falta)")
    ap.add_argument("--musica-db", type=float, default=-6.0, help="ajuste en dB de la musica de fondo (-6 por defecto)")
    ap.add_argument("--relleno", choices=RELLENOS, default="auto",
                    help="clips con otra forma: auto (en vertical rellena solo), recorte, medio, desenfoque o bandas")
    ap.add_argument("--foto-zoom", type=float, default=0.0, help="zoom lento en las fotos, en %% (6 va bien; 0 = quietas)")
    ap.add_argument("--bpm", type=float, help="pulso de la musica: los cortes caen en el (cambia un poco las duraciones)")
    ap.add_argument("--audio-clips", default="si", help="sonido original de los clips: si, no o dB (ej. -18)")
    ap.add_argument("--musica-cruce", type=float, default=MUSICA_CRUCE, help="segundos de cruce al repetir la musica")
    ap.add_argument("--musica-salida", type=float, default=MUSICA_SALIDA, help="segundos de apagado final (0 = en seco)")
    x = ap.parse_args(argv)
    if x.audio_clips not in ("si", "no"):
        try:
            float(x.audio_clips)
        except ValueError:
            ap.error("--audio-clips: si, no o un numero de dB")
    ancho, alto = [int(v) for v in x.res.lower().split("x")]
    clips, avisos = [], []
    for texto in x.clips:
        resto, modo, foco = separar_relleno(texto)
        clips.append(parsear_clip(resto) + (modo, foco))
    if x.bpm:
        clips = clips_al_pulso(clips, x.bpm, x.fundido, x.foto_dur)
    dur = escribir_mlt(x.proyecto, clips, ancho=ancho, alto=alto, fps=x.fps, foto_dur=x.foto_dur,
                       fundido=x.fundido, musica=x.musica, musica_db=x.musica_db, relleno=x.relleno,
                       foto_zoom=x.foto_zoom, audio_clips=x.audio_clips, musica_cruce=x.musica_cruce,
                       musica_salida=x.musica_salida, bpm=x.bpm, avisos=avisos)
    print("proyecto: %s (%.2f s)" % (x.proyecto, dur))
    for a in avisos:
        print("aviso: %s" % a)
    if x.edl:
        print("edl: %s" % escribir_edl(x.edl, clips, fps=x.fps, foto_dur=x.foto_dur))
    if x.render:
        print("render: %s" % renderizar(x.proyecto, x.render))


if __name__ == "__main__":
    main(sys.argv[1:])
