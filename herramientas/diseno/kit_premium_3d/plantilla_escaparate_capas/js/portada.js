// Portada v2: carrusel de sabores con el producto en capas flotantes y una cortina de chocolate líquido que cruza de derecha a izquierda.
window.montarPortada = (S, { anade, euros, quieto }) => {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const sec = $("#sabores"), marco = $(".marco", sec), hueco = $(".p-hueco", sec), bokeh = $(".bokeh", sec);
  const pesosBox = $(".pesos", sec), puntos = $(".puntos", sec), cortinas = $$(".cortina", sec);
  const PESOS = Object.keys(window.PRECIOS);
  let i = 0, peso = "250 g", ocupado = false, capas = [], raton = { x: 0, y: 0 }, rx = 0, ry = 0;

  // precarga de todas las capas (el cambio de sabor no espera a la red)
  S.forEach((s) => (window.CAPAS[s.id] || []).forEach((c) => { const im = new Image(); im.src = c.src; }));

  // ---- orbes ----
  const orbes = Array.from({ length: 7 }, (_, k) => {
    const o = document.createElement("span");
    o.className = "orbe";
    const t = [140, 60, 90, 36, 120, 54, 28, 74, 46][k];
    Object.assign(o.style, { width: t + "px", height: t + "px", left: [8, 22, 70, 83, 90, 40, 62, 15, 50][k] + "%", top: [18, 72, 12, 64, 30, 85, 78, 42, 8][k] + "%" });
    o.style.setProperty("--b", (t > 80 ? 22 : t > 45 ? 9 : 3) + "px"); o.style.setProperty("--o", t > 80 ? 0.18 : t > 45 ? 0.32 : 0.5);
    bokeh.append(o);
    return { el: o, z: t / 60, f: Math.random() * 6 };
  });

  // ---- encaje del marco 16:9 en el hueco central ----
  function encaja() {
    const rs = sec.getBoundingClientRect(), rh = hueco.getBoundingClientRect();
    const cx = rh.left - rs.left + rh.width / 2, cy = rh.top - rs.top + rh.height / 2;
    const movil = innerWidth <= 820;
    let alto = movil ? rh.height * 1.5 : Math.min(rs.height * 1.45, rh.width * 1.1);
    alto = Math.min(alto, (rs.width * (movil ? 2.3 : 1.7)) * 768 / 1376);
    Object.assign(marco.style, { left: cx + "px", top: cy + "px", height: alto + "px", width: alto * 1376 / 768 + "px" });
  }

  // ---- capas del sabor ----
  function ponCapas(s, entrada) {
    marco.innerHTML = "";
    const lista = window.CAPAS[s.id] || [];
    capas = lista.map((c, k) => {
      const d = document.createElement("div");
      const principal = k === 0;
      d.className = "capa" + (principal ? "" : " pieza") + (!principal && k % 4 === 3 ? " lejos" : "");
      Object.assign(d.style, { left: c.x + "%", top: c.y + "%", width: c.w + "%", height: c.h + "%" });
      d.innerHTML = `<img src="${c.src}" alt="" decoding="async">`;
      marco.append(d);
      // las piezas se alejan del centro al entrar y al salir
      const ux = c.x + c.w / 2 - 50, uy = c.y + c.h / 2 - 50, n = Math.hypot(ux, uy) || 1;
      return { el: d, z: principal ? 1 : 1.4 + (k % 4) * 0.35, f: k * 1.7, dx: ux / n, dy: uy / n, principal, t0: performance.now() + (principal ? 0 : 60 * k), entra: entrada };
    });
    $(".p-hueco", sec).setAttribute("aria-label", `Tableta ${s.nombre}: ${s.sub}`);
  }

  // ---- bucle de flotación (todo con transform) ----
  function bucle(t) {
    rx += (raton.x - rx) * 0.06; ry += (raton.y - ry) * 0.06;
    for (const c of capas) {
      let p = 1;
      if (c.entra) p = Math.min(1, Math.max(0, (t - c.t0) / 1100));
      const e = 1 - Math.pow(1 - p, 3), q = c.salida ? Math.min(1, (t - c.salida) / 650) : 0;
      const lejos = (1 - e) * (c.principal ? 0 : 260) + q * (c.principal ? 60 : 320);
      const flota = Math.sin(t / (1400 + c.z * 300) + c.f) * 7 * c.z, gira = Math.sin(t / 2600 + c.f) * (c.principal ? 1.2 : 6);
      const x = rx * 16 * c.z + c.dx * lejos - q * 180 * c.z, y = flota + ry * 12 * c.z + c.dy * lejos;
      const esc = c.principal ? 0.9 + 0.1 * e : 1;
      c.el.style.transform = `translate3d(${x.toFixed(1)}px,${y.toFixed(1)}px,0) rotate(${(gira + (1 - e) * (c.principal ? -6 : 30)).toFixed(2)}deg) scale(${esc.toFixed(3)})`;
      c.el.style.opacity = ((c.entra ? e : 1) * (1 - q)).toFixed(3);
    }
    for (const o of orbes) {
      o.el.style.setProperty("--tx", (rx * 30 * o.z + Math.sin(t / 3000 + o.f) * 14).toFixed(1) + "px");
      o.el.style.setProperty("--ty", (ry * 22 * o.z + Math.cos(t / 3400 + o.f) * 12).toFixed(1) + "px");
    }
    if (!quieto) requestAnimationFrame(bucle);
  }
  sec.addEventListener("pointermove", (e) => {
    if (e.pointerType !== "mouse") return;
    const r = sec.getBoundingClientRect();
    raton = { x: (e.clientX - r.left) / r.width - 0.5, y: (e.clientY - r.top) / r.height - 0.5 };
  });

  // ---- texto con letras que suben ----
  function letras(el, texto) {
    el.innerHTML = ""; let k = 0;
    texto.split(" ").forEach((pal, j) => {
      const w = document.createElement("span"); w.className = "palabra";
      [...pal].forEach((ch) => { const s = document.createElement("span"); s.className = "letra"; s.style.setProperty("--i", k++); s.textContent = ch; w.append(s); });
      if (j) el.append(" "); el.append(w);
    });
    el.setAttribute("aria-label", texto);
  }

  function pinta(entrada) {
    const s = S[i];
    sec.style.setProperty("--fondo", s.fondo); sec.style.setProperty("--tinta", s.tinta); sec.style.setProperty("--acento", s.acento);
    document.querySelector('meta[name="theme-color"]').content = s.fondo;
    if (quieto) $(".nombre", sec).textContent = s.nombre; else letras($(".nombre", sec), s.nombre);
    $(".sub", sec).textContent = s.sub; $(".p-desc", sec).textContent = s.desc;
    $(".fantasma", sec).textContent = s.nombre;
    $(".precio", sec).textContent = euros(window.PRECIOS[peso]);
    $$(".peso", pesosBox).forEach((b) => b.setAttribute("aria-checked", String(b.textContent === peso)));
    $$(".punto", puntos).forEach((b, k) => b.setAttribute("aria-selected", String(k === i)));
    $(".c-act", sec).textContent = String(i + 1).padStart(2, "0");
    ponCapas(s, entrada && !quieto);
  }

  // ---- la cortina: dos láminas con borde ondulado que cruzan de derecha a izquierda ----
  function cortina(sig, alCubrir, alFin) {
    const W = sec.clientWidth, H = sec.clientHeight, A = Math.max(30, W * 0.035), D = 1300, RET = 90;
    cortinas.forEach((c) => { c.style.setProperty("--tinte", `color-mix(in srgb, ${sig.fondo} 55%, ${sig.acento})`); c.style.visibility = "visible"; });
    const t0 = performance.now(); let cubierto = false;
    const suave = (t) => t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
    const borde = (base, fase, lado) => {
      const pts = [];
      for (let k = 0; k <= 20; k++) { const y = (k / 20) * H; pts.push([base + Math.sin((y / H) * Math.PI * 2.2 + fase) * A + Math.sin((y / H) * 7 + fase * 1.7) * A * 0.25, y]); }
      return lado ? pts : pts.reverse();
    };
    function paso(ahora) {
      let todo = true;
      cortinas.forEach((c, k) => {
        const t = Math.min(1, Math.max(0, (ahora - t0 - k * RET) / D));
        if (t < 1) todo = false;
        const ida = suave(Math.min(1, t / 0.55)), vuelta = suave(Math.max(0, (t - 0.45) / 0.55));
        const izq = W + 2 * A - ida * (W + 4 * A), der = W + 2 * A - vuelta * (W + 4 * A);
        const fase = ahora / 380 + k;
        const pts = [...borde(izq, fase, true), ...borde(Math.max(der, izq), fase + 1, false)];
        c.style.clipPath = `polygon(${pts.map(([x, y]) => `${x.toFixed(1)}px ${y.toFixed(1)}px`).join(",")})`;
        c.style.backgroundPosition = `${50 + (1 - t) * 12}% ${50 + Math.sin(ahora / 500) * 3}%`;
      });
      const tf = (ahora - t0 - RET) / D;
      if (!cubierto && tf >= 0.5) { cubierto = true; alCubrir(); }
      if (todo) { cortinas.forEach((c) => { c.style.visibility = "hidden"; c.style.clipPath = ""; }); alFin(); return; }
      requestAnimationFrame(paso);
    }
    requestAnimationFrame(paso);
  }

  function ve(n) {
    n = (n + S.length) % S.length;
    if (n === i || ocupado) return;
    if (quieto) { i = n; pinta(false); return; }
    ocupado = true;
    sec.classList.add("saliendo");
    // las piezas salen despedidas hacia fuera mientras entra la cortina
    const ahora = performance.now();
    capas.forEach((c) => { c.salida = ahora; });
    cortina(S[n], () => { i = n; sec.classList.remove("saliendo"); pinta(true); }, () => { ocupado = false; });
  }

  // ---- controles ----
  $(".c-tot", sec).textContent = String(S.length).padStart(2, "0");
  S.forEach((s, k) => { const b = document.createElement("button"); b.className = "punto"; b.type = "button"; b.setAttribute("role", "tab");
    b.setAttribute("aria-label", s.nombre); b.addEventListener("click", () => ve(k)); puntos.append(b); });
  PESOS.forEach((p) => { const b = document.createElement("button"); b.className = "peso"; b.type = "button"; b.setAttribute("role", "radio");
    b.textContent = p; b.addEventListener("click", () => { peso = p; $(".precio", sec).textContent = euros(window.PRECIOS[peso]);
      $$(".peso", pesosBox).forEach((x) => x.setAttribute("aria-checked", String(x.textContent === peso))); }); pesosBox.append(b); });
  $(".anadir", sec).addEventListener("click", () => anade(`${S[i].nombre} · ${peso}`));
  $(".ant", sec).addEventListener("click", () => ve(i - 1));
  $(".sig", sec).addEventListener("click", () => ve(i + 1));
  sec.addEventListener("keydown", (e) => { if (e.key === "ArrowRight") ve(i + 1); if (e.key === "ArrowLeft") ve(i - 1); });
  // deslizar: a la izquierda = siguiente (también con ratón arrastrando)
  let x0 = null, y0 = null;
  sec.addEventListener("pointerdown", (e) => { if (e.target.closest("button, a")) return; x0 = e.clientX; y0 = e.clientY; });
  addEventListener("pointerup", (e) => { if (x0 === null) return; const dx = e.clientX - x0, dy = e.clientY - y0;
    if (Math.abs(dx) > 60 && Math.abs(dx) > Math.abs(dy)) ve(i + (dx < 0 ? 1 : -1)); x0 = null; });
  window.irASabor = (id) => { const k = S.findIndex((s) => s.id === id); if (k >= 0) ve(k); };

  pinta(true);
  encaja(); addEventListener("resize", encaja);
  document.fonts && document.fonts.ready.then(encaja);
  new ResizeObserver(encaja).observe(hueco);
  requestAnimationFrame(bucle);
};
