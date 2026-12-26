'use strict';
// Tests del modulo de logs en Node. Ejecutar:  node --test tests/
const test = require('node:test');
const assert = require('node:assert');
const { EventEmitter } = require('node:events');
const { requestLogger, crearLog, tachar, idActual, TACHADO } = require('../logs/node/logging_json');

function peticion(cabeceras = {}, status = 200, url = '/pedidos?token=abc') {
  const lineas = [];
  const logger = crearLog((l) => lineas.push(JSON.parse(l)));
  const res = Object.assign(new EventEmitter(), { statusCode: status, cab: {}, setHeader(k, v) { this.cab[k] = v; } });
  const req = { headers: cabeceras, method: 'GET', originalUrl: url };
  let dentro = '';
  requestLogger(logger)(req, res, () => { dentro = idActual(); logger.info('dentro'); });
  res.emit('finish');
  res.emit('close'); // no debe duplicar
  return { lineas, res, dentro };
}

test('propaga X-Request-ID y lo usa en todos los logs de la peticion', () => {
  const { lineas, res, dentro } = peticion({ 'x-request-id': 'abc-12345678' });
  assert.strictEqual(res.cab['X-Request-ID'], 'abc-12345678');
  assert.strictEqual(dentro, 'abc-12345678');
  assert.deepStrictEqual(lineas.map((l) => l.correlation_id), ['abc-12345678', 'abc-12345678']);
  const r = lineas[1];
  assert.strictEqual(lineas.length, 2);
  assert.deepStrictEqual([r.level, r.method, r.path, r.status], ['INFO', 'GET', '/pedidos', 200]);
  assert.ok(typeof r.duration_ms === 'number' && r.ts);
});

test('genera correlation_id si falta o es invalido', () => {
  for (const cab of [{}, { 'x-request-id': 'malo\nINYECTADO' }]) {
    const { lineas, res } = peticion(cab);
    assert.match(lineas[1].correlation_id, /^[0-9a-f]{32}$/);
    assert.strictEqual(res.cab['X-Request-ID'], lineas[1].correlation_id);
  }
});

test('niveles segun estado', () => {
  assert.strictEqual(peticion({}, 503).lineas[1].level, 'ERROR');
  assert.strictEqual(peticion({}, 404).lineas[1].level, 'WARNING');
});

test('tacha datos personales y secretos', () => {
  const sucio = 'mail ana.lopez@correo.es dni 12345678Z iban ES9121000418450200051332 tarjeta 4111 1111 1111 1111 '
    + 'Authorization: Bearer abc.def.ghi password=hunter2 postgres://admin:s3cr3t\x40db/x sk' + '-abcdefghijklmnopqrstuv';
  const limpio = tachar(sucio);
  for (const d of ['ana.lopez', '12345678Z', 'ES9121', '4111', 'abc.def.ghi', 'hunter2', 's3cr3t', 'sk-abcdef']) {
    assert.ok(!limpio.includes(d), d);
  }
  assert.ok(limpio.includes(TACHADO));
  const o = tachar({ user: 'x', password: 'p', n: { apiKey: 'k', nota: 'ok' } });
  assert.deepStrictEqual([o.password, o.n.apiKey, o.n.nota], [TACHADO, TACHADO, 'ok']);
});

test('el log tacha el mensaje y los campos extra', () => {
  const lineas = [];
  crearLog((l) => lineas.push(l)).info('login de luz@x.com', { token: 'zzz999', nota: 'dni 12345678Z' });
  assert.ok(!/luz@x\.com|zzz999|12345678Z/.test(lineas[0]));
});
