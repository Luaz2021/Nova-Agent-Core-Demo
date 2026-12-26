// Sacado de una web de prueba propia
// TÉCNICA: dos láminas a pantalla completa cuyo clip-path es un POLÍGONO con borde ondulado que se recalcula cada
// frame; cruzan de derecha a izquierda (ida = cubre, vuelta = descubre). En el punto medio llama a alCubrir()
// para cambiar el contenido por detrás (otra escena, otra imagen, otra bebida) y al terminar a alFin().
//
// Uso: cortinaLiquida(seccion, [laminaAtras, laminaFrente], { tinte: "#3a1f12", alCubrir: () => cambia(), alFin: () => {} });
// PARÁMETROS (objeto P):
//   amp      amplitud del borde ondulado (px). Original: max(30, ancho*0.035)
//   dur      duración de cada lámina (ms). Original 1300
//   retraso  desfase entre la lámina de atrás y la de delante (ms). Original 90
//   puntos   resolución vertical del borde (nº de segmentos). Original 20
// Reduced motion: no llames a cortinaLiquida; cambia el contenido directamente (el original oculta .cortina).
window.cortinaLiquida = (sec, laminas, { tinte = "transparent", alCubrir = () => {}, alFin = () => {} } = {}) => {
  const W = sec.clientWidth, H = sec.clientHeight;
  const P = { amp: Math.max(30, W * 0.035), dur: 1300, retraso: 90, puntos: 20 };
  laminas.forEach((c) => { c.style.setProperty("--tinte", tinte); c.style.visibility = "visible"; });
  const t0 = performance.now(); let cubierto = false;
  const suave = (t) => t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;      // easeInOutCubic
  const borde = (base, fase, lado) => {
    const pts = [];
    for (let k = 0; k <= P.puntos; k++) {
      const y = (k / P.puntos) * H;
      pts.push([base + Math.sin((y / H) * Math.PI * 2.2 + fase) * P.amp + Math.sin((y / H) * 7 + fase * 1.7) * P.amp * 0.25, y]);
    }
    return lado ? pts : pts.reverse();
  };
  function paso(ahora) {
    let todo = true;
    laminas.forEach((c, k) => {
      const t = Math.min(1, Math.max(0, (ahora - t0 - k * P.retraso) / P.dur));
      if (t < 1) todo = false;
      const ida = suave(Math.min(1, t / 0.55)), vuelta = suave(Math.max(0, (t - 0.45) / 0.55));
      const izq = W + 2 * P.amp - ida * (W + 4 * P.amp), der = W + 2 * P.amp - vuelta * (W + 4 * P.amp);
      const fase = ahora / 380 + k;                                  // el borde "respira" mientras cruza
      const pts = [...borde(izq, fase, true), ...borde(Math.max(der, izq), fase + 1, false)];
      c.style.clipPath = `polygon(${pts.map(([x, y]) => `${x.toFixed(1)}px ${y.toFixed(1)}px`).join(",")})`;
      c.style.backgroundPosition = `${50 + (1 - t) * 12}% ${50 + Math.sin(ahora / 500) * 3}%`;   // textura que se desliza
    });
    const tf = (ahora - t0 - P.retraso) / P.dur;
    if (!cubierto && tf >= 0.5) { cubierto = true; alCubrir(); }
    if (todo) { laminas.forEach((c) => { c.style.visibility = "hidden"; c.style.clipPath = ""; }); alFin(); return; }
    requestAnimationFrame(paso);   // ojo: en una web con GSAP, mejor gsap.ticker.add(paso) y quitarlo al acabar
  }
  requestAnimationFrame(paso);
};
