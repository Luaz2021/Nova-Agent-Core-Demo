/* Escena fija (sticky) con cambio REAL de contenido por capítulos.
   Sacado de una web de prueba propia, generalizado:
   lee colores de cada .cap (--bg / --fg), anima fondo, pieza, nombre y datos, y mueve la barra de progreso.
   Depende de gsap + ScrollTrigger (y Lenis, opcional, a cargo del llamador con un único gsap.ticker). */
function crearEscenaCapitulos(seccion, opciones) {
  const { gsap, ScrollTrigger } = window; // se cargan antes con <script>
  const P = Object.assign({
    duracionFondo: 0.8,     // PARAM: transición del color de fondo
    entrada: 0.9,           // PARAM: duración de la entrada del capítulo
    salida: 0.4,            // PARAM: duración de la salida
    alCambiar: null         // callback (indice)
  }, opciones);
  const caps = gsap.utils.toArray('.cap', seccion);
  const items = gsap.utils.toArray('.progreso li', seccion);
  const relleno = seccion.querySelector('.progreso__relleno');
  const fijo = seccion.querySelector('.escena__fijo');
  const n = caps.length;
  const color = (cap, v) => getComputedStyle(cap).getPropertyValue(v).trim();
  let actual = -1;

  const entran = (c) => ({
    disco: c.querySelector('.disco'), pieza: c.querySelector('.pieza'),
    nombre: c.querySelectorAll('.nombre > span > span'), datos: c.querySelectorAll('.dato, .detalle')
  });

  function mostrar(i) {
    if (i === actual) return;
    const antes = actual; actual = i;
    const dir = antes < 0 ? 1 : (i > antes ? 1 : -1);
    // corta en seco lo pendiente: solo conviven el que entra y el que sale (evita capítulos apilados al bajar rápido)
    caps.forEach((c, k) => { if (k !== i && k !== antes) { gsap.killTweensOf(c); c.classList.remove('on'); gsap.set(c, { opacity: 0 }); } });
    if (antes >= 0) {
      const c = caps[antes], e = entran(c);
      gsap.killTweensOf([c, e.pieza]);
      gsap.to(e.pieza, { y: -60 * dir, rotate: -6 * dir, duration: P.salida, ease: 'power2.in' });
      gsap.to(c, { opacity: 0, duration: P.salida, ease: 'power2.in', onComplete: () => { if (actual !== antes) c.classList.remove('on'); } });
    }
    const c = caps[i], e = entran(c);
    c.classList.add('on');
    gsap.killTweensOf([c, e.pieza, e.disco, e.nombre, e.datos]);
    gsap.set(c, { opacity: 1 });
    if (e.disco) gsap.fromTo(e.disco, { scale: 0.7 }, { scale: 1, duration: P.entrada * 1.1, ease: 'power3.out' });
    if (e.pieza) gsap.fromTo(e.pieza, { y: 90 * dir, rotate: 7 * dir, opacity: 0 }, { y: 0, rotate: 0, opacity: 1, duration: P.entrada, ease: 'power3.out', delay: 0.08 });
    gsap.fromTo(e.nombre, { yPercent: 110 * dir }, { yPercent: 0, duration: P.entrada, ease: 'power4.out', stagger: 0.07, delay: 0.1 });
    gsap.fromTo(e.datos, { y: 22, opacity: 0 }, { y: 0, opacity: 1, duration: 0.6, ease: 'power3.out', stagger: 0.07, delay: 0.3 });
    // fondo y color de texto del capítulo
    gsap.to(fijo, { backgroundColor: color(c, '--bg'), color: color(c, '--fg'), duration: P.duracionFondo, ease: 'power2.inOut', overwrite: true });
    items.forEach((it, k) => it.classList.toggle('on', k === i));
    if (P.alCambiar) P.alCambiar(i);
  }

  mostrar(0);
  return ScrollTrigger.create({
    trigger: seccion, start: 'top top', end: 'bottom bottom',
    onUpdate: (s) => {
      mostrar(Math.min(n - 1, Math.floor(s.progress * n)));
      if (relleno) relleno.style.transform = 'scaleX(' + (s.progress).toFixed(4) + ')';
    }
  });
}
