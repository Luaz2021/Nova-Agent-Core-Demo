// Cacao & Nieve · portada con ola, colección lateral, caja a medida, regalo que se abre, árbol y nieve.
(() => {
  "use strict";
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const quieto = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const euros = (n) => n.toLocaleString("es-ES", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " €";
  const limita = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
  const PESOS = Object.keys(window.PRECIOS);
  const recorte = (s) => ((window.CAPAS || {})[s.id] || [{ src: s.foto }])[0].src;
  function adornos(S) {
    const caja = $(".pie-adornos"), sitios = [[4, 12, -12], [93, 8, 14], [88, 70, -6]];
    S.slice(0, 3).forEach((s, k) => { const lista = window.CAPAS[s.id] || []; const c = lista[1] || lista[0]; if (!c) return;
      const im = document.createElement("img"); im.className = "pie-adorno"; im.src = c.src; im.alt = ""; im.loading = "lazy";
      const [x, y, r] = sitios[k]; Object.assign(im.style, { left: x + "%", top: y + "%", rotate: r + "deg", animationDelay: (-k * 2) + "s" }); caja.append(im); });
  }

  // ---------- bolsa y aviso ----------
  let enBolsa = 0, tAviso;
  const bolsa = $(".bolsa"), aviso = $(".aviso");
  function anade(texto) {
    enBolsa++;
    $(".bolsa-n").textContent = enBolsa;
    bolsa.classList.remove("salta"); void bolsa.offsetWidth; bolsa.classList.add("salta");
    aviso.textContent = "Añadido a la bolsa: " + texto;
    aviso.classList.add("ver");
    clearTimeout(tAviso); tAviso = setTimeout(() => aviso.classList.remove("ver"), 2600);
  }

  // ---------- menú móvil ----------
  const boton = $(".abrir-menu"), movil = $("#menu-movil");
  boton.addEventListener("click", () => {
    const abierto = boton.getAttribute("aria-expanded") === "true";
    boton.setAttribute("aria-expanded", String(!abierto));
    boton.textContent = abierto ? "Menú" : "Cerrar";
    movil.hidden = abierto;
  });
  $$("a", movil).forEach((a) => a.addEventListener("click", () => boton.click()));

  // ---------- desplazamiento suave (Lenis) ----------
  let lenis = null;
  function arrancaLenis() {
    if (quieto || !window.Lenis) return;
    lenis = new window.Lenis({ lerp: 0.08 });
    const bucle = (t) => { lenis.raf(t); requestAnimationFrame(bucle); };
    requestAnimationFrame(bucle);
  }
  document.addEventListener("click", (e) => {
    const a = e.target.closest('a[href^="#"]');
    if (!a || a.getAttribute("href").length < 2) return;
    const destino = $(a.getAttribute("href"));
    if (!destino) return;
    e.preventDefault();
    const cab = parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--cab")) || 64;
    if (lenis) lenis.scrollTo(destino, { offset: -cab, duration: 1.2 });
    else window.scrollTo({ top: destino.getBoundingClientRect().top + scrollY - cab, behavior: quieto ? "auto" : "smooth" });
  });

  // solo los sabores cuya foto existe
  const carga = (s) => new Promise((ok) => { const i = new Image(); i.onload = () => ok(s); i.onerror = () => ok(null); i.src = s.foto; });
  Promise.all(window.SABORES.map(carga)).then((lista) => {
    const S = lista.filter(Boolean);
    if (!S.length) return;
    window.montarPortada(S, { anade, euros, quieto }); coleccion(S); caja(S); regalo(S); tienda(S); arbol(S); adornos(S); $$(".nieve").forEach(nieve);
    arrancaLenis();
  });

  // ---------- 2 · COLECCIÓN ----------
  function coleccion(S) {
    const sec = $("#coleccion"), pista = $(".col-pista", sec);
    sec.style.setProperty("--n", S.length);
    S.forEach((s, k) => {
      const art = document.createElement("article");
      art.className = "panel";
      art.style.setProperty("--f", s.fondo); art.style.setProperty("--t", s.tinta);
      art.innerHTML = `<div class="panel-texto"><p class="panel-num">${String(k + 1).padStart(2, "0")} / ${String(S.length).padStart(2, "0")}</p>
        <div><h3>${s.nombre}<em>${s.sub}</em></h3></div><p class="panel-desc">${s.desc}</p>
        <div class="panel-pie"><p class="panel-precio">desde ${euros(window.PRECIOS["100 g"])}</p>
        <a class="btn btn-linea" href="#sabores" data-sabor="${s.id}">Elegir ${s.nombre}</a></div></div>
        <div class="panel-foto"><img src="${recorte(s)}" alt="" loading="lazy"></div><span class="panel-eco" aria-hidden="true">${s.nombre}</span>`;
      pista.append(art);
    });
    $$("[data-sabor]", pista).forEach((a) => a.addEventListener("click", () => setTimeout(() => window.irASabor(a.dataset.sabor), 500)));
    if (quieto) { sec.classList.add("libre"); return; }
    const ancho = matchMedia("(min-width: 821px)");
    const cab = $(".col-cab", sec), paneles = $$(".panel", pista);
    // el scroll marca a dónde ir; la pista llega con inercia (muelle suave), nunca pegada al scroll
    let actual = 0, meta = 0, vivo = false;
    const curva = (u) => 0.5 - 0.5 * Math.cos(Math.PI * u);           // ease-in-out senoidal
    function objetivo() {
      if (!ancho.matches) return;
      const r = sec.getBoundingClientRect(), recorrido = sec.offsetHeight - innerHeight;
      const p = limita(-r.top / Math.max(1, recorrido)), n = paneles.length;
      const f = Math.min(n - 1, p * n), k = Math.min(n - 1, Math.floor(f)), frac = f - k;   // el último se queda quieto un rato
      const e = k >= n - 1 ? 0 : curva(limita((frac - 0.15) / 0.7));    // quieto al principio y al final de cada tramo
      meta = k + e;
      if (!vivo) { vivo = true; requestAnimationFrame(paso); }
    }
    function paso() {
      actual += (meta - actual) * 0.075;
      if (Math.abs(meta - actual) < 0.0005) actual = meta;
      const n = paneles.length, w = paneles[0].offsetWidth, sobra = Math.max(0, pista.scrollWidth - innerWidth);
      const k = Math.floor(actual), e = actual - k, pos = (j) => Math.min(j * w, sobra);
      const x = pos(k) + (pos(Math.min(n - 1, k + 1)) - pos(k)) * e;
      pista.style.transform = `translate3d(${(-x).toFixed(1)}px,0,0)`;
      // el titular se desvanece durante el cambio y vuelve en cada panel quieto, con el color de ese panel
      const viaje = Math.min(1, Math.sin(e * Math.PI) * 2.2);
      cab.style.opacity = (1 - viaje).toFixed(3);
      cab.style.transform = `translateY(${(-viaje * 12).toFixed(1)}px)`;
      cab.style.color = paneles[Math.min(n - 1, Math.round(actual))].style.getPropertyValue("--t");
      paneles.forEach((pn, j) => {
        const d = Math.min(1, Math.abs(j - actual));                // 0 = el que está quieto
        pn.style.setProperty("--d", d.toFixed(3));
        pn.classList.toggle("activo", d < 0.5);
      });
      if (actual !== meta) requestAnimationFrame(paso); else vivo = false;
    }
    addEventListener("scroll", objetivo, { passive: true }); addEventListener("resize", objetivo); objetivo();
  }

  // ---------- 3 · ARMA TU CAJA ----------
  function caja(S) {
    const sec = $("#caja"), fichas = $(".fichas", sec), huecos = $$(".hueco", sec), btn = $(".anadir-caja", sec);
    const dentro = [null, null, null, null];
    S.forEach((s) => {
      const b = document.createElement("button");
      b.type = "button"; b.className = "ficha";
      b.innerHTML = `<span class="ficha-img" style="--f:${s.fondo} url('${s.foto}')"></span>${s.nombre}`;
      $(".ficha-img", b).style.background = `url('${recorte(s)}') center / contain no-repeat`;
      b.addEventListener("click", () => { const k = dentro.indexOf(null); if (k >= 0) { dentro[k] = s; pinta(); } });
      fichas.append(b);
    });
    huecos.forEach((h, k) => h.addEventListener("click", () => { if (dentro[k]) { dentro[k] = null; pinta(); } }));
    function pinta() {
      huecos.forEach((h, k) => {
        const s = dentro[k];
        h.classList.toggle("lleno", !!s);
        h.style.setProperty("--f", s ? `${s.fondo} url('${s.foto}')` : "");
        h.style.background = s ? `url('${recorte(s)}') center / contain no-repeat, radial-gradient(circle, ${s.fondo}, #3d0715)` : "";
        h.style.setProperty("--t", s ? s.tinta : "");
        h.innerHTML = s ? `<span>${s.nombre}</span>` : "";
        h.setAttribute("aria-label", s ? `Quitar ${s.nombre}` : "Hueco libre");
      });
      const n = dentro.filter(Boolean).length;
      $(".caja-cuenta span", sec).textContent = n;
      btn.disabled = n < 4;
    }
    $(".vaciar", sec).addEventListener("click", () => { dentro.fill(null); pinta(); });
    btn.addEventListener("click", () => { anade("Caja de cuatro · " + dentro.map((s) => s.nombre).join(", ")); dentro.fill(null); pinta(); });
    pinta();
  }

  // ---------- 4 · CAJA REGALO (se abre al bajar) ----------
  function regalo(S) {
    const sec = $("#regalo"), esc = $(".escena", sec), vuelan = $(".vuelan", sec), pie = $(".regalo-pie", sec);
    // racimo que sale de la abertura: [x, y, giro, escala]
    const sitio = [[-330, -10, -26, 0.8], [-235, -125, -12, 0.92], [-95, -150, 6, 0.9], [100, -150, -8, 0.92], [240, -120, 14, 0.95], [335, -5, 24, 0.82]];
    S.slice(0, 6).forEach((s, k) => {
      const m = document.createElement("span");
      m.className = "medalla";
      m.innerHTML = `<img src="${recorte(s)}" alt="">`;
      const [x, y, r, e] = sitio[k];
      m.style.setProperty("--x", x + "px"); m.style.setProperty("--y", y + "px"); m.style.setProperty("--r", r + "deg");
      m.style.setProperty("--e", e); m.style.setProperty("--t", (k * 0.06).toFixed(2));
      vuelan.append(m);
    });
    // destellos dorados que estallan desde la abertura
    const chispas = $(".chispas", sec), colores = ["#ffe6a8", "#f1c36a", "#fff7e6", "#e9a94a", "#ffd27a", "#f4b6c0"];
    for (let k = 0; k < 34; k++) {
      const c = document.createElement("span"), ang = (-160 + Math.random() * 140) * Math.PI / 180, dist = 140 + Math.random() * 260;
      c.className = "chispa" + (k % 3 === 0 ? " estrella" : "");
      const tam = k % 3 === 0 ? 10 + Math.random() * 10 : 3 + Math.random() * 5;
      Object.assign(c.style, { width: tam + "px", height: tam + "px", background: colores[k % colores.length] });
      c.style.setProperty("--x", (Math.cos(ang) * dist).toFixed(0) + "px"); c.style.setProperty("--y", (Math.sin(ang) * dist * 0.9 - 40).toFixed(0) + "px");
      c.style.setProperty("--tw", (1.2 + Math.random() * 1.8).toFixed(2) + "s"); c.style.setProperty("--dl", (-Math.random() * 2).toFixed(2) + "s");
      chispas.append(c);
    }
    // que titular, caja, texto y botón quepan siempre en la pantalla (pantallas bajas o con zoom del navegador)
    const fijo = $(".regalo-fijo", sec);
    function cabe() {
      esc.style.zoom = 1;
      const lado = innerWidth > 900;
      const resto = lado ? 0 : [...fijo.children].filter((el) => el !== esc).reduce((s, el) => s + el.offsetHeight, 0);
      const libre = fijo.clientHeight - resto - 14 * 4 - 40;
      esc.style.zoom = Math.max(0.45, Math.min(1, libre / (esc.offsetHeight + parseFloat(getComputedStyle(esc).marginTop)))).toFixed(3);
    }
    cabe(); addEventListener("resize", cabe); document.fonts && document.fonts.ready.then(cabe);
    if (quieto) return;
    function abre() {
      const r = sec.getBoundingClientRect(), p = limita(-r.top / Math.max(1, sec.offsetHeight - innerHeight));
      esc.style.setProperty("--k", (innerWidth > 900 ? Math.min(1, innerWidth * 0.5 / 760) : Math.min(1, innerWidth / 820)).toFixed(3));
      esc.style.setProperty("--a", limita((p - 0.1) / 0.3).toFixed(3));
      esc.style.setProperty("--b", limita((p - 0.34) / 0.22).toFixed(3));
      esc.style.setProperty("--c", limita((p - 0.42) / 0.3).toFixed(3));
      pie.style.setProperty("--c-pie", limita((p - 0.68) / 0.15).toFixed(3));
    }
    addEventListener("scroll", abre, { passive: true }); addEventListener("resize", abre); abre();
  }

  // ---------- 5 · TIENDA ----------
  function tienda(S) {
    const rej = $(".rejilla");
    S.forEach((s) => {
      let peso = "100 g";
      const t = document.createElement("article");
      t.className = "tarjeta";
      t.innerHTML = `<div class="t-foto" style="--f:${s.fondo}" data-nombre="${s.nombre}"><img src="${recorte(s)}" alt="Tableta ${s.nombre}: ${s.sub}" loading="lazy"></div>
        <div class="t-cab"><h3>${s.nombre}</h3><p class="t-precio"></p></div><p class="t-sub">${s.sub}</p>
        <div class="t-fila"><div class="pesos" role="radiogroup" aria-label="Formato de ${s.nombre}"></div>
        <button class="btn btn-oscuro" type="button">Añadir</button></div>`;
      const caja = $(".pesos", t);
      const pinta = () => { $(".t-precio", t).textContent = euros(window.PRECIOS[peso]);
        $$(".peso", caja).forEach((b) => b.setAttribute("aria-checked", String(b.textContent === peso))); };
      PESOS.forEach((p) => { const b = document.createElement("button"); b.type = "button"; b.className = "peso"; b.setAttribute("role", "radio");
        b.textContent = p; b.addEventListener("click", () => { peso = p; pinta(); }); caja.append(b); });
      $(".btn", t).addEventListener("click", () => anade(`${s.nombre} · ${peso}`));
      pinta(); rej.append(t);
    });
  }

  // ---------- 6 · ÁRBOL ----------
  function arbol(S) {
    const sec = $(".cierre"), g = $(".luces", sec), ns = "http://www.w3.org/2000/svg";
    const sitios = [[8, 14, -8], [16, 52, 6], [6, 78, -4], [80, 12, 8], [88, 46, -6], [78, 76, 5]];
    S.slice(0, 6).forEach((s, k) => { const im = document.createElement("img"); im.src = recorte(s); im.alt = ""; im.loading = "lazy";
      const [x, y, r] = sitios[k]; Object.assign(im.style, { left: x + "%", top: y + "%", rotate: r + "deg", animationDelay: (-k * 1.3) + "s" });
      $(".flotan", sec).append(im); });
    const puntos = [[150, 120], [175, 130], [200, 134], [225, 130], [250, 118], [115, 225], [145, 240], [175, 249], [205, 251], [235, 247],
      [262, 237], [285, 222], [85, 335], [120, 352], [160, 362], [200, 365], [240, 361], [280, 350], [315, 332]];
    puntos.forEach(([x, y], k) => { const c = document.createElementNS(ns, "circle"); c.setAttribute("cx", x); c.setAttribute("cy", y);
      c.setAttribute("r", 4.5); c.setAttribute("class", "luz"); c.style.setProperty("--d", (k * 0.07).toFixed(2) + "s"); g.append(c); });
    if (quieto) { sec.classList.add("encendido"); return; }
    new IntersectionObserver((e, o) => { if (e[0].isIntersecting) { sec.classList.add("encendido"); o.disconnect(); } }, { threshold: 0.35 }).observe(sec);
  }

  // ---------- nieve (solo mientras se ve) ----------
  function nieve(cv) {
    if (quieto) return;
    const ctx = cv.getContext("2d"); let copos = [], vivo = false, w = 0, h = 0;
    function mide() { const r = cv.getBoundingClientRect(), d = Math.min(devicePixelRatio, 2); w = r.width; h = r.height;
      cv.width = w * d; cv.height = h * d; ctx.setTransform(d, 0, 0, d, 0, 0);
      copos = Array.from({ length: Math.round(w / 22) }, () => ({ x: Math.random() * w, y: Math.random() * h, r: Math.random() * 1.8 + 0.5,
        v: Math.random() * 0.35 + 0.15, o: Math.random() * 0.5 + 0.2, f: Math.random() * 6 })); }
    function cuadro(t) {
      if (!vivo) return;
      ctx.clearRect(0, 0, w, h);
      for (const c of copos) { c.y += c.v; c.x += Math.sin(t / 1800 + c.f) * 0.25; if (c.y > h + 4) { c.y = -4; c.x = Math.random() * w; }
        ctx.globalAlpha = c.o; ctx.fillStyle = "#fff6e6"; ctx.beginPath(); ctx.arc(c.x, c.y, c.r, 0, 6.283); ctx.fill(); }
      requestAnimationFrame(cuadro);
    }
    mide(); addEventListener("resize", mide);
    new IntersectionObserver((e) => { const v = e[0].isIntersecting; if (v && !vivo) { vivo = true; requestAnimationFrame(cuadro); } vivo = v; }).observe(cv);
  }
})();
