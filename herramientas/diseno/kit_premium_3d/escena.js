// KIT PREMIUM 3D · escena Three.js reutilizable (28/11/2026, Claude) · sale de la web "Altura".
// El 3D ES la pantalla: <canvas id="lienzo"> fijo a sangre detras de todo, sin caja. La camara cuenta 2-3 PLANOS con el scroll.
// Se configura SIN tocar este archivo, con un bloque JSON en el HTML:
//
// <canvas id="lienzo" aria-hidden="true"></canvas>
// <script type="application/json" id="escena-config">{
//   "modelo": "assets/3d/taza.glb",
//   "desde": "#inicio", "hasta": ".plano--3",            // tramo de scroll que recorre la camara
//   "apagar_en": "#origen",                              // a partir de aqui el lienzo se desvanece (opcional)
//   "planos": [ {"p": [2.3, 1.2, 3.1], "m": [0, 0.38, 0]}, {"p": [-2, 0.8, 2.3], "m": [0, 0.45, 0]}, {"p": [0.02, 2.6, 0.05], "m": [0, 0.62, 0]} ],
//   "fov": 30, "desplazar_x": 1.0,                       // objeto a la derecha en escritorio (titulo a la izquierda)
//   "particulas": "vapor",                               // "vapor" | "polvo" | null
//   "particulas_y": 0.68,                                // altura donde nacen (boca de la taza, chimenea...)
//   "instancias": {"modelo": "assets/3d/grano.glb", "n": 38, "color": "#2b160b", "destino_y": 0.66}, // objetos que vuelan al protagonista (opcional)
//   "texturas": {"Cafe": {"mapa": "assets/3d/crema.webp", "radio": 0.43}}, // material procedural de Blender -> textura del render 4K
//   "exposicion": 0.82, "bloom": 0.14,
//   "respaldo": "assets/3d/taza_4k.webp"                 // imagen si no hay WebGL
// }</script>
// <script type="importmap">{"imports":{"three":"https://unpkg.com/three@0.170.0/build/three.module.js","three/addons/":"https://unpkg.com/three@0.170.0/examples/jsm/"}}</script>
// <script type="module" src="js/escena.js?v=1"></script>   <- sube ?v= al cambiarlo (el navegador cachea los modulos)
//
// CSS minimo: #lienzo{position:fixed;inset:0;width:100%;height:100%;z-index:0;transition:opacity .6s} main{position:relative;z-index:1}
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/addons/postprocessing/UnrealBloomPass.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";

const C = JSON.parse(document.getElementById("escena-config")?.textContent || "{}");
const lienzo = document.getElementById("lienzo");
const quieto = matchMedia("(prefers-reduced-motion: reduce)").matches;
const movil = matchMedia("(max-width: 760px)").matches;
let renderer;
try {
  renderer = new THREE.WebGLRenderer({ canvas: lienzo, antialias: true, alpha: true, powerPreference: "high-performance" });
} catch (e) {
  lienzo.remove();
  if (C.respaldo) document.body.style.background = `url(${C.respaldo}) center/cover fixed`;
  throw e;
}
renderer.setPixelRatio(Math.min(devicePixelRatio, movil ? 1.5 : 2));
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = C.exposicion ?? 0.85;
const escena = new THREE.Scene();
const camara = new THREE.PerspectiveCamera(C.fov ?? 30, 1, 0.05, 80);
escena.environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.04).texture;
const clave = new THREE.DirectionalLight(0xffd7a8, 2.4);
clave.position.set(-3, 4, 3);
const contra = new THREE.DirectionalLight(0x9fb4ff, 0.8);
contra.position.set(3, 2, -3);
escena.add(clave, contra);
const grupo = new THREE.Group();
escena.add(grupo);

// ---- particulas (vapor que sube y se abre / polvo que flota)
let mp = null;
if (C.particulas) {
  const N = movil ? 160 : 420, y0 = C.particulas_y ?? 0.6, vapor = C.particulas === "vapor";
  const g = new THREE.BufferGeometry(), sem = new Float32Array(N * 3);
  for (let i = 0; i < N; i++) sem.set([Math.random(), Math.random() * Math.PI * 2, Math.random()], i * 3);
  g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(N * 3), 3));
  g.setAttribute("semilla", new THREE.BufferAttribute(sem, 3));
  mp = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    uniforms: { t: { value: 0 }, px: { value: renderer.getPixelRatio() } },
    vertexShader: vapor
      ? `attribute vec3 semilla; uniform float t; uniform float px; varying float a;
        void main(){ float v = fract(semilla.x + t*0.06); float r = 0.08 + v*0.22;
          vec3 p = vec3(cos(semilla.y + v*3.0 + t*0.3)*r*(0.4+semilla.z), ${y0.toFixed(3)} + v*1.25, sin(semilla.y*1.3 + v*2.0)*r*0.6);
          a = smoothstep(0.0,0.2,v) * (1.0 - v) * 0.07; vec4 mv = modelViewMatrix * vec4(p,1.0);
          gl_PointSize = (90.0 + v*220.0) * px / -mv.z; gl_Position = projectionMatrix * mv; }`
      : `attribute vec3 semilla; uniform float t; uniform float px; varying float a;
        void main(){ vec3 p = vec3(cos(semilla.y)*(0.6+semilla.z*2.2), ${y0.toFixed(3)} + fract(semilla.x + t*0.01)*2.0 - 0.6, sin(semilla.y)*(0.6+semilla.z*2.2));
          a = 0.35 * (0.5 + 0.5*sin(t + semilla.y*7.0)); vec4 mv = modelViewMatrix * vec4(p,1.0);
          gl_PointSize = (6.0 + semilla.z*10.0) * px / -mv.z * 6.0; gl_Position = projectionMatrix * mv; }`,
    fragmentShader: `varying float a; void main(){ float d = length(gl_PointCoord - 0.5); gl_FragColor = vec4(1.0,0.95,0.88, a*smoothstep(0.5,0.0,d)); }`,
  });
  grupo.add(new THREE.Points(g, mp));
}

// ---- modelo protagonista (Blender -> glb con estudio_blender.py)
const carga = new GLTFLoader();
if (C.modelo) carga.load(C.modelo, (g) => {
  g.scene.traverse((o) => { if (o.isMesh && o.material) o.material.envMapIntensity = 0.7; });
  // materiales procedurales de Blender no viajan en el glb: textura recortada del render cenital, UV plana desde arriba
  for (const [nombre, tx] of Object.entries(C.texturas || {})) {
    const m = g.scene.getObjectByName(nombre);
    if (!m || !m.geometry) continue;
    const pos = m.geometry.attributes.position, uv = new Float32Array(pos.count * 2), k = 0.93 / (2 * (tx.radio || 0.5));
    for (let i = 0; i < pos.count; i++) { uv[i * 2] = pos.getX(i) * k + 0.5; uv[i * 2 + 1] = pos.getZ(i) * k + 0.5; }
    m.geometry.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
    const tex = new THREE.TextureLoader().load(tx.mapa);
    tex.colorSpace = THREE.SRGBColorSpace;
    m.material = new THREE.MeshPhysicalMaterial({ map: tex, color: tx.tinte || 0xffffff, roughness: 0.28, clearcoat: 0.8, clearcoatRoughness: 0.2 });
  }
  grupo.add(g.scene);
});

// ---- instancias que vuelan hacia el protagonista y se funden al llegar
let inst = null;
const origen = [], destino = [];
const I = C.instancias;
if (I && I.modelo) carga.load(I.modelo, (g) => {
  let malla;
  g.scene.traverse((o) => { if (o.isMesh && !malla) malla = o; });
  if (!malla) return;
  g.scene.updateMatrixWorld(true);
  const geo = malla.geometry.clone().applyMatrix4(malla.matrixWorld); // la escala viene en el nodo, no en la malla
  geo.center();
  const n = movil ? Math.round((I.n || 38) * 0.6) : I.n || 38;
  const mat = I.color ? new THREE.MeshPhysicalMaterial({ color: I.color, roughness: 0.38, clearcoat: 0.6, clearcoatRoughness: 0.25 }) : malla.material;
  inst = new THREE.InstancedMesh(geo, mat, n);
  for (let i = 0; i < n; i++) {
    const a = Math.random() * Math.PI * 2, r = 1.05 + Math.random() * 0.9; // lejos de la lente: si no, tapan la pantalla
    origen.push(new THREE.Vector3(Math.cos(a) * r, Math.random() * 1.6 - 0.2, Math.sin(a) * r));
    const b = Math.random() * Math.PI * 2, rr = Math.random() * 0.3;
    destino.push(new THREE.Vector3(Math.cos(b) * rr, (I.destino_y ?? 0.6) + Math.random() * 0.05, Math.sin(b) * rr));
  }
  grupo.add(inst);
});

// ---- planos de camara a lo largo del tramo "desde" -> "hasta"
const planos = (C.planos || [{ p: [2.3, 1.2, 3.1], m: [0, 0.4, 0] }, { p: [0, 2.6, 0.05], m: [0, 0.6, 0] }])
  .map((x) => ({ p: new THREE.Vector3(...x.p), m: new THREE.Vector3(...x.m) }));
const suave = (x) => x * x * (3 - 2 * x);
function progreso() {
  const ini = document.querySelector(C.desde || "main"), fin = document.querySelector(C.hasta || C.desde || "main");
  if (!ini || !fin) return 0;
  const total = fin.offsetTop + fin.offsetHeight - innerHeight - ini.offsetTop;
  return Math.min(Math.max((scrollY - ini.offsetTop) / Math.max(total, 1), 0), 1);
}

const composer = new EffectComposer(renderer);
composer.addPass(new RenderPass(escena, camara));
composer.addPass(new UnrealBloomPass(new THREE.Vector2(1, 1), C.bloom ?? 0.14, 0.5, 0.96));
composer.addPass(new OutputPass());
function medida() {
  renderer.setSize(innerWidth, innerHeight, false);
  composer.setSize(innerWidth, innerHeight);
  camara.aspect = innerWidth / innerHeight;
  camara.updateProjectionMatrix();
  grupo.position.x = innerWidth > 900 ? C.desplazar_x ?? 0 : 0;
  grupo.position.y = innerWidth / innerHeight < 0.8 ? 0.32 : 0; // movil: objeto arriba, titulo abajo
}
addEventListener("resize", medida);
medida();

const raton = new THREE.Vector2();
addEventListener("pointermove", (e) => raton.set(e.clientX / innerWidth - 0.5, e.clientY / innerHeight - 0.5));
const tmp = new THREE.Object3D(), pos = new THREE.Vector3(), mira = new THREE.Vector3(), reloj = new THREE.Clock();
const apagar = C.apagar_en && document.querySelector(C.apagar_en);

function cuadro() {
  const t = reloj.getElapsedTime(), p = quieto ? 0 : progreso();
  const tramos = planos.length - 1, k = Math.min(Math.floor(p * tramos), tramos - 1), f = suave(p * tramos - k);
  pos.lerpVectors(planos[k].p, planos[k + 1].p, f);
  mira.lerpVectors(planos[k].m, planos[k + 1].m, f);
  const sigue = grupo.position.x * p * 0.6; // al bajar, la camara se acerca al objeto (que esta desplazado)
  pos.x += sigue; mira.x += sigue;
  // pantalla vertical (movil): alejar la camara segun la proporcion, o el objeto llena la pantalla y tapa el titulo
  const lejos = Math.max(1, 1.25 / Math.max(camara.aspect, 0.3) * 0.62);
  pos.sub(mira).multiplyScalar(lejos).add(mira);
  camara.position.copy(pos).add(new THREE.Vector3(raton.x * 0.25, -raton.y * 0.15, 0));
  camara.lookAt(mira);
  grupo.rotation.y = quieto ? 0.4 : t * 0.12 + p * 1.2;
  if (mp) mp.uniforms.t.value = t;
  if (inst) {
    const g = Math.min(Math.max((p - 0.15) / 0.75, 0), 1);
    for (let i = 0; i < inst.count; i++) {
      const q = suave(Math.min(Math.max(g * 1.4 - (i / inst.count) * 0.4, 0), 1));
      tmp.position.lerpVectors(origen[i], destino[i], q);
      tmp.position.y += Math.sin(t * 0.8 + i) * 0.04 * (1 - q);
      tmp.rotation.set(t * 0.3 + i, t * 0.2 + i * 2, 0);
      tmp.scale.setScalar(0.62 * (1 - q)); // se funden al llegar
      tmp.updateMatrix();
      inst.setMatrixAt(i, tmp.matrix);
    }
    inst.instanceMatrix.needsUpdate = true;
  }
  if (apagar) lienzo.style.opacity = scrollY > apagar.offsetTop - innerHeight * 0.4 ? "0" : "1";
  composer.render();
  if (!quieto) requestAnimationFrame(cuadro);
}
cuadro();
if (quieto) addEventListener("scroll", () => requestAnimationFrame(cuadro), { passive: true });
