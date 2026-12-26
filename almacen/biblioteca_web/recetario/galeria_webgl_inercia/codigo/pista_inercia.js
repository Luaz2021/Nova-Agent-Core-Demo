// Sacado de una web de prueba propia.
// TÉCNICA: una pista horizontal de paneles dentro de una sección alta con position:sticky. El SCROLL solo marca
// el destino (`meta`, en unidades de panel); la pista llega con un muelle suave (`actual += (meta-actual)*VUELO`),
// así nunca va pegada al scroll. Cada panel recibe --d (0 = quieto en pantalla, 1 = lejos) y la clase "activo".
// Esto NO es WebGL ni arrastre: es la parte de inercia que se reutiliza en demo.html (allí con muelle y arrastre por puntero).
//
// HTML esperado: <section class="coleccion" style="height:400vh"><div class="fijo" style="position:sticky;top:0;overflow:hidden">
//                   <div class="pista" style="display:flex;will-change:transform"> <article class="panel">...</article> x N </div></div></section>
// PARÁMETROS (objeto I): VUELO (0.075 = inercia; menor = más pesado), REPOSO (0.15 = fracción del tramo en que el panel se queda quieto
//                        al principio y al final), UMBRAL (0.0005, cuándo se da por llegado).
// Reduced motion: no llamar; dejar la pista con overflow-x:auto y scroll-snap (el original añade la clase "libre").
function pistaInercia(seccion, pista) {
  const I = { VUELO: 0.075, REPOSO: 0.15, UMBRAL: 0.0005 };
  const paneles = [...pista.children];
  const limita = (v) => Math.min(1, Math.max(0, v));
  const curva = (u) => 0.5 - 0.5 * Math.cos(Math.PI * u);              // ease-in-out senoidal
  let actual = 0, meta = 0, vivo = false;

  function objetivo() {                                                 // el scroll marca a dónde ir
    const r = seccion.getBoundingClientRect(), recorrido = seccion.offsetHeight - innerHeight;
    const p = limita(-r.top / Math.max(1, recorrido)), n = paneles.length;
    const f = Math.min(n - 1, p * n), k = Math.min(n - 1, Math.floor(f)), frac = f - k;
    const e = k >= n - 1 ? 0 : curva(limita((frac - I.REPOSO) / (1 - 2 * I.REPOSO)));   // quieto al principio y al final de cada tramo
    meta = k + e;
    if (!vivo) { vivo = true; requestAnimationFrame(paso); }            // en una web con GSAP: gsap.ticker.add(paso)
  }
  function paso() {
    actual += (meta - actual) * I.VUELO;                                // el muelle suave
    if (Math.abs(meta - actual) < I.UMBRAL) actual = meta;
    const n = paneles.length, w = paneles[0].offsetWidth, sobra = Math.max(0, pista.scrollWidth - innerWidth);
    const k = Math.floor(actual), e = actual - k, pos = (j) => Math.min(j * w, sobra);
    const x = pos(k) + (pos(Math.min(n - 1, k + 1)) - pos(k)) * e;
    pista.style.transform = `translate3d(${(-x).toFixed(1)}px,0,0)`;
    paneles.forEach((pn, j) => {
      const d = Math.min(1, Math.abs(j - actual));                      // 0 = el que está quieto
      pn.style.setProperty("--d", d.toFixed(3));
      pn.classList.toggle("activo", d < 0.5);
    });
    if (actual !== meta) requestAnimationFrame(paso); else vivo = false;
  }
  addEventListener("scroll", objetivo, { passive: true }); addEventListener("resize", objetivo); objetivo();
}
