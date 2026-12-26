"""Demo del kit "Marketplace premium": las 5 pantallas del LEEME con datos falsos.

    python demo.py                          # ventana de escritorio 390x844 con selector de pantallas
    python demo.py --pantalla ficha         # abre directamente una pantalla (sin selector)
    python demo.py --oscuro                 # modo oscuro
    python demo.py --web 8551               # servidor web sin abrir navegador (lo usa capturar.py)
    python demo.py --web 8551 --abrir       # idem, abriendo el navegador
    python demo.py --invitado               # cabecera de escritorio sin sesión

Pantallas: inicio, buscar, ficha, publicar (paso 1 fotos), precio (paso 3), chat, perfil.
Con 760 px de ancho o más se usa la estructura de escritorio (LEEME 6b) y se readapta al redimensionar.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import flet as ft

import componentes as co
import tema
from tema import t, texto

KIT = Path(__file__).resolve().parent
PANTALLAS = ["inicio", "buscar", "ficha", "publicar", "precio", "chat", "perfil"]


def foto(palabra: str) -> str:
    return f"https://picsum.photos/seed/{palabra}/800/1000"


ANUNCIOS = [
    {"titulo": "Zapatillas Nike Pegasus 40", "precio": 65, "precio_antes": 90, "imagen": foto("zapatillas"), "condicion": "Como nuevo", "ciudad": "Madrid", "favorito": True,
     "talla": "42", "marca": "Nike", "categoria": "Deporte"},
    {"titulo": "Chaqueta de plumas negra", "precio": 48, "imagen": foto("chaqueta"), "condicion": "Buen estado", "ciudad": "Madrid", "estado": "reservado"},
    {"titulo": "Bicicleta de carretera Orbea", "precio": 1250, "imagen": foto("bicicleta"), "condicion": "Muy buen estado", "ciudad": "Getafe"},
    {"titulo": "Cámara Fujifilm X-T30", "precio": 12.5 * 52, "imagen": foto("camara"), "condicion": "Como nuevo", "ciudad": "Alcalá"},
    {"titulo": "Sofá de dos plazas lino", "precio": 180, "imagen": foto("sofa"), "condicion": "Buen estado", "ciudad": "Madrid", "favorito": True},
    {"titulo": "Auriculares Sony WH-1000XM4", "precio": 125.5, "imagen": foto("auriculares"), "condicion": "Como nuevo", "ciudad": "Leganés"},
    {"titulo": "Reloj Casio vintage", "precio": 35, "imagen": foto("reloj"), "condicion": "Usado", "ciudad": "Madrid", "estado": "vendido"},
    {"titulo": "Guitarra acústica Yamaha", "precio": 95, "imagen": foto("guitarra"), "condicion": "Buen estado", "ciudad": "Móstoles"},
]

CATEGORIAS = ["Todo", "Moda", "Deporte", "Tecnología", "Hogar", "Motor", "Música", "Niños"]
# En escritorio hay más categorías para que la fila se desplace y se vean las flechas.
CATEGORIAS_ESCRITORIO = CATEGORIAS + ["Libros", "Jardín", "Mascotas", "Coleccionismo", "Videojuegos", "Electrodomésticos", "Muebles", "Herramientas", "Fotografía"]
DESCRIPCION = (
    "Las he usado muy poco, un par de salidas cortas. Siguen como el primer día, sin marcas en la suela. "
    "Incluyo la caja original. Entrega en mano por el centro de Madrid."
)
VENDEDOR = {"nombre": "Lucía Martín", "avatar": "https://picsum.photos/seed/lucia/200/200", "ventas": 32}


def pantalla_inicio(ir):
    c = t()
    campana = ft.Stack(
        [
            ft.Icon(ft.Icons.NOTIFICATIONS_NONE_ROUNDED, size=tema.TAM_ICONO, color=c.tinta),
            ft.Container(width=8, height=8, border_radius=4, bgcolor=c.acento, right=1, top=1),
        ],
        width=tema.TAM_ICONO,
        height=tema.TAM_ICONO,
    )
    cabecera = ft.Container(
        padding=ft.padding.only(left=tema.MARGEN, right=tema.MARGEN, top=tema.ESP_16, bottom=tema.ESP_12),
        content=ft.Row(
            [
                texto("Plaza", "titular", size=24),
                ft.Row([campana, co.avatar(VENDEDOR["avatar"], 32)], spacing=tema.ESP_16, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
    )
    cuerpo = ft.Column(
        [
            cabecera,
            ft.Container(padding=ft.padding.symmetric(horizontal=tema.MARGEN), content=co.buscador("Busca zapatillas, bicis, sofás...")),
            ft.Container(height=tema.ESP_12),
            co.fila_chips(CATEGORIAS, "Todo"),
            ft.Container(height=tema.ESP_24),
            co.encabezado_seccion("Cerca de ti", "Ver todo"),
            ft.Container(height=tema.ESP_12),
            co.rejilla_anuncios(ANUNCIOS, on_click=lambda a: ir("ficha", a)),
        ],
        spacing=0,
        scroll=ft.ScrollMode.HIDDEN,
        expand=True,
    )
    return cuerpo, co.barra_navegacion(0, lambda i: ir(["inicio", "inicio", "chat", "perfil"][i]), lambda: ir("publicar")), None


def pantalla_ficha(ir, anuncio=None):
    c = t()
    a = anuncio or ANUNCIOS[0]
    meta = f"{a['condicion']} · {a['ciudad']} · hace 2 h"
    imagen = co.foto_principal(a["imagen"], 1, 6, on_atras=lambda _e: ir("inicio"), favorito=a.get("favorito", False))
    precio_txt = texto(co.precio_es(a["precio"]), "precio_xl", color=c.acento if a.get("precio_antes") else None)
    cuerpo = ft.Column(
        [
            imagen,
            ft.Container(
                padding=ft.padding.only(left=tema.MARGEN, right=tema.MARGEN, top=tema.ESP_16, bottom=tema.ESP_16),
                content=ft.Column(
                    [precio_txt, texto(a["titulo"], "titulo_ficha"), co.etiqueta(meta)],
                    spacing=tema.ESP_8,
                ),
            ),
            co.separador(),
            co.fila_vendedor(VENDEDOR["nombre"], VENDEDOR["avatar"], "4,9", VENDEDOR["ventas"], "1 h"),
            co.separador(),
            ft.Container(
                padding=tema.MARGEN,
                content=texto(DESCRIPCION, "cuerpo"),
            ),
            ft.Container(
                padding=ft.padding.symmetric(horizontal=tema.MARGEN),
                content=ft.Column(
                    [
                        co.fila_dato("Estado", a["condicion"]),
                        co.fila_dato("Categoría", a.get("categoria", "Deporte")),
                        co.fila_dato("Marca", a.get("marca", "Sin marca")),
                        co.fila_dato("Talla", a.get("talla", "Única")),
                        co.fila_dato("Ubicación", a["ciudad"]),
                    ],
                    spacing=0,
                ),
            ),
            ft.Container(height=tema.ESP_24),
        ],
        spacing=0,
        scroll=ft.ScrollMode.HIDDEN,
        expand=True,
    )
    return cuerpo, co.barra_compra(lambda _e: ir("chat"), lambda _e: None), lambda: co.aparecer(imagen)


def _cabecera_publicar(paso, titulo, ir):
    return ft.Column(
        [
            co.barra_progreso(paso, 4),
            ft.Container(
                padding=ft.padding.only(left=tema.MARGEN, right=tema.MARGEN, top=tema.ESP_24, bottom=tema.ESP_8),
                content=ft.Column(
                    [co.etiqueta(f"{paso} / 4"), texto(titulo, "titular")],
                    spacing=tema.ESP_8,
                ),
            ),
        ],
        spacing=0,
    )


def _boton_continuar(ir, destino):
    c = t()
    return ft.Container(
        padding=ft.padding.all(tema.MARGEN),
        bgcolor=c.superficie,
        border=ft.border.only(top=ft.BorderSide(tema.GROSOR_LINEA, c.linea)),
        content=ft.SafeArea(top=False, minimum_padding=0, content=co.boton_principal("Continuar", lambda _e: ir(destino))),
    )


def pantalla_publicar(ir):
    c = t()
    cuerpo = ft.Column(
        [
            _cabecera_publicar(1, "Fotos", ir),
            ft.Container(
                padding=ft.padding.symmetric(horizontal=tema.MARGEN),
                content=texto("Sube hasta 6 fotos con buena luz. La primera será la portada.", "cuerpo", color=c.tinta_suave),
            ),
            ft.Container(height=tema.ESP_24),
            ft.Container(padding=ft.padding.symmetric(horizontal=tema.MARGEN), content=co.rejilla_huecos(6)),
        ],
        spacing=0,
        scroll=ft.ScrollMode.HIDDEN,
        expand=True,
    )
    return cuerpo, _boton_continuar(ir, "precio"), None


def pantalla_precio(ir):
    c = t()
    cuerpo = ft.Column(
        [
            _cabecera_publicar(3, "Precio", ir),
            ft.Container(expand=True),
            ft.Container(
                alignment=ft.alignment.center,
                content=ft.Row(
                    [
                        texto("45", "precio_xl", size=64),
                        texto("€", "precio_xl", size=64, color=c.tinta_suave),
                    ],
                    alignment=ft.MainAxisAlignment.CENTER,
                    spacing=tema.ESP_8,
                ),
            ),
            ft.Container(
                alignment=ft.alignment.center,
                padding=ft.padding.only(top=tema.ESP_12),
                content=co.etiqueta("Se suelen vender entre 40 y 55 €"),
            ),
            ft.Container(expand=True),
        ],
        spacing=0,
        expand=True,
    )
    return cuerpo, _boton_continuar(ir, "publicar"), None


def pantalla_chat(ir):
    c = t()
    a = ANUNCIOS[0]
    fijado = ft.Container(
        padding=tema.MARGEN,
        border=ft.border.only(bottom=ft.BorderSide(tema.GROSOR_LINEA, c.linea)),
        content=ft.Row(
            [
                ft.Container(width=48, height=48, bgcolor=c.foto, image=ft.DecorationImage(src=a["imagen"], fit=ft.ImageFit.COVER)),
                ft.Column(
                    [texto(a["titulo"], "titulo", max_lines=1, overflow=ft.TextOverflow.ELLIPSIS), texto(co.precio_es(a["precio"]), "precio")],
                    spacing=tema.ESP_4,
                    expand=True,
                ),
            ],
            spacing=tema.ESP_12,
        ),
    )
    cabecera = ft.Container(
        padding=ft.padding.only(left=tema.MARGEN, right=tema.MARGEN, top=tema.ESP_16, bottom=tema.ESP_12),
        content=ft.Row(
            [
                ft.GestureDetector(content=ft.Icon(ft.Icons.ARROW_BACK_ROUNDED, size=tema.TAM_ICONO, color=c.tinta), on_tap=lambda _e: ir("inicio")),
                co.avatar(VENDEDOR["avatar"], 36),
                ft.Column([texto("Lucía Martín", "boton"), co.etiqueta("En línea")], spacing=2),
            ],
            spacing=tema.ESP_12,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
    )
    mensajes = ft.Column(
        [
            co.burbuja_chat("Hola Lucía, ¿siguen disponibles las zapatillas?", True),
            co.burbuja_chat("¡Hola! Sí, siguen disponibles. Están como nuevas, las usé dos veces.", False),
            co.burbuja_chat("Genial. ¿Aceptarías 55 € si las recojo hoy?", True),
            co.burbuja_chat("Mmm, te las dejo en 60 € y te regalo unos cordones de repuesto.", False),
            co.burbuja_chat("Trato hecho. ¿Quedamos en Atocha a las 19:00?", True),
            co.burbuja_chat("Perfecto, allí nos vemos.", False),
        ],
        spacing=tema.ESP_8,
    )
    cuerpo = ft.Column(
        [
            cabecera,
            fijado,
            ft.Container(padding=tema.MARGEN, content=mensajes, expand=True),
        ],
        spacing=0,
        expand=True,
    )
    pie = ft.Container(
        bgcolor=c.superficie,
        border=ft.border.only(top=ft.BorderSide(tema.GROSOR_LINEA, c.linea)),
        padding=ft.padding.all(tema.ESP_12),
        content=ft.SafeArea(top=False, minimum_padding=0, content=co.campo_mensaje()),
    )
    return cuerpo, pie, None


def pantalla_perfil(ir):
    c = t()

    def cifra(n, etq):
        return ft.Container(
            expand=True,
            padding=ft.padding.symmetric(vertical=tema.ESP_16),
            content=ft.Column(
                [texto(n, "precio_xl", size=30), co.etiqueta(etq)],
                spacing=0,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )

    cifras = ft.Container(
        border=ft.border.only(top=ft.BorderSide(tema.GROSOR_LINEA, c.linea), bottom=ft.BorderSide(tema.GROSOR_LINEA, c.linea)),
        content=ft.Row([cifra("12", "En venta"), co.separador(True), cifra("48", "Vendidos"), co.separador(True), cifra("37", "Opiniones")], spacing=0, height=84),
    )
    cabecera = ft.Container(
        padding=ft.padding.only(left=tema.MARGEN, right=tema.MARGEN, top=tema.ESP_32, bottom=tema.ESP_24),
        content=ft.Column(
            [
                co.avatar(VENDEDOR["avatar"], 72),
                ft.Container(height=tema.ESP_4),
                texto("Lucía Martín", "titular", size=28),
                co.linea_valoracion("4,9", "Madrid · en Plaza desde 2025", size=14),
            ],
            spacing=tema.ESP_8,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        ),
    )
    cuerpo = ft.Column(
        [
            cabecera,
            cifras,
            ft.Container(height=tema.ESP_16),
            ft.Container(alignment=ft.alignment.center, content=co.interruptor(["En venta", "Vendidos"], "En venta")),
            ft.Container(height=tema.ESP_16),
            co.rejilla_anuncios(ANUNCIOS[:6], on_click=lambda a: ir("ficha", a)),
        ],
        spacing=0,
        scroll=ft.ScrollMode.HIDDEN,
        expand=True,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )
    return cuerpo, co.barra_navegacion(3, lambda i: ir(["inicio", "inicio", "chat", "perfil"][i]), lambda: ir("publicar")), None


def pantalla_buscar(ir):
    cuerpo = ft.Column(
        [
            ft.Container(
                padding=ft.padding.only(left=tema.MARGEN, right=tema.MARGEN, top=tema.ESP_16, bottom=tema.ESP_12),
                content=texto("Buscar", "titular"),
            ),
            ft.Container(padding=ft.padding.symmetric(horizontal=tema.MARGEN), content=co.buscador("Busca zapatillas, bicis, sofás...")),
            ft.Container(height=tema.ESP_12),
            co.fila_chips(CATEGORIAS, "Todo"),
            ft.Container(height=tema.ESP_24),
            co.encabezado_seccion("Resultados", f"{len(ANUNCIOS)} anuncios"),
            ft.Container(height=tema.ESP_12),
            co.rejilla_anuncios(ANUNCIOS, on_click=lambda a: ir("ficha", a)),
        ],
        spacing=0,
        scroll=ft.ScrollMode.HIDDEN,
        expand=True,
    )
    return cuerpo, co.barra_navegacion(0, lambda i: ir(["inicio", "inicio", "chat", "perfil"][i]), lambda: ir("publicar")), None


# ---------------------------------------------------------------------------- escritorio


def _pagina_escritorio(bloques, ancho):
    """Cuerpo con scroll y todo el contenido centrado en el ancho útil."""
    util = co.ancho_contenido(ancho)
    return ft.Column(
        [ft.Container(height=tema.ESP_24), co.centrado(ft.Column(bloques, spacing=0), util), ft.Container(height=tema.ESP_48)],
        spacing=0,
        scroll=ft.ScrollMode.AUTO,
        expand=True,
    )


def _titulo_escritorio(titulo, accion=None, on_click=None):
    cab = co.encabezado_seccion(titulo, accion, on_click)
    cab.padding = 0  # alineado con los bordes de la rejilla
    return cab


def escritorio_listado(ir, ancho, titulo, accion, on_accion=None):
    bloques = [
        co.fila_chips_escritorio(CATEGORIAS_ESCRITORIO, co.ancho_contenido(ancho), "Todo"),
        ft.Container(height=tema.ESP_32),
        _titulo_escritorio(titulo, accion, on_accion),
        ft.Container(height=tema.ESP_12),
        co.rejilla_escritorio(ANUNCIOS, ancho, on_click=lambda a: ir("ficha", a)),
    ]
    return _pagina_escritorio(bloques, ancho), None


def escritorio_ficha(ir, ancho, anuncio=None):
    c = t()
    a = anuncio or ANUNCIOS[0]
    util = co.ancho_contenido(ancho)
    izquierda = round((util - tema.ESP_32) * 0.6)
    derecha = util - tema.ESP_32 - izquierda
    imagen = co.foto_principal(a["imagen"], 1, 6, on_atras=lambda _e: ir("inicio"), favorito=a.get("favorito", False))
    # Con aspect_ratio el ancho lo fija un contenedor exterior; si no, la foto no tiene límite dentro del Row.
    vendedor = co.fila_vendedor(VENDEDOR["nombre"], VENDEDOR["avatar"], "4,9", VENDEDOR["ventas"], "1 h")
    vendedor.content.padding = ft.padding.symmetric(vertical=tema.ESP_16)
    info = ft.Column(
        [
            texto(co.precio_es(a["precio"]), "precio_xl", color=c.acento if a.get("precio_antes") else None),
            ft.Container(height=tema.ESP_8),
            texto(a["titulo"], "titulo_ficha"),
            ft.Container(height=tema.ESP_8),
            co.etiqueta(f"{a['condicion']} · {a['ciudad']} · hace 2 h"),
            ft.Container(height=tema.ESP_24),
            co.botones_compra(lambda _e: ir("chat"), lambda _e: None),
            ft.Container(height=tema.ESP_24),
            co.separador(),
            vendedor,
            co.separador(),
            ft.Container(padding=ft.padding.symmetric(vertical=tema.ESP_16), content=texto(DESCRIPCION, "cuerpo")),
            co.fila_dato("Estado", a["condicion"]),
            co.fila_dato("Categoría", a.get("categoria", "Deporte")),
            co.fila_dato("Marca", a.get("marca", "Sin marca")),
            co.fila_dato("Talla", a.get("talla", "Única")),
            co.fila_dato("Ubicación", a["ciudad"]),
        ],
        spacing=0,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )
    dos = ft.Row(
        [ft.Container(width=izquierda, content=imagen), ft.Container(width=derecha, content=info)],
        spacing=tema.ESP_32,
        vertical_alignment=ft.CrossAxisAlignment.START,
    )
    return _pagina_escritorio([dos], ancho), lambda: co.aparecer(imagen)


def escritorio_perfil(ir, ancho):
    cuerpo_movil, _pie, _tras = pantalla_perfil(ir)
    cabecera, cifras, _e1, selector_venta, _e2, _rejilla = cuerpo_movil.controls
    cabecera.padding = ft.padding.only(bottom=tema.ESP_24)
    angosto = co.ANCHO_COLUMNA
    bloques = [
        co.centrado(cabecera, angosto),
        co.centrado(cifras, angosto),
        ft.Container(height=tema.ESP_24),
        selector_venta,
        ft.Container(height=tema.ESP_24),
        co.rejilla_escritorio(ANUNCIOS, ancho, on_click=lambda a: ir("ficha", a)),
    ]
    return _pagina_escritorio(bloques, ancho), None


def escritorio_columna(ir, pantalla):
    """Publicar, precio y mensajes: la pantalla de móvil en una columna centrada de 560."""
    cuerpo, pie, tras = CONSTRUCTORES[pantalla](ir)
    columna = ft.Container(width=co.ANCHO_COLUMNA, content=ft.Column([cuerpo, pie], spacing=0, expand=True))
    return ft.Row([columna], alignment=ft.MainAxisAlignment.CENTER, vertical_alignment=ft.CrossAxisAlignment.STRETCH, expand=True), tras


def construir_vista(pantalla, ancho, ir, anuncio=None, invitado=False):
    """Devuelve (controles de la pantalla, función tras pintar) para móvil o escritorio según `ancho`."""
    if not co.es_escritorio(ancho):
        args = (ir, anuncio) if pantalla == "ficha" else (ir,)
        cuerpo, pie, tras = CONSTRUCTORES[pantalla](*args)
        return [x for x in (cuerpo, pie) if x is not None], tras
    cabecera = co.cabecera_escritorio(
        ancho, ir, invitado=invitado, avatar_src=VENDEDOR["avatar"],
        on_buscar=lambda _e: ir("buscar"), sugerencia="Busca zapatillas, bicis, sofás...",
    )
    if pantalla == "inicio":
        cuerpo, tras = escritorio_listado(ir, ancho, "Cerca de ti", "Ver todo", lambda _e: ir("buscar"))
    elif pantalla == "buscar":
        cuerpo, tras = escritorio_listado(ir, ancho, "Resultados", f"{len(ANUNCIOS)} anuncios")
    elif pantalla == "ficha":
        cuerpo, tras = escritorio_ficha(ir, ancho, anuncio)
    elif pantalla == "perfil":
        cuerpo, tras = escritorio_perfil(ir, ancho)
    else:
        cuerpo, tras = escritorio_columna(ir, pantalla)
    return [cabecera, cuerpo], tras


CONSTRUCTORES = {
    "inicio": pantalla_inicio,
    "buscar": pantalla_buscar,
    "ficha": pantalla_ficha,
    "publicar": pantalla_publicar,
    "precio": pantalla_precio,
    "chat": pantalla_chat,
    "perfil": pantalla_perfil,
}


def crear_main(pantalla_inicial: str, oscuro: bool, con_selector: bool, invitado: bool = False):
    def main(page: ft.Page):
        page.title = "Plaza - kit marketplace premium"
        try:
            page.window.width = 390
            page.window.height = 844
            page.window.resizable = True
        except Exception:
            pass
        estado = {"pantalla": pantalla_inicial, "oscuro": oscuro, "anuncio": None, "forma": None}

        def forma():
            """Lo que obliga a repintar al redimensionar: en móvil nada, en escritorio el ancho."""
            return page.width if co.es_escritorio(page.width) else "movil"

        def dibujar(pantalla=None, anuncio=None):
            if pantalla:
                estado["pantalla"] = pantalla
                estado["anuncio"] = anuncio
            estado["forma"] = forma()
            tema.aplicar_tema(page, estado["oscuro"], "fuentes")
            partes, tras = construir_vista(estado["pantalla"], page.width, ir_a, estado["anuncio"], invitado)
            if con_selector:
                partes.insert(0, selector())
            page.controls.clear()
            page.add(ft.Column(partes, spacing=0, expand=True))
            if tras:
                tras()

        def ir_a(pantalla, anuncio=None):
            dibujar(pantalla, anuncio)

        def selector():
            c = t()
            piezas = []
            for p in PANTALLAS:
                activo = p == estado["pantalla"]
                piezas.append(
                    ft.GestureDetector(
                        content=ft.Container(padding=ft.padding.symmetric(horizontal=6, vertical=4), content=texto(p, "etiqueta", size=9, color=c.tinta if activo else c.tinta_suave)),
                        on_tap=lambda _e, p=p: ir_a(p),
                    )
                )

            def _modo(_e):
                estado["oscuro"] = not estado["oscuro"]
                dibujar()

            piezas.append(
                ft.GestureDetector(
                    content=ft.Container(padding=ft.padding.symmetric(horizontal=6, vertical=4), content=texto("claro/oscuro", "etiqueta", size=9, color=c.tinta_suave)),
                    on_tap=_modo,
                )
            )
            return ft.Container(
                bgcolor=c.fondo,
                border=ft.border.only(bottom=ft.BorderSide(tema.GROSOR_LINEA, c.linea)),
                content=ft.Row(piezas, alignment=ft.MainAxisAlignment.CENTER, spacing=0, scroll=ft.ScrollMode.HIDDEN),
            )

        def al_redimensionar(_e):
            if forma() != estado["forma"]:
                dibujar()

        page.on_resized = al_redimensionar
        dibujar()

    return main


def cli():
    ap = argparse.ArgumentParser(description="Demo del kit marketplace premium")
    ap.add_argument("--pantalla", choices=PANTALLAS, help="abre esta pantalla (y oculta el selector)")
    ap.add_argument("--oscuro", action="store_true", help="modo oscuro")
    ap.add_argument("--web", type=int, metavar="PUERTO", help="sirve la demo como web en ese puerto (sin abrir navegador)")
    ap.add_argument("--invitado", action="store_true", help="escritorio sin sesión iniciada")
    ap.add_argument("--abrir", action="store_true", help="con --web, abre el navegador")
    return ap.parse_args()


if __name__ == "__main__":
    a = cli()
    main = crear_main(a.pantalla or "inicio", a.oscuro, a.pantalla is None, a.invitado)
    if a.web:
        ft.app(main, assets_dir=str(KIT), view=ft.AppView.WEB_BROWSER if a.abrir else None, port=a.web)
    else:
        ft.app(main, assets_dir=str(KIT))
