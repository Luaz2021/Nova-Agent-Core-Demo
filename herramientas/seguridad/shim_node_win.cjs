// Shim para Windows: node no define O_NOFOLLOW/O_NONBLOCK y validate-findings.cjs se niega a leer.
// Se define con valores que libuv ignora en Windows. Solo se carga con `node -r` desde nova_seguridad.py.
const fs = require("fs");
for (const [k, v] of [["O_NOFOLLOW", 0x20000], ["O_NONBLOCK", 0x800]]) {
  if (!Number.isInteger(fs.constants[k]) || fs.constants[k] === 0) {
    try { Object.defineProperty(fs.constants, k, { value: v, enumerable: true }); } catch (e) { fs.constants[k] = v; }
  }
}
