"""Tema del kit "Marketplace premium" (Flet 0.28.3).

Fuente de verdad: LEEME.md. Aquí viven los tokens de color (claro/oscuro), las
medidas, los estilos de texto y `aplicar_tema(page)`. Sin dependencias salvo flet.

Uso mínimo::

    import flet as ft
    from tema import aplicar_tema, texto

    def main(page: ft.Page):
        aplicar_tema(page)                     # claro (oscuro=True para el oscuro)
        page.add(texto("Cerca de ti", "titular"))

    ft.app(main, assets_dir="carpeta_que_contiene_fuentes")

Las fuentes: `page.fonts` usa rutas RELATIVAS a `assets_dir` de `ft.app(...)`.
Si `assets_dir` es la carpeta del kit, `ruta_fuentes="fuentes"` es lo correcto; si
copias las fuentes a `src/assets/fuentes/`, usa `assets_dir="src/assets"` y deja
`ruta_fuentes="fuentes"`.
"""
from __future__ import annotations

import flet as ft

# ----------------------------------------------------------------------------
# 1. Colores (tabla 2 del LEEME)
# ----------------------------------------------------------------------------


class Tokens:
    """Conjunto de colores de un modo (claro u oscuro). Acceso por atributo o `t["fondo"]`."""

    def __init__(self, **colores: str):
        self.__dict__.update(colores)

    def __getitem__(self, nombre: str) -> str:
        return self.__dict__[nombre]


CLARO = Tokens(
    fondo="#FAFAF8",
    superficie="#FFFFFF",
    foto="#F1F0EC",
    tinta="#111111",
    tinta_suave="#6E6E6A",
    linea="#E6E4DF",
    acento="#FF5A1F",
    sobre_tinta="#FFFFFF",
)

OSCURO = Tokens(
    fondo="#0D0D0C",
    superficie="#161615",
    foto="#1E1E1C",
    tinta="#F5F4F0",
    tinta_suave="#9C9A94",
    linea="#2A2927",
    acento="#FF6A33",
    sobre_tinta="#0D0D0C",
)

# Modo activo. Lo cambia `aplicar_tema`; los componentes lo leen con `t()`.
_estado = {"tokens": CLARO, "oscuro": False}


def t() -> Tokens:
    """Devuelve los tokens del modo activo (claro u oscuro)."""
    return _estado["tokens"]


def es_oscuro() -> bool:
    """True si el modo activo es el oscuro."""
    return _estado["oscuro"]


# Colores fijos que el LEEME define fuera de la tabla (círculos sobre foto).
BLANCO_FAVORITO = ft.Colors.with_opacity(0.9, "#FFFFFF")  # círculo favorito: blanco al 90 %
NEGRO_FAVORITO_ICONO = "#111111"  # corazón de línea sobre ese círculo (siempre sobre blanco)

# ----------------------------------------------------------------------------
# 2. Espaciado y medidas (sección 5)
# ----------------------------------------------------------------------------

ESP_4, ESP_8, ESP_12, ESP_16, ESP_24, ESP_32, ESP_48 = 4, 8, 12, 16, 24, 32, 48
MARGEN = 16  # márgenes laterales de pantalla

ALTO_BOTON = 56
ALTO_CHIP = 36
PADDING_CHIP = 16
ALTO_BUSCADOR = 48
GAP_REJILLA = 2
RATIO_FOTO = 4 / 5  # ancho / alto (4:5)
PADDING_TARJETA_H = 12
PADDING_TARJETA_V = 10
ALTO_BARRA_NAV = 64
TAM_ICONO = 24
TAM_MAS = 52
TAM_FAVORITO = 32
RADIO_BURBUJA = 20
ANCHO_BURBUJA_MAX = 0.78
GROSOR_LINEA = 1
GROSOR_PROGRESO = 2
ANIM_BOTON_MS = 120
ANIM_CHIP_MS = 180
ANIM_FOTO_MS = 220
ESCALA_PULSADO = 0.97

# Nombres de familia registrados en page.fonts
FUENTE_TITULOS = "Barlow Condensed"
FUENTE_CUERPO = "Hanken Grotesk"

# ----------------------------------------------------------------------------
# 3. Estilos de texto (tabla 3)
# ----------------------------------------------------------------------------

W = ft.FontWeight

# nombre: (familia, tamaño, peso, mayúsculas, altura de línea, letter-spacing)
ESTILOS: dict[str, tuple[str, float, ft.FontWeight, bool, float | None, float]] = {
    "precio_xl": (FUENTE_TITULOS, 44, W.W_700, False, None, 0),
    "titular": (FUENTE_TITULOS, 34, W.W_700, True, 0.95, 0),
    "seccion": (FUENTE_TITULOS, 22, W.W_700, True, None, 0),
    "precio": (FUENTE_TITULOS, 22, W.W_700, False, None, 0),
    "cuerpo": (FUENTE_CUERPO, 15, W.W_400, False, 1.45, 0),
    "titulo": (FUENTE_CUERPO, 14, W.W_500, False, None, 0),
    "titulo_ficha": (FUENTE_CUERPO, 18, W.W_500, False, None, 0),
    "etiqueta": (FUENTE_CUERPO, 11, W.W_600, True, None, 1.2),
    "boton": (FUENTE_CUERPO, 15, W.W_600, False, None, 0),
}


def estilo_texto(estilo: str, color: str | None = None, size: float | None = None) -> ft.TextStyle:
    """Devuelve un `ft.TextStyle` de la tabla 3. `color` por defecto = `tinta`; `size` sobrescribe el tamaño."""
    familia, tam, peso, _may, altura, tracking = ESTILOS[estilo]
    return ft.TextStyle(
        font_family=familia,
        size=size or tam,
        weight=peso,
        height=altura,
        letter_spacing=tracking,
        color=color or t().tinta,
    )


def texto(
    contenido: str,
    estilo: str = "cuerpo",
    color: str | None = None,
    size: float | None = None,
    **kwargs,
) -> ft.Text:
    """Devuelve un `ft.Text` con un estilo de la tabla 3 (p. ej. `texto("35 €", "precio")`).

    Pasa las MAYÚSCULAS automáticamente en `titular`, `seccion` y `etiqueta`.
    `kwargs` va directo a `ft.Text` (max_lines, text_align, expand...).
    """
    _f, _t, _p, mayus, _h, _s = ESTILOS[estilo]
    kwargs.setdefault("no_wrap", False)
    return ft.Text(
        contenido.upper() if mayus else contenido,
        style=estilo_texto(estilo, color, size),
        **kwargs,
    )


# ----------------------------------------------------------------------------
# 4. Aplicar el tema a la página
# ----------------------------------------------------------------------------


def aplicar_tema(page: ft.Page, oscuro: bool = False, ruta_fuentes: str = "fuentes") -> Tokens:
    """Configura la página con el kit: fuentes, tema Material 3, colores y fondo.

    - `oscuro`: usa los tokens oscuros (y fuerza ThemeMode.DARK).
    - `ruta_fuentes`: carpeta de las fuentes RELATIVA al `assets_dir` de `ft.app(...)`.
      Ejemplo: `ft.app(main, assets_dir="src/assets")` + fuentes en
      `src/assets/fuentes/` -> `ruta_fuentes="fuentes"`.
    Devuelve los tokens activos.
    """
    _estado["tokens"] = OSCURO if oscuro else CLARO
    _estado["oscuro"] = oscuro
    c = t()

    page.fonts = {
        FUENTE_TITULOS: f"{ruta_fuentes}/BarlowCondensed-Bold.ttf",
        "Barlow Condensed SemiBold": f"{ruta_fuentes}/BarlowCondensed-SemiBold.ttf",
        FUENTE_CUERPO: f"{ruta_fuentes}/HankenGrotesk.ttf",
    }

    esquema = ft.ColorScheme(
        primary=c.tinta,
        on_primary=c.sobre_tinta,
        secondary=c.tinta,
        on_secondary=c.sobre_tinta,
        surface=c.superficie,
        on_surface=c.tinta,
        on_surface_variant=c.tinta_suave,
        outline=c.linea,
        outline_variant=c.linea,
        error=c.acento,
        on_error=c.sobre_tinta,
        surface_tint=c.superficie,  # sin tinte M3 sobre las superficies
        shadow="#00000000",
    )

    def _tema() -> ft.Theme:
        return ft.Theme(
            font_family=FUENTE_CUERPO,
            use_material3=True,
            color_scheme=esquema,
            scaffold_bgcolor=c.fondo,
            divider_color=c.linea,
            splash_color="#00000000",
            highlight_color="#00000000",
        )

    page.theme = _tema()
    page.dark_theme = _tema()
    page.theme_mode = ft.ThemeMode.DARK if oscuro else ft.ThemeMode.LIGHT
    page.bgcolor = c.fondo
    page.padding = 0
    page.spacing = 0
    return c
