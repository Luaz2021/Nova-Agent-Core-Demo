// v2 · pantalla de muestra. Capítulo 1: zoom al producto (empieza en la esfera y se aleja). Capítulo 2: despiece con
// fotogramas de Veo a 24 fps, inercia y fundido entre fotogramas (nada de "película de 1880"). Scroll suave con Lenis si está cargado (si no, scroll normal).
// Robusto: sin despiece (sin #lienzo, fotogramas 0) o sin vídeo de agua, la página funciona igual.
const clamp01 = (x) => Math.min(1, Math.max(0, x));
const suave = (a, b, x) => { const t = clamp01((x - a) / (b - a)); return t * t * (3 - 2 * t); };
// la barra fija tapa los primeros px: la escena fija empieza debajo de ella (top: var(--cab))
const cab = () => document.querySelector(".cabecera").offsetHeight;
const avance = (sec) => { const r = sec.getBoundingClientRect(), c = cab(); return clamp01((c - r.top) / (r.height - (innerHeight - c))); };

// ---------- capítulo 1 ----------
const capJoya = document.querySelector(".cap--joya");
const joya = document.getElementById("joya");
const textoJoya = capJoya ? capJoya.querySelector(".cap__texto") : null;   // joya puede no existir si no hay foto de producto

// ---------- capítulo 2: fotogramas ----------
const capDespiece = document.querySelector(".cap--despiece");
const lienzo = document.getElementById("lienzo"), ctx = lienzo ? lienzo.getContext("2d") : null;
const total = lienzo ? Number(document.body.dataset.fotogramas) || 188 : 0;   // sin lienzo = sin despiece
const carpeta = innerWidth < 760 ? "fotogramas_movil/" : "fotogramas/";
const barra = document.getElementById("progreso");
// vídeo del agua: solo se reproduce cuando se ve
const agua = document.querySelector(".agua__video");
if (agua && agua.play) new IntersectionObserver(([e]) => (e.isIntersecting ? agua.play().catch(() => {}) : agua.pause()), { threshold: 0.25 })
  .observe(document.querySelector(".agua"));
const imgs = new Array(total);
const listo = (im) => im && im.complete && im.naturalWidth;
const ruta = (i) => `${carpeta}f_${String(i + 1).padStart(3, "0")}.webp`;
let pos = 0, objetivo = 0;
function cargar(i) { if (i < 0 || i >= total || imgs[i]) return; const im = new Image(); im.decoding = "async"; im.src = ruta(i);
  im.onload = () => Math.abs(i - pos) < 2 && dibujar(); imgs[i] = im; }
const orden = []; for (const paso of [12, 6, 3, 1]) for (let i = 0; i < total; i += paso) if (!orden.includes(i)) orden.push(i);
let cola = 0; cargar(0);
(function tanda() { for (let k = 0; k < 8 && cola < orden.length; k++) cargar(orden[cola++]); if (cola < orden.length) setTimeout(tanda, 90); })();
function cercano(i) { for (let d = 0; d < total; d++) { if (listo(imgs[i - d])) return imgs[i - d]; if (listo(imgs[i + d])) return imgs[i + d]; } return null; }
// 02/12 (el usuario): con "cover" una pantalla más apaisada que el vídeo cortaba el cristal arriba y el fondo abajo.
// Ahora el fotograma entra ENTERO (contain al 94 %) y solo se funden con el fondo los bordes de la propia imagen.
// En vertical (móvil) se ajusta al alto: los brazaletes se salen por los lados, pero las piezas del centro se ven.
const FONDO = "#0b0d0c";
function marco(im) {
  const w = lienzo.width, h = lienzo.height, iw = im.naturalWidth, ih = im.naturalHeight;
  const s = (w >= h ? Math.min(w / iw, h / ih) : h / ih) * 0.94;
  const dw = iw * s, dh = ih * s; return { x: (w - dw) / 2, y: (h - dh) / 2, dw, dh };
}
function pintar(im, alfa) { const m = marco(im); ctx.globalAlpha = alfa; ctx.drawImage(im, m.x, m.y, m.dw, m.dh); ctx.globalAlpha = 1; }
function fundirBordes(m) {
  const fx = m.dw * 0.12, fy = m.dh * 0.10, lado = (x0, y0, x1, y1, rx, ry, rw, rh) => {
    const g = ctx.createLinearGradient(x0, y0, x1, y1); g.addColorStop(0, FONDO); g.addColorStop(1, "rgba(11,13,12,0)");
    ctx.fillStyle = g; ctx.fillRect(rx, ry, rw, rh); };
  lado(0, m.y, 0, m.y + fy, m.x, m.y - 1, m.dw, fy + 1);                                   // arriba
  lado(0, m.y + m.dh, 0, m.y + m.dh - fy, m.x, m.y + m.dh - fy, m.dw, fy + 1);             // abajo
  lado(m.x, 0, m.x + fx, 0, m.x - 1, m.y, fx + 1, m.dh);                                   // izquierda
  lado(m.x + m.dw, 0, m.x + m.dw - fx, 0, m.x + m.dw - fx, m.y, fx + 1, m.dh);             // derecha
}
function dibujar() {
  if (!lienzo) return;
  const i = Math.floor(pos), f = pos - i, a = cercano(i); if (!a) return;
  ctx.fillStyle = FONDO; ctx.fillRect(0, 0, lienzo.width, lienzo.height);
  pintar(a, 1); const b = imgs[i + 1]; if (f > 0.02 && listo(b)) pintar(b, f);
  fundirBordes(marco(a));
}
function tamano() { if (!lienzo) return; const r = Math.min(devicePixelRatio, 2); lienzo.width = lienzo.clientWidth * r; lienzo.height = lienzo.clientHeight * r; dibujar(); }

// ---------- 02/12: scroll suave (Lenis, lerp 0.08 como la skill cinematic-gsap-lenis-motion-system de Nova) ----------
const quieto = matchMedia("(prefers-reduced-motion: reduce)").matches;
const lenis = !quieto && window.Lenis ? new window.Lenis({ lerp: 0.08, smoothWheel: true, anchors: { offset: -cab() } }) : null;

// entradas al bajar: cada .revela aparece una vez, cuando asoma un 15 %
const vistos = new IntersectionObserver((es) => es.forEach((e) => { if (e.isIntersecting) { e.target.classList.add("visto"); vistos.unobserve(e.target); } }),
  { threshold: 0.15, rootMargin: "0px 0px -8% 0px" });
document.querySelectorAll(".revela, .revela-hijos").forEach((el) => (quieto ? el.classList.add("visto") : vistos.observe(el)));

// manifiesto: las palabras se encienden según se baja (lo que se lee, resalta)
const encender = document.querySelector(".encender");
const palabras = [];
if (encender) {
  encender.innerHTML = encender.innerHTML.split(/(<br>)/).map((trozo) => trozo === "<br>" ? trozo :
    trozo.split(" ").filter(Boolean).map((w) => `<span class="palabra">${w}</span>`).join(" ")).join("");
  palabras.push(...encender.querySelectorAll(".palabra"));
}
// macros y agua: --vis = 1 en el centro de la pantalla, baja hacia 0 al entrar o salir
const conVis = [...document.querySelectorAll(".macro, .agua")];

// ---------- un solo bucle: lee el scroll y anima con inercia ----------
let zoom = 1.75, zoomObj = 1.75;
function cuadro(ms) {
  if (lenis) lenis.raf(ms);
  // capítulo 1: de 1,75x sobre la esfera a 1x (reloj entero); el nombre entra cuando el reloj ya se ve entero
  if (capJoya && joya) {
  const p1 = avance(capJoya);
  // 02/12: antes se desvanecía al 82 % y dejaba casi una pantalla en negro antes del despiece. Ahora sigue a la vista
  // hasta que el despiece la tapa al subir.
  zoomObj = 1.75 - 0.75 * suave(0, 0.85, p1);
  zoom += (zoomObj - zoom) * 0.12;
  joya.style.transform = `scale(${zoom.toFixed(4)})`;
  if (textoJoya) textoJoya.style.opacity = "1";
  }
  // capítulo 2: fotograma con decimales (fundido) y texto que se va cuando las piezas suben
  if (capDespiece && lienzo) {
    const p2 = avance(capDespiece);
    objetivo = p2 * (total - 1);
    if (Math.abs(objetivo - pos) > 0.01) { pos += (objetivo - pos) * 0.16; dibujar(); }
    if (barra) barra.style.height = (p2 * 100).toFixed(1) + "%";
  }
  if (!quieto) {
    const H = innerHeight;
    for (const s of conVis) { const r = s.getBoundingClientRect(); if (r.bottom < -50 || r.top > H + 50) continue;
      const d = Math.abs((r.top + r.height / 2) - (cab() + (H - cab()) / 2)) / H; s.style.setProperty("--vis", (1 - suave(0.05, 0.75, d)).toFixed(3)); }
    if (palabras.length) { const r = encender.parentElement.getBoundingClientRect();
      const q = clamp01((H * 0.8 - r.top) / (r.height * 0.55)); const n = Math.round(q * palabras.length);
      palabras.forEach((w, k) => w.classList.toggle("on", k < n)); }
  } else palabras.forEach((w) => w.classList.add("on"));
  requestAnimationFrame(cuadro);
}
addEventListener("resize", tamano);
tamano(); requestAnimationFrame(cuadro);
