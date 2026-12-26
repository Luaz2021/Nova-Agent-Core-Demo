import flet as ft

from estilo import tema
from estilo.tema import c


def boton_ancho(etiqueta, on_click):
    """Boton 'de ancho completo'. Solo es valido dentro de Column/View: dentro de un Row da ancho infinito."""
    return ft.GestureDetector(
        on_tap=on_click,
        content=ft.Container(
            width=float("inf"), padding=12, bgcolor=c.primario, border_radius=tema.RADIO,
            content=tema.texto(etiqueta, "cuerpo"), alignment=ft.alignment.center,
        ),
    )


def boton_flexible(etiqueta, on_click):
    """Version para Row: ocupa lo que sobra con expand en vez de width=inf."""
    return ft.GestureDetector(
        on_tap=on_click, expand=True,
        content=ft.Container(padding=12, bgcolor=c.primario, border_radius=tema.RADIO,
                             content=tema.texto(etiqueta, "cuerpo"), alignment=ft.alignment.center),
    )


def dropdown_kit(etiqueta, opciones):
    """Pasa las opciones tal cual: hay que darle ft.dropdown.Option, no str."""
    return ft.Dropdown(label=etiqueta, options=opciones, width=220)
