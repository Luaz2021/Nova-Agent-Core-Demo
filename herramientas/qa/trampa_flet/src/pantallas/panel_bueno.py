"""Mismo panel que panel_roto pero con los componentes BIEN usados: no debe dar ningun error."""
import flet as ft

from estilo import tema
from estilo.componentes import boton_ancho, boton_flexible, dropdown_kit
from estilo.tema import c, texto
from servicios import datos


def tarjeta(u):
    return ft.Container(
        bgcolor=c.superficie, border_radius=tema.RADIO, padding=10,
        content=ft.Row([texto(u["nombre"]), texto(u["estado"], "pequeno")],
                       alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
    )


def construir_panel(page, sesion):
    token = sesion["token"]
    uid = sesion.get("uid", "?")
    lista = ft.Column(spacing=6)
    estado = ft.Column()
    audit = ft.Column()

    # la carga es SINCRONA y antes de devolver la View
    try:
        for u in datos.cargar_usuarios(token):
            lista.controls.append(tarjeta(u))
        datos.cargar_denuncias(token)
    except Exception as ex:
        estado.controls.append(texto("No se pudieron cargar los datos: %s" % ex, "pequeno"))
    if sesion.get("rol") == "superadmin":
        for f in datos.leer_auditoria():
            audit.controls.append(texto("%s %s" % (f["accion"], f["uid"]), "pequeno"))

    def exportar(e):
        estado.controls.append(texto("Exportado", "pequeno"))
        page.update()

    def filtrar(e):
        page.open(ft.AlertDialog(
            title=texto("Filtrar", "titulo"),
            content=dropdown_kit("Estado", [ft.dropdown.Option("Todos"), ft.dropdown.Option("Activo"),
                                            ft.dropdown.Option("Bloqueado")]),
        ))

    def acciones(e):
        dlg = ft.AlertDialog(title=texto("Acciones", "titulo"))

        def aplicar(ev):
            datos.registrar_auditoria("aplicar", uid)
            page.close(dlg)
            estado.controls.append(texto("Aplicado", "pequeno"))
            page.update()

        dlg.actions = [ft.TextButton("Aplicar", on_click=aplicar)]
        page.open(dlg)

    def ayuda(e):
        estado.controls.append(ft.Container(border_radius=tema.RADIO, border=ft.border.all(1, c.texto_suave),
                                            content=texto("Ayuda")))
        page.update()

    cabecera = ft.Row(wrap=True, controls=[texto("Panel admin", "titulo"), texto(sesion.get("email", ""), "pequeno")])
    fila_exportar = ft.Column([boton_ancho("Exportar", exportar)])
    botones = ft.Row([ft.ElevatedButton("Filtrar", on_click=filtrar),
                      ft.ElevatedButton("Acciones", on_click=acciones),
                      ft.TextButton("Ayuda", on_click=ayuda),
                      boton_flexible("Rapido", exportar)])
    scroll_interior = ft.Container(height=200, content=ft.ListView(controls=[lista], expand=True))

    return ft.View(route="/admin", scroll=ft.ScrollMode.AUTO,
                   controls=[ft.Column([cabecera, fila_exportar, botones, scroll_interior, estado, audit])])
