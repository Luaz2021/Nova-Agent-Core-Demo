# Recetas Flet para paneles y dashboards (13/12/2026)

**Regla obligatoria:** antes de escribir código, mira la versión de Flet del proyecto (`requirements.txt` o `pip show flet`) y usa la receta de esa versión. Entre Flet **0.28.x** y **1.x** cambia la API y mezclarlas rompe la app.

## Cambios clave 0.28.x -> 1.x

| Concepto | Flet 0.28.x | Flet 1.x |
|---|---|---|
| Arranque | `ft.app(target=main)` | `ft.run(main)` |
| Colores | `ft.colors.*` | `ft.Colors.*` |
| Botón principal | `ft.ElevatedButton("Texto", ...)` | `ft.Button(content="Texto", ...)` |
| Diálogos | `page.open(dlg)` / `page.close(dlg)` | `page.show_dialog(dlg)` / `page.pop_dialog()` |
| Iconos | `ft.Icon(name=...)` | `ft.Icon(icon=...)` |
| Navegación | `page.go("/ruta")` | `await page.push_route("/ruta")` |
| Cifras tabulares | no hay (`ft.FontFeature` NO existe: rompe la pantalla). Usa una fuente de cifras iguales o un ancho fijo | comprobar antes de usarlo |
| Controles propios | `UserControl` | `@ft.control` con `init()` |
| Código bloqueante | Congela la UI si bloquea el hilo | Usar `asyncio.to_thread`, `page.run_thread` o `page.run_task` |

Nota: en Flet 1.1 las superficies del tema ya son neutras por defecto (`ThemeSurfaces` si quieres teñirlas). Para fuentes personalizadas usa `page.fonts` con `.ttf` estáticos en `assets_dir="assets"`.

---

## 1. Tema con `color_scheme_seed`, superficies neutras y modo oscuro

### Flet 0.28.x
```python
import flet as ft


def configurar_tema(page: ft.Page, acento: str = "#2563EB") -> None:
    page.theme = ft.Theme(
        color_scheme_seed=acento,
        color_scheme=ft.ColorScheme(
            surface="#F8FAFC",
            surface_container="#FFFFFF",
            outline_variant="#E2E8F0",
        ),
    )
    page.dark_theme = ft.Theme(
        color_scheme_seed=acento,
        color_scheme=ft.ColorScheme(
            surface="#0F172A",
            surface_container="#1E293B",
            outline_variant="#334155",
        ),
    )
    page.theme_mode = ft.ThemeMode.LIGHT


def alternar_modo(page: ft.Page, _e: ft.ControlEvent) -> None:
    es_oscuro = page.theme_mode == ft.ThemeMode.DARK
    page.theme_mode = ft.ThemeMode.LIGHT if es_oscuro else ft.ThemeMode.DARK
    page.update()
```

### Flet 1.x
Mismo código para `configurar_tema` y `alternar_modo`. En el arranque se usa `ft.run(main)` en lugar de `ft.app(target=main)`; en 1.1 las superficies del `ColorScheme` ya vienen neutras por defecto.

---

## 2. Barra lateral (`NavigationRail`) con sección activa

### Flet 0.28.x
```python
import flet as ft


def crear_rail(secciones: list[tuple[str, str]], al_cambiar) -> ft.NavigationRail:
    destinos = [
        ft.NavigationRailDestination(icon=icono, label=etiqueta)
        for etiqueta, icono in secciones
    ]
    return ft.NavigationRail(
        selected_index=0,
        extended=True,
        min_extended_width=220,
        bgcolor=ft.colors.SURFACE_CONTAINER,
        destinations=destinos,
        on_change=lambda e: al_cambiar(e.control.selected_index),
    )


def layout_panel(page: ft.Page) -> None:
    secciones = [
        ("Resumen", ft.icons.DASHBOARD_OUTLINED),
        ("Pedidos", ft.icons.RECEIPT_LONG_OUTLINED),
        ("Clientes", ft.icons.PEOPLE_OUTLINE),
    ]
    cuerpo = ft.Container(expand=True, padding=24, content=ft.Text("Resumen", size=20))

    def cambiar(idx: int) -> None:
        cuerpo.content = ft.Text(secciones[idx][0], size=20)
        page.update()

    rail = crear_rail(secciones, cambiar)
    page.add(ft.Row([rail, ft.VerticalDivider(width=1), cuerpo], expand=True))
```

### Flet 1.x
Cambia las constantes en minúscula por mayúscula: `ft.Colors.SURFACE_CONTAINER` y `ft.Icons.DASHBOARD_OUTLINED` / `ft.Icons.RECEIPT_LONG_OUTLINED` / `ft.Icons.PEOPLE_OUTLINE`. En anchos `< 600` px conviene cambiar `NavigationRail` por `NavigationBar` escuchando `page.on_resize`.

---

## 3. Fila de tarjetas KPI

### Flet 0.28.x
```python
import flet as ft


def tarjeta_kpi(titulo: str, valor: str, delta: str, al_abrir) -> ft.Container:
    return ft.Container(
        col={"xs": 12, "md": 6, "lg": 3},
        padding=16,
        border_radius=8,
        bgcolor=ft.colors.SURFACE_CONTAINER,
        border=ft.border.all(1, ft.colors.OUTLINE_VARIANT),
        on_click=al_abrir,
        content=ft.Column(
            spacing=8,
            controls=[
                ft.Text(titulo, size=13, color=ft.colors.ON_SURFACE_VARIANT),
                ft.Text(valor, size=24, weight=ft.FontWeight.W_600),
                ft.Text(delta, size=12, color=ft.colors.PRIMARY),
            ],
        ),
    )


def fila_kpis(kpis: list[dict], al_abrir) -> ft.ResponsiveRow:
    return ft.ResponsiveRow(
        spacing=16,
        run_spacing=16,
        controls=[
            tarjeta_kpi(k["titulo"], k["valor"], k["delta"], lambda _e, k=k: al_abrir(k))
            for k in kpis
        ],
    )
```

### Flet 1.x
Sustituye `ft.colors.SURFACE_CONTAINER`, `ft.colors.OUTLINE_VARIANT`, `ft.colors.ON_SURFACE_VARIANT` y `ft.colors.PRIMARY` por `ft.Colors.*`. Sin degradados ni sombras duras.

---

## 4. Tabla con búsqueda, orden manual, paginación y acciones por fila

### Flet 0.28.x
```python
import flet as ft

def construir_tabla(page: ft.Page, filas: list[dict], on_editar, on_borrar) -> ft.Column:
    st = {"q": "", "orden": "nombre", "asc": True, "pag": 0, "por_pag": 20}
    tabla = ft.DataTable(sort_column_index=0, sort_ascending=True, columns=[], rows=[])
    info = ft.Text(size=13)
    def refrescar() -> None:
        q = st["q"].strip().lower()
        vis = [r for r in filas if not q or q in r["nombre"].lower()]
        vis.sort(key=lambda r: r[st["orden"]], reverse=not st["asc"])
        total = max(1, (len(vis) + st["por_pag"] - 1) // st["por_pag"])
        st["pag"] = min(st["pag"], total - 1)
        ini = st["pag"] * st["por_pag"]
        tabla.rows = [
            ft.DataRow(cells=[
                ft.DataCell(ft.Text(r["nombre"], size=13)),
                ft.DataCell(ft.Text(f"{r['importe']:.2f} €", size=13)),
                ft.DataCell(ft.Row([
                    ft.IconButton(ft.icons.EDIT_OUTLINED, on_click=lambda _e, r=r: on_editar(r)),
                    ft.IconButton(ft.icons.DELETE_OUTLINE, on_click=lambda _e, r=r: on_borrar(r)),
                ], spacing=4)),
            ]) for r in vis[ini : ini + st["por_pag"]]
        ]
        info.value = f"Página {st['pag'] + 1} de {total} ({len(vis)})"
        page.update()
    def ordenar(col: str, e: ft.DataColumnSortEvent) -> None:
        st.update(orden=col, asc=e.ascending, pag=0)
        tabla.sort_column_index, tabla.sort_ascending = e.column_index, e.ascending
        refrescar()
    tabla.columns = [
        ft.DataColumn(ft.Text("Cliente"), on_sort=lambda e: ordenar("nombre", e)),
        ft.DataColumn(ft.Text("Importe"), numeric=True, on_sort=lambda e: ordenar("importe", e)),
        ft.DataColumn(ft.Text("Acciones")),
    ]
    busq = ft.TextField(hint_text="Buscar...", width=260, on_change=lambda e: (st.update(q=e.control.value, pag=0), refrescar()))
    pie = ft.Row([ft.OutlinedButton("Ant.", on_click=lambda _e: (st.update(pag=max(0, st["pag"] - 1)), refrescar())), info, ft.OutlinedButton("Sig.", on_click=lambda _e: (st.update(pag=st["pag"] + 1), refrescar()))], spacing=12)
    refrescar()
    return ft.Column([busq, tabla, pie], spacing=12)
```

### Flet 1.x
Cambia `ft.icons.EDIT_OUTLINED` y `ft.icons.DELETE_OUTLINE` por `ft.Icons.EDIT_OUTLINED` y `ft.Icons.DELETE_OUTLINE`. Recuerda que `DataTable` no pagina ni fija cabeceras de forma nativa; con más de 100 filas construye solo las visibles (y para cabecera fija existe `flet-datatable2`).

---

## 5. Diálogo de confirmación de acción destructiva

### Flet 0.28.x
```python
import flet as ft


def confirmar_borrado(page: ft.Page, nombre: str, al_confirmar) -> None:
    def cerrar(_e: ft.ControlEvent) -> None:
        page.close(dialogo)

    def ejecutar(_e: ft.ControlEvent) -> None:
        page.close(dialogo)
        al_confirmar()

    dialogo = ft.AlertDialog(
        modal=True,
        title=ft.Text(f"Eliminar pedido de {nombre}"),
        content=ft.Text("Esta acción no se puede deshacer y borrará el historial asociado.", size=14),
        actions=[
            ft.TextButton("Mantener pedido", on_click=cerrar),
            ft.ElevatedButton(
                "Eliminar pedido",
                bgcolor=ft.colors.ERROR,
                color=ft.colors.ON_ERROR,
                on_click=ejecutar,
            ),
        ],
        actions_alignment=ft.MainAxisAlignment.END,
    )
    page.open(dialogo)
```

### Flet 1.x
```python
import flet as ft


def confirmar_borrado_v1(page: ft.Page, nombre: str, al_confirmar) -> None:
    def cerrar(_e: ft.ControlEvent) -> None:
        page.pop_dialog()

    def ejecutar(_e: ft.ControlEvent) -> None:
        page.pop_dialog()
        al_confirmar()

    dialogo = ft.AlertDialog(
        modal=True,
        title=ft.Text(f"Eliminar pedido de {nombre}"),
        content=ft.Text("Esta acción no se puede deshacer y borrará el historial asociado.", size=14),
        actions=[
            ft.TextButton(content="Mantener pedido", on_click=cerrar),
            ft.Button(
                content="Eliminar pedido",
                bgcolor=ft.Colors.ERROR,
                color=ft.Colors.ON_ERROR,
                on_click=ejecutar,
            ),
        ],
        actions_alignment=ft.MainAxisAlignment.END,
    )
    page.show_dialog(dialogo)
```

---

## 6. Estado vacío, estado de carga (esqueleto) y estado de error

### Flet 0.28.x
```python
import flet as ft


def estado_vacio(motivo: str, texto_accion: str, al_pulsar) -> ft.Container:
    return ft.Container(
        padding=32,
        alignment=ft.alignment.center,
        content=ft.Column(
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=12,
            controls=[
                ft.Icon(name=ft.icons.INBOX_OUTLINED, size=32, color=ft.colors.ON_SURFACE_VARIANT),
                ft.Text(motivo, size=14),
                ft.ElevatedButton(texto_accion, on_click=al_pulsar),
            ],
        ),
    )


def estado_carga(filas: int = 5) -> ft.Column:
    bloques = [
        ft.Container(height=40, border_radius=6, bgcolor=ft.colors.SURFACE_CONTAINER_HIGHEST)
        for _ in range(filas)
    ]
    return ft.Column(controls=bloques, spacing=8)


def estado_error(mensaje: str, al_reintentar) -> ft.Container:
    return ft.Container(
        padding=24,
        border_radius=8,
        border=ft.border.all(1, ft.colors.ERROR),
        content=ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            controls=[
                ft.Row([ft.Icon(name=ft.icons.ERROR_OUTLINE, color=ft.colors.ERROR), ft.Text(mensaje, size=14)], spacing=8),
                ft.OutlinedButton("Reintentar", on_click=al_reintentar),
            ],
        ),
    )
```

### Flet 1.x
```python
import flet as ft


def estado_vacio_v1(motivo: str, texto_accion: str, al_pulsar) -> ft.Container:
    return ft.Container(
        padding=32,
        alignment=ft.Alignment.CENTER,
        content=ft.Column(
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=12,
            controls=[
                ft.Icon(icon=ft.Icons.INBOX_OUTLINED, size=32, color=ft.Colors.ON_SURFACE_VARIANT),
                ft.Text(motivo, size=14),
                ft.Button(content=texto_accion, on_click=al_pulsar),
            ],
        ),
    )


def estado_carga_v1(filas: int = 5) -> ft.Column:
    bloques = [
        ft.Container(height=40, border_radius=6, bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST)
        for _ in range(filas)
    ]
    return ft.Column(controls=bloques, spacing=8)


def estado_error_v1(mensaje: str, al_reintentar) -> ft.Container:
    return ft.Container(
        padding=24,
        border_radius=8,
        border=ft.border.all(1, ft.Colors.ERROR),
        content=ft.Row(
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            controls=[
                ft.Row([ft.Icon(icon=ft.Icons.ERROR_OUTLINE, color=ft.Colors.ERROR), ft.Text(mensaje, size=14)], spacing=8),
                ft.OutlinedButton(content="Reintentar", on_click=al_reintentar),
            ],
        ),
    )
```
