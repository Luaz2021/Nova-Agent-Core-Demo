/* Piezas recortadas que flotan con profundidad, siguen al ratón con inercia y se "montan" con el scroll.
   NÚCLEO sacado de una web de prueba propia
   Math.sin, ratón con lerp, dirección radial hacia fuera ux/uy) y 94-98 (pointermove solo con ratón).
   AMPLIADO (código nuevo): 3 planos de profundidad con CSS 3D (translateZ + perspectiva), montaje por progreso de scroll.
   Sin WebGL, solo transform + filter. NO crea su requestAnimationFrame: llama a  f.actualizar(dtMs, progreso)  desde gsap.ticker.

   Uso:
     const f = crearFlotantes(marcoEl, CAPAS, { zonaRaton: escenaEl, raton: true });
     gsap.ticker.add((t, dt) => f.actualizar(dt, progreso));     // progreso 0 = desmontado, 1 = montado
   CAPAS: [{src, x, y, w, h, plano?}] con x,y,w,h en % del marco; el primero es el producto principal.
   CSS necesario (ver demo.html): .escena { perspective: 1200px } .marco { transform-style: preserve-3d; aspect-ratio: 16/9 }
*/
function crearFlotantes(marco, capas, opciones) {
  const P = Object.assign({
    zonaRaton: marco,       // elemento donde se escucha el puntero
    raton: true,            // false en móvil/táctil
    inercia: 5,             // PARAM: velocidad del lerp del ratón (1/s; más alto = más pegado)
    inclinar: 4,            // PARAM: grados de inclinación del marco con el ratón
    // PARAM: los 3 planos. z (px, CSS 3D), blur (px), par (px de parallax con ratón), amp (px de flotación),
    //        vel (velocidad de flotación), ini/fin (tramo del progreso en que se monta), dist (px hacia fuera, fracción del ancho)
    planos: [
      { z: 280,  blur: 2.6, par: 34, amp: 10, vel: 1.00, ini: 0.00, fin: 0.70, dist: 0.34 },   // cerca
      { z: 40,   blur: 0.6, par: 16, amp: 7,  vel: 0.75, ini: 0.08, fin: 0.84, dist: 0.27 },   // medio
      { z: -260, blur: 1.4, par: 7,  amp: 4,  vel: 0.50, ini: 0.16, fin: 1.00, dist: 0.20 }    // lejos
    ]
  }, opciones);

  const el = [];
  const clamp01 = (x) => Math.min(1, Math.max(0, x));
  const salida = (t) => 1 - Math.pow(1 - t, 3);               // easeOutCubic

  capas.forEach((c, k) => {
    const principal = k === 0;
    const d = document.createElement('div');
    d.className = 'capa' + (principal ? ' principal' : ' pieza');
    Object.assign(d.style, { position: 'absolute', left: c.x + '%', top: c.y + '%', width: c.w + '%', height: c.h + '%' });
    const im = new Image(); im.src = c.src; im.alt = ''; im.decoding = 'async'; im.style.cssText = 'width:100%;height:100%;display:block';
    d.append(im); marco.append(d);
    const ux = c.x + c.w / 2 - 50, uy = c.y + c.h / 2 - 50, n = Math.hypot(ux, uy) || 1;     // dirección radial (portada.js:46)
    el.push({ d, principal, plano: principal ? -1 : (c.plano != null ? c.plano : k % 3), dx: ux / n, dy: uy / n,
      fase: k * 1.7, rot: ((k * 53) % 70) - 35, blurActual: -1 });
  });

  let rx = 0, ry = 0, tx = 0, ty = 0, t = 0;
  if (P.raton) P.zonaRaton.addEventListener('pointermove', (e) => {
    if (e.pointerType !== 'mouse') return;
    const r = P.zonaRaton.getBoundingClientRect();
    tx = (e.clientX - r.left) / r.width - 0.5; ty = (e.clientY - r.top) / r.height - 0.5;
  });

  return {
    piezas: el.length - 1,
    // devuelve cuántas piezas están ya montadas
    actualizar(dt, progreso) {
      t += dt;
      const k = 1 - Math.exp(-(dt / 1000) * P.inercia);      // lerp independiente de los fps
      rx += (tx - rx) * k; ry += (ty - ry) * k;
      const W = marco.parentElement.clientWidth;
      const montadas = { n: 0 };
      marco.style.transform = `rotateY(${(rx * P.inclinar).toFixed(2)}deg) rotateX(${(-ry * P.inclinar).toFixed(2)}deg)`;
      for (const c of el) {
        if (c.principal) {
          const e = salida(clamp01(progreso / 0.6));
          c.d.style.transform = `translate3d(${(rx * 10).toFixed(1)}px,${(ry * 6).toFixed(1)}px,0) scale(${(0.94 + 0.06 * e).toFixed(3)})`;
          continue;
        }
        const pl = P.planos[c.plano % P.planos.length];
        const e = salida(clamp01((progreso - pl.ini) / (pl.fin - pl.ini)));
        const lejos = (1 - e) * pl.dist * W, quieto = 1 - e * 0.9;
        const fl = Math.sin(t / (1400 / pl.vel) + c.fase) * pl.amp * quieto;
        const x = c.dx * lejos + rx * pl.par * (1 - e * 0.6), y = c.dy * lejos + fl + ry * pl.par * 0.7 * (1 - e * 0.6);
        const z = pl.z * (1 - e), giro = c.rot * (1 - e) + Math.sin(t / 2600 + c.fase) * 4 * quieto;
        c.d.style.transform = `translate3d(${x.toFixed(1)}px,${y.toFixed(1)}px,${z.toFixed(1)}px) rotate(${giro.toFixed(2)}deg)`;
        const b = +(pl.blur * (1 - e)).toFixed(1);
        if (b !== c.blurActual) { c.blurActual = b; c.d.style.filter = `${b > 0 ? 'blur(' + b + 'px) ' : ''}drop-shadow(0 12px 14px rgba(0,0,0,.35))`; }
        if (e > 0.985) montadas.n++;
      }
      return montadas.n;
    }
  };
}
