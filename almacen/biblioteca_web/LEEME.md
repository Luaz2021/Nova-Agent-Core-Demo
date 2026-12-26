# Biblioteca de webs de Nova

Nova hace webs de negocios **minimalistas y con identidad propia**, sin escribir código y sin gastar tokens de nube.
Esta carpeta tiene dos partes: **los datos** (que puedes tocar sin saber programar) y **el motor** (los `.py`).

## Cómo está organizada

```
biblioteca_web/
├── general/
│   ├── paletas.json             colores propios de Nova (fondo, texto, botones…)
│   └── estilos/<estilo>.json    un archivo por estilo: galeria, tostador, fuerza, retiro, oscuro-tech…
├── categorias/<categoria>/
│   ├── _categoria.json          qué secciones lleva la web (recetas), rótulos y si "la foto vende"
│   └── <tipo>.json              cada tipo de negocio: cafeteria.json, gimnasio.json, clinica.json…
├── plantilla_datos*.json        la ficha que rellena Nova con los datos REALES del negocio
└── *.py                         el motor (no hace falta tocarlo)
```

## Cómo elige Nova el diseño (todo automático)

1. Mira **de qué va el negocio** (`negocio.tipo` en la ficha) → categoría y tipo.
2. **Fotos**: primero las de la biblioteca que casan con el tema; si no llegan, busca en internet
   fotografías con licencia libre (y pone el crédito). Nunca fotos que no casen.
3. **Estilo**: solo entre los estilos hechos para ese tipo (`"tipos"` del estilo). Alterna y no repite el anterior.
4. **Colores**: una de las 3 paletas del estilo, sin repetir las últimas de la misma categoría.
5. **Efectos**: los del estilo (scroll bonito, 3D…). En el móvil y con "reducir movimiento" todo sale quieto.
6. Si el cliente **pide** colores o estilo (`"estilo"` en la ficha), mandan los suyos.

## Recetas rápidas (sin programar)

**Añadir un tipo de negocio** (p. ej. heladería): copia `categorias/hosteleria/cafeteria.json` como
`heladeria.json` y cambia:
- `"detectar"`: palabras que lo reconocen (`"helad|gelat"`).
- `"fotos"`: palabras en inglés de las fotos que valen (`"ice cream|gelato"`).
- `"buscar"`: búsquedas en internet (`["gelato shop", "ice cream cone"]`).
- `"paletas"`: ids de paletas de `general/paletas.json`.

**Añadir un estilo nuevo** (p. ej. a partir de una web de referencia): copia un archivo de `general/estilos/`, ponle
otro nombre y cambia:
- `"tipos"`: para qué negocios vale (`["cafeteria", "panaderia"]`).
- `"tipografia"`: letra de Google Fonts.
- `"rasgos"`: `escala` (pequena, media, grande, enorme), `mayus` (true/false), `tracking` (espaciado), `radius` (esquinas).
- `"variantes"`: cómo es la portada (`foto`, `partido`, `tipografico`) y los destacados (`tarjetas`, `lista`, `zigzag`, `bento`).
- `"efecto"` / `"cierre"` / `"decoradores"`: efectos de scroll (`pasos`, `horizontal`, `apiladas` / `zoom`, `mascara` / `titular`, `magnetico`).
- `"tres_d"`: `{"protagonista": "liquido" | "formas" | "particulas3d", "ligero": "profundidad"}` o `{}` para nada.
- `"paletas"`: 3 ids de paleta.

**Cambiar colores**: edita la paleta en `general/paletas.json` (fondo `bg`, texto `ink`, botones `accent`).

Regla de oro: **se copian principios de diseño de las webs de referencia, nunca marcas, logos ni textos.**
Un 3D a medida (configuradores, escenas propias) no sale de aquí: se hace con Claude.

## Probar

```
python montar.py --datos <carpeta>/datos.json --categoria auto --out index.html
```
(Nova lo hace sola con `nova_tarea.py --categoria auto --datos <carpeta>/datos.json`).

## Webs PREMIUM de producto (no las monta esta biblioteca)
Si el pedido es una tienda premium con colección de variantes (bombones, perfumes, cosmética, licores: el tipo
`chocolateria` ya existe aquí para las webs normales), no se monta con `montar.py`: se copia
`herramientas/diseno/kit_premium_3d/plantilla_escaparate_capas/` y se rellena según su LEEME. Para relojes, joyas y
coches: `plantilla_capitulos_a_sangre/`; desde el 03/12 `web.py nueva ...` la monta sola (`estilos/capitulos.py`) cuando el
pedido es reloj, joya o coche de lujo (o con `--molde capitulos`). El despiece con fotogramas sigue siendo a mano.

## Tiendas deportivas y ecommerce "tipo Nike / On / Arc'teryx" (03/12/2026)
- Tipo `comercio/tienda_deportiva` (zapatillas, sneakers, ropa deportiva, running, outdoor, tienda de deporte).
- Estilos: `ecom-campana` (gran marca, condensada en MAYÚSCULAS, botones pastilla), `ecom-tecnico` (running técnico,
  negro puro, pastillas finas) y `ecom-premium` (outdoor caro, todo recto, serifa en MAYÚSCULAS). También valen para
  `tienda`. Paletas `ecom-*` en `general/paletas.json`.
- Medidas reales (botones, tallas, ficha de producto, cesta) y qué estilo elegir según lo que pida el usuario:
  `herramientas/diseno/REFERENCIAS_ECOMMERCE.md`. La ficha de producto, los filtros y la cesta NO los monta
  `montar.py`: son un proyecto aparte que sigue esa guía.
