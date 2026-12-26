"""Documentos LEGALES sin IA (22/12/2026, Claude): aviso legal + privacidad + cookies, encargo de tratamiento y NDA.

Textos comprobados el 22/12/2026 en la fuente oficial:
- LSSI (Ley 34/2002) arts. 10.1, 22.2, 38 y 39: https://www.boe.es/buscar/act.php?id=BOE-A-2002-13758
  (sanciones, art. 39: leves hasta 30.000 EUR; graves de 30.001 a 150.000; muy graves de 150.001 a 600.000)
- RGPD (UE) 2016/679 arts. 13, 28 y 33: https://www.boe.es/buscar/doc.php?id=DOUE-L-2016-80807
El RGPD (art. 33.2) obliga al encargado a avisar "sin dilacion indebida", sin horas: el plazo en horas es un pacto.
"""

from __future__ import annotations

from .campos import AVISO_PROFESIONAL, Campos, firmas, sec


def aviso_legal(guion: dict) -> tuple[list[dict], list[str]]:
    c = Campos(guion)
    t = guion.get("titular") or {}
    web = c.txt("dominio", "dirección de la web")
    datos = [
        AVISO_PROFESIONAL, "",
        f"En cumplimiento del artículo 10 de la Ley 34/2002 (LSSI), estos son los datos del titular de {web}:", "",
        f"- Titular: {c.txt('titular.nombre', 'nombre o denominación social')}",
        f"- NIF: {c.txt('titular.documento', 'NIF')}",
        f"- Domicilio: {c.txt('titular.direccion', 'domicilio')}",
        f"- Correo electrónico: {c.txt('titular.correo', 'correo electrónico')}",
        f"- Otro medio de contacto directo: {c.txt('titular.telefono', 'teléfono u otro contacto directo')}",
    ]
    # Solo si existen: registro (sociedades), autorizacion, colegio y codigos de conducta (letras b, c, d y g)
    if t.get("registro") or t.get("sociedad"):
        datos.append(f"- Datos registrales: {c.txt('titular.registro', 'inscripción en el Registro Mercantil')}")
    for clave, nombre in (("autorizacion", "Autorización administrativa y órgano supervisor"),
                          ("colegio", "Colegio profesional, número de colegiado, título y normas aplicables"),
                          ("codigos_conducta", "Códigos de conducta")):
        if clave in t:
            datos.append(f"- {nombre}: {c.txt(f'titular.{clave}', nombre.lower())}")
    uso = [
        f"Esta web ofrece {c.txt('actividad', 'actividad o servicio de la web')}. Quien la usa se compromete a no emplearla "
        "para fines ilícitos ni de forma que la dañe o impida su uso a otras personas.", "",
    ]
    if guion.get("precios"):
        uso += [f"Precios: {c.txt('precios', 'si los precios incluyen impuestos y gastos de envío')}.", ""]
    prop = [
        "Los textos, imágenes, marcas, diseño y código de esta web pertenecen a su titular o se usan con licencia de sus "
        "dueños. No se pueden reproducir ni transformar sin permiso, salvo en los casos que permite la ley.",
        "", "Los enlaces a otras webs son informativos. El titular no controla esos contenidos; si detectas uno ilícito, "
        "avísanos y lo revisaremos.",
    ]
    base = c.tabla("tratamientos", [("finalidad", "Finalidad"), ("datos", "Datos"), ("base", "Base jurídica"),
                                    ("plazo", "Conservación")])
    priv = [f"Responsable del tratamiento: {c.txt('titular.nombre', 'nombre o denominación social')}, con los datos de "
            "contacto del aviso legal.", ""]
    if t.get("dpd"):
        priv += [f"Delegado de protección de datos: {t['dpd']}.", ""]
    priv += ["### Para qué usamos los datos", *base]
    interes = [x for x in guion.get("tratamientos") or [] if "interés legítimo" in str(x.get("base", "")).lower()]
    for i, x in enumerate(interes, 1):
        priv += [f"Interés legítimo para «{x.get('finalidad')}»: "
                 f"{c.valor(x.get('interes'), f'tratamientos.interes[{i}]', 'cuál es el interés legítimo')}.", ""]
    dest = guion.get("destinatarios")
    priv += ["### A quién se comunican",
             "No se comunican datos a terceros, salvo obligación legal." if dest is False else
             "Pueden acceder a los datos, además de quien la ley obligue:", ""]
    if dest is not False:
        priv += [*c.lista("destinatarios", "destinatarios o categorías (hosting, correo, analítica...)"), ""]
    transf = guion.get("transferencias")
    priv += ["No se envían datos fuera del Espacio Económico Europeo." if transf is False else
             f"Transferencias fuera del Espacio Económico Europeo: {c.txt('transferencias', 'si las hay, a qué país y con qué garantía')}.",
             "", "### Tus derechos",
             "Puedes pedir el acceso a tus datos, su rectificación o supresión, la limitación del tratamiento y la portabilidad, "
             f"y oponerte al tratamiento, escribiendo a {c.txt('titular.correo', 'correo electrónico')}. Si diste tu "
             "consentimiento, puedes retirarlo cuando quieras; eso no afecta a lo hecho antes.",
             "", "También puedes reclamar ante la Agencia Española de Protección de Datos (www.aepd.es).", "",
             "### Datos obligatorios y decisiones automáticas",
             c.txt("datos_obligatorios", "si es obligatorio dar los datos y qué pasa si no se dan"), ""]
    auto = guion.get("decisiones_automatizadas")
    priv += ["No se toman decisiones automatizadas ni se elaboran perfiles con estos datos." if auto is False else
             f"Decisiones automatizadas o perfiles: {c.txt('decisiones_automatizadas', 'si las hay y con qué lógica')}."]
    ck = guion.get("cookies")
    if ck is False:
        cookies = ["Esta web no usa cookies ni técnicas parecidas que necesiten consentimiento."]
    else:
        cookies = [
            "Una cookie es un archivo que la web guarda en tu equipo. Las técnicas, necesarias para que la web funcione, no "
            "necesitan permiso. Las demás solo se instalan si las aceptas (artículo 22.2 de la LSSI).", "",
            *c.tabla("cookies", [("nombre", "Cookie"), ("proveedor", "Proveedor"), ("finalidad", "Finalidad"),
                                 ("duracion", "Duración"), ("tipo", "Tipo")]),
            f"Puedes cambiar o retirar tu consentimiento en {c.txt('panel_cookies', 'dónde está el panel de cookies')}.",
        ]
    return [sec("Aviso legal", datos), sec("Condiciones de uso", uso), sec("Propiedad intelectual y enlaces", prop),
            sec("Política de privacidad", priv), sec("Política de cookies", cookies),
            sec("Actualización y ley aplicable", f"Última actualización: {c.txt('fecha', 'fecha de actualización')}. Se aplica la "
                "ley española. Si eres consumidor, conservas los derechos y los tribunales que te da la ley.")], c.faltan


def encargo(guion: dict, anexo: bool = False) -> tuple[list[dict], list[str]]:
    """Art. 28 RGPD. guion: responsable, encargado, servicio, duracion, naturaleza, finalidad, datos_tratados,
    interesados, subencargados (lista | False), autorizacion_subencargados (especifica|general), brecha_horas, al_terminar."""
    c = Campos(guion)
    sub = guion.get("subencargados")
    modo = guion.get("autorizacion_subencargados")
    if sub is False:
        s_sub = ["El encargado no recurre a otros encargados. Para hacerlo necesitará autorización previa y por escrito del "
                 "responsable."]
    else:
        s_sub = ["El responsable autoriza a estos otros encargados:", "",
                 *c.tabla("subencargados", [("nombre", "Subencargado"), ("servicio", "Servicio"), ("ubicacion", "Ubicación de los datos")])]
        if modo == "general":
            s_sub.append("La autorización es general: el encargado avisará antes de incorporar o sustituir a otro, con "
                         f"{c.txt('aviso_subencargados_dias', 'días de aviso')} días para que el responsable pueda oponerse.")
        elif modo == "especifica":
            s_sub.append("La autorización es específica: para añadir o cambiar a otro hace falta un nuevo permiso por escrito.")
        else:
            s_sub.append(c.falta("autorizacion_subencargados", "autorización específica o general"))
    s_sub += ["", "A cada subencargado se le impondrán por contrato las mismas obligaciones de protección de datos. Si las "
              "incumple, el encargado responde plenamente ante el responsable."]
    fin = {"suprimir": "suprimirá todos los datos personales", "devolver": "devolverá todos los datos personales al responsable"}.get(
        guion.get("al_terminar")) or c.falta("al_terminar", "suprimir o devolver los datos, a elección del responsable")
    horas = guion.get("brecha_horas")
    brecha = ("El encargado avisará al responsable de cualquier violación de seguridad de los datos sin dilación indebida"
              + (f" y, como máximo, en {horas} horas desde que la conozca" if horas else "")
              + ". El aviso describirá qué ha pasado, a qué datos y personas afecta y qué medidas se han tomado, para que el "
              "responsable pueda notificarla a la autoridad de control cuando proceda (artículo 33 del RGPD: de ser posible, en 72 horas).")
    partes = [] if anexo else [AVISO_PROFESIONAL, ""]
    partes += [f"Responsable del tratamiento: {c.parte('responsable', 'responsable')}.", "",
               f"Encargado del tratamiento: {c.parte('encargado', 'encargado')}.", "",
               "Ambas partes firman este acuerdo conforme al artículo 28 del Reglamento (UE) 2016/679 (RGPD)."]
    transf = guion.get("transferencias")
    secs = [
        sec("Partes", partes),
        sec("Objeto, duración y datos tratados",
            f"El encargado tratará datos personales por cuenta del responsable para prestar este servicio: "
            f"{c.txt('servicio', 'servicio que se presta')}.",
            [f"- Duración: {c.txt('duracion', 'duración del encargo')}",
             f"- Naturaleza del tratamiento: {c.txt('naturaleza', 'operaciones: alojar, consultar, modificar...')}",
             f"- Finalidad: {c.txt('finalidad', 'finalidad del tratamiento')}",
             f"- Tipo de datos: {c.txt('datos_tratados', 'tipos de datos personales')}",
             f"- Categorías de interesados: {c.txt('interesados', 'categorías de interesados')}"]),
        sec("Obligaciones del encargado", "El encargado se obliga a (artículo 28.3 del RGPD):", [
            "- a) Tratar los datos solo siguiendo instrucciones documentadas del responsable, también para las transferencias a "
            "terceros países, salvo obligación legal; en ese caso le informará antes, si la ley lo permite.",
            "- b) Garantizar que las personas autorizadas se han comprometido a la confidencialidad.",
            "- c) Aplicar las medidas de seguridad del artículo 32 del RGPD, detalladas en este acuerdo.",
            "- d) Respetar las condiciones para recurrir a otro encargado.",
            "- e) Ayudar al responsable a responder a quienes ejerzan sus derechos.",
            "- f) Ayudarle a cumplir los artículos 32 a 36 del RGPD (seguridad, violaciones de seguridad, evaluación de "
            "impacto y consulta previa).",
            "- g) Suprimir o devolver los datos al terminar, según lo indicado en este acuerdo.",
            "- h) Poner a su disposición la información que demuestre el cumplimiento y permitir auditorías e inspecciones.",
            "", "Si el encargado cree que una instrucción infringe la normativa, avisará de inmediato al responsable."]),
        sec("Obligaciones del responsable", "El responsable entregará los datos necesarios, dará instrucciones por escrito, "
            "velará por que el tratamiento cumpla el RGPD y supervisará al encargado."),
        sec("Subencargados", s_sub),
        sec("Transferencias internacionales", "No se transfieren datos fuera del Espacio Económico Europeo." if transf is False else
            f"{c.txt('transferencias', 'si las hay, país y garantía')}."),
        sec("Violaciones de seguridad", brecha),
        sec("Final del encargo", f"Al terminar el servicio, el encargado {fin} y eliminará las copias existentes, salvo las que "
            "la ley obligue a conservar."),
        sec("Medidas de seguridad", c.lista("medidas", "medidas de seguridad concretas")),
    ]
    if not anexo:
        secs.append(sec("Firmas", f"En {c.txt('lugar', 'lugar')}, a {c.txt('fecha', 'fecha')}.",
                        firmas(c, ("responsable", "EL RESPONSABLE"), ("encargado", "EL ENCARGADO"))))
    return secs, c.faltan


def nda(guion: dict) -> tuple[list[dict], list[str]]:
    c = Campos(guion)
    mutuo = guion.get("mutuo")
    quien = ("Las dos partes comparten información y las dos quedan obligadas." if mutuo is True else
             "La PARTE A comparte la información y la PARTE B queda obligada." if mutuo is False else
             c.falta("mutuo", "si obliga a las dos partes o solo a la B"))
    secs = [
        sec("Partes", AVISO_PROFESIONAL, f"PARTE A: {c.parte('parte_a', 'parte A')}.", f"PARTE B: {c.parte('parte_b', 'parte B')}.", quien),
        sec("Finalidad", f"La información se comparte solo para {c.txt('finalidad', 'finalidad: negociación, proyecto...')}."),
        sec("Información confidencial", "Es confidencial la información técnica, comercial o personal que se entregue para esa "
            "finalidad, en cualquier formato. No lo es la que:", [
                "- sea pública sin incumplir este acuerdo;", "- ya conociera quien la recibe, y pueda demostrarlo;",
                "- llegue de un tercero que podía darla;", "- se desarrolle por cuenta propia sin usarla."]),
        sec("Obligaciones", [
            "- Usarla solo para la finalidad indicada.", "- No revelarla a terceros sin permiso escrito.",
            "- Darla solo a quien la necesite y esté obligado al mismo secreto.",
            "- Avisar cuanto antes de cualquier acceso no autorizado.", "",
            "Si una autoridad obliga a revelarla, se dará solo lo exigido y se avisará antes a la otra parte, si la ley lo permite."]),
        sec("Duración", f"El acuerdo dura {c.txt('duracion', 'vigencia')}. El deber de secreto sigue "
            f"{c.txt('secreto_despues', 'tiempo de secreto tras terminar')} después de terminar."),
        sec("Devolución o destrucción", "Al terminar, o si se pide por escrito, se devolverá o destruirá la información y sus "
            "copias, salvo las que la ley obligue a conservar."),
        sec("Propiedad y datos personales", "Este acuerdo no cede derechos ni licencias sobre la información. Si incluye datos "
            "personales tratados por cuenta de la otra parte, se firmará además un encargo de tratamiento (artículo 28 del RGPD)."),
        sec("Incumplimiento", "Quien incumpla responderá de los daños causados."
            + (f" Penalización pactada: {guion['penalizacion']}." if guion.get("penalizacion") else "")),
        sec("Ley y tribunales", f"Se aplica la ley española. Tribunales: {c.txt('jurisdiccion', 'ciudad de los juzgados')}."),
        sec("Firmas", f"En {c.txt('lugar', 'lugar')}, a {c.txt('fecha', 'fecha')}.", firmas(c, ("parte_a", "PARTE A"), ("parte_b", "PARTE B"))),
    ]
    return secs, c.faltan
