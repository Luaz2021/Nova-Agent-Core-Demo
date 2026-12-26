// Belle Saison · movimiento lento: scroll de mantequilla, entradas suaves, grosellas que flotan, carta que se posa.
(() => {
  const { gsap, ScrollTrigger, Lenis } = window; // se cargan antes por CDN
  const quieto = matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (quieto || !window.gsap) return;
  gsap.registerPlugin(ScrollTrigger);
  const lenis = new Lenis({ lerp: 0.07, wheelMultiplier: 0.9 });
  lenis.on("scroll", ScrollTrigger.update);
  gsap.ticker.add((t) => lenis.raf(t * 1000));
  gsap.ticker.lagSmoothing(0);
  const suave = "power2.out";

  // portada: las lineas suben una a una, los croissants se posan girando
  gsap.from(".portada__titulo .ln", { yPercent: 100, opacity: 0, duration: 1.4, ease: "power3.out", stagger: 0.16, delay: 0.2 });
  gsap.from(".portada__lead, .baja, .ficha--esquina", { opacity: 0, y: 16, duration: 1.2, ease: suave, stagger: 0.1, delay: 0.9 });
  gsap.from(".portada__foto img", { opacity: 0, scale: 1.12, duration: 2.2, ease: "power3.out", delay: 0.1 });
  gsap.to(".portada__foto img", { yPercent: 8, scale: 1.06, ease: "none", scrollTrigger: { trigger: ".hoja--portada", start: "top top", end: "bottom top", scrub: true } });

  // manifiesto: cada trozo de la frase entra desde su lado, la pieza sube despacio
  const m = { scrollTrigger: { trigger: ".hoja--manifiesto", start: "top 70%" } };
  gsap.from(".trozo--a", { ...m, x: -40, opacity: 0, duration: 1.4, ease: suave });
  gsap.from(".trozo--b", { ...m, x: 40, opacity: 0, duration: 1.4, ease: suave, delay: 0.2 });
  gsap.from(".trozo--c", { ...m, y: 40, opacity: 0, duration: 1.4, ease: suave, delay: 0.4 });
  gsap.from(".pieza", { ...m, y: 80, opacity: 0, scale: 0.94, duration: 1.8, ease: suave, delay: 0.1 });
  gsap.from(".manifiesto__col > *, .fichas > *", { ...m, y: 18, opacity: 0, duration: 1.1, ease: suave, stagger: 0.08, delay: 0.5 });

  // hoja dulce: la tarta gira muy poco con el scroll, las grosellas flotan a distinto ritmo (parallax)
  gsap.to(".dulce__tarta", { rotate: 12, ease: "none", scrollTrigger: { trigger: ".hoja--dulce", start: "top bottom", end: "bottom top", scrub: true } });
  document.querySelectorAll(".flotan .f").forEach((f, i) => {
    gsap.to(f, { y: -120 - i * 50, ease: "none", scrollTrigger: { trigger: ".hoja--dulce", start: "top bottom", end: "bottom top", scrub: true } });
    gsap.to(f, { rotate: "+=14", y: "+=10", duration: 4 + i, ease: "sine.inOut", yoyo: true, repeat: -1 });
  });
  gsap.from(".dulce__titulo", { y: 40, opacity: 0, duration: 1.4, ease: suave, scrollTrigger: { trigger: ".hoja--dulce", start: "top 55%" } });

  // carta: cada plato se posa desde abajo con un giro leve, uno detras de otro
  gsap.utils.toArray(".plato").forEach((p, i) => {
    gsap.from(p, { y: 50, opacity: 0, duration: 1.3, ease: suave, delay: (i % 3) * 0.12, scrollTrigger: { trigger: p, start: "top 90%" } });
  });

  // salon: la foto se acerca muy despacio
  gsap.to(".salon__foto img", { scale: 1, ease: "none", scrollTrigger: { trigger: ".hoja--salon", start: "top bottom", end: "bottom top", scrub: true } });
  gsap.from(".salon__texto > *", { y: 30, opacity: 0, duration: 1.2, ease: suave, stagger: 0.12, scrollTrigger: { trigger: ".hoja--salon", start: "top 60%" } });
  gsap.from(".venir__firma", { yPercent: 30, opacity: 0, duration: 1.6, ease: suave, scrollTrigger: { trigger: ".hoja--venir", start: "top 70%" } });

  // foto que se ondula al pasar el raton (sin librerias: desplazamiento SVG)
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("width", "0"); svg.setAttribute("height", "0"); svg.style.position = "absolute";
  svg.innerHTML = '<filter id="onda"><feTurbulence type="fractalNoise" baseFrequency="0.012 0.02" numOctaves="2" seed="3" result="r"/><feDisplacementMap in="SourceGraphic" in2="r" scale="0"/></filter>';
  document.body.appendChild(svg);
  const desp = svg.querySelector("feDisplacementMap"), turb = svg.querySelector("feTurbulence");
  document.querySelectorAll("[data-onda] img").forEach((img) => {
    img.style.filter = (img.style.filter ? img.style.filter + " " : "") + "url(#onda)";
    const o = { s: 0, f: 0.012 };
    img.addEventListener("pointerenter", () => gsap.to(o, { s: 18, f: 0.018, duration: 1.2, ease: suave, onUpdate: () => { desp.setAttribute("scale", o.s); turb.setAttribute("baseFrequency", `${o.f} ${o.f * 1.6}`); } }));
    img.addEventListener("pointerleave", () => gsap.to(o, { s: 0, f: 0.012, duration: 1.4, ease: suave, onUpdate: () => { desp.setAttribute("scale", o.s); turb.setAttribute("baseFrequency", `${o.f} ${o.f * 1.6}`); } }));
  });
})();
