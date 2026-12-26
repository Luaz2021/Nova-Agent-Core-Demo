"""Tokens y estilos de texto de la trampa (copia mínima del patrón de un proyecto real)."""
import flet as ft


class Tokens:
    fondo = "#0F172A"
    superficie = "#1E293B"
    texto = "#F8FAFC"
    texto_suave = "#94A3B8"
    primario = "#38BDF8"
    error = "#F87171"
    # OJO: aquí NO existen fondo_suave ni borde


c = Tokens
RADIO = 12
ESPACIO = 12

ESTILOS = {
    "titulo": {"size": 22, "weight": ft.FontWeight.BOLD, "color": c.texto},
    "cuerpo": {"size": 14, "weight": None, "color": c.texto},
    "pequeno": {"size": 12, "weight": None, "color": c.texto_suave},
}


def texto(valor, estilo="cuerpo", **kw):
    e = ESTILOS[estilo]  # KeyError si el estilo no existe
    return ft.Text(str(valor), size=e["size"], weight=e["weight"], color=e["color"], **kw)
