# Guía de diseño de paneles y dashboards (13/12/2026)

Base: guías públicas de Primer, Polaris y otras (13/12/2026). Lo que se añade por criterio propio o sin confirmación en fuente oficial va marcado con `[criterio]`. Esta es la guía mandante para paneles de administración, dashboards, backoffice y CRM internos; se pueden consultar otras guías de diseño como apoyo, pero aquí manda esta.

## 1. Panel frente a web de marketing

- Una **web de marketing** busca impacto en una visita puntual.
- Un **panel** se usa a diario para tareas repetidas: manda la **densidad controlada, el escaneo rápido y la consistencia** por encima del efecto visual.
- Para datos planos que se comparan se usa una **tabla** (Primer). Conviene distinguir una tabla de solo lectura de una **index table** (listas largas con filtros, orden, paginación y acciones en lote; Polaris).

## 2. Pinta de viejo frente a actual

| Pinta de viejo (evitar) | Pinta de actual (objetivo) |
|---|---|
| Bordes y sombras duras en cada tarjeta | Bordes de 1 px de bajo contraste; sombras suaves o ninguna |
| Degradados en fondos de datos o tarjetas KPI | Superficies neutras; un solo acento para lo interactivo y colores de estado |
| Fuente por defecto sin escala tipográfica | Una familia de letra con pocos pesos (p. ej. Linear: Inter Display en títulos, Inter en cuerpo) y escala fija |
| Espaciados arbitrarios | Escala de espaciado constante (múltiplos de 4 px) |
| Tablas apretadas, texto cortado, números a la izquierda | Columnas legibles, números alineados a la derecha con cifras tabulares |
| Iconos mezclados de distintas familias y grosores | Iconos de una sola familia, mismo tamaño y grosor |
| Gráficas 3D, tartas con muchas porciones, gauges | Barras ordenadas, líneas de tendencia, bullet charts limpios |
| Pantallas en blanco al cargar o fallar | Estados vacío, carga y error explícitos; modo oscuro del mismo sistema de color |

## 3. Patrones obligatorios

### Navegación
- **Adaptativa por ancho** (Material 3 / Android): barra inferior por debajo de 600 dp, rail lateral en ancho medio (600-840 dp) y drawer o barra lateral fija en grande.
- **Escritorio**: barra lateral con la sección activa claramente marcada y todas las etiquetas alineadas (Linear).

### Cabecera de vista
- Contiene el **título de la vista**, la **búsqueda** y las **acciones principales**.
- En la barra de una tabla, **máximo 5 acciones visibles**; el resto va dentro de un menú (Carbon).

### Tarjetas KPI
- Fila de **4 a 6 tarjetas** con el valor principal, la variación frente a un periodo y un enlace o acceso al detalle, **sin decoración ni degradados** `[criterio]`.
- En visualización de datos, la posición y la longitud son los atributos más legibles (NN/g).

### Tablas (el bloque más importante)
- **Filtros**: fáciles de encontrar y con indicador visible de filtro activo (NN/g). Ordenar no es filtrar.
- **Orden y paginación**: cabeceras clicables con indicador de orden; paginación obligatoria en conjuntos grandes (Primer sugiere 20 filas por página).
- **Acciones por fila y en lote**: 1 o 2 acciones directas por fila; si hay más, menú desplegable. Con selección múltiple, mostrar una barra de acciones en lote al marcar al menos una fila (Carbon, Polaris).
- **Columnas y lectura**: columnas importantes primero, primera columna siempre legible y cabecera fija si la tabla es larga (NN/g).
- **Números y celdas vacías**: números alineados a la derecha con cifras tabulares (Polaris, Primer). Las celdas vacías se dejan en blanco, sin `-` ni `x` (Primer).
- **Edición**: editar registros en un **panel lateral** para no tapar el contexto de la tabla, en lugar de un modal centrado (NN/g).

### Formularios `[criterio]`
- Texto base de 13-14 px y etiquetas visibles sobre cada campo (no solo placeholder).
- Los errores de validación se muestran en el propio formulario, junto al campo afectado, con texto claro.
- Para editar una fila desde una tabla, usar panel lateral en vez de modal bloqueante (NN/g).

### Confirmaciones (NN/g)
- Solo para acciones **graves o irreversibles**; nunca para acciones rutinarias.
- Texto específico que explique la consecuencia (prohibido el genérico "¿Seguro?").
- Botones con el **nombre exacto de la acción** ("Cancelar reserva" / "Mantener reserva"), sin "Sí" por defecto.
- Siempre que sea posible, preferir **deshacer** en lugar de pedir confirmación.

### Estados (vacío, carga y error)
- **Carga**: esqueleto parecido a la estructura del contenido (Primer). **Nunca mostrar "sin registros" mientras se carga** (NN/g).
- **Vacío**: explicar el motivo en una línea y ofrecer una acción clara (NN/g).
- **Error**: indicar qué ha pasado en lenguaje claro y ofrecer un botón de reintento.

### Avisos (toasts) `[criterio]`
- Usar para confirmaciones breves de acciones completadas, con botón "Deshacer" cuando tenga sentido.
- Los errores que requieren corrección del usuario van en el formulario o en el bloque afectado, no solo en un toast que desaparece.

### Modo oscuro `[criterio]`
- Debe salir del **mismo sistema de color** que el modo claro (mismas variables de base, acento y contraste, como el tema de 3 variables de Linear), manteniendo el contraste mínimo en texto, bordes y estados.

## 4. Color, tipografía, espaciado y accesibilidad

- **Color (Geist)**: escalas de 10 pasos con uso fijo por tramo (fondo, borde, alto contraste, texto). Gris para fondos, texto, bordes y divisores; el color de marca se reserva solo para lo interactivo o activo.
- **Estados**: éxito, aviso y error se comunican siempre con **texto o icono además del color**, nunca solo con color.
- **Tipografía**: una sola familia de letra y máximo dos pesos, con tamaños de una escala fija. Texto base de **13-14 px** en tablas y formularios, y títulos en escala discreta `[criterio]`.
- **Espaciado**: múltiplos de **4 px** (escala de 4/8 px) `[criterio]`.
- **Accesibilidad (WCAG 2.2)**: contraste mínimo de **4,5:1** en texto normal y **3:1** en texto grande y componentes de interfaz.

## 5. Gráficas (NN/g)

- **Qué usar**:
  - **Barras ordenadas** para comparar categorías.
  - **Líneas** para tendencias en el tiempo.
  - **Dispersión** para correlación.
  - **Bullet chart** para comparar un valor frente a un objetivo.
- **Qué evitar**: gráficas 3D, gauges en la vista principal, radar, anillos y tartas con muchas porciones (área y ángulo se comparan mal), usar el color como única forma de distinguir series o para expresar cantidad.
- **Excepción de tartas**: solo si hay 3 o 4 categorías muy claras (ONS).
- **Criterios de lectura `[criterio]`**: eje Y desde cero en gráficas de barras, unidades visibles, rejilla mínima, título y etiqueta directa; 1 serie por defecto o máximo 4 colores de serie.

## 6. Las 15 reglas comprobables

1. Una familia de letra y máximo dos pesos; tamaños de una escala fija.
2. Texto base de 13-14 px en tablas y formularios; títulos en escala discreta.
3. Espaciado en múltiplos de 4 px.
4. Neutros para fondo, texto, bordes y divisores; un solo acento para lo interactivo.
5. Estados (éxito, aviso, error) siempre con texto o icono, nunca solo color.
6. Sin degradados en fondos de datos ni en tarjetas KPI.
7. Bordes de 1 px de bajo contraste; sombras suaves o ninguna.
8. Iconos de una sola familia, mismo tamaño y grosor.
9. Números alineados a la derecha.
10. Máximo 5 acciones visibles en la barra de una tabla.
11. Toda tabla con búsqueda, orden, paginación y estado vacío.
12. Con selección múltiple, barra de acciones en lote al marcar una fila.
13. Barras para comparar y líneas para tendencia; sin 3D, sin tartas de más de 5 porciones, sin gauges en la vista principal.
14. Cada gráfica con título, unidad y etiqueta directa; máximo 4 colores de serie.
15. Acciones destructivas con diálogo que nombra la acción y sin "Sí" por defecto, o deshacer; nunca diálogos para lo rutinario.

## 7. Checklist visual (20 puntos, para revisar capturas)

1. El título de la vista y la acción principal se ven en menos de 2 segundos.
2. Una sola familia de letra con pesos coherentes.
3. Contraste de texto de 4,5:1 (3:1 si es grande).
4. Fondo neutro; el color de marca solo en lo interactivo o activo.
5. Sin degradados ni sombras duras.
6. Bordes finos y suaves en tarjetas y tablas.
7. Márgenes y rellenos de la misma escala.
8. Iconos de la misma familia, tamaño y grosor.
9. Barra lateral con la sección activa marcada y etiquetas alineadas.
10. Cabecera con título, búsqueda y 5 acciones como mucho.
11. Tabla con cabecera clara, orden visible y números a la derecha.
12. Tabla con paginación o scroll con la cabecera a la vista.
13. Casillas de selección y barra de lote cuando hay selección.
14. Filtros activos con indicador.
15. Estado vacío con explicación y acción.
16. Estado de carga con esqueleto.
17. Error con mensaje claro y reintento.
18. Gráficas sin 3D, con etiquetas y unidad.
19. Estados con texto, no solo color.
20. Modo oscuro del mismo sistema de color.
