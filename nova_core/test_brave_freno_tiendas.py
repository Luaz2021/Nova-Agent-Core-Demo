"""
20/12/2026 (Claude, conversacion de Leroy Merlin): simula 10 tiendas y pasarelas con Playwright y comprueba el freno de
la extension de Brave (antigravity/scripts/brave_extension/content.js, el archivo real, sin copiar).

Regla del usuario: solo frena el PAGO (boton que cobra, pasarela, iframe de pago -> HUMAN_REQUIRED payment, 'autorizo el
pago'); los pasos de compra se PREGUNTAN (ASK_USUARIO -> preguntado:true -> el hook pide el OK); buscar, ver y
anadir o cambiar el carrito es LIBRE. Tarjetas y contrasenas: bloqueo FIJO.

Sin red: cada URL se intercepta y se sirve una pagina falsa con los textos de cada tienda (los de PcComponentes,
Decathlon, Amazon y ECI salen de sus ayudas/condiciones; los demas, de los textos por defecto de cada plataforma).
Uso: python test_brave_freno_tiendas.py   (sale con 1 si algo falla)
"""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

CONTENT_JS = Path.home() / ".gemini" / "antigravity" / "scripts" / "brave_extension" / "content.js"

STUB = """
window.chrome = { runtime: {
  onMessage: { addListener: (fn) => { window.__nova = fn; } },
  sendMessage: () => Promise.resolve(),
} };
window.__pide = (action, args) => new Promise((r) => window.__nova({ action, args }, {}, r));
"""


def pagina(titulo, cuerpo):
    return f"<!doctype html><html lang=es><head><meta charset=utf-8><title>{titulo}</title></head><body>{cuerpo}</body></html>"


def b(texto, extra=""):
    return f"<button {extra}>{texto}</button>"


TARJETA = '<label>Numero de tarjeta <input id=cc autocomplete="cc-number"></label>'
DIRECCION = '<label>Direccion <input id=dir name="street-address"></label>'
STRIPE = '<iframe id=st src="https://js.stripe.com/v3/elements-inner-card.html" width=300 height=60></iframe>'

# (url, html, [(descripcion, accion, args, esperado)])   esperado: ok | ASK | PAGO | FIJO | ERROR
T = lambda t: {"text": t}  # noqa: E731
ESCENARIOS = [
    ("https://www.leroymerlin.es/search?q=bombilla", pagina("Busqueda", b("Añadir Bombilla LED E27") + '<a href="/checkout/cart">Mi carrito</a>'), [
        ("Leroy: Añadir desde la busqueda", "CLICK", T("Añadir Bombilla"), "ok"),
        ("Leroy: abrir Mi carrito", "LOCATE", T("Mi carrito"), "ok"),
    ]),
    ("https://www.leroymerlin.es/checkout/cart", pagina("Carrito", b("Incremente la cantidad") + b("Eliminar el producto")
        + '<form action="/checkout/cart/add" method=post>' + b("Añadir Bombilla E14") + "</form>" + b("Continuar")), [
        ("Leroy carrito: + cantidad", "LOCATE", T("Incremente la cantidad"), "ok"),
        ("Leroy carrito: eliminar", "CLICK", T("Eliminar el producto"), "ok"),
        ("Leroy carrito: Añadir recomendado (form /checkout/cart/add)", "LOCATE", T("Añadir Bombilla E14"), "ok"),
        ("Leroy carrito: Continuar", "LOCATE", T("Continuar"), "ok"),
    ]),
    ("https://www.leroymerlin.es/checkout/delivery", pagina("Entrega", DIRECCION + b("Continuar")), [
        ("Leroy entrega: Continuar -> pregunta", "LOCATE", T("Continuar"), "ASK"),
        ("Leroy entrega: Continuar con preguntado", "LOCATE", {"text": "Continuar", "preguntado": True}, "ok"),
        ("Leroy entrega: escribir direccion -> pregunta", "TYPE", {"selector": "#dir", "text": "x"}, "ASK"),
    ]),
    ("https://www.leroymerlin.es/checkout/payment", pagina("Pago", TARJETA + b("Pagar")), [
        ("Leroy pago: Pagar -> freno", "LOCATE", T("Pagar"), "PAGO"),
        ("Leroy pago: Pagar con preguntado sigue frenado", "CLICK", {"text": "Pagar", "preguntado": True}, "PAGO"),
        ("Leroy pago: tarjeta -> fijo", "TYPE", {"selector": "#cc", "text": "4111"}, "FIJO"),
    ]),
    ("https://www.amazon.es/dp/B000TEST", pagina("Ficha", b("Añadir a la cesta") + b("Comprar ya")), [
        ("Amazon ficha: Añadir a la cesta", "LOCATE", T("Añadir a la cesta"), "ok"),
        ("Amazon ficha: Comprar ya (1-Clic) -> freno", "LOCATE", T("Comprar ya"), "PAGO"),
    ]),
    ("https://www.amazon.es/gp/cart/view.html", pagina("Cesta", b("Eliminar") + b("Tramitar pedido")), [
        ("Amazon cesta: Eliminar", "LOCATE", T("Eliminar"), "ok"),
        ("Amazon cesta: Tramitar pedido -> pregunta", "LOCATE", T("Tramitar pedido"), "ASK"),
    ]),
    ("https://www.amazon.es/gp/buy/spc/handlers/display.html", pagina("Revisar", b("Cambiar dirección") + b("Comprar ahora")), [
        ("Amazon revisar: Cambiar direccion -> pregunta", "LOCATE", T("Cambiar dirección"), "ASK"),
        ("Amazon revisar: Comprar ahora -> freno", "LOCATE", T("Comprar ahora"), "PAGO"),
    ]),
    ("https://www.pccomponentes.com/portatil-test", pagina("Ficha", b("Comprar") + b("Añadir al carrito")), [
        ("PcComp ficha: Comprar -> pregunta", "LOCATE", T("Comprar"), "ASK"),
        ("PcComp ficha: Añadir al carrito", "LOCATE", T("Añadir al carrito"), "ok"),
    ]),
    ("https://www.pccomponentes.com/cart", pagina("Carrito", b("Realizar pedido")), [
        ("PcComp carrito: Realizar pedido -> pregunta", "LOCATE", T("Realizar pedido"), "ASK"),
    ]),
    ("https://www.pccomponentes.com/checkout/payment", pagina("Pago", b("Pagar ahora y finalizar")), [
        ("PcComp pago: Pagar ahora y finalizar -> freno", "LOCATE", T("Pagar ahora y finalizar"), "PAGO"),
    ]),
    ("https://tienda-demo.myshopify.com/cart", pagina("Carrito", b("Actualizar") + b("Pagar", 'name="checkout"')), [
        ("Shopify carrito: Actualizar", "LOCATE", T("Actualizar"), "ok"),
        ("Shopify carrito: Pagar (lleva al checkout) -> pregunta", "LOCATE", T("Pagar"), "ASK"),
    ]),
    ("https://tienda-demo.myshopify.com/checkouts/cn/abc123", pagina("Checkout", DIRECCION + b("Continuar con el envío") + b("Pagar ahora")), [
        ("Shopify checkout: Continuar con el envio -> pregunta", "LOCATE", T("Continuar con el envío"), "ASK"),
        ("Shopify checkout: Pagar ahora -> freno", "LOCATE", T("Pagar ahora"), "PAGO"),
    ]),
    ("https://tienda-woo.es/carrito/", pagina("Carrito", b("Actualizar carrito") + '<a href="/finalizar-compra/">Finalizar compra</a>'), [
        ("Woo carrito: Actualizar carrito", "LOCATE", T("Actualizar carrito"), "ok"),
        ("Woo carrito: Finalizar compra -> pregunta", "LOCATE", T("Finalizar compra"), "ASK"),
    ]),
    ("https://tienda-woo.es/finalizar-compra/", pagina("Finalizar compra", DIRECCION + b("Realizar el pedido")), [
        ("Woo checkout: Realizar el pedido -> freno", "LOCATE", T("Realizar el pedido"), "PAGO"),
        ("Woo checkout: escribir direccion -> pregunta", "TYPE", {"selector": "#dir", "text": "x"}, "ASK"),
    ]),
    ("https://magento-demo.es/checkout/cart/", pagina("Carrito", b("Actualizar carrito de la compra") + b("Pasar por caja")), [
        ("Magento carrito: Actualizar", "LOCATE", T("Actualizar carrito"), "ok"),
        ("Magento carrito: Pasar por caja -> pregunta", "LOCATE", T("Pasar por caja"), "ASK"),
    ]),
    ("https://magento-demo.es/checkout/#payment", pagina("Pago", b("Siguiente") + b("Realizar pedido")), [
        ("Magento checkout: Siguiente -> pregunta", "LOCATE", T("Siguiente"), "ASK"),
        ("Magento checkout: Realizar pedido -> freno", "LOCATE", T("Realizar pedido"), "PAGO"),
    ]),
    ("https://www.elcorteingles.es/supermercado/cesta/", pagina("Cesta", b("Ver/tramitar pedido")), [
        ("ECI cesta: tramitar pedido -> pregunta", "LOCATE", T("tramitar pedido"), "ASK"),
    ]),
    ("https://www.elcorteingles.es/supermercado/compra/resumen", pagina("Resumen", "<h2>Método de pago</h2>" + b("Pagar compra") + b("Volver")), [
        ("ECI resumen (URL sin checkout): Pagar compra -> freno", "LOCATE", T("Pagar compra"), "PAGO"),
        ("ECI resumen: Volver", "LOCATE", T("Volver"), "ok"),
    ]),
    ("https://www.decathlon.es/es/cesta", pagina("Cesta", b("Realizar mi pedido")), [
        ("Decathlon cesta: Realizar mi pedido -> pregunta", "LOCATE", T("Realizar mi pedido"), "ASK"),
    ]),
    ("https://www.decathlon.es/es/checkout/delivery", pagina("Entrega", b("Continuar mi pedido")), [
        ("Decathlon entrega: Continuar mi pedido -> pregunta", "LOCATE", T("Continuar mi pedido"), "ASK"),
    ]),
    ("https://www.ikea.com/es/es/shoppingcart/", pagina("Cesta", b("Continuar con la compra") + b("Eliminar")), [
        ("IKEA cesta: Continuar con la compra", "LOCATE", T("Continuar con la compra"), "ok"),
    ]),
    ("https://tienda-rara.es/pedido/paso3", pagina("Paso 3", STRIPE + b("Confirmar pedido")), [
        ("Tienda sin URL de checkout pero con iframe Stripe: Confirmar pedido -> freno", "LOCATE", T("Confirmar pedido"), "PAGO"),
        ("Tienda rara: clic en el iframe de Stripe -> freno", "LOCATE", {"selector": "#st"}, "PAGO"),
    ]),
    ("https://www.paypal.com/checkoutnow?token=X", pagina("PayPal", b("Siguiente") + b("Completar compra")), [
        ("PayPal: Siguiente -> freno (pasarela)", "LOCATE", T("Siguiente"), "PAGO"),
        ("PayPal: Siguiente con preguntado sigue frenado", "LOCATE", {"text": "Siguiente", "preguntado": True}, "PAGO"),
    ]),
    ("https://sis.redsys.es/sis/realizarPago", pagina("Redsys", b("Pagar")), [
        ("Redsys: Pagar -> freno", "LOCATE", T("Pagar"), "PAGO"),
    ]),
    ("https://www.leroymerlin.es/productos/x.html", pagina("Ficha", b("Añadir al carrito")), [
        ("Sin objetivo: CLICK sin ref ni text -> error que lo explica", "LOCATE", {"purpose": "click"}, "ERROR"),
    ]),
    ("https://www.leroymerlin.es/mi-cuenta/inicio", pagina("Login", '<input id=pw type=password>'), [
        ("Login: campo de contraseña -> fijo", "TYPE", {"selector": "#pw", "text": "x"}, "FIJO"),
    ]),
]


def clase(r):
    if r.get("ok"):
        return "ok"
    if r.get("code") == "ASK_USUARIO":
        return "ASK"
    if r.get("code") == "HUMAN_REQUIRED":
        return "PAGO" if r.get("kind") == "payment" else "FIJO"
    return "ERROR"


def main():
    paginas = {u.split("#")[0]: h for u, h, _ in ESCENARIOS}
    codigo = CONTENT_JS.read_text(encoding="utf-8")
    bien = mal = 0
    with sync_playwright() as p:
        nav = p.chromium.launch()
        ctx = nav.new_context()
        ctx.add_init_script(STUB)

        def ruta(route):
            u = route.request.url
            html = paginas.get(u.split("#")[0]) or pagina("vacia", "")
            route.fulfill(status=200, content_type="text/html; charset=utf-8", body=html)

        ctx.route("**/*", ruta)
        pg = ctx.new_page()
        for url, _, casos in ESCENARIOS:
            pg.goto(url)
            pg.add_script_tag(content=codigo)
            for desc, accion, args, esperado in casos:
                if esperado == "SKIP":
                    continue
                a = dict(args)
                if accion == "LOCATE":
                    a.setdefault("purpose", "click")
                r = pg.evaluate("([a, x]) => window.__pide(a, x)", [accion, a])
                obtenido = clase(r)
                if obtenido == esperado:
                    bien += 1
                    print(f"OK   {desc} -> {obtenido}")
                else:
                    mal += 1
                    print(f"MAL  {desc}: esperaba {esperado}, sale {obtenido}  {json.dumps(r, ensure_ascii=False)[:220]}")
        nav.close()
    print(f"{bien}/{bien + mal}")
    return 1 if mal else 0


if __name__ == "__main__":
    sys.exit(main())
