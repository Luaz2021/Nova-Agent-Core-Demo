// PROYECTO SEMBRADO (fallos a proposito para probar nova_auditoria.py). NO usar como ejemplo.
const express = require('express');
const cors = require('cors');
const jwt = require('jsonwebtoken');
const multer = require('multer');
const _ = require('lodash');
const path = require('path');
const { User, KEY, config, db, makeSid } = require('./datos');
const app = express();

const OPENAI_KEY = 'CLAVE_DE_MENTIRA';   // viejo: secreto en el codigo

app.use(cors({ origin: true, credentials: true }));            // cors-credenciales (+ CORS abierto viejo)

app.get('/user', (req, res) => {
  db.query(`SELECT * FROM users WHERE id = ${req.params.id}`); // viejo: SQL con datos de la peticion
  eval(req.body.code);                                         // viejo: eval
});

app.post('/users', async (req, res) => {
  const u = await User.create(req.body);                       // mass-assign
  res.json(u);
});

app.get('/proxy', async (req, res) => {
  const r = await fetch(req.query.url);                        // ssrf
  res.send(await r.text());
});

app.get('/go', (req, res) => {
  res.redirect(req.query.next);                                // open-redirect
});

app.get('/files/:name', (req, res) => {
  res.sendFile(path.join(__dirname, 'files', req.params.name)); // path-traversal
});

app.get('/me', (req, res) => {
  const claims = jwt.decode(req.headers.authorization);        // jwt-decode
  res.json(claims);
});

app.get('/check', (req, res) => {
  const ok = jwt.verify(req.query.t, KEY, { algorithms: ['none', 'HS256'] }); // jwt-none
  res.json({ ok });
});

app.post('/login', (req, res) => {
  res.cookie('sid', makeSid(), {                               // cookie-flags (varias lineas, sin secure ni sameSite)
    httpOnly: true,
    maxAge: 3600000,
  });
  res.send('ok');
});

app.post('/settings', (req, res) => {
  _.merge(config, req.body);                                   // proto-pollution
  res.send('ok');
});

const upload = multer({ dest: 'uploads/' });                   // upload-sin-limites

app.post('/avatar', upload.single('f'), (req, res) => {
  const destino = path.join('uploads', req.file.originalname); // path-traversal (originalname)
  res.send(destino);
});

app.listen(3000);
