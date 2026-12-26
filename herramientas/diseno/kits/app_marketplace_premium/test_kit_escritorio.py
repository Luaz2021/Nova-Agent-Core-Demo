"""Pruebas del kit en móvil y escritorio, sin abrir ventana ni red.

    <python con flet> -m unittest test_kit_escritorio -v
"""
from __future__ import annotations

import unittest
from unittest import mock

import flet as ft

import componentes as co
import demo
import tema


def recorrer(control):
    """Todos los controles del árbol (controls y content)."""
    yield control
    hijos = list(getattr(control, "controls", None) or [])
    contenido = getattr(control, "content", None)
    if isinstance(contenido, ft.Control):
        hijos.append(contenido)
    for h in hijos:
        yield from recorrer(h)


def vista(pantalla, ancho, **kw):
    partes, _tras = demo.construir_vista(pantalla, ancho, lambda *a: None, **kw)
    return [c for p in partes for c in recorrer(p)]


def marcas(controles):
    return {c.data for c in controles if isinstance(c.data, str)}


class KitEscritorio(unittest.TestCase):
    def setUp(self):
        tema._estado.update(tokens=tema.CLARO, oscuro=False)

    def test_todas_las_vistas_se_construyen(self):
        for pantalla in demo.PANTALLAS:
            for ancho in (390, 760, 1023, 1024, 1440, 1920):
                for invitado in (False, True):
                    with self.subTest(pantalla=pantalla, ancho=ancho, invitado=invitado):
                        self.assertTrue(vista(pantalla, ancho, invitado=invitado))

    def test_barra_inferior_solo_en_movil(self):
        for pantalla in ("inicio", "buscar", "perfil"):
            self.assertIn("barra_navegacion", marcas(vista(pantalla, 390)))
            self.assertNotIn("cabecera_escritorio", marcas(vista(pantalla, 390)))
        for pantalla in demo.PANTALLAS:
            for ancho in (760, 1440):
                with self.subTest(pantalla=pantalla, ancho=ancho):
                    m = marcas(vista(pantalla, ancho))
                    self.assertNotIn("barra_navegacion", m)
                    self.assertIn("cabecera_escritorio", m)

    def test_umbral_760(self):
        self.assertFalse(co.es_escritorio(759))
        self.assertTrue(co.es_escritorio(760))
        self.assertFalse(co.es_escritorio(None))

    def test_invitado_sin_enlaces(self):
        def textos(invitado):
            return {c.value for c in vista("inicio", 1440, invitado=invitado) if isinstance(c, ft.Text)}

        self.assertIn("Entrar", textos(True))
        self.assertFalse({"Guardados", "Mensajes", "Compras", "Mis anuncios", "Subir"} & textos(True))
        self.assertTrue({"Guardados", "Mensajes", "Compras", "Mis anuncios", "Subir"} <= textos(False))

    def test_columnas_de_la_rejilla(self):
        for ancho, n in ((760, 3), (1023, 3), (1024, 4), (1440, 4), (1920, 4)):
            with self.subTest(ancho=ancho):
                rejillas = [c for c in vista("inicio", ancho) if isinstance(c, ft.ResponsiveRow)]
                self.assertEqual(len(rejillas), 1)
                self.assertEqual({12 / x.col for x in rejillas[0].controls}, {n})
        movil = [c for c in vista("inicio", 390) if isinstance(c, ft.ResponsiveRow)][0]
        self.assertEqual({x.col for x in movil.controls}, {6})

    def test_contenido_con_ancho_maximo(self):
        self.assertEqual(co.ancho_contenido(1920), 1200)
        anchos = [c.width for c in vista("ficha", 1920) if isinstance(c, ft.Container) and c.width]
        self.assertLessEqual(max(anchos), 1200)

    def test_flechas_llaman_a_scroll_to(self):
        fila_flechas = co.fila_chips_escritorio(demo.CATEGORIAS_ESCRITORIO, 1200)
        fila, izquierda, derecha = fila_flechas.controls
        self.assertFalse(fila.auto_scroll)
        self.assertFalse(izquierda.visible)
        self.assertTrue(derecha.visible)
        with mock.patch.object(fila, "scroll_to") as scroll_to:
            derecha.on_click(None)
            izquierda.on_click(None)
        self.assertEqual([k.kwargs["delta"] for k in scroll_to.call_args_list], [300, -300])

    def test_flechas_se_ocultan_en_los_extremos(self):
        fila, izquierda, derecha = co.fila_chips_escritorio(demo.CATEGORIAS_ESCRITORIO, 700).controls
        for pixels, ve_izq, ve_der in ((0, False, True), (400, True, True), (900, True, False)):
            evento = mock.Mock(pixels=pixels, min_scroll_extent=0, max_scroll_extent=900)
            al_desplazar = getattr(fila.on_scroll, "handler", fila.on_scroll)
            al_desplazar(evento)
            self.assertEqual((izquierda.visible, derecha.visible), (ve_izq, ve_der))


if __name__ == "__main__":
    unittest.main()
