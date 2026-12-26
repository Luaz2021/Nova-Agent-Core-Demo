// Belle Saison · lo que la hace CHILL: la luz del dia cambia al bajar, un dia en horizontal, lluvia suave opcional,
// cursor suave y una nota escrita a mano. (29/11, el usuario: "demasiado simple, no va de acuerdo a chill")
(() => {
  const { gsap, ScrollTrigger } = window; // se cargan antes por CDN
  const quieto = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const raiz = document.documentElement;

  // ---- sonido de ambiente: lluvia suave en la ventana (WebAudio, sin archivos; nunca suena solo)
  const boton = document.querySelector(".ambiente");
  let ctx = null, salida = null;
  const arrancar = () => {
    ctx = new (window.AudioContext || window.webkitAudioContext)();
    const n = ctx.sampleRate * 4, buf = ctx.createBuffer(2, n, ctx.sampleRate);
    for (let c = 0; c < 2; c++) {  // ruido marron: grave y suave, como lluvia detras del cristal
      const d = buf.getChannelData(c); let ult = 0;
      for (let i = 0; i < n; i++) { const b = Math.random() * 2 - 1; ult = (ult + 0.02 * b) / 1.02; d[i] = ult * 3.2; }
    }
    const lluvia = ctx.createBufferSource(); lluvia.buffer = buf; lluvia.loop = true;
    const filtro = ctx.createBiquadFilter(); filtro.type = "lowpass"; filtro.frequency.value = 1100;
    const vaiven = ctx.createOscillator(), prof = ctx.createGain(); vaiven.frequency.value = 0.07; prof.gain.value = 250;
    vaiven.connect(prof).connect(filtro.frequency);
    salida = ctx.createGain(); salida.gain.value = 0;
    lluvia.connect(filtro).connect(salida).connect(ctx.destination);
    lluvia.start(); vaiven.start();
    // gotas sueltas en el cristal, de vez en cuando
    const gota = () => {
      if (!ctx) return;
      const o = ctx.createOscillator(), g = ctx.createGain(), t = ctx.currentTime;
      o.type = "sine"; o.frequency.setValueAtTime(1800 + Math.random() * 1600, t); o.frequency.exponentialRampToValueAtTime(600, t + 0.08);
      g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.025, t + 0.005); g.gain.exponentialRampToValueAtTime(0.0001, t + 0.12);
      o.connect(g).connect(salida); o.start(t); o.stop(t + 0.15);
      setTimeout(gota, 180 + Math.random() * 900);
    };
    gota();
  };
  boton?.addEventListener("click", () => {
    const on = boton.getAttribute("aria-pressed") !== "true";
    boton.setAttribute("aria-pressed", String(on));
    const A = (window.WEB && window.WEB.ambiente) || {}; boton.querySelector(".ambiente__txt").textContent = on ? (A.encendido || "Lluvia en la ventana") : (A.apagado || "Escuchar el salón");
    if (on && !ctx) arrancar();
    if (ctx) { ctx.resume(); salida.gain.cancelScheduledValues(ctx.currentTime); salida.gain.linearRampToValueAtTime(on ? 0.55 : 0, ctx.currentTime + 2); }
  });

  if (quieto || !window.gsap) return;
  gsap.registerPlugin(ScrollTrigger);

  // ---- la luz del dia: cada seccion es una hora; los colores de la pagina se templan despacio
  const luz = {
    manana: ["#E8E2D6", "#F2EDE3", "#3A2A1F", "#6E5D50"],
    mediodia: ["#EFE7D7", "#F7F1E6", "#3A2A1F", "#6E5D50"],
    tarde: ["#F1DCC7", "#F6E7D8", "#3E2A1E", "#76604F"],
    atardecer: ["#E7CFC0", "#EED9CC", "#3E2A22", "#7A6255"],
  };
  const poner = (k) => gsap.to(raiz, { "--papel": luz[k][0], "--papel2": luz[k][1], "--tinta": luz[k][2], "--suave": luz[k][3], duration: 1.6, ease: "power1.inOut", overwrite: true });
  [[".hoja--portada", "manana"], [".hoja--manifiesto", "manana"], [".hoja--dulce", "mediodia"], [".hoja--carta", "mediodia"],
   [".dia", "tarde"], [".nota-sec", "tarde"], [".hoja--salon", "atardecer"]].forEach(([s, k]) => {
    const el = document.querySelector(s); if (!el) return;
    ScrollTrigger.create({ trigger: el, start: "top 55%", end: "bottom 45%", onEnter: () => poner(k), onEnterBack: () => poner(k) });
  });
  ScrollTrigger.create({ trigger: ".hoja--venir", start: "top 60%", onEnter: () => document.body.classList.add("noche"), onLeaveBack: () => document.body.classList.remove("noche") });

  // ---- un dia en Belle Saison: la pista avanza en horizontal, cada foto respira un poco
  const pista = document.querySelector(".dia__pista");
  if (pista && innerWidth > 760) {
    gsap.to(pista, { x: () => -(pista.scrollWidth - innerWidth), ease: "none",
      scrollTrigger: { trigger: ".dia", start: "top top", end: "bottom bottom", scrub: 1.2, invalidateOnRefresh: true } });
    gsap.utils.toArray(".hora").forEach((h, i) => gsap.from(h, { opacity: 0, y: 40, duration: 1.2, ease: "power2.out", delay: i * 0.08,
      scrollTrigger: { trigger: ".dia", start: "top 60%" } }));
  }

  // ---- la nota se posa sobre la mesa
  gsap.from(".nota", { y: 80, rotate: 6, opacity: 0, duration: 1.8, ease: "power3.out", scrollTrigger: { trigger: ".nota-sec", start: "top 70%" } });

  // ---- cursor suave
  const cur = document.querySelector(".cursor");
  if (cur && matchMedia("(hover: hover)").matches) {
    let x = innerWidth / 2, y = innerHeight / 2, cx = x, cy = y;
    addEventListener("pointermove", (e) => { x = e.clientX; y = e.clientY; });
    gsap.ticker.add(() => { cx += (x - cx) * 0.14; cy += (y - cy) * 0.14; cur.style.transform = `translate(${cx}px, ${cy}px)`; });
    document.querySelectorAll("a, button, .plato, .hora").forEach((el) => {
      el.addEventListener("pointerenter", () => cur.classList.add("grande"));
      el.addEventListener("pointerleave", () => cur.classList.remove("grande"));
    });
  }
})();
