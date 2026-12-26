# -*- coding: utf-8 -*-
"""App Flet trivial para probar n3/flet_web.py: campo "Nombre", boton "Saludar" y un saludo en pantalla."""
import flet as ft


def main(page: ft.Page):
    page.title = "Trampa Flet web"
    campo = ft.TextField(label="Nombre", width=300)
    saludo = ft.Text("")

    def saludar(e):
        saludo.value = "Hola %s" % (campo.value or "").strip()
        page.update()

    page.add(ft.Column([ft.Text("Trampa Flet web", size=24), campo, ft.ElevatedButton("Saludar", on_click=saludar), saludo]))


if __name__ == "__main__":
    ft.app(target=main)
