// PROYECTO LIMPIO: las mismas rutas que el sembrado, hechas bien. Nivel 2 debe dar 0 hallazgos.
const express = require('express');
const cors = require('cors');
const helmet = require('helmet');
const jwt = require('jsonwebtoken');
const multer = require('multer');
const _ = require('lodash');
const path = require('path');
const crypto = require('crypto');
const { User, config, db, makeSid } = require('./datos');
const app = express();
app.use(helmet());

const SECRETO = process.env.JWT_SECRET;
const SITIOS = { docs: 'https://docs.example.com', status: 'https://status.example.com' };

app.use(cors({ origin: ['https://app.example.com'], credentials: true }));

app.get('/user', (req, res) => {
  const { id } = req.params;
  db.query('SELECT * FROM users WHERE id = ?', [id]);
  res.send('ok');
});

app.post('/users', async (req, res) => {
  const u = await User.create({ name: req.body.name, email: req.body.email });
  res.json(u);
});

app.get('/proxy', async (req, res) => {
  const base = SITIOS[req.query.site];
  if (!base) return res.status(400).end();
  const r = await fetch(base);
  res.send(await r.text());
});

app.get('/go', (req, res) => {
  const siguiente = String(req.query.next || '/');
  const destino = siguiente.startsWith('/') && !siguiente.startsWith('//') ? siguiente : '/';
  res.redirect(destino);
});

app.get('/files/:name', (req, res) => {
  res.sendFile(path.join(__dirname, 'files', path.basename(req.params.name)));
});

app.get('/me', (req, res) => {
  const claims = jwt.verify(req.headers.authorization, SECRETO, { algorithms: ['HS256'], expiresIn: '1h' });
  res.json(claims);
});

app.post('/login', (req, res) => {
  res.cookie('sid', makeSid(), {
    httpOnly: true,
    secure: true,
    sameSite: 'lax',
    maxAge: 3600000,
  });
  res.send('ok');
});

app.post('/settings', (req, res) => {
  _.merge(config, _.pick(req.body, ['theme', 'lang']));
  res.send('ok');
});

const upload = multer({
  dest: 'uploads/',
  limits: { fileSize: 2 * 1024 * 1024, files: 1 },
  fileFilter: (req, file, cb) => cb(null, ['image/png', 'image/jpeg'].includes(file.mimetype)),
});

app.post('/avatar', upload.single('f'), (req, res) => {
  const destino = path.join('uploads', crypto.randomUUID() + path.extname(req.file.originalname));
  res.send(destino);
});

app.listen(3000);
