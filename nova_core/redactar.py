"""Redactor de documentos de Nova por TIPOS (sustituye a redactor.py). Formal y sin colores.

Tipos:  python redactar.py tipos                 (lista y ejemplo de guion:  python redactar.py tipos presupuesto)

Datos (presupuesto, solicitud_presupuesto, contrato, autorizacion): sin IA, cuentas y texto fijo hechos por el codigo.
    python redactar.py nuevo --tipo presupuesto --guion guion.json --carpeta solar_iquitos
    (autorizacion = autorizacion y reglas de enfrentamiento para pruebas de seguridad; ejemplo: tipos autorizacion)

    Legales y de proyecto (22/12/2026): factura, aviso_legal, encargo_tratamiento, nda, acta_aceptacion, requisitos, sla,
    sow, orden_cambio, informe_pentest, plan_pruebas, runbook, changelog, api y adr.

DATOS INVENTADOS (22/12/2026): los tipos con "exige_dado" necesitan "dado" en el guion (o --dado): lo que ha escrito el
usuario TAL CUAL y/o rutas de sus archivos. Todo importe, fecha, porcentaje, NIF, nombre... que no este ahi ni en "datos"
con fuente sale como [PENDIENTE: ...] y se lista en revision.md. No se rellena nada.

Redaccion (proyecto, academico, tesis, informe, doc_software): borrador por secciones -> corriges -> exportas.
    python redactar.py nuevo     --tipo tesis --guion guion.json --carpeta tfg
    python redactar.py revisar   --carpeta tfg
    python redactar.py rehacer   --carpeta tfg --seccion 3 --nota "mas corta y con el ejemplo de Iquitos"
    python redactar.py bloquear  --carpeta tfg --seccion 1,2      (o --seccion todas)
    python redactar.py exportar  --carpeta tfg [--formatos docx,pdf]      (crea <nombre>_vN: nunca sobrescribe)

Memorias academicas (17/12/2026): cada cifra o fecha va en "datos" del guion con su "fuente"; las dudas del modelo salen
como comentarios de Word ([DUDA: ...]); con [PENDIENTE] no se exporta salvo --forzar; la declaracion de IA la genera
el programa (secciones "literal" = equipo, "puntos" = borrador de IA) y el indice se rellena con Word antes del PDF.

--carpeta con un nombre suelto = <documentos>/<nombre> (la carpeta documentos de tu NOVA_TRABAJO, si lo pusiste; si no, antigravity/documentos_generados).
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from redaccion import (  # noqa: E402
    base,
    borrador,
    calidad,
    datos,
    enunciado,
    excel,
    inventados,
    logica,
    ortografia,
    word,
)

GUION, BORRADOR = "guion.json", "borrador.md"
# Documentos de datos por secciones: tipo -> (modulo, funcion). Cada funcion devuelve (secciones, faltan).
POR_SECCIONES = {
    "aviso_legal": ("legales", "aviso_legal"), "encargo_tratamiento": ("legales", "encargo"), "nda": ("legales", "nda"),
    "acta_aceptacion": ("proyectos", "acta"), "requisitos": ("proyectos", "requisitos"), "sla": ("proyectos", "sla"),
    "sow": ("proyectos", "sow"), "orden_cambio": ("proyectos", "orden_cambio"),
    "informe_pentest": ("proyectos", "informe_pentest"), "plan_pruebas": ("proyectos", "plan_pruebas"),
    "runbook": ("proyectos", "runbook"), "changelog": ("proyectos", "changelog"), "api": ("proyectos", "api"),
    "adr": ("proyectos", "adr"),
}


def _secciones_datos(guion: dict) -> tuple[list[dict], list[str]]:
    import importlib

    modulo, funcion = POR_SECCIONES[guion["tipo"]]
    return getattr(importlib.import_module(f"redaccion.{modulo}"), funcion)(guion)


def _quitar_inventados(carpeta: Path, guion: dict, ficha: dict, forzar: bool = False) -> dict | None:
    """Guion sin los datos que no constan en lo dado (None = no se puede exportar). El guion.json no se toca."""
    if not ficha.get("exige_dado"):
        return guion
    motivo = inventados.falta_dado(guion, ficha)
    if motivo and not forzar:
        print(f"[NO EXPORTADO] {motivo}")
        return None
    avisos = [f"NIF con letra o dígito de control que no cuadra, compruébalo: {x}" for x in inventados.nifs_dudosos(guion)]
    if motivo:
        print(f"[aviso] FORZADO sin comprobar los datos. {motivo}")
        quitado = []
    else:
        guion, quitado = inventados.limpiar_guion(guion, inventados.Dado(inventados.texto_dado(guion, carpeta)))
    lineas = [f"{q['campo']}: «{q['valor'][:80]}» ({q['tipo']}) no consta en lo que ha dado el usuario" for q in quitado]
    for x in lineas:
        print(f"[INVENTADO] {x} -> sale como [PENDIENTE]. Pregúntaselo; si es suyo, añade sus palabras a \"dado\".")
    for a in avisos:
        print(f"[aviso] {a}")
    _informe(carpeta, [f"[INVENTADO] {x}" for x in lineas], avisos)
    return guion


def _estricto_dado(guion: dict, ficha: dict) -> bool:
    return bool(guion.get("dado") or ficha.get("exige_dado"))


def _fuentes(carpeta: Path, guion: dict, ficha: dict | None = None) -> str:
    """Todo lo que cuenta como 'dato dado'. Con "datos_con_fuente" en la ficha (memorias academicas, 17/12) solo valen los
    datos CON fuente, los textos literales del equipo, el enunciado y las referencias: ni el contexto ni los puntos,
    que los escribe Nova (asi se colo en una memoria el "semaforo de 4 niveles" y los sprints con fechas)."""
    ficha = ficha or {}
    estricto = ficha.get("datos_con_fuente", False)
    partes = [
        guion.get("titulo", ""),
        guion.get("subtitulo", ""),
        json.dumps({k: guion.get(k) for k in ("autor", "autores", "tutor", "fecha", "lugar", "ciclo")},
                   ensure_ascii=False),
        calidad.texto_datos(guion, solo_con_fuente=estricto),
        "\n".join(guion.get("referencias", [])),
    ]
    if _estricto_dado(guion, ficha):  # 22/12: contexto, puntos y literales los escribe Nova; manda lo dado
        partes[0] = partes[1] = partes[2] = ""
        partes.append(inventados.texto_dado(guion, carpeta))
    elif not estricto:
        partes.append(str(guion.get("contexto", "")))
        partes += [p for s in guion.get("secciones", []) for p in s.get("puntos", [])]
    if not _estricto_dado(guion, ficha):
        partes += [s["literal"] for s in guion.get("secciones", []) if s.get("literal")]
    if ficha.get("declaracion_ia"):
        partes.append(borrador.declaracion_ia(guion, ficha))
    partes.append(enunciado.texto_guardado(carpeta))
    return "\n".join(partes)


def revision_final(
    secciones: list[dict],
    fuentes: str,
    reqs: list[dict] | None,
    con_logica: bool,
    cifras: bool = True,
) -> tuple[list[str], list[str]]:
    """Los filtros de antes de entregar: calidad (tildes, cifras, humano), ortografia de Word y logica de Qwen."""
    bloqueos, avisos = calidad.revisar(secciones, fuentes, cifras=cifras)
    texto = "\n\n".join(f"{s['titulo']}\n{s['cuerpo']}" for s in secciones)
    malas, gramatica = ortografia.revisar_texto(texto, extra=fuentes)
    if malas:
        bloqueos.append(
            f"[ORTOGRAFÍA] {len(malas)} palabra(s) mal escrita(s): {', '.join(malas[:15])}. "
            "Si alguna está bien (nombre propio, término técnico), añádela a redaccion/diccionario.txt."
        )
    avisos += [f"[GRAMÁTICA] Revisa: «{g}»" for g in gramatica[:10]]
    if con_logica:
        print(
            "[*] Revisión de lógica con Qwen en local (puede tardar un minuto)...",
            flush=True,
        )
        avisos += logica.revisar(texto, reqs)
    return bloqueos, avisos


def _informe(carpeta: Path, bloqueos: list[str], avisos: list[str]) -> None:
    lineas = [
        "# Revisión final",
        "",
        f"Bloqueos: {len(bloqueos)} · Avisos: {len(avisos)}",
        "",
    ]
    lineas += [f"- [BLOQUEO] {b}" for b in bloqueos] + [f"- {a}" for a in avisos]
    (carpeta / "revision.md").write_text("\n".join(lineas) + "\n", encoding="utf-8")


def _control(
    carpeta: Path, guion: dict, ficha: dict, forzar: bool, con_logica: bool = False
) -> bool:
    """Revision final + cobertura del enunciado. True = se puede exportar."""
    secciones = borrador.leer(carpeta / BORRADOR)
    reqs = enunciado.cargar(carpeta)[0] if ficha.get("enunciado") else None
    refs_guion = [{"titulo": "Referencias (guion)", "cuerpo": "\n".join(guion.get("referencias", []))}]
    bloqueos, avisos = revision_final(
        secciones + (refs_guion if guion.get("referencias") else []),
        _fuentes(carpeta, guion, ficha), reqs, con_logica,
    )
    # 22/12: nombres, NIF, correos, fechas e importes que no constan, y relleno tipico (la revision de cifras no lo veia)
    if not ficha.get("codigo"):
        dado = inventados.Dado(_fuentes(carpeta, guion, ficha))
        estricto = _estricto_dado(guion, ficha)
        for s in secciones:
            if s["titulo"].strip().lower().startswith(("referencias", "bibliograf")):
                continue
            hallados = inventados.buscar(s["cuerpo"], dado, cifras=False)
            graves = [h for h in hallados if estricto or "relleno" in h[1] or h[1] in ("NIF", "cuenta bancaria")]
            for destino, lista in ((bloqueos, graves), (avisos, [h for h in hallados if h not in graves])):
                if lista:
                    destino.append(f"[INVENTADO] '{s['titulo'][:50]}': {', '.join(f'{v} ({t})' for v, t in lista[:8])} no consta "
                                   "en lo dado. Pregúntaselo al usuario; si es suyo, va en \"dado\" o en \"datos\" con su fuente.")
    if motivo := inventados.falta_dado(guion, ficha):
        bloqueos.append(f"[DADO] {motivo}")
    # 17/12: cada dato con su fuente (bloquea en memorias academicas; aviso en el resto)
    b_datos, a_datos = calidad.datos_sin_fuente(guion, carpeta)
    if ficha.get("datos_con_fuente"):
        bloqueos += b_datos
    else:
        avisos += b_datos
    avisos += a_datos
    # 17/12: con [PENDIENTE] no se entrega (las dudas van como [DUDA: ...] -> comentario de Word)
    texto_md = "\n".join(s["cuerpo"] for s in secciones)
    if ficha.get("declaracion_ia"):
        texto_md += "\n" + borrador.declaracion_ia(guion, ficha)
    if pend := base.pendientes(texto_md):
        bloqueos.append(
            f"[PENDIENTE] Quedan {len(pend)} en el borrador: {'; '.join(pend[:5])}. Rellénalos o pásalos a "
            "[DUDA: ...] (sale como comentario de Word)."
        )
    if ficha.get("declaracion_ia"):  # la declaración dice que el equipo revisó lo que hizo la IA
        literales = {s["id"] for s in borrador.secciones_del_guion(guion, ficha) if s.get("literal")}
        sin_revisar = [s["titulo"] for s in secciones if s["estado"] != "bloqueada" and s["id"] not in literales]
        if sin_revisar:
            bloqueos.append(
                f"[IA] La declaración de IA dirá que revisasteis estos apartados y siguen sin bloquear: "
                f"{', '.join(sin_revisar[:6])}. Revísalos con el usuario y: redactar.py bloquear --seccion N."
            )
    if ficha.get("enunciado"):
        faltan, avisos_enunciado = enunciado.cobertura(carpeta, guion)
        bloqueos += faltan
        avisos += avisos_enunciado
    _informe(carpeta, bloqueos, avisos)
    for a in avisos:
        print(f"[aviso] {a}")
    for b in bloqueos:
        print(f"[BLOQUEO] {b}")
    if bloqueos and not forzar:
        print(
            f"[NO EXPORTADO] {len(bloqueos)} bloqueos. Corrige el borrador (o rehacer --nota) y vuelve a exportar. "
            "Solo si el usuario lo pide: exportar --forzar."
        )
        return False
    return True


def _ids(texto: str | None) -> list[int] | None:
    if not texto or texto == "todas":
        return None
    return [int(x) for x in texto.replace(" ", "").split(",") if x]


def _cargar(carpeta: Path) -> tuple[dict, dict]:
    ruta = carpeta / GUION
    if not ruta.exists():
        raise SystemExit(
            f"[error] No hay {GUION} en {carpeta}. Empieza con: redactar.py nuevo --tipo ... --guion ..."
        )
    guion = json.loads(ruta.read_text(encoding="utf-8"))
    return guion, base.cargar_ficha(guion["tipo"])


def _formatos(args, ficha: dict) -> list[str]:
    return [
        f.strip().lower()
        for f in (args.formatos.split(",") if args.formatos else ficha["formatos"])
    ]


def _faltan_obligatorios(guion: dict, ficha: dict) -> list[str]:
    faltan = []
    for campo in ficha.get("obligatorio", []):
        valor = guion
        for parte in campo.split("."):
            valor = valor.get(parte) if isinstance(valor, dict) else None
        if not valor:
            faltan.append(campo)
    return faltan


def exportar(
    carpeta: Path, guion: dict, ficha: dict, formatos: list[str]
) -> list[Path]:
    if guion.get("tipo") == "autorizacion" and not (guion.get("archivo") or guion.get("titulo")):
        from redaccion import autorizacion  # 15/12: que el archivo no se llame "documento"

        nombre = base.nombre_archivo({"titulo": autorizacion.TITULO_DEFECTO})
    elif guion.get("tipo") == "anteproyecto":  # "archivo" es el .md de origen: el nombre sale del título
        nombre = base.nombre_archivo({"titulo": guion.get("titulo") or "Anteproyecto"})
    else:
        nombre = base.nombre_archivo(guion)
    nombre = _version_libre(carpeta, nombre)  # 17/12: <nombre>_vN, nunca se sobrescribe una entrega
    hechos: list[Path] = []
    quiere_word = "docx" in formatos or "pdf" in formatos
    docx = carpeta / f"{nombre}.docx"
    if guion["tipo"] in POR_SECCIONES:
        from redaccion import campos

        secciones, pendientes = _secciones_datos(guion)
        for falta in pendientes:
            print(f"[PENDIENTE] {falta}")
        if ficha.get("legal"):
            print("[aviso] MODELO ORIENTATIVO: que lo revise un profesional antes de usarlo con un cliente.")
        if quiere_word:
            campos.a_docx(guion, guion["tipo"], secciones, docx)
            hechos.append(docx)
        if "md" in formatos:
            campos.a_md(guion, guion["tipo"], secciones, carpeta / f"{nombre}.md")
            hechos.append(carpeta / f"{nombre}.md")
    elif ficha["clase"] == "datos":
        if quiere_word:
            if guion["tipo"] == "factura":  # 22/12: factura completa (RD 1619/2012, art. 6), sin IA
                from redaccion import factura

                constructor = factura.factura_docx
                print(f"[aviso] {factura.ESTADO_FISCAL}")
                print("[aviso] Que la revise tu asesor. Si la operación se hizo otro día, añade \"fecha_operacion\".")
            elif guion["tipo"] == "contrato":  # 30/11 (D6): contrato de prestacion de servicios, sin IA
                from redaccion import contrato

                constructor = contrato.contrato_docx
                print("[aviso] Contrato = MODELO ORIENTATIVO. Si el importe o el riesgo lo merecen, revisalo con un abogado.")
            elif guion["tipo"] == "autorizacion":  # 15/12 (Claude): autorizacion de pruebas de seguridad, sin IA
                from redaccion import autorizacion

                constructor = autorizacion.autorizacion_docx
                print("[aviso] Autorización = documento interno; revisa el alcance con el titular antes de firmar.")
            elif guion["tipo"] == "anteproyecto":  # 19/12 (Claude): anteproyecto desde docs/ANTEPROYECTO.md, sin IA
                from redaccion import anteproyecto

                constructor = anteproyecto.anteproyecto_docx
                print("[aviso] Anteproyecto: exporta lo que diga docs/ANTEPROYECTO.md; compruébalo antes con anteproyecto.py comprobar.")
            else:
                constructor = (
                    datos.presupuesto_docx
                    if guion["tipo"] == "presupuesto"
                    else datos.solicitud_docx
                )
            pendientes = constructor(guion, docx)
            for falta in pendientes or []:
                print(f"[PENDIENTE] {falta}")
            hechos.append(docx)
        if "xlsx" in formatos and guion["tipo"] == "presupuesto":
            datos.presupuesto_xlsx(guion, carpeta / f"{nombre}.xlsx")
            hechos.append(carpeta / f"{nombre}.xlsx")
        if "txt" in formatos and guion["tipo"] == "solicitud_presupuesto":
            (carpeta / f"{nombre}_correo.txt").write_text(
                datos.solicitud_correo(guion), encoding="utf-8"
            )
            hechos.append(carpeta / f"{nombre}_correo.txt")
    else:
        secciones = borrador.leer(carpeta / BORRADOR)
        if quiere_word:
            borrador.a_word(guion, ficha, secciones, docx)
            hechos.append(docx)
            if "pdf" not in formatos and not word.actualizar_campos(docx):
                print("[aviso] Sin Word: el índice se rellenará al abrir el .docx (Word preguntará si actualiza campos).")
        if "md" in formatos:
            borrador.a_markdown(guion, secciones, carpeta / f"{nombre}.md")
            hechos.append(carpeta / f"{nombre}.md")
        if "gamma" in formatos:
            from redaccion import gamma

            hechos += gamma.generar(guion, secciones, carpeta, nombre)
    if "pdf" in formatos:
        pdf = word.a_pdf(docx)
        if pdf:
            hechos.append(pdf)
        else:
            print(
                "[aviso] No se pudo crear el PDF (ni Word ni LibreOffice). Queda el .docx."
            )
    return hechos


def _version_libre(carpeta: Path, nombre: str) -> str:
    """Siguiente <nombre>_vN libre (mira docx, pdf, md, xlsx, txt y pptx)."""
    usadas = [
        int(m.group(1))
        for f in carpeta.glob(f"{nombre}_v*.*")
        if (m := re.fullmatch(re.escape(nombre) + r"_v(\d+)(?:_correo)?", f.stem))
    ]
    return f"{nombre}_v{max(usadas, default=0) + 1}"


def cmd_tipos(args) -> None:
    tipos = base.listar_tipos()
    if args.tipo:
        ficha = base.cargar_ficha(args.tipo)
        print(f"{ficha['nombre']}: {ficha['descripcion']}\n")
        if ficha.get("ejemplo"):
            print(
                "Guion de ejemplo:\n"
                + json.dumps(ficha["ejemplo"], ensure_ascii=False, indent=2)
            )
        else:
            ejemplo = {
                "tipo": args.tipo,
                "titulo": "...",
                "autor": "...",
                "fecha": "...",
                "contexto": "datos verdaderos que la IA debe usar tal cual",
                "secciones": [
                    {"titulo": "...", "puntos": ["..."]},
                    {"titulo": "...", "literal": "texto tuyo tal cual"},
                ],
            }
            print(
                "Guion de ejemplo:\n"
                + json.dumps(ejemplo, ensure_ascii=False, indent=2)
            )
            print("Secciones por defecto si no las das:")
            for s in ficha["secciones"]:
                print(f"  - {s['titulo']}: {s['guia']}")
        return
    for clave, ficha in tipos.items():
        print(f"{clave:<22} {ficha['descripcion']}  [{', '.join(ficha['formatos'])}]")


def cmd_nuevo(args) -> None:
    guion = json.loads(Path(args.guion).read_text(encoding="utf-8"))
    guion["tipo"] = args.tipo or guion.get("tipo")
    if not guion["tipo"]:
        raise SystemExit("[error] Indica --tipo (python redactar.py tipos)")
    if guion["tipo"] == "doc_software" and guion.get("documento_software") in ("changelog", "api", "runbook", "adr"):
        guion["tipo"] = guion["documento_software"]
    ficha = base.cargar_ficha(guion["tipo"])
    carpeta = base.resolver_carpeta(args.carpeta)
    if args.dado:
        if Path(args.dado[:300]).suffix and Path(args.dado[:300]).resolve() == Path(args.guion).resolve():
            raise SystemExit("[error] El guion no vale como --dado: lo escribe Nova. Pon lo que ha escrito el usuario o un archivo suyo.")
        previo = guion.get("dado") or []
        guion["dado"] = (previo if isinstance(previo, list) else [previo]) + [args.dado]
    if cambiadas := borrador.normalizar_secciones(guion):
        print(f"[aviso] Secciones con el texto en otra clave (se usa como \"literal\"): {', '.join(cambiadas)}")
    (carpeta / GUION).write_text(
        json.dumps(guion, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"[*] {ficha['nombre']} en {carpeta}")
    faltan = _faltan_obligatorios(guion, ficha)
    if faltan:
        print(
            f"[PENDIENTE] Faltan datos: {', '.join(faltan)}. Pideselos al usuario; en el documento salen como [PENDIENTE]."
        )
    if ficha.get("datos_con_fuente"):
        sin_fuente, _ = calidad.datos_sin_fuente(guion, carpeta)
        for b in sin_fuente:
            print(f"[DATOS] {b}  -> no se exportará hasta que tenga fuente.")

    if ficha["clase"] == "datos":
        guion = _quitar_inventados(carpeta, guion, ficha)
        if guion is None:
            raise SystemExit(1)
        if guion["tipo"] == "presupuesto":
            c = datos.calcular(guion)
            for aviso in datos.comprobar_totales(guion, c):
                print(f"[aviso] {aviso}")
            print(datos.presupuesto_md(guion))
        for ruta in exportar(carpeta, guion, ficha, _formatos(args, ficha)):
            print(f"[ok] {ruta}")
        return

    if ficha.get("enunciado"):
        if not guion.get("enunciado"):
            raise SystemExit(
                '[error] El tipo \'actividad\' necesita "enunciado": "<ruta del enunciado>" en el guion. '
                "Primero: redactar.py enunciado --archivo <enunciado> --carpeta <carpeta>"
            )
        enunciado.preparar(Path(guion["enunciado"]), carpeta)
    borrador.generar(guion, ficha, carpeta / BORRADOR)
    if _estricto_dado(guion, ficha) and not ficha.get("codigo") and not inventados.falta_dado(guion, ficha):
        dado = inventados.Dado(_fuentes(carpeta, guion, ficha))
        for titulo, valor, que in borrador.marcar_inventados(guion, carpeta / BORRADOR, dado):
            print(f"[INVENTADO] '{titulo}': «{valor}» ({que}) no consta en lo dado -> [PENDIENTE]")
    print(
        f"[ok] Borrador: {carpeta / BORRADOR}\n{borrador.resumen(carpeta / BORRADOR)}"
    )
    listo = _control(carpeta, guion, ficha, forzar=False)
    print("Siguiente: el usuario lo lee y corrige -> rehacer / bloquear -> exportar.")
    if args.exportar and listo:
        for ruta in exportar(carpeta, guion, ficha, _formatos(args, ficha)):
            print(f"[ok] {ruta}")


def cmd_revisar(args) -> None:
    carpeta = base.resolver_carpeta(args.carpeta)
    guion, ficha = _cargar(carpeta)
    if ficha["clase"] == "datos":
        guion = _quitar_inventados(carpeta, guion, ficha, forzar=True)
        if guion["tipo"] == "autorizacion":
            from redaccion import autorizacion

            print(autorizacion.autorizacion_md(guion))
        elif guion["tipo"] in POR_SECCIONES:
            secciones, pendientes = _secciones_datos(guion)
            print("\n\n".join(f"## {s['titulo']}\n\n{s['cuerpo']}" for s in secciones))
            print("\nPendiente: " + ("; ".join(pendientes) or "nada"))
        elif guion["tipo"] == "anteproyecto":
            print("[aviso] El anteproyecto no tiene vista previa aquí: léelo en docs/ANTEPROYECTO.md o exporta el .docx.")
        elif guion["tipo"] in ("contrato", "factura"):
            print(f"[aviso] El tipo {guion['tipo']} no tiene vista previa en texto: exporta el .docx para revisarlo.")
        else:
            print(
                datos.presupuesto_md(guion)
                if guion["tipo"] == "presupuesto"
                else datos.solicitud_correo(guion)
            )
        return
    print(borrador.resumen(carpeta / BORRADOR))


def cmd_rehacer(args) -> None:
    carpeta = base.resolver_carpeta(args.carpeta)
    guion, ficha = _cargar(carpeta)
    ids = _ids(args.seccion)
    if ids is None:
        ids = [s["id"] for s in borrador.leer(carpeta / BORRADOR)]
    hechas = borrador.rehacer(guion, ficha, carpeta / BORRADOR, ids, args.nota or "")
    print(
        f"[ok] Rehechas: {', '.join(hechas) or 'ninguna'}\n{borrador.resumen(carpeta / BORRADOR)}"
    )


def cmd_estado(args, estado: str) -> None:
    carpeta = base.resolver_carpeta(args.carpeta)
    guion, _ = _cargar(carpeta)
    borrador.cambiar_estado(guion, carpeta / BORRADOR, _ids(args.seccion), estado)
    print(borrador.resumen(carpeta / BORRADOR))


def cmd_exportar(args) -> None:
    carpeta = base.resolver_carpeta(args.carpeta)
    guion, ficha = _cargar(carpeta)
    if ficha["clase"] == "redaccion":
        if not _control(
            carpeta, guion, ficha, args.forzar, con_logica=not args.sin_logica
        ):
            raise SystemExit(1)
    else:
        guion = _quitar_inventados(carpeta, guion, ficha, args.forzar)
        if guion is None:
            raise SystemExit(1)
    for ruta in exportar(carpeta, guion, ficha, _formatos(args, ficha)):
        print(f"[ok] {ruta}")


def _secciones_de_archivo(ruta: Path) -> list[dict]:
    """Texto por partes: una por diapositiva (pptx), por pagina (pdf) o por titulo (docx/md)."""
    import conversor

    ext = ruta.suffix.lower()
    if ext in (".pptx", ".pdf"):
        trozos = (conversor.extraer_pptx if ext == ".pptx" else conversor.extraer_pdf)(
            ruta
        )
        nombre = "Diapositiva" if ext == ".pptx" else "Página"
        return [
            {"titulo": f"{nombre} {n}", "cuerpo": t, "md": False}
            for n, t in enumerate(trozos, 1)
            if t.strip()
        ]
    if ext == ".docx":
        lineas = enunciado.leer(ruta)
    else:
        lineas = [
            ("titulo" if ln.startswith("#") else "parrafo", ln.lstrip("# "))
            for ln in ruta.read_text(encoding="utf-8").splitlines()
            if ln.strip()
        ]
    md = ext not in (".docx",)
    secciones = [{"titulo": "Inicio", "cuerpo": "", "md": md}]
    for tipo, texto in lineas:
        if tipo == "titulo":
            secciones.append({"titulo": texto, "cuerpo": "", "md": md})
        elif tipo != "fin_tabla" and not re.search(r"\t\d+\s*$", texto):  # 17/12: fuera las líneas del índice
            secciones[-1]["cuerpo"] += texto + "\n"
    return [s for s in secciones if s["cuerpo"].strip()]


def cmd_comprobar(args) -> None:
    ruta = Path(args.archivo)
    if not ruta.exists():
        raise SystemExit(f"[error] No existe {ruta}")
    secciones = _secciones_de_archivo(ruta)
    datos_txt = ""
    if args.datos:
        datos_txt = (
            Path(args.datos).read_text(encoding="utf-8")
            if Path(args.datos).exists()
            else args.datos
        )
    guion_dir = ruta.parent / GUION
    con_cifras = bool(args.datos)
    if not args.datos and guion_dir.exists():  # 17/12: un documento de redactar.py se compara con SU guion
        guion = json.loads(guion_dir.read_text(encoding="utf-8"))
        datos_txt = _fuentes(ruta.parent, guion, base.cargar_ficha(guion["tipo"]))
        print(f"[*] Cifras comparadas con los datos con fuente de {guion_dir}")
        con_cifras = True
    reqs, normas = [], {}
    if args.enunciado:
        lineas = enunciado.leer(Path(args.enunciado))
        reqs, normas = enunciado.extraer(lineas), enunciado.reglas(lineas)
        datos_txt += "\n" + "\n".join(t for _, t in lineas)
    print(
        f"[*] Revisando {ruta.name}: {len(secciones)} partes"
        + (f", enunciado con {len(reqs)} requisitos" if reqs else "")
    )
    bloqueos, avisos = revision_final(
        secciones,
        datos_txt,
        reqs,
        con_logica=not args.sin_logica,
        cifras=con_cifras,
    )
    if normas.get("formato") == "presentación" and ruta.suffix.lower() not in (
        ".pptx",
        ".pdf",
    ):
        bloqueos.append("[FORMATO] El enunciado pide una PRESENTACIÓN y esto no lo es.")
    _informe(ruta.parent if ruta.parent.exists() else Path.cwd(), bloqueos, avisos)
    for a in avisos:
        print(f"[aviso] {a}")
    for b in bloqueos:
        print(f"[PROBLEMA] {b}")
    print(
        f"[{'MAL' if bloqueos else 'OK'}] {len(bloqueos)} problemas y {len(avisos)} avisos. "
        f"Informe: {ruta.parent / 'revision.md'}"
    )
    if bloqueos:
        raise SystemExit(1)


def cmd_excel(args) -> None:
    carpeta = base.resolver_carpeta(args.carpeta)
    tabla = excel.cargar(Path(args.datos))
    destino = (
        carpeta
        / f"{base.nombre_archivo({'archivo': tabla.get('archivo') or Path(args.datos).stem})}.xlsx"
    )
    excel.crear(tabla, destino)
    filas = sum(len(h["filas"]) for h in tabla["hojas"])
    print(f"[ok] {destino}  ({len(tabla['hojas'])} hoja(s), {filas} filas)")


def cmd_enunciado(args) -> None:
    carpeta = base.resolver_carpeta(args.carpeta)
    reqs, normas = enunciado.preparar(Path(args.archivo), carpeta)
    print(
        f"[REGLAS] formato: {normas['formato'].upper()} | modalidad: {normas['modalidad']} | "
        f"extensión: {', '.join(normas['extension']) or 'no indicada'} | normas: {', '.join(normas['normas']) or 'ninguna'}"
    )
    if normas["formato"] not in ("documento", "informe"):
        print(
            f"[FORMATO] Piden {normas['formato'].upper()}: un Word no basta. Presentación -> exportar --formatos gamma."
        )
    print(
        f"[ok] {len(reqs)} requisitos del enunciado (guardados en {carpeta / enunciado.REQUISITOS}):"
    )
    for r in reqs:
        print(f"  {r['id']:>4} [{r['clase']:<8}] {r['texto']}")
    plantilla = enunciado.plantilla_guion(Path(args.archivo), reqs, normas)
    (carpeta / "guion_plantilla.json").write_text(
        json.dumps(plantilla, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        f"[ok] Plantilla de guion: {carpeta / 'guion_plantilla.json'}\n"
        'Siguiente: rellena cada seccion (literal o puntos) y su lista "cubre" con los ids que responde; '
        'pon en "datos" toda cifra que uses. Luego: redactar.py nuevo --guion <guion> --carpeta <carpeta>'
    )


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Redactor de documentos de Nova por tipos (formal, 0 tokens de nube)"
    )
    sub = ap.add_subparsers(dest="orden", required=True)
    p = sub.add_parser("tipos")
    p.add_argument("tipo", nargs="?")
    p = sub.add_parser("nuevo")
    p.add_argument("--tipo")
    p.add_argument("--guion", required=True)
    p.add_argument("--carpeta", required=True)
    p.add_argument("--formatos")
    p.add_argument("--dado", help="Lo que ha escrito el usuario TAL CUAL, o la ruta de un archivo suyo")
    p.add_argument(
        "--exportar",
        action="store_true",
        help="Exportar ya, sin pasar por la revision del borrador",
    )
    for nombre in ("revisar", "rehacer", "bloquear", "desbloquear", "exportar"):
        p = sub.add_parser(nombre)
        p.add_argument("--carpeta", required=True)
        if nombre in ("rehacer", "bloquear", "desbloquear"):
            p.add_argument(
                "--seccion", required=nombre != "rehacer", help="1,2,3 o todas"
            )
        if nombre == "rehacer":
            p.add_argument("--nota", help="Que quiere cambiar el usuario")
        if nombre == "exportar":
            p.add_argument("--formatos", help="docx,pdf,xlsx,md,txt")
            p.add_argument(
                "--forzar",
                action="store_true",
                help="Exportar aunque haya bloqueos de calidad (SOLO si el usuario lo pide)",
            )
            p.add_argument(
                "--sin-logica",
                action="store_true",
                help="Saltar la revision de logica con Qwen",
            )
    p = sub.add_parser(
        "comprobar",
        help="Revision final de CUALQUIER archivo (docx, pptx, pdf, md, txt)",
    )
    p.add_argument("--archivo", required=True)
    p.add_argument(
        "--enunciado", help="Enunciado para comprobar que se responde todo lo que pide"
    )
    p.add_argument(
        "--datos",
        help="Texto o archivo con las cifras reales (si no, las cifras no se comprueban)",
    )
    p.add_argument("--sin-logica", action="store_true")
    p = sub.add_parser(
        "excel",
        help="Tabla (json, csv o markdown) -> .xlsx con formato. NUNCA entregar CSV",
    )
    p.add_argument("--datos", required=True)
    p.add_argument("--carpeta", required=True)
    p = sub.add_parser(
        "enunciado",
        help="Lee un enunciado y saca la lista de requisitos + plantilla de guion",
    )
    p.add_argument("--archivo", required=True)
    p.add_argument("--carpeta", required=True)
    args = ap.parse_args()
    acciones = {
        "tipos": cmd_tipos,
        "nuevo": cmd_nuevo,
        "revisar": cmd_revisar,
        "rehacer": cmd_rehacer,
        "bloquear": lambda a: cmd_estado(a, "bloqueada"),
        "desbloquear": lambda a: cmd_estado(a, "borrador"),
        "exportar": cmd_exportar,
        "enunciado": cmd_enunciado,
        "excel": cmd_excel,
        "comprobar": cmd_comprobar,
    }
    acciones[args.orden](args)


if __name__ == "__main__":
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
