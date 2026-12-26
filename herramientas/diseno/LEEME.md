# Cerebro de diseño de Nova (28/11/2026

Para que Nova tenga **lógica de diseño** igual en todas sus puertas (biblioteca, estudio web, `nova_tarea.py`, director).
Pensado para usuarios que NO saben de diseño: dicen "quiero una web bonita" y sale una web **100 % hecha y profesional**,
con fotos de muestra (banco o IA) que luego el cliente cambia por las suyas.
**Antes de entregar CUALQUIER interfaz:** `GUIA_UX_UI_QA.md` sección 0 (cómo piensan UX/UI y QA profesionales; lista de comprobación y `revisar_interfaz.py` para capturas por ancho y rol) (03/12).
**Tienda online / ecommerce deportivo o de moda ("tipo Nike, On, Arc'teryx"):** `REFERENCIAS_ECOMMERCE.md` (03/12).
**App móvil de compraventa / marketplace en Flet ("premium", "tipo Wallapop pero bonito"):** kit `kits/app_marketplace_premium/` (03/12).
**TODA web (06/12, puerta única):** ESTUDIO DE DISEÑO `web.py diseno <carpeta> "<pedido>"` (skill `almacen/skills/nova-diseno-estudio`) con nivel `normal|chill|top|premium` en `idea.md`. El criterio es `METODO_DISENADOR.md` (local); el color se mide con `paleta_imagenes.py`; los conceptos se eligen mirando las láminas (`estudio_diseno.py lamina`). `web.py nueva` ya NO monta moldes (rc 4 y manda al estudio); el montaje antiguo que describe esta guía solo con `--molde biblioteca|capitulos`.

## Uso rápido

```powershell
# Web completa (pregunta lo que falte; con --auto decide Nova)
<PYTHON> "<NOVA_HOME>/antigravity/herramientas/diseno/web.py" nueva "<carpeta>" "quiero una web para mi heladería en Valencia" --auto --nombre "Gelato Turia" [--video] [--sin-ia]
# Juez de "cara de IA" (webs y dashboards)
<PYTHON> ".../herramientas/diseno/detector_ia.py" "<carpeta|index.html|URL>" --perfil auto|web|panel
```

## Piezas

| Archivo | Qué hace |
|---|---|
| `paleta_imagenes.py` | (06/12) Color medido: paleta de las imágenes de Flow (k-means en OKLab, % de área), comparación con la paleta declarada y con `marca/identidad.json`, y colores de la web que no salen de ellas. Lo usa el estudio al construir y en la crítica; CLI `auditar <proyecto>`. |
| `recortar_producto.py` + `GUIA_RECORTE_PRODUCTO.md` | (conectado 23/12) Recorta la foto de un producto (fruta, bote, vaso, botella) con calidad de web y saca una HOJA con los bordes ampliados ×4, que hay que mirar antes de usar el recorte. Tests: `test_recortar_producto.py`. |
| `estudio_diseno.py` + `estudio_piezas.py` | El estudio por pasos. `estudio_piezas.py` (22/12) añade a los pasos que ya había: las 3 carpetas, la marca y la estructura (`direccion_arte`), las técnicas (`momento_firma` y `construir`) y las apps (`Soporte: movil`, `escritorio` o `movil, escritorio`; 23/12, probado con una app real de Flet: láminas con la pantalla dibujada, `Sin planos:` si no lleva fotos, la fuente tiene que ir dentro de la app, y una captura con la pantalla de error de Flet no vale). Tests: `test_estudio_diseno`, `test_estudio_piezas`. |
| `estudio_visual.py` | (22/12) Lo usa el estudio. En `conceptos`: composición de portada distinta en cada uno, qué se recordará y que la foto enseñe lo que se vende; en `eleccion`, el riesgo. En `critica`: elemento fijo que tapa texto o botones al bajar, texto sin margen en móvil y portada que no es la prometida. Tests: `test_estudio_visual.py`. |
| `web.py` | (montaje antiguo, solo con `--molde`) Puerta única: brief → ADN → datos (muestra) → fotos → biblioteca → detector → memoria. Salida 0 OK, 1 fallas, 3 faltan respuestas. |
| `entrevista.py` | `preguntas` (5 preguntas con opciones), `responder`, `auto`. Escribe `<carpeta>/diseno/brief.json`. |
| `adn.py` | Decisiones de diseñador, 0 tokens: paleta 60-30-10 con contraste comprobado (o medida en `diseno/referencias/*.png` con k-means, o con los colores del cliente), 2 fuentes libres comprobadas en Google Fonts, estilo de la biblioteca, estilo de foto, 1 efecto firma + máx. 3 micro. No repite las últimas webs. Escribe `adn.json`, `tokens.css` y `direccion_biblioteca.json`; rellena la ficha del estudio si está vacía. |
| `detector_ia.py` | Playwright + estilos computados contra `datos/reglas.json`. Perfil `web` (degradado violeta, etiqueta en mayúsculas encima del título, badge, palabra pintada en el H1, frases de plantilla, 3 tarjetas gemelas con icono, emojis, 2 botones en portada, >2 fuentes, fuente genérica en el H1, azul SaaS/lavanda, contraste, líneas largas, todo centrado, carrusel, glass/brillos, pasos 1-2-3, franja de cifras, logo de iniciales, reduced-motion) y perfil `panel` (KPI con icono en círculo, gráficas arcoíris o colores por defecto de Chart.js/Excel, tarjetas de color, sombras gordas, números no tabulares, sidebar con degradado, radios exagerados, tartas de muchas porciones). |
| `generar.py` | **Banco de medios** (`datos/banco_medios`, viaja por Drive) + generador. Antes de generar busca en el banco; lo generado se guarda con etiquetas para otras webs. Fotos: CLI de Antigravity `agy` (gasta del cupo de Antigravity; la API de Gemini de la clave del cofre da 403/429 para imágenes) y, de respaldo, API de Gemini. Vídeo: Pexels si hay `PEXELS_API_KEY`; si no, vídeo local con FFmpeg desde una foto (0 créditos). `kit` = juego completo según lo que compra el cliente. |
| `concepto.py` | (28/11 tarde) La IDEA de cada web con Qwen en local: idea en una frase, publico, manifiesto y TITULOS propios de cada seccion (describen lo que hay en ella). `diseno/concepto.json`. |
| `composicion.py` | (28/11 tarde) El ARCO (orden de golpes segun lo que compra el cliente), el tipo de PORTADA segun la sensacion y la variante de cada seccion con RITMO (nada de pesado+pesado). No repite la estructura de las ultimas webs ni el orden de plantilla de siempre (juez de originalidad en web.py). Catalogo en `datos/composicion.json`. Bloques nuevos en `almacen/biblioteca_web/bloques_comp.py` (portadas titular_sangre, collage, indice, poster; manifiesto; galeria tira/mosaico; carta indice; reservar gigante). |
| `flow.py` (RETIRADO 02/12) | Era para la interfaz antigua de Flow; movido a `_archivo_2026-11-08/retirados_2026-12-02/flow/`. Flow ahora solo por la extension de Brave: `GUIA_FLOW.md` (06/12: Nova genera sola). Los vídeos los baja Nova con el botón de descarga de Flow y `flow_descargas.py recoger` (de Descargas a `media/`). Cadena del kit: `NOVA_GENERADOR=agy,api`. |
| `comun.py` | Rutas, color (contraste, ΔE), Google Fonts y **memoria única** (lee las memorias viejas de biblioteca y estudio y escribe en `datos/memoria.json`). |

## Datos (`datos/`, editables sin programar)

- `reglas.json`: umbrales y chequeos (`falla` / `aviso` / `off`).
- `sensaciones.json`: las 6 sensaciones (cálido, elegante, enérgico, tranquilo, técnico, divertido) con estilos, fuentes, paletas, foto, efectos y qué evitar.
- `glosario.json`: nombre real de cada pieza de UI, cómo lo dice un usuario y su medida por defecto.
- `efectos.json`: efectos firma y micro, con su implementación (bloque/decorador de la biblioteca o skill).
- `fuentes_externas.json`: lista blanca de webs de referencia y recursos libres (composición, nunca copiar).
- `skills_por_fase.json`: qué skills leer en cada fase (igual para todas las puertas).
- `paneles/panel_base.html`: plantilla de dashboard moderna (sin librerías, modo oscuro, pasa el detector).
- `banco_medios/`: fotos y vídeos generados o descargados + `indice.json`.
- `memoria.json`: últimas webs de todas las puertas (para no repetir).

## Dónde está enganchado

- `almacen/biblioteca_web/montar.py`: respeta la paleta "fijada" del ADN y quita la etiqueta en mayúsculas encima de los títulos. Nuevo tipo `heladeria` en hostelería.
- `herramientas/estudio_web/estudio.py`: `ficha` enseña el ADN; `validar` exige `diseno/brief.json`; `revisar` pasa el detector (FALLAS bloquean); memoria única.
- `scripts/nova_tarea.py`: si hay ADN, manda el ADN (sin sorteo); al final pasa el detector.
- `herramientas/director/nova_director.py`: las fases de front reciben las prohibiciones de `reglas.json`, el ADN y `tokens.css` (y la plantilla de panel si es un panel); la revisión visual incluye el detector.
- `herramientas/carriles/carril_web.md`: Nova entra por `web.py`.


## Kit premium 3D (28/11)
`kit_premium_3d/`: `estudio_blender.py` (modelo -> render 4K + cenital + video + glb), `escena.js` (lienzo a sangre + camara con scroll, se configura con JSON), `ejemplo_taza.py` (modelar por codigo). Reglas en su LEEME. El detector (`detector_ia.py`) ahora mira la COMPOSICION: 3D en caja, antetitulos, maqueta repetida, sangre, titular gigante y camara con scroll (estas 3 ultimas solo en premium; premium = la web tiene WebGL o `--premium`).
