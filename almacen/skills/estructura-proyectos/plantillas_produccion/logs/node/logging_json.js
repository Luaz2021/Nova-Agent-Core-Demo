'use strict';
/* Logs estructurados (capa 06). Copiar a la app (p. ej. src/logging_json.js). Sin dependencias.
 *
 * Una linea JSON por peticion: ts, level, msg, correlation_id, method, path, status, duration_ms.
 * El correlation_id sale de la cabecera X-Request-ID (si es valida) o se genera, y se devuelve en la respuesta.
 * Un filtro tacha datos personales y secretos conocidos.
 *
 * Express:
 *   const { requestLogger, log } = require('./logging_json');
 *   app.use(requestLogger());
 *   log.info('pedido creado', { pedido: 42 });   // lleva el correlation_id de la peticion en curso
 *
 * Proyecto ESM ("type": "module" en package.json, como la plantilla node de plantillas_despliegue): copiarlo como
 * src/logging_json.cjs (si no, Node lo trata como ESM y falla) e importarlo asi (probado en Docker el 15/12/2026):
 *   import lj from './logging_json.cjs';
 *   const { requestLogger, log } = lj;
 * Sin Express (node:http):  const mw = requestLogger();  http.createServer((req, res) => mw(req, res, () => { ... }))
 */
const crypto = require('node:crypto');
const { AsyncLocalStorage } = require('node:async_hooks');

const CABECERA = 'x-request-id';
const TACHADO = '[REDACTADO]';
const ID_VALIDO = /^[A-Za-z0-9._-]{8,128}$/; // evita inyectar saltos de linea o basura en los logs
const almacen = new AsyncLocalStorage();

const CLAVES_SECRETAS = ['password', 'passwd', 'contrasena', 'secret', 'token', 'authorization', 'api_key', 'apikey',
  'cookie', 'credential', 'private_key', 'dni', 'iban', 'card', 'tarjeta', 'cvv'];
const PATRONES = [
  /[\w.+-]+@[\w-]+(?:\.[\w-]+)+/g,                                   // email
  /\b\d{8}[A-Za-z]\b/g,                                              // DNI
  /\b[XYZxyz]\d{7}[A-Za-z]\b/g,                                      // NIE
  /\b[A-Z]{2}\d{2}(?: ?\d{4}){5}\b/g,                                // IBAN espanol
  /\b(?:\d[ -]?){13,19}\b/g,                                         // tarjeta
  /\bbearer\s+[A-Za-z0-9._~+/=-]+/gi,                                // Bearer
  /\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]*/g,      // JWT
  /\b(?:sk|pk|rk)[-_][A-Za-z0-9_-]{16,}/g,                           // sk-...
  /\b(?:ghp|gho|ghs|github_pat)_[A-Za-z0-9_]{20,}/g,                 // GitHub
  /\bAKIA[0-9A-Z]{16}\b/g,                                           // AWS
  /\bAIza[0-9A-Za-z_-]{30,}/g,                                       // Google
  /\b(password|passwd|pwd|secret|token|api[_-]?key)\s*[=:]\s*\S+/gi, // clave=valor
  /(?<=:\/\/)[^/\s:@]+:[^/\s@]+(?=@)/g,                              // usuario:clave@ en URLs
];

function tachar(valor) {
  if (typeof valor === 'string') return PATRONES.reduce((s, p) => s.replace(p, TACHADO), valor);
  if (Array.isArray(valor)) return valor.map(tachar);
  if (valor instanceof Error) return tachar(String(valor.stack || valor.message));
  if (valor && typeof valor === 'object') {
    const out = {};
    for (const [k, v] of Object.entries(valor)) {
      out[k] = CLAVES_SECRETAS.some((s) => k.toLowerCase().includes(s)) ? TACHADO : tachar(v);
    }
    return out;
  }
  return valor;
}

function idActual() {
  const s = almacen.getStore();
  return s ? s.correlation_id : '';
}

function crearLog(escribir = (linea) => process.stdout.write(linea + '\n')) {
  const emitir = (level, msg, extra = {}) => {
    const reg = { ts: new Date().toISOString(), level, msg, correlation_id: idActual(), ...extra };
    escribir(JSON.stringify(tachar(reg)));
  };
  return {
    debug: (m, e) => emitir('DEBUG', m, e), info: (m, e) => emitir('INFO', m, e),
    warn: (m, e) => emitir('WARNING', m, e), error: (m, e) => emitir('ERROR', m, e),
  };
}

const log = crearLog();

function requestLogger(logger = log) {
  return function (req, res, next) {
    const recibido = String(req.headers[CABECERA] || '');
    const cid = ID_VALIDO.test(recibido) ? recibido : crypto.randomUUID().replace(/-/g, '');
    res.setHeader('X-Request-ID', cid);
    const inicio = process.hrtime.bigint();
    almacen.run({ correlation_id: cid }, () => {
      let hecho = false;
      const fin = () => {
        if (hecho) return;
        hecho = true;
        const status = res.statusCode;
        const nivel = status >= 500 ? 'error' : status >= 400 ? 'warn' : 'info';
        // Solo la ruta, nunca la query string (puede llevar tokens o datos personales).
        const path = String(req.originalUrl || req.url || '').split('?')[0];
        logger[nivel]('request', { correlation_id: cid, method: req.method, path, status,
          duration_ms: Math.round(Number(process.hrtime.bigint() - inicio) / 1e5) / 10 });
      };
      res.on('finish', fin);
      res.on('close', fin);
      next();
    });
  };
}

module.exports = { requestLogger, log, crearLog, tachar, idActual, TACHADO };
