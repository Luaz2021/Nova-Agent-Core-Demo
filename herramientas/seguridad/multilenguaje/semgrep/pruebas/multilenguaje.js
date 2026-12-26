function a(x, req) {
  // ruleid: nova-js-eval
  eval(req.query.expr);
  // ok: nova-js-eval
  eval("1 + 1");
  // ruleid: nova-js-tls-off
  const o = { rejectUnauthorized: false };
  // ok: nova-js-tls-off
  const p = { rejectUnauthorized: true };
  // ruleid: nova-js-electron-nodeintegration
  const w = { nodeIntegration: true };
  // ok: nova-js-electron-nodeintegration
  const v = { nodeIntegration: false };
}
