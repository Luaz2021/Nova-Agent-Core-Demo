// ASCUA · precarga, brasas flotando, barra de progreso, ingredientes que se posan, explosion, capitulos con palabra que se
// revela y video que arranca al entrar, glitch en la bebida de autor.
(() => {
  const { gsap, ScrollTrigger, Lenis } = window; // se cargan antes por CDN
  const quieto = matchMedia("(prefers-reduced-motion: reduce)").matches;

  // videos: si el clip de Veo aun no existe, se queda el poster (foto)
  document.querySelectorAll("video").forEach((v) => v.addEventListener("error", () => v.removeAttribute("src"), true));

  // precarga: el grano late, la barra se llena y la pagina se abre
  const fin = () => { document.body.classList.remove("cargando"); const pc = document.querySelector(".precarga"); if (pc) pc.remove(); };
  if (quieto || !window.gsap) { fin(); return; }
  gsap.registerPlugin(ScrollTrigger);
  gsap.to(".precarga__barra i", { width: "100%", duration: 1.6, ease: "power2.inOut" });
  gsap.to(".precarga", { clipPath: "inset(0 0 100% 0)", duration: 0.9, ease: "power4.inOut", delay: 1.7, onComplete: fin });
  gsap.from(".portada__sub", { opacity: 0, y: 20, duration: 1, delay: 2.2 });

  const lenis = new Lenis({ lerp: 0.09 });
  lenis.on("scroll", ScrollTrigger.update);
  gsap.ticker.add((t) => lenis.raf(t * 1000));
  gsap.ticker.lagSmoothing(0);

  // barra de progreso
  gsap.to(".progreso i", { scaleX: 1, ease: "none", scrollTrigger: { start: 0, end: "max", scrub: true } });

  // brasas: chispas que suben por toda la pagina (canvas 2D, ligero)
  const c = document.getElementById("brasas"), g = c.getContext("2d");
  const N = innerWidth < 760 ? 40 : 90, chispas = [];
  const medida = () => { c.width = innerWidth * devicePixelRatio; c.height = innerHeight * devicePixelRatio; };
  addEventListener("resize", medida); medida();
  const nueva = (y) => ({ x: Math.random() * c.width, y: y ?? c.height + Math.random() * c.height * 0.3, v: 0.4 + Math.random() * 1.4, r: 0.6 + Math.random() * 2.2, o: Math.random() * Math.PI * 2, a: 0.3 + Math.random() * 0.7 });
  for (let i = 0; i < N; i++) chispas.push(nueva(Math.random() * c.height));
  let vel = 0;
  lenis.on("scroll", (e) => { vel = Math.min(Math.abs(e.velocity) * 0.15, 6); });
  gsap.ticker.add(() => {
    g.clearRect(0, 0, c.width, c.height);
    chispas.forEach((s, i) => {
      s.y -= (s.v + vel) * devicePixelRatio; s.o += 0.03; s.x += Math.sin(s.o) * 0.6;
      if (s.y < -10) chispas[i] = nueva();
      const r = s.r * devicePixelRatio, gr = g.createRadialGradient(s.x, s.y, 0, s.x, s.y, r * 4);
      gr.addColorStop(0, `rgba(255,170,80,${s.a})`); gr.addColorStop(0.4, `rgba(255,106,26,${s.a * 0.5})`); gr.addColorStop(1, "rgba(255,80,0,0)");
      g.fillStyle = gr; g.beginPath(); g.arc(s.x, s.y, r * 4, 0, Math.PI * 2); g.fill();
    });
    vel *= 0.92;
  });

  // la mezcla: los ingredientes llegan flotando desde fuera y se posan en su tarjeta
  gsap.from(".mezcla__t", { yPercent: 40, opacity: 0, duration: 1.2, ease: "power4.out", scrollTrigger: { trigger: ".mezcla", start: "top 70%" } });
  gsap.utils.toArray(".ingredientes li").forEach((li, i) => {
    const img = li.querySelector("img");
    gsap.from(li, { opacity: 0, y: 60, duration: 0.9, ease: "power3.out", delay: i * 0.08, scrollTrigger: { trigger: ".ingredientes", start: "top 80%" } });
    // 29/11 el usuario: "sube mucho hasta arriba" -> vuelo corto (antes -260/-420 px, tapaba el titulo) y se posan antes
    gsap.from(img, { y: -70 - i * 12, x: (i - 2) * 40, rotate: (i - 2) * 12, scale: 1.12, ease: "none", scrollTrigger: { trigger: ".ingredientes", start: "top bottom", end: "top 45%", scrub: true } });
    gsap.to(img, { y: -8, rotate: i % 2 ? 3 : -3, duration: 2.4 + i * 0.3, ease: "sine.inOut", yoyo: true, repeat: -1 });
  });

  // estalla: la foto crece y tiembla, la palabra aparece
  gsap.fromTo(".estalla__img", { scale: 0.6, rotate: -6, filter: "brightness(.4)" }, { scale: 1.25, rotate: 3, filter: "brightness(1)", ease: "none", scrollTrigger: { trigger: ".estalla", start: "top bottom", end: "bottom bottom", scrub: true } });
  gsap.from(".estalla__t", { scale: 3, opacity: 0, ease: "power4.out", duration: 0.8, scrollTrigger: { trigger: ".estalla", start: "top top", toggleActions: "play none none reverse" } });

  // capitulos: la palabra se revela de izquierda a derecha y el video arranca solo al entrar
  document.querySelectorAll("[data-cap]").forEach((s) => {
    const v = s.querySelector("video");
    gsap.to(s.querySelector(".palabra"), { clipPath: "inset(0 0% 0 0)", ease: "none", scrollTrigger: { trigger: s, start: "top 60%", end: "top top", scrub: true } });
    gsap.from(s.querySelector("p"), { opacity: 0, y: 30, duration: 1, scrollTrigger: { trigger: s, start: "top 30%" } });
    gsap.fromTo(v, { scale: 1.15 }, { scale: 1, ease: "none", scrollTrigger: { trigger: s, start: "top bottom", end: "bottom top", scrub: true } });
    ScrollTrigger.create({ trigger: s, start: "top bottom", end: "bottom top",
      onToggle: (st) => { if (!v.getAttribute("src")) return; if (st.isActive) { v.preload = "auto"; v.play().catch(() => {}); } else v.pause(); } });
  });

  // bebida de autor: glitch al entrar y al pasar el raton
  const gl = () => { document.querySelectorAll(".glitch, .glitch-t").forEach((e) => { e.classList.remove("on"); void e.offsetWidth; e.classList.add("on"); }); };
  ScrollTrigger.create({ trigger: ".firma", start: "top 60%", onEnter: gl, onEnterBack: gl });
  document.querySelector(".firma__foto").addEventListener("pointerenter", gl);
  gsap.from(".firma__texto > *", { y: 30, opacity: 0, duration: 0.9, stagger: 0.08, ease: "power3.out", scrollTrigger: { trigger: ".firma", start: "top 60%" } });

  // carta, llevar, ven
  gsap.from(".rejilla li", { y: 60, opacity: 0, duration: 0.9, stagger: 0.08, ease: "power3.out", scrollTrigger: { trigger: ".rejilla", start: "top 80%" } });
  gsap.fromTo(".llevar__bolsa", { y: 120, rotate: -10 }, { y: -40, rotate: 6, ease: "none", scrollTrigger: { trigger: ".llevar", start: "top bottom", end: "bottom top", scrub: true } });
  gsap.to(".ven__foto", { scale: 1, ease: "none", scrollTrigger: { trigger: ".ven", start: "top bottom", end: "bottom bottom", scrub: true } });
  gsap.utils.toArray(".gigante").forEach((h) => gsap.from(h, { yPercent: 30, opacity: 0, duration: 1.1, ease: "power4.out", scrollTrigger: { trigger: h, start: "top 85%" } }));
})();
