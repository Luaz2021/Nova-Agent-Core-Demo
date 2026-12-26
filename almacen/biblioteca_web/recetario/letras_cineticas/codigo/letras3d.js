/* Letras 3D reales (Three.js TextGeometry, una malla por letra) que salen volando al hacer scroll.
   Sacado de una web de prueba propia, limpio y parametrizado. 
   El render NO crea su propio requestAnimationFrame: llama a  letras.pintar(t)  desde gsap.ticker.
   Requiere importmap: "three" y "three/addons/" (ver demo.html).
*/
import * as THREE from 'three';
import { FontLoader } from 'three/addons/loaders/FontLoader.js';
import { TextGeometry } from 'three/addons/geometries/TextGeometry.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

export function crearLetras(opts) {
  const P = Object.assign({
    canvas: null,            // <canvas> fijo a pantalla completa
    seccion: null,           // sección alta (sticky): su recorrido de scroll da el progreso 0-1
    texto: 'LETRAS',         // PARAM: la palabra
    fuente: 'https://cdn.jsdelivr.net/npm/three@0.170.0/examples/fonts/helvetiker_bold.typeface.json',
    tam: 2.4, profundidad: 0.9, separacion: 0.28,      // PARAM: tamaño, grosor y hueco entre letras
    colorLetra: 0xf4eee6, colorContraluz: 0xff6a1a, intensidadContraluz: 220,
    dprMax: 1.5,
    mouse: true,             // las letras siguen al ratón un poco mientras están juntas
    alCargar: null           // callback cuando las letras existen
  }, opts);

  let renderer;
  try { renderer = new THREE.WebGLRenderer({ canvas: P.canvas, antialias: true, alpha: true }); }
  catch (e) { return null; }                          // sin WebGL: el llamador enseña el fallback DOM
  renderer.setPixelRatio(Math.min(devicePixelRatio, P.dprMax));
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.1;

  const escena = new THREE.Scene();
  escena.environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.04).texture;
  const camara = new THREE.PerspectiveCamera(32, 1, 0.1, 100);
  camara.position.set(0, 0, 14);
  const contraluz = new THREE.PointLight(P.colorContraluz, P.intensidadContraluz, 40); contraluz.position.set(0, 2, -6);
  const clave = new THREE.DirectionalLight(0xfff1e0, 1.6); clave.position.set(-4, 5, 8);
  escena.add(contraluz, clave);

  const letras = [];
  const material = new THREE.MeshPhysicalMaterial({ color: P.colorLetra, roughness: 0.32, metalness: 0.05, clearcoat: 0.6, clearcoatRoughness: 0.3 });

  new FontLoader().load(P.fuente, (fuente) => {
    let x = 0;
    const mallas = [...P.texto].map((c) => {
      const g = new TextGeometry(c, { font: fuente, size: P.tam, depth: P.profundidad, curveSegments: 8,
        bevelEnabled: true, bevelThickness: 0.08, bevelSize: 0.05, bevelSegments: 4 });
      g.computeBoundingBox(); g.center();
      const ancho = g.boundingBox.max.x - g.boundingBox.min.x;
      const m = new THREE.Mesh(g, material.clone());
      m.material.transparent = true;
      m.userData = { ancho, x0: x + ancho / 2 };
      x += ancho + P.separacion;
      return m;
    });
    const total = x - P.separacion, n = mallas.length;
    mallas.forEach((m, i) => {
      m.userData.x0 -= total / 2;
      m.position.set(m.userData.x0, 0, 0);
      const s = i % 2 ? 1 : -1;
      // destino de cada letra (determinista, distinto por letra): se alejan al fondo y a los lados, girando
      m.userData.fin = { x: m.userData.x0 * 3.2 + s * 2.5, y: (i - n / 2) * 2.2 + s * 2.5, z: -10 - i * 3,
        rx: s * (1.4 + i * 0.3), ry: (i - n / 2) * 1.1, rz: -s * 0.8 };
      escena.add(m); letras.push(m);
    });
    medir();
    if (P.alCargar) P.alCargar();
  });

  function medir() {
    const w = innerWidth, h = innerHeight;
    renderer.setSize(w, h, false);
    camara.aspect = w / h;
    camara.position.z = w / h < 1 ? 18 / (w / h) * 1.4 : Math.max(18, 26 / (w / h));   // que la palabra quepa también en móvil
    camara.updateProjectionMatrix();
  }
  addEventListener('resize', medir); medir();

  const raton = new THREE.Vector2();
  if (P.mouse) addEventListener('pointermove', (e) => { if (e.pointerType === 'mouse') raton.set(e.clientX / innerWidth - 0.5, e.clientY / innerHeight - 0.5); });
  const suave = (x) => x * x * (3 - 2 * x);
  const clamp01 = (x) => Math.min(1, Math.max(0, x));
  let visible = true;
  new IntersectionObserver(([e]) => { visible = e.isIntersecting; }, { rootMargin: '100px' }).observe(P.seccion);

  return {
    get cargadas() { return letras.length; },
    pintar(t, progresoFijo) {                         // t en segundos; progresoFijo (opcional) fuerza el avance 0-1
      if (!visible) return;
      const r = P.seccion.getBoundingClientRect();
      const p = progresoFijo != null ? progresoFijo : clamp01(-r.top / Math.max(r.height - innerHeight, 1));
      const k = suave(p);
      letras.forEach((m, i) => {
        const f = m.userData.fin;
        m.position.set(m.userData.x0 + (f.x - m.userData.x0) * k, f.y * k + Math.sin(t * 1.2 + i) * 0.06 * (1 - k), f.z * k);
        m.rotation.set(f.rx * k + raton.y * 0.25 * (1 - k), f.ry * k + raton.x * 0.4 * (1 - k), f.rz * k);
        m.material.opacity = Math.max(0, 1 - Math.max(0, k - 0.35) / 0.55);
      });
      contraluz.intensity = P.intensidadContraluz + Math.sin(t * 7) * 18 + Math.sin(t * 13) * 10;   // el contraluz "respira"
      P.canvas.style.opacity = String(1 - Math.max(0, (p - 0.75) / 0.25));
      renderer.render(escena, camara);
    }
  };
}
