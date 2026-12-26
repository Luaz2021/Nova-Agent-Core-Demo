"""Panel admin CON LAS 7 CLASES DE ERROR plantadas (trampa para humo_flet.py). No arreglar: es el caso de prueba.

 1. atributos de tema inexistentes: c.fondo_suave (carga), c.borde y tema.RADIO_PASTILLA (clic en "Ayuda")
 2. Row wrap + hijos expand; Column scroll+expand anidada en otra con scroll (maquetacion, cliente)
 3. boton ancho completo (width=inf) dentro de un ft.Row
 4. doc_id(doc.get("name","")) -> str donde se espera dict; la vista lo captura y lo PINTA como texto
 5. texto(..., "subtitulo") con estilo inexistente: auditoria (solo superadmin) y dialogo "Aplicar"
 6. page.run_task(cargar_async) durante la construccion
 7. dropdown_kit("Estado", ["Todos", ...]) con str en lugar de ft.dropdown.Option (dialogo "Filtrar")
"""
import flet as ft

from estilo import tema
from estilo.componentes import boton_ancho, dropdown_kit
from estilo.tema import c, texto
from servicios import datos


def tarjeta(u):
    return ft.Container(
        bgcolor=c.fondo_suave,  # (1) no existe
        border_radius=tema.RADIO, padding=10,
        content=ft.Row([texto(u["nombre"]), texto(u["estado"], "pequeno")]),
    )


def construir_panel(page, sesion):
    token = sesion["token"]
    lista = ft.Column(spacing=6)
    estado = ft.Column()
    audit = ft.Column()

    def exportar(e):
        estado.controls.append(texto("Exportado", "pequeno"))
        page.update()

    def filtrar(e):
        dlg = ft.AlertDialog(
            title=texto("Filtrar", "titulo"),
            content=dropdown_kit("Estado", ["Todos", "Activo", "Bloqueado"]),  # (7) str en vez de Option
        )
        page.open(dlg)

    def acciones(e):
        def aplicar(ev):
            page.open(ft.AlertDialog(content=texto("Aplicado", "subtitulo")))  # (5) estilo inexistente

        page.open(ft.AlertDialog(title=texto("Acciones", "titulo"),
                                 actions=[ft.TextButton("Aplicar", on_click=aplicar)]))

    def ayuda(e):
        estado.controls.append(ft.Container(border_radius=tema.RADIO_PASTILLA,  # (1) no existe
                                            border=ft.border.all(1, c.borde),  # (1) no existe
                                            content=texto("Ayuda")))
        page.update()

    cabecera = ft.Row(  # (2) wrap=True con hijos expand
        wrap=True,
        controls=[ft.Container(expand=True, content=texto("Panel admin", "titulo")),
                  ft.Container(expand=True, content=texto(sesion.get("email", ""), "pequeno"))],
    )
    fila_exportar = ft.Row([boton_ancho("Exportar", exportar)])  # (3) width=inf dentro de Row
    botones = ft.Row([ft.ElevatedButton("Filtrar", on_click=filtrar),
                      ft.ElevatedButton("Acciones", on_click=acciones),
                      ft.TextButton("Ayuda", on_click=ayuda)])
    interior = ft.Column(scroll=ft.ScrollMode.AUTO, expand=True, controls=[lista, estado, audit])  # (2) scroll+expand anidado

    async def cargar_async():
        try:
            datos.cargar_denuncias_roto(token)  # (4)
        except Exception as ex:
            estado.controls.append(texto("No se pudieron cargar los datos: %s" % ex, "pequeno"))
        for u in datos.cargar_usuarios(token):
            lista.controls.append(tarjeta(u))  # (1) c.fondo_suave
        page.update()

    async def cargar_auditoria():
        for f in datos.leer_auditoria():
            audit.controls.append(texto("%s %s" % (f["accion"], f["uid"]), "subtitulo"))  # (5)
        page.update()

    page.run_task(cargar_async)  # (6) carrera: antes de devolver/montar la View
    if sesion.get("rol") == "superadmin":
        page.run_task(cargar_auditoria)

    return ft.View(route="/admin", scroll=ft.ScrollMode.AUTO,
                   controls=[ft.Column(scroll=ft.ScrollMode.AUTO, controls=[cabecera, fila_exportar, botones, interior])])
