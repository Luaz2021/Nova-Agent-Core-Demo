// ASCUA · la marca en LETRAS 3D de verdad (Three.js TextGeometry, una malla por letra). Contraluz naranja, brillo de brasa.
// Al bajar, cada letra sale volando y girando por su cuenta; al volver arriba se recomponen.
import * as THREE from "three";
import { FontLoader } from "three/addons/loaders/FontLoader.js";
import { TextGeometry } from "three/addons/geometries/TextGeometry.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";

const lienzo = document.getElementById("letras");
const quieto = matchMedia("(prefers-reduced-motion: reduce)").matches;
let renderer;
try { renderer = new THREE.WebGLRenderer({ canvas: lienzo, antialias: true, alpha: true }); } catch (e) { lienzo.remove(); throw e; }
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.1;
const escena = new THREE.Scene();
escena.environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.04).texture;
const camara = new THREE.PerspectiveCamera(32, 1, 0.1, 100);
camara.position.set(0, 0, 14);
const contraluz = new THREE.PointLight(0xff6a1a, 220, 40); contraluz.position.set(0, 2, -6);
const clave = new THREE.DirectionalLight(0xfff1e0, 1.6); clave.position.set(-4, 5, 8);
const brasa = new THREE.PointLight(0xff8a2a, 60, 20); brasa.position.set(0, -4, 4);
escena.add(contraluz, clave, brasa);

const letras = [];
const material = new THREE.MeshPhysicalMaterial({ color: 0xf4eee6, roughness: 0.32, metalness: 0.05, clearcoat: 0.6, clearcoatRoughness: 0.3 });
new FontLoader().load("https://unpkg.com/three@0.170.0/examples/fonts/helvetiker_bold.typeface.json", (fuente) => {
  const texto = ((window.WEB && window.WEB.marca_3d) || "ASCUA").toUpperCase(), tam = texto.length > 6 ? 2.4 * 5 / texto.length : 2.4;
  let x = 0;
  const geos = [...texto].map((c) => {
    const g = new TextGeometry(c, { font: fuente, size: tam, depth: 0.9, curveSegments: 8, bevelEnabled: true, bevelThickness: 0.08, bevelSize: 0.05, bevelSegments: 4 });
    g.computeBoundingBox(); g.center();
    const ancho = g.boundingBox.max.x - g.boundingBox.min.x;
    const m = new THREE.Mesh(g, material);
    m.userData = { ancho, x0: x + ancho / 2 };
    x += ancho + 0.28;
    return m;
  });
  const total = x - 0.28;
  geos.forEach((m, i) => {
    m.userData.x0 -= total / 2;
    m.position.set(m.userData.x0, 0, 0);
    // a donde vuela cada letra (determinista, distinto por letra)
    const s = i % 2 ? 1 : -1;
    // 29/11 (pelicula de scroll): antes volaban HACIA la camara y una letra gigante tapaba la pantalla. Ahora se alejan
    // hacia el fondo y los lados, girando, y se apagan.
    m.userData.fin = { x: m.userData.x0 * 3.2 + s * 2.5, y: (i - 2) * 2.2 + s * 2.5, z: -10 - i * 3, rx: s * (1.4 + i * 0.3), ry: (i - 2) * 1.1, rz: -s * 0.8 };
    m.material = material.clone();
    m.material.transparent = true;
    escena.add(m); letras.push(m);
  });
  medida();
});

function medida() {
  const w = innerWidth, h = innerHeight;
  renderer.setSize(w, h, false);
  camara.aspect = w / h;
  // que la palabra quepa en pantalla tambien en movil
  camara.position.z = w / h < 1 ? 18 / (w / h) * 1.4 : Math.max(18, 26 / (w / h));
  camara.updateProjectionMatrix();
}
addEventListener("resize", medida); medida();

const raton = new THREE.Vector2();
addEventListener("pointermove", (e) => raton.set(e.clientX / innerWidth - 0.5, e.clientY / innerHeight - 0.5));
const suave = (x) => x * x * (3 - 2 * x);
const reloj = new THREE.Clock();
(function cuadro() {
  const t = reloj.getElapsedTime();
  const sec = document.querySelector(".portada");
  const p = quieto ? 0 : Math.min(Math.max(scrollY / Math.max(sec.offsetHeight - innerHeight, 1), 0), 1);
  const k = suave(p);
  letras.forEach((m, i) => {
    const f = m.userData.fin;
    m.position.set(m.userData.x0 + (f.x - m.userData.x0) * k, f.y * k + Math.sin(t * 1.2 + i) * 0.06 * (1 - k), f.z * k);
    m.rotation.set(f.rx * k + raton.y * 0.25 * (1 - k), f.ry * k + raton.x * 0.4 * (1 - k), f.rz * k);
    m.material.opacity = Math.max(0, 1 - Math.max(0, k - 0.35) / 0.55);
  });
  contraluz.intensity = 200 + Math.sin(t * 7) * 18 + Math.sin(t * 13) * 10; // la brasa respira
  lienzo.style.opacity = String(1 - Math.max(0, (p - 0.75) / 0.25));
  renderer.render(escena, camara);
  requestAnimationFrame(cuadro);
})();
