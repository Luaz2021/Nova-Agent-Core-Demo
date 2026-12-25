// anteproyecto_render.mjs - lo usa SOLO anteproyecto.py.
// Valida/dibuja varios diagramas Mermaid con UN solo navegador (mmdc abre uno por diagrama: lento).
// Uso: node anteproyecto_render.mjs <encargo.json>
// encargo: { paquete, navegador?, formato: "svg"|"png", items: [{ id, codigo, salida? }] }
// Salida: una línea JSON por diagrama: {"id":0,"ok":true} | {"id":0,"error":"..."}; o {"fatal":"..."} (no se validó).
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";

const di = (o) => process.stdout.write(JSON.stringify(o) + "\n");
const MARCA = (s) => String(s && s.message ? s.message : s);

let browser;
try {
  const enc = JSON.parse(fs.readFileSync(process.argv[2], "utf-8"));
  const indice = path.join(enc.paquete, "src", "index.js");
  const { renderMermaid } = await import(pathToFileURL(indice).href);
  const pupRuta = createRequire(indice).resolve("puppeteer");
  const puppeteer = (await import(pathToFileURL(pupRuta).href)).default;
  const opciones = { headless: "shell" };
  if (enc.navegador) opciones.executablePath = enc.navegador;
  browser = await puppeteer.launch(opciones);
  const formato = enc.formato || "svg";
  let sig = 0;
  const uno = async () => {
    while (sig < enc.items.length) {
      const it = enc.items[sig++];
      try {
        const extra = formato === "png" ? { viewport: { width: 800, height: 600, deviceScaleFactor: 2 } } : {};
        const { data } = await renderMermaid(browser, it.codigo, formato, extra);
        if (it.salida) fs.writeFileSync(it.salida, data);
        di({ id: it.id, ok: true });
      } catch (e) {
        di({ id: it.id, error: MARCA(e).slice(0, 600) });
      }
    }
  };
  console.warn = () => {};
  await Promise.all([uno(), uno(), uno()]);
} catch (e) {
  di({ fatal: MARCA(e).slice(0, 400) });
  process.exitCode = 2;
} finally {
  if (browser) await browser.close().catch(() => {});
  process.exit(process.exitCode || 0);
}
