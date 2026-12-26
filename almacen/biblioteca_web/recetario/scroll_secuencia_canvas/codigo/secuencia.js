/* Secuencia de fotogramas en canvas ligada al scroll.
   Sacado de una web de prueba propia, limpio y sin marca.
   NO crea su propio requestAnimationFrame: llama a  actualizar()  desde tu reloj único (gsap.ticker). Ejemplo:
     const sec = crearSecuencia(document.querySelector('.secuencia'));
     gsap.ticker.add(() => sec.actualizar());
*/
function crearSecuencia(seccion, opciones = {}) {
  const P = Object.assign({
    fondo: '#0b0d0c',      // color del fondo (igual que el de la escena fija)
    contain: 0.94,         // 1 = el fotograma entero ajustado; <1 deja margen. En vertical se ajusta al alto
    suavizado: 0.16,       // lerp del fotograma (0.05 muy blando, 1 pegado al scroll)
    fundirBordes: true,    // difumina los bordes de la imagen contra el fondo (sin rectángulo visible)
    pasosPrecarga: [12, 6, 3, 1], // orden de carga progresiva: cada 12, luego cada 6...
    dprMax: 2,             // resolución máxima del canvas (móvil: 1.5)
    umbralMovil: 760       // ancho bajo el cual se usa la carpeta de móvil
  }, opciones);

  const total = Number(seccion.dataset.fotogramas);
  const carpeta = innerWidth < P.umbralMovil ? seccion.dataset.carpetaMovil : seccion.dataset.carpeta;
  const lienzo = seccion.querySelector('canvas'), ctx = lienzo.getContext('2d');
  const barra = seccion.querySelector('.secuencia__barra span');
  const imgs = new Array(total);
  const listo = (im) => im && im.complete && im.naturalWidth;
  const ruta = (i) => `${carpeta}f_${String(i + 1).padStart(3, '0')}.webp`;   // f_001.webp ...
  let pos = 0, objetivo = 0, visible = true;

  const clamp01 = (x) => Math.min(1, Math.max(0, x));
  // progreso 0-1 dentro de la sección alta (la escena fija recorre height - viewport)
  const avance = () => { const r = seccion.getBoundingClientRect(); return clamp01(-r.top / (r.height - innerHeight)); };

  function cargar(i) {
    if (i < 0 || i >= total || imgs[i]) return;
    const im = new Image(); im.decoding = 'async'; im.src = ruta(i);
    im.onload = () => Math.abs(i - pos) < 2 && dibujar();
    imgs[i] = im;
  }
  const orden = [];
  for (const paso of P.pasosPrecarga) for (let i = 0; i < total; i += paso) if (!orden.includes(i)) orden.push(i);
  let cola = 0; cargar(0);
  (function tanda() { for (let k = 0; k < 8 && cola < orden.length; k++) cargar(orden[cola++]); if (cola < orden.length) setTimeout(tanda, 90); })();

  // el fotograma más cercano ya cargado (así nunca se ve un hueco mientras llegan los demás)
  function cercano(i) { for (let d = 0; d < total; d++) { if (listo(imgs[i - d])) return imgs[i - d]; if (listo(imgs[i + d])) return imgs[i + d]; } return null; }

  function marco(im) {
    const w = lienzo.width, h = lienzo.height, iw = im.naturalWidth, ih = im.naturalHeight;
    const s = (w >= h ? Math.min(w / iw, h / ih) : h / ih) * P.contain;
    const dw = iw * s, dh = ih * s; return { x: (w - dw) / 2, y: (h - dh) / 2, dw, dh };
  }
  function pintar(im, alfa) { const m = marco(im); ctx.globalAlpha = alfa; ctx.drawImage(im, m.x, m.y, m.dw, m.dh); ctx.globalAlpha = 1; }
  function difuminar(m) {
    const fx = m.dw * 0.12, fy = m.dh * 0.10, c0 = P.fondo, lado = (x0, y0, x1, y1, rx, ry, rw, rh) => {
      const g = ctx.createLinearGradient(x0, y0, x1, y1); g.addColorStop(0, c0); g.addColorStop(1, 'rgba(0,0,0,0)');
      ctx.fillStyle = g; ctx.fillRect(rx, ry, rw, rh); };
    lado(0, m.y, 0, m.y + fy, m.x, m.y - 1, m.dw, fy + 1);
    lado(0, m.y + m.dh, 0, m.y + m.dh - fy, m.x, m.y + m.dh - fy, m.dw, fy + 1);
    lado(m.x, 0, m.x + fx, 0, m.x - 1, m.y, fx + 1, m.dh);
    lado(m.x + m.dw, 0, m.x + m.dw - fx, 0, m.x + m.dw - fx, m.y, fx + 1, m.dh);
  }
  function dibujar() {
    const i = Math.floor(pos), f = pos - i, a = cercano(i); if (!a) return;
    ctx.fillStyle = P.fondo; ctx.fillRect(0, 0, lienzo.width, lienzo.height);
    pintar(a, 1);
    const b = imgs[i + 1]; if (f > 0.02 && listo(b)) pintar(b, f);   // fundido entre fotogramas: nada de "película antigua"
    if (P.fundirBordes) difuminar(marco(a));
  }
  function tamano() { const r = Math.min(devicePixelRatio, P.dprMax); lienzo.width = lienzo.clientWidth * r; lienzo.height = lienzo.clientHeight * r; dibujar(); }

  new IntersectionObserver(([e]) => { visible = e.isIntersecting; }, { rootMargin: '100px' }).observe(seccion);
  addEventListener('resize', tamano); tamano();

  return {
    // llamar una vez por frame desde gsap.ticker
    actualizar() {
      if (!visible) return;
      const p = avance(); objetivo = p * (total - 1);
      if (Math.abs(objetivo - pos) > 0.01) { pos += (objetivo - pos) * P.suavizado; dibujar(); }   // solo redibuja si cambia
      if (barra) barra.style.height = (p * 100).toFixed(1) + '%';
    },
    get progreso() { return avance(); }
  };
}
