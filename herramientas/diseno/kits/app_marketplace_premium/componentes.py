"""Componentes del kit "Marketplace premium" (Flet 0.28.3).

Cada función devuelve un control de Flet listo para meter en una pantalla. Solo usan
tokens, medidas y estilos de `tema.py` (llama antes a `aplicar_tema(page)`).
Regla del kit: se toca = pastilla; se mira = recto; personas = círculo. Sin sombras.
"""
from __future__ import annotations

from typing import Callable, Optional

import flet as ft

import tema
from tema import t, texto

RADIO_PASTILLA = 999  # equivale a StadiumBorder en un Container


# ----------------------------------------------------------------------------
# Utilidades internas
# ----------------------------------------------------------------------------


def _actualizar(ctrl: ft.Control) -> None:
    """Actualiza un control solo si ya está en la página (evita errores al pintar)."""
    try:
        ctrl.update()
    except Exception:
        pass


def _tocable(contenido: ft.Container, on_click: Optional[Callable] = None, expand=None) -> ft.GestureDetector:
    """Envuelve un Container para que reaccione al toque: escala 0.97 en 120 ms al pulsar."""
    contenido.animate_scale = ft.Animation(tema.ANIM_BOTON_MS, ft.AnimationCurve.EASE_OUT)
    contenido.scale = 1

    def _bajar(_e):
        contenido.scale = tema.ESCALA_PULSADO
        _actualizar(contenido)

    def _subir(_e):
        contenido.scale = 1
        _actualizar(contenido)

    def _tap(e):
        _subir(e)
        if on_click:
            on_click(e)

    return ft.GestureDetector(
        content=contenido,
        on_tap_down=_bajar,
        on_tap_up=_subir,
        on_tap=_tap,
        mouse_cursor=ft.MouseCursor.CLICK,
        expand=expand,
    )


def precio_es(valor: float | int) -> str:
    """Formatea un precio a la española: 1250 -> "1.250 €", 35 -> "35 €", 12.5 -> "12,50 €"."""
    valor = round(float(valor), 2)
    if valor == int(valor):
        return f"{int(valor):,}".replace(",", ".") + " €"
    entero, dec = f"{valor:.2f}".split(".")
    return f"{int(entero):,}".replace(",", ".") + f",{dec} €"


# ----------------------------------------------------------------------------
# Botones, chips, buscador
# ----------------------------------------------------------------------------


def _boton(contenido_texto: str, on_click, principal: bool, expand: bool, icono=None) -> ft.GestureDetector:
    c = t()
    fila = []
    color = c.sobre_tinta if principal else c.tinta
    if icono:
        fila.append(ft.Icon(icono, size=tema.TAM_ICONO - 4, color=color))
    fila.append(texto(contenido_texto, "boton", color=color))
    cont = ft.Container(
        height=tema.ALTO_BOTON,
        width=None if expand else float("inf"),
        bgcolor=c.tinta if principal else None,
        border=None if principal else ft.border.all(tema.GROSOR_LINEA, c.tinta),
        border_radius=RADIO_PASTILLA,
        alignment=ft.alignment.center,
        content=ft.Row(fila, alignment=ft.MainAxisAlignment.CENTER, spacing=tema.ESP_8, tight=True),
    )
    return _tocable(cont, on_click, expand=1 if expand else None)


def boton_principal(contenido: str, on_click: Optional[Callable] = None, expand: bool = False, icono=None) -> ft.Control:
    """Botón principal: pastilla de 56 de alto, fondo `tinta`, texto `sobre_tinta`.

    Ancho completo por defecto; con `expand=True` ocupa su parte en un Row (mitad y mitad).
    Al pulsar se encoge a 0.97 en 120 ms.
    """
    return _boton(contenido, on_click, True, expand, icono)


def boton_secundario(contenido: str, on_click: Optional[Callable] = None, expand: bool = False, icono=None) -> ft.Control:
    """Botón secundario: igual que el principal pero transparente con borde de 1 px `tinta`."""
    return _boton(contenido, on_click, False, expand, icono)


def _pintar_chip(ctrl: ft.GestureDetector, elegido: bool) -> None:
    c = t()
    cont: ft.Container = ctrl.content
    cont.bgcolor = c.tinta if elegido else None
    cont.border = ft.border.all(tema.GROSOR_LINEA, c.tinta if elegido else c.linea)
    cont.content.style = tema.estilo_texto("boton", c.sobre_tinta if elegido else c.tinta, size=14)
    cont.data = elegido


def chip(contenido: str, elegido: bool = False, on_click: Optional[Callable] = None) -> ft.GestureDetector:
    """Chip de categoría: pastilla de 36 de alto. Elegido = fondo `tinta`; sin elegir = borde `linea`.

    El cambio de estado se anima en 180 ms. `on_click(e)` recibe el evento del toque.
    """
    cont = ft.Container(
        height=tema.ALTO_CHIP,
        padding=ft.padding.symmetric(horizontal=tema.PADDING_CHIP),
        border_radius=RADIO_PASTILLA,
        alignment=ft.alignment.center,
        animate=ft.Animation(tema.ANIM_CHIP_MS, ft.AnimationCurve.EASE_OUT),
        content=texto(contenido, "boton", size=14),
    )
    g = ft.GestureDetector(content=cont, on_tap=on_click, mouse_cursor=ft.MouseCursor.CLICK)
    _pintar_chip(g, elegido)
    return g


def fila_chips(opciones: list[str], elegido: str | None = None, on_cambio: Optional[Callable[[str], None]] = None) -> ft.Row:
    """Fila de chips desplazable en horizontal. Al tocar uno lo marca y llama `on_cambio(texto)`.

    Lleva margen lateral de 16 dentro del scroll (la primera y la última no pegan al borde).
    """
    chips: dict[str, ft.GestureDetector] = {}

    def _elegir(nombre):
        def _h(_e):
            for n, ch in chips.items():
                _pintar_chip(ch, n == nombre)
                _actualizar(ch.content)
            if on_cambio:
                on_cambio(nombre)

        return _h

    for o in opciones:
        chips[o] = chip(o, o == elegido, _elegir(o))
    controles = [ft.Container(width=tema.MARGEN - tema.ESP_8)] + list(chips.values()) + [ft.Container(width=tema.MARGEN - tema.ESP_8)]
    return ft.Row(controles, spacing=tema.ESP_8, scroll=ft.ScrollMode.HIDDEN, height=tema.ALTO_CHIP)


def buscador(sugerencia: str = "Buscar en Plaza", on_change: Optional[Callable] = None) -> ft.Container:
    """Buscador: pastilla de 48 de alto, fondo `foto`, lupa a la izquierda y sin borde."""
    c = t()
    campo = ft.TextField(
        hint_text=sugerencia,
        hint_style=tema.estilo_texto("cuerpo", c.tinta_suave),
        text_style=tema.estilo_texto("cuerpo", c.tinta),
        border=ft.InputBorder.NONE,
        content_padding=ft.padding.all(0),
        cursor_color=c.tinta,
        on_change=on_change,
        expand=True,
        dense=True,
    )
    return ft.Container(
        height=tema.ALTO_BUSCADOR,
        bgcolor=c.foto,
        border_radius=RADIO_PASTILLA,
        padding=ft.padding.symmetric(horizontal=tema.ESP_16),
        content=ft.Row(
            [ft.Icon(ft.Icons.SEARCH_ROUNDED, size=tema.TAM_ICONO, color=c.tinta_suave), campo],
            spacing=tema.ESP_12,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
    )


def interruptor(opciones: list[str], elegido: str, on_cambio: Optional[Callable[[str], None]] = None) -> ft.Container:
    """Interruptor en pastillas ("En venta | Vendidos"): contenedor `foto`, opción elegida en `tinta`."""
    c = t()
    items: dict[str, ft.Container] = {}

    def _pintar(sel):
        for n, it in items.items():
            on = n == sel
            it.bgcolor = c.tinta if on else None
            it.content.style = tema.estilo_texto("boton", c.sobre_tinta if on else c.tinta_suave, size=14)

    def _h(nombre):
        def _f(_e):
            _pintar(nombre)
            for it in items.values():
                _actualizar(it)
            if on_cambio:
                on_cambio(nombre)

        return _f

    controles = []
    for o in opciones:
        it = ft.Container(
            height=40,
            padding=ft.padding.symmetric(horizontal=tema.ESP_24),
            border_radius=RADIO_PASTILLA,
            alignment=ft.alignment.center,
            animate=ft.Animation(tema.ANIM_CHIP_MS, ft.AnimationCurve.EASE_OUT),
            content=texto(o, "boton", size=14),
        )
        items[o] = it
        controles.append(ft.GestureDetector(content=it, on_tap=_h(o), mouse_cursor=ft.MouseCursor.CLICK))
    _pintar(elegido)
    return ft.Container(
        bgcolor=c.foto,
        border_radius=RADIO_PASTILLA,
        padding=ft.padding.all(4),
        content=ft.Row(controles, spacing=0, tight=True),
    )


# ----------------------------------------------------------------------------
# Texto auxiliar: etiqueta, separador, filas
# ----------------------------------------------------------------------------


def etiqueta(contenido: str, acento: bool = False, **kwargs) -> ft.Text:
    """Etiqueta en mayúsculas (11/600, tracking 1.2). `tinta_suave`, o `acento` si `acento=True`."""
    c = t()
    return texto(contenido, "etiqueta", color=c.acento if acento else c.tinta_suave, **kwargs)


def separador(vertical: bool = False) -> ft.Container:
    """Línea de 1 px en `linea`. Con `vertical=True` es una línea vertical (cifras del perfil)."""
    c = t()
    if vertical:
        return ft.Container(width=tema.GROSOR_LINEA, bgcolor=c.linea, alignment=ft.alignment.center)
    return ft.Container(height=tema.GROSOR_LINEA, bgcolor=c.linea, margin=0)


def encabezado_seccion(titulo: str, accion: str | None = None, on_click: Optional[Callable] = None) -> ft.Container:
    """Título de sección (`seccion`) con acción opcional a la derecha en `etiqueta` ("Ver todo")."""
    c = t()
    fila = [texto(titulo, "seccion")]
    if accion:
        fila.append(
            ft.GestureDetector(
                content=texto(accion, "etiqueta", color=c.tinta),
                on_tap=on_click,
                mouse_cursor=ft.MouseCursor.CLICK,
            )
        )
    return ft.Container(
        padding=ft.padding.symmetric(horizontal=tema.MARGEN),
        content=ft.Row(fila, alignment=ft.MainAxisAlignment.SPACE_BETWEEN, vertical_alignment=ft.CrossAxisAlignment.END),
    )


def fila_dato(nombre: str, valor: str) -> ft.Container:
    """Fila de ficha técnica: nombre a la izquierda (suave), valor a la derecha, línea de 1 px debajo."""
    c = t()
    return ft.Container(
        padding=ft.padding.symmetric(vertical=tema.ESP_16),
        border=ft.border.only(bottom=ft.BorderSide(tema.GROSOR_LINEA, c.linea)),
        content=ft.Row(
            [texto(nombre, "cuerpo", color=c.tinta_suave, size=14), texto(valor, "titulo", size=14)],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        ),
    )


def linea_valoracion(nota: str, resto: str, size: float = 13) -> ft.Row:
    """"★ 4,9 · 32 ventas…" en `tinta_suave`. La estrella es un icono de línea redondeado (no glifo)."""
    c = t()
    return ft.Row(
        [
            ft.Icon(ft.Icons.STAR_ROUNDED, size=size + 2, color=c.tinta),
            texto(f"{nota} · {resto}", "cuerpo", color=c.tinta_suave, size=size),
        ],
        spacing=tema.ESP_4,
        tight=True,
    )


# ----------------------------------------------------------------------------
# Personas: avatar y vendedor
# ----------------------------------------------------------------------------


def avatar(fuente: str, tam: int = 44) -> ft.Container:
    """Avatar circular. Si `fuente` empieza por http o es una ruta de imagen, la muestra; si no, son iniciales."""
    c = t()
    if fuente.startswith(("http", "/", "assets")) or fuente.lower().endswith((".jpg", ".png", ".jpeg", ".webp")):
        return ft.Container(
            width=tam,
            height=tam,
            border_radius=tam / 2,
            bgcolor=c.foto,
            image=ft.DecorationImage(src=fuente, fit=ft.ImageFit.COVER),
        )
    return ft.Container(
        width=tam,
        height=tam,
        border_radius=tam / 2,
        bgcolor=c.foto,
        alignment=ft.alignment.center,
        content=texto(fuente[:2], "precio", size=tam * 0.42, color=c.tinta),
    )


def fila_vendedor(
    nombre: str,
    avatar_src: str,
    nota: str = "4,9",
    ventas: int = 0,
    respuesta: str = "1 h",
    on_click: Optional[Callable] = None,
) -> ft.GestureDetector:
    """Fila de vendedor: avatar 44, nombre (15/600), "★ nota · N ventas · responde en X" y flecha."""
    c = t()
    cont = ft.Container(
        padding=ft.padding.symmetric(horizontal=tema.MARGEN, vertical=tema.ESP_16),
        content=ft.Row(
            [
                avatar(avatar_src, 44),
                ft.Column(
                    [
                        texto(nombre, "boton"),
                        linea_valoracion(nota, f"{ventas} ventas · responde en {respuesta}"),
                    ],
                    spacing=tema.ESP_4,
                    expand=True,
                ),
                ft.Icon(ft.Icons.CHEVRON_RIGHT_ROUNDED, size=tema.TAM_ICONO, color=c.tinta_suave),
            ],
            spacing=tema.ESP_12,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
    )
    return ft.GestureDetector(content=cont, on_tap=on_click, mouse_cursor=ft.MouseCursor.CLICK)


# ----------------------------------------------------------------------------
# Foto, favorito, tarjeta y rejilla
# ----------------------------------------------------------------------------


def _circulo_foto(icono, tam: int = tema.TAM_FAVORITO, color_icono: str | None = None) -> ft.Container:
    """Círculo blanco al 90 % para poner sobre una foto (favorito, atrás)."""
    return ft.Container(
        width=tam,
        height=tam,
        border_radius=tam / 2,
        bgcolor=tema.BLANCO_FAVORITO,
        alignment=ft.alignment.center,
        content=ft.Icon(icono, size=18 if tam <= 32 else 20, color=color_icono or tema.NEGRO_FAVORITO_ICONO),
    )


def boton_favorito(activo: bool = False, on_click: Optional[Callable[[bool], None]] = None, tam: int = tema.TAM_FAVORITO) -> ft.GestureDetector:
    """Favorito sobre la foto: círculo de 32 blanco al 90 % con corazón de línea (activo: relleno `acento`).

    `on_click(activo)` recibe el nuevo estado; el corazón se actualiza solo.
    """
    c = t()
    estado = {"on": activo}
    circ = _circulo_foto(ft.Icons.FAVORITE_BORDER_ROUNDED, tam)
    icono: ft.Icon = circ.content

    def _pintar():
        icono.name = ft.Icons.FAVORITE_ROUNDED if estado["on"] else ft.Icons.FAVORITE_BORDER_ROUNDED
        icono.color = c.acento if estado["on"] else tema.NEGRO_FAVORITO_ICONO

    def _tap(_e):
        estado["on"] = not estado["on"]
        _pintar()
        _actualizar(circ)
        if on_click:
            on_click(estado["on"])

    _pintar()
    return ft.GestureDetector(content=circ, on_tap=_tap, mouse_cursor=ft.MouseCursor.CLICK)


def _sello_estado(estado: str) -> ft.Container:
    """Etiqueta de estado sobre la foto: RESERVADO en `acento`, VENDIDO en `tinta`. Fondo neutro `superficie`."""
    c = t()
    return ft.Container(
        bgcolor=c.superficie,
        padding=ft.padding.symmetric(horizontal=tema.ESP_8, vertical=tema.ESP_4),
        content=etiqueta(estado, acento=estado.lower() == "reservado")
        if estado.lower() == "reservado"
        else texto(estado, "etiqueta", color=c.tinta),
    )


def tarjeta_anuncio(anuncio: dict, on_click: Optional[Callable[[dict], None]] = None, on_favorito: Optional[Callable[[dict, bool], None]] = None) -> ft.GestureDetector:
    """Tarjeta de anuncio (radio 0, sin sombra): foto 4:5 + favorito en círculo + precio, título y etiqueta.

    `anuncio`: dict con `titulo`, `precio`, `imagen`, `condicion`, `ciudad`; opcionales `estado`
    ("reservado" | "vendido"), `favorito` (bool) y `precio_antes` (precio rebajado: el precio pasa a `acento`).
    """
    c = t()
    estado = (anuncio.get("estado") or "").lower()
    capas: list[ft.Control] = []
    if estado == "vendido":
        capas.append(ft.Container(bgcolor=ft.Colors.with_opacity(0.5, c.foto), left=0, top=0, right=0, bottom=0))
    if estado in ("reservado", "vendido"):
        capas.append(ft.Container(content=_sello_estado(estado), left=tema.ESP_8, bottom=tema.ESP_8))
    capas.append(
        ft.Container(
            content=boton_favorito(
                anuncio.get("favorito", False),
                lambda v: (anuncio.__setitem__("favorito", v), on_favorito(anuncio, v) if on_favorito else None),
            ),
            right=tema.ESP_8,
            top=tema.ESP_8,
        )
    )
    foto = ft.Container(
        aspect_ratio=tema.RATIO_FOTO,
        bgcolor=c.foto,
        border_radius=0,
        image=ft.DecorationImage(src=anuncio["imagen"], fit=ft.ImageFit.COVER),
        content=ft.Stack(capas),
    )

    precio_fila = [texto(precio_es(anuncio["precio"]), "precio", color=c.acento if anuncio.get("precio_antes") else None)]
    if anuncio.get("precio_antes"):
        precio_fila.append(
            ft.Text(
                precio_es(anuncio["precio_antes"]),
                style=ft.TextStyle(
                    font_family=tema.FUENTE_CUERPO, size=12, color=c.tinta_suave, decoration=ft.TextDecoration.LINE_THROUGH
                ),
            )
        )
    meta = f"{anuncio.get('condicion', '')} · {anuncio.get('ciudad', '')}".strip(" ·")
    cuerpo = ft.Container(
        padding=ft.padding.symmetric(horizontal=tema.PADDING_TARJETA_H, vertical=tema.PADDING_TARJETA_V),
        content=ft.Column(
            [
                ft.Row(precio_fila, spacing=tema.ESP_8, vertical_alignment=ft.CrossAxisAlignment.END),
                texto(anuncio["titulo"], "titulo", max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                etiqueta(meta, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
            ],
            spacing=tema.ESP_4,
            tight=True,
        ),
    )
    return ft.GestureDetector(
        content=ft.Column([foto, cuerpo], spacing=0, tight=True),
        on_tap=(lambda _e: on_click(anuncio)) if on_click else None,
        mouse_cursor=ft.MouseCursor.CLICK,
    )


def rejilla_anuncios(anuncios: list[dict], on_click: Optional[Callable[[dict], None]] = None, on_favorito: Optional[Callable] = None) -> ft.ResponsiveRow:
    """Rejilla de 2 columnas a sangre (sin márgenes laterales) con 2 px entre fotos."""
    return ft.ResponsiveRow(
        [
            ft.Container(col=6, content=tarjeta_anuncio(a, on_click, on_favorito))
            for a in anuncios
        ],
        columns=12,
        spacing=tema.GAP_REJILLA,
        run_spacing=tema.GAP_REJILLA,
    )


def hueco_foto(portada: bool = False, on_click: Optional[Callable] = None) -> ft.GestureDetector:
    """Hueco cuadrado para subir foto: borde 1 px `linea` y un "+" fino. El primero (`portada=True`) lo dice."""
    c = t()
    hijos: list[ft.Control] = [ft.Icon(ft.Icons.ADD, size=28, color=c.tinta_suave)]
    if portada:
        hijos.append(etiqueta("Portada"))
    cont = ft.Container(
        aspect_ratio=1,
        border=ft.border.all(tema.GROSOR_LINEA, c.linea),
        alignment=ft.alignment.center,
        content=ft.Column(hijos, alignment=ft.MainAxisAlignment.CENTER, horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=tema.ESP_4),
    )
    return ft.GestureDetector(content=cont, on_tap=on_click, mouse_cursor=ft.MouseCursor.CLICK)


def rejilla_huecos(total: int = 6, on_click: Optional[Callable] = None) -> ft.ResponsiveRow:
    """Rejilla de 3 columnas de huecos de foto (el primero es la portada)."""
    return ft.ResponsiveRow(
        [ft.Container(col=4, content=hueco_foto(i == 0, on_click)) for i in range(total)],
        columns=12,
        spacing=tema.ESP_8,
        run_spacing=tema.ESP_8,
    )


def foto_principal(imagen: str, indice: int = 1, total: int = 1, on_atras: Optional[Callable] = None, favorito: bool = False) -> ft.Container:
    """Foto de ficha a todo lo ancho (4:5, radio 0) con atrás y favorito en círculos y contador "1/6".

    Arranca con opacidad 0; llama a `aparecer(foto)` tras añadirla a la página para el fundido de 220 ms.
    """
    c = t()
    atras = ft.GestureDetector(
        content=_circulo_foto(ft.Icons.ARROW_BACK_ROUNDED, 40), on_tap=on_atras, mouse_cursor=ft.MouseCursor.CLICK
    )
    contador = ft.Container(
        bgcolor=tema.BLANCO_FAVORITO,
        border_radius=RADIO_PASTILLA,
        padding=ft.padding.symmetric(horizontal=tema.ESP_12, vertical=tema.ESP_4 + 2),
        content=ft.Text(f"{indice}/{total}", style=tema.estilo_texto("etiqueta", tema.NEGRO_FAVORITO_ICONO)),
    )
    return ft.Container(
        aspect_ratio=tema.RATIO_FOTO,
        bgcolor=c.foto,
        image=ft.DecorationImage(src=imagen, fit=ft.ImageFit.COVER),
        opacity=0,
        animate_opacity=ft.Animation(tema.ANIM_FOTO_MS, ft.AnimationCurve.EASE_OUT),
        content=ft.Stack(
            [
                ft.Container(content=atras, left=tema.MARGEN, top=tema.MARGEN),
                ft.Container(content=boton_favorito(favorito, tam=40), right=tema.MARGEN, top=tema.MARGEN),
                ft.Container(content=contador, right=tema.MARGEN, bottom=tema.MARGEN),
            ]
        ),
    )


def aparecer(control: ft.Control) -> None:
    """Hace el fundido de entrada (opacidad 0 -> 1, 220 ms) de un control creado con opacidad 0."""
    control.opacity = 1
    _actualizar(control)


# ----------------------------------------------------------------------------
# Barras fijas: compra y navegación
# ----------------------------------------------------------------------------


def barra_compra(on_chat: Optional[Callable] = None, on_comprar: Optional[Callable] = None) -> ft.Container:
    """Barra de compra fija: fondo `superficie`, línea superior de 1 px, "Chat" y "Comprar" mitad y mitad."""
    c = t()
    return ft.Container(
        bgcolor=c.superficie,
        border=ft.border.only(top=ft.BorderSide(tema.GROSOR_LINEA, c.linea)),
        padding=ft.padding.only(left=tema.MARGEN, right=tema.MARGEN, top=tema.ESP_12, bottom=tema.ESP_12),
        content=ft.SafeArea(
            top=False,
            minimum_padding=0,
            content=ft.Row(
                [
                    boton_secundario("Chat", on_chat, expand=True),
                    boton_principal("Comprar", on_comprar, expand=True),
                ],
                spacing=tema.ESP_12,
            ),
        ),
    )


def barra_navegacion(indice: int = 0, on_cambio: Optional[Callable[[int], None]] = None, on_mas: Optional[Callable] = None) -> ft.Container:
    """Barra inferior: 4 iconos de línea (24) y un "+" central en círculo `tinta` de 52.

    `indice` 0..3 = inicio, guardados, mensajes, perfil. El activo lleva la variante rellena y `tinta`;
    el resto, de línea y `tinta_suave`. `on_cambio(i)` y `on_mas()` son los callbacks.
    """
    c = t()
    items = [
        (ft.Icons.HOME_OUTLINED, ft.Icons.HOME_ROUNDED),
        (ft.Icons.FAVORITE_BORDER_ROUNDED, ft.Icons.FAVORITE_ROUNDED),
        (ft.Icons.CHAT_BUBBLE_OUTLINE_ROUNDED, ft.Icons.CHAT_BUBBLE_ROUNDED),
        (ft.Icons.PERSON_OUTLINE_ROUNDED, ft.Icons.PERSON_ROUNDED),
    ]

    def _icono(i):
        activo = i == indice
        return ft.GestureDetector(
            content=ft.Container(
                width=56,
                height=tema.ALTO_BARRA_NAV,
                alignment=ft.alignment.center,
                content=ft.Icon(items[i][1] if activo else items[i][0], size=tema.TAM_ICONO, color=c.tinta if activo else c.tinta_suave),
            ),
            on_tap=(lambda _e, i=i: on_cambio(i)) if on_cambio else None,
            mouse_cursor=ft.MouseCursor.CLICK,
        )

    mas = _tocable(
        ft.Container(
            width=tema.TAM_MAS,
            height=tema.TAM_MAS,
            border_radius=tema.TAM_MAS / 2,
            bgcolor=c.tinta,
            alignment=ft.alignment.center,
            content=ft.Icon(ft.Icons.ADD_ROUNDED, size=28, color=c.sobre_tinta),
        ),
        (lambda _e: on_mas()) if on_mas else None,
    )
    return ft.Container(
        data="barra_navegacion",
        bgcolor=c.superficie,
        border=ft.border.only(top=ft.BorderSide(tema.GROSOR_LINEA, c.linea)),
        content=ft.SafeArea(
            top=False,
            minimum_padding=0,
            content=ft.Row(
                [_icono(0), _icono(1), mas, _icono(2), _icono(3)],
                alignment=ft.MainAxisAlignment.SPACE_EVENLY,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                height=tema.ALTO_BARRA_NAV,
            ),
        ),
    )


# ----------------------------------------------------------------------------
# Chat y publicar
# ----------------------------------------------------------------------------


def burbuja_chat(contenido: str, mia: bool = False) -> ft.Row:
    """Burbuja de chat (radio 20, "persona"): las mías en `tinta`/`sobre_tinta`, las otras en `foto`/`tinta`.

    Ocupa como máximo ~78 % del ancho (78/22 de flex) y se ajusta al texto.
    """
    c = t()
    burbuja = ft.Container(
        bgcolor=c.tinta if mia else c.foto,
        border_radius=tema.RADIO_BURBUJA,
        padding=ft.padding.symmetric(horizontal=tema.ESP_16, vertical=tema.ESP_12),
        content=texto(contenido, "cuerpo", color=c.sobre_tinta if mia else c.tinta),
    )
    # Flexible (expand_loose): la burbuja se ajusta al texto pero nunca pasa del 78 % y el texto hace salto de línea.
    burbuja.expand = True
    burbuja.expand_loose = True
    lado = ft.Container(
        expand=78,
        content=ft.Row([burbuja], alignment=ft.MainAxisAlignment.END if mia else ft.MainAxisAlignment.START),
    )
    hueco = ft.Container(expand=22)
    return ft.Row([hueco, lado] if mia else [lado, hueco], spacing=0)


def campo_mensaje(on_enviar: Optional[Callable] = None, sugerencia: str = "Escribe un mensaje") -> ft.Container:
    """Campo de texto en pastilla (`foto`) con botón de enviar en círculo `tinta`."""
    c = t()
    campo = ft.TextField(
        hint_text=sugerencia,
        hint_style=tema.estilo_texto("cuerpo", c.tinta_suave),
        text_style=tema.estilo_texto("cuerpo", c.tinta),
        border=ft.InputBorder.NONE,
        content_padding=ft.padding.all(0),
        cursor_color=c.tinta,
        expand=True,
        dense=True,
    )
    enviar = _tocable(
        ft.Container(
            width=40,
            height=40,
            border_radius=20,
            bgcolor=c.tinta,
            alignment=ft.alignment.center,
            content=ft.Icon(ft.Icons.ARROW_UPWARD_ROUNDED, size=20, color=c.sobre_tinta),
        ),
        on_enviar,
    )
    return ft.Container(
        height=tema.ALTO_BUSCADOR,
        bgcolor=c.foto,
        border_radius=RADIO_PASTILLA,
        padding=ft.padding.only(left=tema.MARGEN, right=4),
        content=ft.Row([campo, enviar], spacing=tema.ESP_8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
    )


def barra_progreso(paso: int, total: int) -> ft.Container:
    """Barra de progreso fina (2 px): tramo hecho en `tinta` sobre `linea`."""
    c = t()
    partes = [ft.Container(expand=max(paso, 0), bgcolor=c.tinta)]
    if total - paso > 0:
        partes.append(ft.Container(expand=total - paso))
    return ft.Container(
        height=tema.GROSOR_PROGRESO,
        bgcolor=c.linea,
        content=ft.Row(partes, spacing=0),
    )


# ----------------------------------------------------------------------------
# Escritorio y web ancha (LEEME 6b). El móvil no usa nada de esto.
# ----------------------------------------------------------------------------

ANCHO_ESCRITORIO = 760  # a partir de aquí cambia la estructura
ANCHO_MAX = 1200  # contenido centrado
ANCHO_COLUMNA = 560  # publicar, acceso y mensajes
MARGEN_ESCRITORIO = tema.ESP_24
ALTO_CABECERA = 72
TAM_FLECHA = 36
SALTO_CHIPS = 300
ANCHO_CABECERA_UNA_LINEA = 1100  # por debajo, los enlaces del registrado pasan a una segunda línea

ENLACES = [("Guardados", "inicio"), ("Mensajes", "chat"), ("Compras", "perfil"), ("Mis anuncios", "perfil")]


def es_escritorio(ancho: float | None) -> bool:
    """True si el ancho de la página pide la estructura de escritorio (>= 760)."""
    return bool(ancho) and ancho >= ANCHO_ESCRITORIO


def ancho_contenido(ancho: float) -> float:
    """Ancho útil: el de la página menos márgenes, con un máximo de 1200."""
    return min(ancho - 2 * MARGEN_ESCRITORIO, ANCHO_MAX)


def columnas_rejilla(ancho: float) -> int:
    """4 columnas desde 1024 y 3 entre 760 y 1023."""
    return 4 if ancho >= 1024 else 3


def centrado(contenido: ft.Control, ancho: float) -> ft.Row:
    """Contenedor de ancho fijo centrado en la página."""
    return ft.Row([ft.Container(width=ancho, content=contenido)], alignment=ft.MainAxisAlignment.CENTER, spacing=0)


def rejilla_escritorio(anuncios: list[dict], ancho: float, on_click: Optional[Callable[[dict], None]] = None, on_favorito: Optional[Callable] = None) -> ft.ResponsiveRow:
    """Rejilla de 3 o 4 columnas (según el ancho de la página) con 2 px de separación."""
    n = columnas_rejilla(ancho)
    return ft.ResponsiveRow(
        [ft.Container(col=12 // n, content=tarjeta_anuncio(a, on_click, on_favorito)) for a in anuncios],
        columns=12,
        spacing=tema.GAP_REJILLA,
        run_spacing=tema.GAP_REJILLA,
    )


def _enlace(contenido: str, al_tocar: Callable) -> ft.GestureDetector:
    return ft.GestureDetector(
        content=texto(contenido, "boton", size=14),
        on_tap=lambda _e: al_tocar(),
        mouse_cursor=ft.MouseCursor.CLICK,
    )


def _pastilla_cabecera(contenido: str, al_tocar: Callable) -> ft.GestureDetector:
    c = t()
    return _tocable(
        ft.Container(
            height=40,
            padding=ft.padding.symmetric(horizontal=tema.ESP_24),
            bgcolor=c.tinta,
            border_radius=RADIO_PASTILLA,
            alignment=ft.alignment.center,
            content=texto(contenido, "boton", color=c.sobre_tinta, size=14),
        ),
        lambda _e: al_tocar(),
    )


def cabecera_escritorio(
    ancho: float,
    on_ir: Callable[[str], None],
    invitado: bool = False,
    avatar_src: str = "",
    on_buscar: Optional[Callable] = None,
    sugerencia: str = "Buscar en Plaza",
) -> ft.Container:
    """Cabecera de escritorio: marca, buscador, enlaces y acciones. Sustituye a la barra inferior.

    Invitado: solo marca, buscador y "Entrar". Registrado: enlaces, campana, "Subir" y avatar.
    `on_ir(pantalla)` navega; `on_buscar(e)` salta al pulsar Intro en el buscador.
    """
    c = t()
    util = ancho_contenido(ancho)
    marca = ft.GestureDetector(
        content=texto("Plaza", "titular", size=24), on_tap=lambda _e: on_ir("inicio"), mouse_cursor=ft.MouseCursor.CLICK
    )
    busca = buscador(sugerencia)
    busca.content.controls[1].on_submit = on_buscar
    enlaces = [] if invitado else [_enlace(n, lambda d=d: on_ir(d)) for n, d in ENLACES]
    una_linea = ancho >= ANCHO_CABECERA_UNA_LINEA
    if invitado:
        acciones = [_pastilla_cabecera("Entrar", lambda: on_ir("perfil"))]
    else:
        campana = ft.Stack(
            [
                ft.Icon(ft.Icons.NOTIFICATIONS_NONE_ROUNDED, size=tema.TAM_ICONO, color=c.tinta),
                ft.Container(width=8, height=8, border_radius=4, bgcolor=c.acento, right=1, top=1),
            ],
            width=tema.TAM_ICONO,
            height=tema.TAM_ICONO,
        )
        acciones = [
            campana,
            _pastilla_cabecera("Subir", lambda: on_ir("publicar")),
            ft.GestureDetector(content=avatar(avatar_src or "CE", 36), on_tap=lambda _e: on_ir("perfil"), mouse_cursor=ft.MouseCursor.CLICK),
        ]
    centro = [ft.Row(enlaces, spacing=tema.ESP_24, tight=True)] if enlaces and una_linea else []
    fila = ft.Row(
        [marca, ft.Container(content=busca, expand=True)]
        + centro
        + [ft.Row(acciones, spacing=tema.ESP_16, tight=True, vertical_alignment=ft.CrossAxisAlignment.CENTER)],
        spacing=tema.ESP_32,
        height=ALTO_CABECERA,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )
    filas: list[ft.Control] = [fila]
    if enlaces and not una_linea:
        filas.append(ft.Container(padding=ft.padding.only(bottom=tema.ESP_12), content=ft.Row(enlaces, spacing=tema.ESP_24, alignment=ft.MainAxisAlignment.CENTER)))
    return ft.Container(
        data="cabecera_escritorio",
        bgcolor=c.fondo,
        border=ft.border.only(bottom=ft.BorderSide(tema.GROSOR_LINEA, c.linea)),
        content=centrado(ft.Column(filas, spacing=0, tight=True), util),
    )


def _flecha(icono, al_tocar: Callable) -> ft.Container:
    c = t()
    return ft.Container(
        width=TAM_FLECHA,
        height=TAM_FLECHA,
        border_radius=TAM_FLECHA / 2,
        border=ft.border.all(tema.GROSOR_LINEA, c.linea),
        alignment=ft.alignment.center,
        content=ft.Icon(icono, size=20, color=c.tinta),
        on_click=al_tocar,
    )


def fila_chips_escritorio(
    opciones: list[str], ancho: float, elegido: str | None = None, on_cambio: Optional[Callable[[str], None]] = None
) -> ft.Row:
    """Chips con dos flechas a la derecha que desplazan la fila 300 px. Cada una se oculta en su extremo.

    `ancho` es el hueco disponible: si los chips caben enteros no se muestra ninguna flecha.
    Devuelve `Row([fila_desplazable, flecha_izquierda, flecha_derecha])`.
    """
    fila = fila_chips(opciones, elegido, on_cambio)
    fila.controls = fila.controls[1:-1]  # sin el margen lateral del móvil
    fila.auto_scroll = False
    fila.expand = True

    def _mover(delta):
        return lambda _e: fila.scroll_to(delta=delta, duration=tema.ANIM_CHIP_MS)

    izquierda = _flecha(ft.Icons.CHEVRON_LEFT_ROUNDED, _mover(-SALTO_CHIPS))
    derecha = _flecha(ft.Icons.CHEVRON_RIGHT_ROUNDED, _mover(SALTO_CHIPS))
    # Estimación del ancho de los chips (letra de 14): antes de pintar Flet no da medidas.
    no_caben = sum(len(o) * 7.5 + 2 * tema.PADDING_CHIP + tema.ESP_8 for o in opciones) > ancho
    izquierda.visible = False
    derecha.visible = no_caben

    def _al_desplazar(e: ft.OnScrollEvent):
        izquierda.visible = e.pixels > e.min_scroll_extent + 1
        derecha.visible = e.pixels < e.max_scroll_extent - 1
        _actualizar(izquierda)
        _actualizar(derecha)

    fila.on_scroll_interval = 50
    fila.on_scroll = _al_desplazar
    return ft.Row([fila, izquierda, derecha], spacing=tema.ESP_8, height=tema.ALTO_CHIP)


def botones_compra(on_chat: Optional[Callable] = None, on_comprar: Optional[Callable] = None) -> ft.Row:
    """"Chat" y "Comprar" a su ancho natural, para la columna derecha de la ficha de escritorio."""
    botones = [boton_secundario("Chat", on_chat, expand=True), boton_principal("Comprar", on_comprar, expand=True)]
    for b in botones:
        b.expand = None
        b.content.width = None
        b.content.padding = ft.padding.symmetric(horizontal=tema.ESP_48)
    return ft.Row(botones, spacing=tema.ESP_12)
