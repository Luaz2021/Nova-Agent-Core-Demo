# -*- coding: utf-8 -*-
"""App Flet trampa para n3/flet_web.py (fallo real del 23/12 con Taller Buje): al terminar «Bici roja» sale un aviso con SU nombre,
la tarjeta se va al final de la lista (fuera de la pantalla) y los datos viven en el modulo, comunes a todas las visitas."""
import flet as ft

BICIS = [{"nombre": "Bici roja", "hecha": False}] + [{"nombre": f"Bici {i}", "hecha": False} for i in range(1, 9)]


def main(page: ft.Page):
    page.title = "Trampa aviso"
    lista = ft.ListView(expand=True, spacing=12)
    ficha = ft.Text("")

    def abrir(b):
        ficha.value = f"Ficha de {b['nombre']}"
        page.update()

    def terminar(b):
        b["hecha"] = True
        page.open(ft.SnackBar(ft.Text(f"{b['nombre']} terminada"), duration=20000))
        pintar()

    def tarjeta(b):
        cosas = [ft.Text(b["nombre"], size=20)]
        if b["nombre"] == "Bici roja" and not b["hecha"]:
            cosas.append(ft.ElevatedButton("Terminar roja", on_click=lambda e: terminar(b)))
        return ft.Container(ft.Column(cosas), height=180, padding=16, bgcolor="#DDE6EA", on_click=lambda e: abrir(b))

    def pintar():
        lista.controls = [tarjeta(b) for b in sorted(BICIS, key=lambda b: b["hecha"])]
        page.update()

    page.add(ficha, lista)
    pintar()


if __name__ == "__main__":
    ft.app(target=main)
