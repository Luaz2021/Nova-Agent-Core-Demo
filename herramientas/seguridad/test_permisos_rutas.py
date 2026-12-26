r"""
TEST de permisos_rutas.py (22/12/2026). Apps trampa de Flask, FastAPI, Express, Next y Laravel: cada ruta lleva apuntado quien
deberia poder entrar y si tiene que saltar un aviso. Mide aciertos y falsas alarmas. Sin red; todo son textos de este archivo.
Uso: <PYTHON> test_permisos_rutas.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import permisos_rutas as P  # noqa: E402

TOTAL = FALLOS = 0


def comprueba(nombre: str, cond: bool, detalle: str = "") -> None:
    global TOTAL, FALLOS
    TOTAL += 1
    FALLOS += not cond
    print(("OK  " if cond else "MAL ") + nombre + ("" if cond or not detalle else f" -> {detalle}"))


def ext(rel: str) -> str:
    return "." + rel.rsplit(".", 1)[-1]


def analiza(archivos: dict[str, str]) -> dict:
    return P.analizar(sorted((r, ext(r), t) for r, t in archivos.items()))


# Cada app: archivos + {(metodo, ruta): (quien entra, gravedad del aviso o "")}
APPS: dict[str, tuple[dict[str, str], dict[tuple[str, str], tuple[str, str]]]] = {}

APPS["Flask"] = ({
    "app.py": '''
from flask import Flask, session, abort, request, jsonify, render_template
from seguridad import login_required, admin_required, falso_required
from pedidos import bp as pedidos_bp
from panel import panel
app = Flask(__name__)
app.register_blueprint(pedidos_bp, url_prefix="/pedidos")
app.register_blueprint(panel)

@app.route("/")
def inicio():
    return "hola"

@app.route("/login", methods=["GET", "POST"])
def login():
    return "entrar"

@app.route("/productos/<int:id>")
def producto(id):
    return jsonify(Producto.query.get_or_404(id))

@app.route("/usuarios/<int:id>")
def usuario(id):
    return jsonify(Usuario.query.get_or_404(id))

@app.route("/notas/<int:id>", methods=["DELETE"])
def borrar_nota(id):
    db.execute("DELETE FROM notas WHERE id = ?", (id,))
    return "", 204

@app.route("/facturas/<int:id>")
@login_required
def factura(id):
    return render_template("f.html", factura=Factura.query.get_or_404(id), user=current_user)

@app.route("/facturas/<int:id>/pdf")
@login_required
def factura_pdf(id):
    f = Factura.query.get_or_404(id)
    if f.user_id != current_user.id:
        abort(403)
    return f.pdf

@app.route("/mensajes/<int:id>")
@login_required
def mensaje(id):
    uid = session["uid"]
    return jsonify(Mensaje.query.filter_by(id=id, user_id=uid).first_or_404())

@login_required
@app.route("/perfil/editar", methods=["PUT"])
def editar_perfil():
    return "ok"

@app.route("/cuenta", methods=["PUT"])
@falso_required
def cuenta():
    return "ok"

@app.route("/admin/usuarios")
@admin_required
def admin_usuarios():
    return "lista"

@app.route("/admin/borrar/<int:id>", methods=["POST"])
@login_required
def admin_borrar(id):
    Usuario.query.filter_by(id=id).delete()
    return "ok"
''',
    "seguridad.py": '''
from functools import wraps
from flask import session, redirect, abort
def login_required(f):
    @wraps(f)
    def w(*a, **k):
        if "uid" not in session:
            return redirect("/login")
        return f(*a, **k)
    return w
def admin_required(f):
    @wraps(f)
    def w(*a, **k):
        if session.get("rol") != "admin":
            abort(403)
        return f(*a, **k)
    return w
def falso_required(f):
    @wraps(f)
    def w(*a, **k):
        print("auth pendiente")
        return f(*a, **k)
    return w
''',
    "pedidos.py": '''
from flask import Blueprint, session, abort
bp = Blueprint("pedidos", __name__)
@bp.before_request
def exigir_sesion():
    if not session.get("uid"):
        abort(401)
@bp.route("/<int:pedido_id>")
def ver(pedido_id):
    pedido = db.session.get(Pedido, pedido_id)
    return pedido.json()
@bp.route("/<int:pedido_id>/cancelar", methods=["POST"])
def cancelar(pedido_id):
    pedido = obtener_pedido(pedido_id, session["uid"])
    return pedido.json()
def obtener_pedido(pid, uid):
    return Pedido.query.filter_by(id=pid, user_id=uid).first_or_404()
''',
    "panel.py": '''
from flask import Blueprint
panel = Blueprint("panel", __name__, url_prefix="/admin")
@panel.get("/estadisticas")
def estadisticas():
    return "todo"
'''},
    {("GET", "/"): ("publica", ""), ("GET/POST", "/login"): ("publica", ""), ("GET", "/productos/<int:id>"): ("publica", ""),
     ("GET", "/usuarios/<int:id>"): ("publica", "ALTA"), ("DELETE", "/notas/<int:id>"): ("publica", "ALTA"),
     ("GET", "/facturas/<int:id>"): ("sesion", "ALTA"), ("GET", "/facturas/<int:id>/pdf"): ("dueno", ""), ("GET", "/mensajes/<int:id>"): ("dueno", ""),
     ("PUT", "/perfil/editar"): ("publica", "ALTA"), ("PUT", "/cuenta"): ("publica", "ALTA"), ("GET", "/admin/usuarios"): ("rol", ""),
     ("POST", "/admin/borrar/<int:id>"): ("sesion", "ALTA"), ("GET", "/pedidos/<int:pedido_id>"): ("sesion", "ALTA"),
     ("POST", "/pedidos/<int:pedido_id>/cancelar"): ("dueno", ""), ("GET", "/admin/estadisticas"): ("publica", "ALTA")})

APPS["Flask con guarda global"] = ({"app.py": '''
from flask import Flask, session, request, abort
app = Flask(__name__)
LIBRES = {"/", "/entrar", "salud"}
@app.before_request
def guardia():
    if request.path not in LIBRES and "uid" not in session:
        abort(401)
@app.get("/")
def inicio():
    return "hola"
@app.get("/ajustes")
def ajustes():
    return "mis ajustes"
@app.get("/citas/<int:id>")
def cita(id):
    return Cita.query.get(id)
@app.post("/citas")
def crear():
    return "ok"
'''}, {("GET", "/"): ("publica", ""), ("GET", "/ajustes"): ("sesion", ""), ("GET", "/citas/<int:id>"): ("sesion", "ALTA"), ("POST", "/citas"): ("sesion", "")})

APPS["FastAPI"] = ({
    "main.py": '''
from fastapi import FastAPI, Depends
from rutas import pedidos, admin
app = FastAPI()
app.include_router(pedidos.router, prefix="/api")
app.include_router(admin.router, prefix="/api/admin", dependencies=[Depends(admin.solo_admin)])
@app.get("/salud")
def salud():
    return {"ok": True}
@app.get("/pacientes/{paciente_id}")
async def paciente(paciente_id: int, db=Depends(get_db)):
    return db.get(Paciente, paciente_id)
''',
    "seguridad.py": '''
from typing import Annotated
from fastapi import Depends, HTTPException
def get_current_user(token: str = Depends(oauth2_scheme)):
    u = decode(token)
    if not u:
        raise HTTPException(401)
    return u
Actual = Annotated[User, Depends(get_current_user)]
''',
    "rutas/pedidos.py": '''
from fastapi import APIRouter, Depends, HTTPException
from seguridad import get_current_user, Actual
router = APIRouter(prefix="/pedidos")
@router.get("/{pedido_id}")
def ver(pedido_id: int, user=Depends(get_current_user), db=Depends(get_db)):
    return db.query(Pedido).filter(Pedido.id == pedido_id).first()
@router.get("/{pedido_id}/lineas")
def lineas(pedido_id: int, yo: Actual, db=Depends(get_db)):
    p = db.query(Pedido).filter(Pedido.id == pedido_id, Pedido.usuario_id == yo.id).first()
    if not p:
        raise HTTPException(404)
    return p.lineas
@router.delete("/{pedido_id}")
def borrar(pedido_id: int, db=Depends(get_db)):
    db.delete(db.get(Pedido, pedido_id))
@router.get("/")
def mios(yo: Actual):
    return yo.pedidos
''',
    "rutas/admin.py": '''
from fastapi import APIRouter, Depends, HTTPException
from seguridad import get_current_user
router = APIRouter()
def solo_admin(user=Depends(get_current_user)):
    if user.rol != "admin":
        raise HTTPException(403)
    return user
@router.delete("/usuarios/{usuario_id}")
def borrar(usuario_id: int, db=Depends(get_db)):
    db.delete(db.get(Usuario, usuario_id))
'''},
    {("GET", "/salud"): ("publica", ""), ("GET", "/pacientes/{paciente_id}"): ("publica", "ALTA"), ("GET", "/api/pedidos/{pedido_id}"): ("sesion", "ALTA"),
     ("GET", "/api/pedidos/{pedido_id}/lineas"): ("dueno", ""), ("DELETE", "/api/pedidos/{pedido_id}"): ("publica", "ALTA"),
     ("GET", "/api/pedidos"): ("sesion", ""), ("DELETE", "/api/admin/usuarios/{usuario_id}"): ("rol", "")})

APPS["Express"] = ({
    "server.js": '''
const express = require('express');
const session = require('express-session');
const { requireAuth, requireAdmin } = require('./middleware/auth');
const facturas = require('./routes/facturas');
const app = express();
app.use(express.json());
app.use(session({ secret: process.env.S }));
app.get('/', (req, res) => res.send('hola'));
app.get('/articulos/:id', async (req, res) => { res.json(await Articulo.findByPk(req.params.id)); });
app.post('/webhook/pago', firma, (req, res) => res.sendStatus(200));
// app.get('/comentada/:id', (req, res) => res.json(db[req.params.id]));
app.get('/clientes/:id', async (req, res) => {
  const c = await Cliente.findByPk(req.params.id);
  res.json(c);
});
app.use('/facturas', requireAuth, facturas);
app.use('/admin', requireAuth, requireAdmin);
app.get('/admin/panel', (req, res) => res.send('panel'));
app.route('/reservas/:id')
  .get(requireAuth, async (req, res) => {
    const reserva = await Reserva.findOne({
      where: { id: req.params.id, userId: req.user.id },
    });
    res.json(reserva);
  })
  .delete(requireAuth, async (req, res) => {
    await Reserva.destroy({ where: { id: req.params.id } });
    res.json({ borrada: req.params.id, por: req.user.id });
  });
app.put('/tareas/:id', async (req, res) => {
  await Tarea.update(req.body, { where: { id: req.params.id } });
  res.sendStatus(204);
});
app.listen(3000);
''',
    "middleware/auth.js": '''
function requireAuth(req, res, next) {
  if (!req.session.user) return res.status(401).json({ error: 'no' });
  req.user = req.session.user;
  next();
}
const requireAdmin = (req, res, next) => {
  if (req.user.role !== 'admin') return res.status(403).end();
  next();
};
module.exports = { requireAuth, requireAdmin };
''',
    "routes/facturas.js": '''
const router = require('express').Router();
const express = require('express');
const r = express.Router();
const ctrl = require('../controllers/facturas');
r.get('/:id', ctrl.ver);
r.get('/:id/pdf', ctrl.pdf);
r.get('/', async (req, res) => res.json(await Factura.findAll({ where: { userId: req.user.id } })));
module.exports = r;
''',
    "controllers/facturas.js": '''
exports.ver = async (req, res) => {
  const { id } = req.params;
  const factura = await db.query('SELECT * FROM facturas WHERE id = $1', [id]);
  res.json({ factura, usuario: req.user });
};
exports.pdf = async function (req, res) {
  const factura = await Factura.findByPk(req.params.id);
  if (!factura || factura.userId !== req.user.id) {
    return res.status(404).end();
  }
  res.send(factura.pdf);
};
''',
    "cliente/api.js": "import axios from 'axios';\nexport const f = () => api.get('/pedidos/1', opciones);\n"},
    {("GET", "/"): ("publica", ""), ("GET", "/articulos/:id"): ("publica", ""), ("POST", "/webhook/pago"): ("publica", ""),
     ("GET", "/clientes/:id"): ("publica", "ALTA"), ("GET", "/admin/panel"): ("rol", ""), ("GET", "/reservas/:id"): ("dueno", ""),
     ("DELETE", "/reservas/:id"): ("sesion", "ALTA"), ("PUT", "/tareas/:id"): ("publica", "ALTA"), ("GET", "/facturas/:id"): ("sesion", "ALTA"),
     ("GET", "/facturas/:id/pdf"): ("dueno", ""), ("GET", "/facturas"): ("sesion", "")})

APPS["Next"] = ({
    "middleware.ts": '''
import { NextResponse } from 'next/server';
export function middleware(req) {
  const token = req.cookies.get('session');
  if (!token) return NextResponse.redirect(new URL('/login', req.url));
  return NextResponse.next();
}
export const config = { matcher: ['/api/privado/:path*'] };
''',
    "app/api/privado/ajustes/route.ts": "export async function GET() { return Response.json({ tema: 'claro' }); }\n",
    "app/api/privado/chats/[id]/route.ts": '''
export async function GET(req: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const chat = await prisma.chat.findUnique({ where: { id } });
  return Response.json(chat);
}
''',
    "app/api/pedidos/[id]/route.ts": '''
import { auth } from '@/lib/auth';
export async function GET(req: Request, { params }: { params: Promise<{ id: string }> }) {
  const session = await auth();
  if (!session) return new Response('no', { status: 401 });
  const { id } = await params;
  const pedido = await prisma.pedido.findFirst({
    where: { id, userId: session.user.id },
  });
  return Response.json(pedido);
}
export async function DELETE(req: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  await prisma.pedido.delete({ where: { id } });
  return new Response(null, { status: 204 });
}
''',
    "app/(web)/api/productos/route.ts": "export const GET = async () => Response.json(await prisma.producto.findMany());\n",
    "pages/api/usuarios/[id].js": "export default async function handler(req, res) {\n  const { id } = req.query;\n  res.json(await db.usuario.findUnique({ where: { id } }));\n}\n",
    "app/api/auth/[...nextauth]/route.ts": "import { handlers } from '@/auth';\nexport const { GET, POST } = handlers;\n"},
    {("GET", "/api/privado/ajustes"): ("sesion", ""), ("GET", "/api/privado/chats/[id]"): ("sesion", "ALTA"), ("GET", "/api/pedidos/[id]"): ("dueno", ""),
     ("DELETE", "/api/pedidos/[id]"): ("publica", "ALTA"), ("GET", "/api/productos"): ("publica", ""), ("ANY", "/api/usuarios/[id]"): ("publica", "ALTA")})

APPS["Laravel"] = ({
    "routes/web.php": '''<?php
use App\\Http\\Controllers\\PedidoController;
Route::get('/', fn () => view('inicio'));
Route::get('/usuarios/{id}', [UsuarioController::class, 'show']);
Route::middleware(['auth'])->group(function () {
    Route::resource('pedidos', PedidoController::class)->only(['index', 'show', 'destroy']);
    Route::get('/facturas/{factura}', [FacturaController::class, 'show']);
    Route::prefix('admin')->middleware('role:admin')->group(function () {
        Route::delete('/usuarios/{id}', [UsuarioController::class, 'destroy']);
    });
});
Route::post('/tareas/{id}', [TareaController::class, 'update']);
''',
    "routes/api.php": "<?php\nRoute::middleware('auth:sanctum')->get('/yo', fn (Request $request) => $request->user());\nRoute::get('/productos/{id}', [ProductoController::class, 'show']);\n",
    "app/Http/Controllers/UsuarioController.php": "<?php\nclass UsuarioController {\n  public function show($id) { return User::findOrFail($id); }\n  public function destroy($id) { User::findOrFail($id)->delete(); }\n}\n",
    "app/Http/Controllers/PedidoController.php": '''<?php
class PedidoController {
  public function index(Request $request) { return $request->user()->pedidos; }
  public function show(Pedido $pedido) { $this->authorize('view', $pedido); return $pedido; }
  public function destroy($id) { Pedido::findOrFail($id)->delete(); }
}
''',
    "app/Http/Controllers/FacturaController.php": "<?php\nclass FacturaController {\n  public function show(Factura $factura) { return $factura; }\n}\n",
    "app/Http/Controllers/TareaController.php": "<?php\nclass TareaController {\n  public function update(Request $request, $id) { Tarea::findOrFail($id)->update($request->validated()); }\n}\n",
    "app/Http/Controllers/ProductoController.php": "<?php\nclass ProductoController {\n  public function show($id) { return Producto::findOrFail($id); }\n}\n"},
    {("GET", "/"): ("publica", ""), ("GET", "/usuarios/{id}"): ("publica", "ALTA"), ("GET", "/pedidos"): ("sesion", ""), ("GET", "/pedidos/{id}"): ("dueno", ""),
     ("DELETE", "/pedidos/{id}"): ("sesion", "ALTA"), ("GET", "/facturas/{factura}"): ("sesion", "ALTA"), ("DELETE", "/admin/usuarios/{id}"): ("rol", ""),
     ("POST", "/tareas/{id}"): ("publica", "ALTA"), ("GET", "/api/yo"): ("sesion", ""), ("GET", "/api/productos/{id}"): ("publica", "")})


# Segunda tanda: escrita DESPUES que las reglas, con otro estilo, para no medir solo lo que las reglas ya esperaban.
APPS["Express con clases (TypeScript)"] = ({
'src/app.ts': '''import express, { Router, Request, Response } from "express";
import userRoutes from "./modules/users/user.routes";
import { invoiceRouter } from "./modules/invoices/invoice.routes";
import { authenticate } from "./shared/authenticate";
const app = express();
const api = Router();
api.use("/users", userRoutes);
api.use("/invoices", authenticate, invoiceRouter);
app.use("/api/v1", api);
export default app;''',
'src/shared/authenticate.ts': '''import jwt from "jsonwebtoken";
export const authenticate = async (req: Request, res: Response, next: NextFunction): Promise<void> => {
  const header = req.headers.authorization;
  if (!header?.startsWith("Bearer ")) { next(new HttpError(401, "missing")); return; }
  try { req.user = jwt.verify(header.slice(7), config.secret) as Claims; next(); } catch (e) { next(new HttpError(401, "bad")); }
};
export function allow(...roles: string[]) {
  return (req: Request, res: Response, next: NextFunction) => {
    if (!roles.includes(req.user.role)) return res.status(403).json({});
    next();
  };
}''',
'src/modules/users/user.routes.ts': '''import { Router } from "express";
import { authenticate, allow } from "../../shared/authenticate";
import { UserController } from "./user.controller";
const router = Router();
const controller = new UserController();
router.get("/", authenticate, allow("admin"), controller.list);
router.get("/:userId", authenticate, controller.getOne);
router.patch("/:userId", authenticate, controller.update.bind(controller));
router.post("/", controller.create);
router.delete("/:userId", [authenticate, allow("admin")], controller.remove);
export default router;''',
'src/modules/users/user.controller.ts': '''export class UserController {
  async list(req: Request, res: Response) { res.json(await repo.find()); }
  async getOne(req: Request, res: Response) {
    const user = await this.service.findById(req.params.userId);
    if (!user) { res.status(404).json({ message: "nope" }); return; }
    res.json(user);
  }
  async update(req: Request, res: Response) {
    if (req.user.id !== req.params.userId && req.user.role !== "admin") {
      return res.status(403).json({});
    }
    res.json(await this.service.update(req.params.userId, req.body));
  }
  create = async (req: Request, res: Response) => { res.status(201).json(await repo.save(req.body)); };
  async remove(req: Request, res: Response) { await repo.delete(req.params.userId); res.sendStatus(204); }
}''',
'src/modules/invoices/invoice.routes.ts': '''import { Router } from "express";
export const invoiceRouter = Router();
invoiceRouter.get("/:id", async (req, res, next) => {
  try {
    const invoice = await service.getInvoice(req.params.id, req.user!.sub);
    return res.json(invoice);
  } catch (err) { return next(err); }
});
invoiceRouter.get("/:id/download", async (req, res, next) => {
  try {
    const invoice = await prisma.invoice.findUniqueOrThrow({ where: { id: Number(req.params.id) } });
    res.setHeader("Content-Disposition", `attachment; filename="${invoice.number}.pdf"`);
    createReadStream(invoice.path).pipe(res);
  } catch (err) { next(err); }
});'''},
    {("GET", "/api/v1/invoices/:id/download"): ("sesion", "ALTA"), ("GET", "/api/v1/users/:userId"): ("sesion", "ALTA"),
     ("PATCH", "/api/v1/users/:userId"): ("dueno", ""), ("POST", "/api/v1/users"): ("publica", "BAJA"), ("GET", "/api/v1/invoices/:id"): ("dueno", ""),
     ("GET", "/api/v1/users"): ("rol", ""), ("DELETE", "/api/v1/users/:userId"): ("rol", "")})

APPS["Next con envoltorio"] = ({
'src/app/api/teams/[teamId]/members/route.ts': '''import { getServerSession } from "next-auth";
export async function GET(_req: NextRequest, context: { params: Promise<{ teamId: string }> }) {
  const session = await getServerSession(authOptions);
  if (!session?.user?.id) { return NextResponse.json({ error: "Unauthorized" }, { status: 401 }); }
  const { teamId } = await context.params;
  const membership = await db.membership.findFirst({ where: { teamId, userId: session.user.id } });
  if (!membership) return NextResponse.json({ error: "Forbidden" }, { status: 403 });
  return NextResponse.json(await db.membership.findMany({ where: { teamId } }));
}
export async function DELETE(req: NextRequest, context: { params: Promise<{ teamId: string }> }) {
  const session = await getServerSession(authOptions);
  if (!session) return NextResponse.json({}, { status: 401 });
  const { teamId } = await context.params;
  const id = req.nextUrl.searchParams.get("memberId");
  await db.membership.delete({ where: { teamId, id } });
  return NextResponse.json({ ok: true, by: session.user.id });
}''',
'src/app/api/upload/route.ts': '''import { withUser } from "@/lib/with-user";
export const POST = withUser(async (req, user) => { const f = await req.formData(); await save(f, user.id); return Response.json({}); });''',
'src/lib/with-user.ts': '''export function withUser(handler) {
  return async (req, ctx) => {
    const user = await getUserFromCookie();
    if (!user) return new Response("Unauthorized", { status: 401 });
    return handler(req, user, ctx);
  };
}'''},
    {("DELETE", "/api/teams/[teamId]/members"): ("sesion", "ALTA"), ("POST", "/api/upload"): ("sesion", ""), ("GET", "/api/teams/[teamId]/members"): ("dueno", "")})

APPS["FastAPI con servicios"] = ({
'app/api/deps.py': '''from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
reusable = OAuth2PasswordBearer(tokenUrl="login")
def get_db(): yield 1
def usuario_logueado(db=Depends(get_db), token: str = Depends(reusable)):
    try:
        payload = jwt.decode(token, KEY, algorithms=["HS256"])
    except Exception:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN)
    return db.get(User, payload["sub"])
class RequireRole:
    def __init__(self, role): self.role = role
    def __call__(self, user=Depends(usuario_logueado)):
        if user.role != self.role: raise HTTPException(403)
        return user''',
'app/api/items.py': '''from fastapi import APIRouter, Depends, HTTPException
from app.api import deps
from app.services import docs as docs_service
router = APIRouter(prefix="/documentos", tags=["d"])
@router.get("/{doc_id}", response_model=Doc)
async def read(doc_id: int, db=Depends(deps.get_db), current=Depends(deps.usuario_logueado)):
    doc = await docs_service.obtener(db, doc_id)
    if doc is None:
        raise HTTPException(status_code=404)
    return doc
@router.put("/{doc_id}")
async def put(doc_id: int, body: DocIn, db=Depends(deps.get_db), current=Depends(deps.usuario_logueado)):
    doc = await docs_service.obtener(db, doc_id)
    if doc.owner_id != current.id:
        raise HTTPException(status_code=403)
    return await docs_service.guardar(db, doc, body)
@router.delete("/{doc_id}", dependencies=[Depends(deps.RequireRole("admin"))])
async def rm(doc_id: int, db=Depends(deps.get_db)):
    await docs_service.borrar(db, doc_id)
@router.post("/", status_code=201)
async def nuevo(body: DocIn, producto_id: int, current=Depends(deps.usuario_logueado)):
    return await docs_service.crear(body, current.id)''',
'app/services/docs.py': '''async def obtener(db, doc_id):
    return (await db.execute(select(Doc).where(Doc.id == doc_id))).scalar_one_or_none()
async def guardar(db, doc, body): ...
async def borrar(db, doc_id):
    await db.execute(delete(Doc).where(Doc.id == doc_id))''',
'app/main.py': '''from fastapi import FastAPI
from app.api.items import router as docs_router
def create_app():
    app = FastAPI()
    app.include_router(docs_router, prefix="/v1")
    return app
app = create_app()'''},
    {("GET", "/v1/documentos/{doc_id}"): ("sesion", "ALTA"), ("PUT", "/v1/documentos/{doc_id}"): ("dueno", ""),
     ("DELETE", "/v1/documentos/{doc_id}"): ("rol", ""), ("POST", "/v1/documentos"): ("sesion", "")})

APPS["Flask con fabrica"] = ({
'web/__init__.py': '''from flask import Flask
def create_app():
    app = Flask(__name__)
    from .citas import bp
    from . import auth
    app.register_blueprint(bp)
    app.register_blueprint(auth.bp, url_prefix="/cuenta")
    return app''',
'web/auth.py': '''import functools
from flask import Blueprint, g, redirect, url_for, session, request
bp = Blueprint("auth", __name__, url_prefix="/auth")
@bp.before_app_request
def cargar():
    uid = session.get("user_id")
    g.user = None if uid is None else get_db().execute("SELECT * FROM user WHERE id = ?", (uid,)).fetchone()
@bp.route("/login", methods=("GET", "POST"))
def login():
    if request.method == "POST":
        session["user_id"] = 1
        return redirect(url_for("index"))
    return "x"
def con_cuenta(view):
    @functools.wraps(view)
    def wrapped(**kw):
        if g.user is None:
            return redirect(url_for("auth.login"))
        return view(**kw)
    return wrapped''',
'web/citas.py': '''from flask import Blueprint, g, request, render_template
from werkzeug.exceptions import abort
from .auth import con_cuenta
bp = Blueprint("citas", __name__)
def coger(id, check_author=True):
    c = get_db().execute("SELECT * FROM cita WHERE id = ?", (id,)).fetchone()
    if c is None:
        abort(404)
    if check_author and c["author_id"] != g.user["id"]:
        abort(403)
    return c
@bp.route("/<int:id>/update", methods=("GET", "POST"))
@con_cuenta
def update(id):
    c = coger(id)
    return render_template("u.html", c=c)
@bp.route("/citas/<int:id>/nota", methods=["POST"])
@con_cuenta
def nota(id):
    get_db().execute("UPDATE cita SET nota = ? WHERE id = ?", (request.form["nota"], id))
    return "ok"
@bp.route("/citas/ver")
@con_cuenta
def ver():
    cita_id = request.args.get("cita_id", type=int)
    return Cita.query.get(cita_id).texto'''},
    {("POST", "/citas/<int:id>/nota"): ("sesion", "ALTA"), ("GET", "/citas/ver"): ("sesion", "MEDIA"), ("GET/POST", "/cuenta/login"): ("publica", ""),
     ("GET/POST", "/<int:id>/update"): ("dueno", "")})


APPS["aiohttp"] = ({
    "servidor/app.py": '''
from aiohttp import web
from servidor.libros import rutas as rutas_libros
from servidor.servicios import Prestamos, Socios
ABIERTAS = {"/", "/acceso", "/imagenes"}
def montar(prestamos: Prestamos, socios: Socios):
    @web.middleware
    async def portero(request, handler):
        abierta = request.path in ABIERTAS or request.path.startswith("/estatico/")
        if not abierta:
            socio = socios.comprobar_sesion(request.cookies.get("s"))
            if socio is None:
                return web.json_response({"error": "sin sesion"}, status=401)
            request["user"] = socio
        resp = await handler(request)
        if request.path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        return resp
    async def portada(request):
        return web.Response(text="hola")
    async def ver(request):
        return web.json_response(prestamos.buscar(request.match_info["prestamo_id"]))
    async def mio(request):
        return web.json_response(prestamos.buscar_mio(request.match_info["prestamo_id"], request["user"]))
    async def alta(request):
        datos = await request.json()
        return web.json_response(socios.alta(request["user"], datos["nombre"]))
    async def cancelar(request):
        datos = await leer_json(request, Cancelar)
        prestamos.cancelar(datos.prestamo_id)
        return web.json_response({})
    async def lista(request):
        return web.json_response(prestamos.lista(request["user"], request.query.get("socio_id")))
    app = web.Application(middlewares=[portero])
    app.router.add_get("/", portada)
    app.router.add_static("/estatico", "web")
    app.router.add_get("/api/prestamos/{prestamo_id}", ver)
    app.router.add_get("/api/mis-prestamos/{prestamo_id}", mio)
    app.router.add_route("GET", "/api/prestamos", lista)
    app.router.add_route("POST", "/api/socios", alta)
    app.add_routes([web.post("/api/cancelaciones", cancelar), web.get("/api/perfil", portada)])
    app.add_routes(rutas_libros)
    return app
''',
    "servidor/libros.py": '''
from aiohttp import web
rutas = web.RouteTableDef()
@rutas.get("/api/libros/{libro_id}")
async def libro(request):
    return web.json_response(LIBROS[request.match_info["libro_id"]])
@rutas.delete("/api/clientes/{cliente_id}")
async def borrar(request):
    await db.execute("DELETE FROM clientes WHERE id = $1", request.match_info["cliente_id"])
    return web.Response(status=204)
''',
    "servidor/servicios.py": '''
class Prestamos:
    def buscar(self, pid):
        return self.db.uno("SELECT * FROM prestamos WHERE id = ?", (pid,))
    def buscar_mio(self, pid, quien):
        return self.db.uno("SELECT * FROM prestamos WHERE id = ? AND socio = ?", (pid, quien["id"]))
    def cancelar(self, pid):
        self.db.execute("DELETE FROM prestamos WHERE id = ?", (pid,))
    def lista(self, quien, socio_id):
        if quien["rol"] != "jefe":
            return self.db.varios("SELECT * FROM prestamos WHERE socio = ?", (quien["id"],))
        return self.db.varios("SELECT * FROM prestamos WHERE socio = ?", (socio_id,))
class Socios:
    def solo_jefe(self, quien):
        if quien["rol"] != "jefe":
            raise Prohibido("no", 403)
    def alta(self, quien, nombre):
        self.solo_jefe(quien)
        return self.db.execute("INSERT INTO socios VALUES (?)", (nombre,))
'''},
    {("GET", "/"): ("publica", ""), ("GET", "/estatico/{archivo}"): ("publica", ""), ("GET", "/api/prestamos/{prestamo_id}"): ("sesion", "MEDIA"),
     ("GET", "/api/mis-prestamos/{prestamo_id}"): ("dueno", ""), ("GET", "/api/prestamos"): ("dueno", ""), ("POST", "/api/socios"): ("rol", ""),
     ("POST", "/api/cancelaciones"): ("sesion", "MEDIA"), ("GET", "/api/perfil"): ("sesion", ""), ("GET", "/api/libros/{libro_id}"): ("sesion", ""),
     ("DELETE", "/api/clientes/{cliente_id}"): ("sesion", "ALTA")})

APPS["aiohttp con subaplicacion"] = ({"main.py": '''
from aiohttp import web
@web.middleware
async def solo_panel(request, handler):
    if request.path.startswith("/panel"):
        if (await sacar_usuario(request)) is None or not request.get("user"):
            raise web.HTTPUnauthorized()
    return await handler(request)
async def hola(request):
    return web.Response(text="hola")
async def factura(request):
    return web.json_response(FACTURAS[request.match_info["id"]])
panel = web.Application()
panel.router.add_get("/ajustes", hola)
app = web.Application(middlewares=[solo_panel])
app.router.add_get("/", hola)
app.router.add_get("/facturas/{id}", factura)
app.add_subapp("/panel", panel)
web.run_app(app)
'''}, {("GET", "/"): ("publica", ""), ("GET", "/facturas/{id}"): ("publica", "ALTA"), ("GET", "/panel/ajustes"): ("sesion", "")})


def red_general() -> None:
    """Un servidor que no se entiende tiene que salir como NO PROBADO, sea el marco que sea."""
    casos = {
        "Tornado": {"a.py": "import tornado.web\nclass M(tornado.web.RequestHandler):\n    def get(self): pass\napp = tornado.web.Application([(r'/x', MainHandler)])\napp.listen(80)\n"},
        "Bottle": {"a.py": "from bottle import route, run\n@route('/x')\ndef x(): return 'a'\nrun(port=80)\n"},
        "Starlette": {"a.py": "from starlette.applications import Starlette\napp = Starlette(routes=[Route('/x', x)])\n"},
        "http.server de Python": {"a.py": "from http.server import *\nclass H(BaseHTTPRequestHandler):\n    def do_GET(self): pass\nHTTPServer(('', 80), H).serve_forever()\n"},
        "http de Node": {"a.js": "const http = require('http');\nhttp.createServer((req, res) => { if (req.url === '/x') res.end('a'); }).listen(80);\n"},
        "WSGI a pelo": {"a.py": "def aplicacion(environ, start_response):\n    return [b'a']\n"},
        "un marco inventado": {"a.py": "from marcoraro import App\napp = App()\n@app.ruta('/x')\ndef x(): return 'a'\n"},
        "otro marco inventado, en JS": {"a.js": "import { crea } from 'marcoraro';\nconst s = crea();\ns.route('/x', () => 1);\n"},
        "solo el arranque": {"main.py": "import uvicorn\nuvicorn.run('x:app')\n"}}
    for nombre, archivos in casos.items():
        an = analiza(archivos)
        md = P.tabla_md(an)
        comprueba(f"red general: {nombre} sale como NO PROBADO", bool(an["no_probado"] or any(f["acceso"] == "no probado" for f in an["filas"]))
                  and "ni nada con pinta" not in md and not any(f["acceso"] == "publica" for f in an["filas"]), str(an))
    mixto = analiza({**APPS["Flask con guarda global"][0], "viejo.py": casos["http.server de Python"]["a.py"]})
    comprueba("red general: un servidor sin entender al lado de uno entendido tambien sale", any("viejo.py" in x for x in mixto["no_probado"]), str(mixto["no_probado"]))
    ruido = {a: analiza(x[0])["no_probado"] for a, x in APPS.items()}
    comprueba("red general: no mete ruido en las apps que si se entienden", not any(ruido.values()), str({k: v for k, v in ruido.items() if v}))
    nada = analiza({"util.py": "import requests\ndef f():\n    return requests.get('/x')\n", "c.js": "fetch('/api/x').then(r => r.json());\n"})
    comprueba("red general: un proyecto sin servidor no se inventa uno, y avisa de que no ha visto rutas", not nada["no_probado"] and "NO VALE" in P.tabla_md(nada), str(nada))
    import tempfile
    with tempfile.TemporaryDirectory() as t:
        (Path(t) / "requirements.txt").write_text("requests==2.0\naiohttp>=3.9\n", encoding="utf-8")
        an = P.analizar([], Path(t))
        comprueba("red general: depender de un servidor web sin rutas a la vista tambien se dice", any("aiohttp" in x for x in an["no_probado"]), str(an))


def aiohttp_dudas() -> None:
    base = "from aiohttp import web\nasync def ver(request):\n    return web.json_response(P[request.match_info['id']])\n"
    f = analiza({"a.py": base + "from fuera import auth_middleware\napp = web.Application(middlewares=[auth_middleware])\napp.router.add_get('/pedidos/{id}', ver)\n"})["filas"][0]
    comprueba("aiohttp: middleware de sesion cuyo codigo no esta = no se sabe", (f["acceso"], f["sev"]) == ("no se sabe", "MEDIA"), str(f))
    f = analiza({"a.py": base + "app = web.Application()\napp.router.add_get('/pedidos/{id}', otro.sitio)\n"})["filas"][0]
    comprueba("aiohttp: manejador que no se encuentra = no se sabe", f["acceso"] == "no se sabe", str(f))
    f = analiza({"a.py": base + "app = web.Application()\napp.router.add_view('/pedidos/{id}', Vista)\n"})
    comprueba("aiohttp: vistas con clase = NO PROBADO", bool(f["no_probado"]), str(f))
    cab = ("from flask import Flask, session, request, abort\napp = Flask(__name__)\n@app.before_request\ndef g():\n    if request.path.startswith('/api/'):\n        request.x = 1\n"
           "    if 'uid' not in session:\n        abort(401)\n@app.get('/api/ajustes')\ndef a():\n    return 'x'\n")
    f = analiza({"a.py": cab})["filas"][0]
    comprueba("un if por ruta que solo prepara cosas no la deja como publica", f["acceso"] == "sesion", str(f))


def medir() -> None:
    malos = buenos = pillados = falsas = 0
    for app, (archivos, esperado) in APPS.items():
        an = analiza(archivos)
        vistas = {(f["met"], f["ruta"]): f for f in an["filas"]}
        comprueba(f"{app}: encuentra todas sus rutas y ninguna de mas", set(vistas) - {("ANY", "/api/auth/[...nextauth]")} == set(esperado),
                  f"faltan {set(esperado) - set(vistas)} sobran {set(vistas) - set(esperado)}")
        for clave, (acceso, sev) in esperado.items():
            f = vistas.get(clave, {"acceso": "(no vista)", "sev": "?", "donde": "", "nota": ""})
            comprueba(f"{app}: {clave[0]} {clave[1]} = {acceso}{' ' + sev if sev else ''}", (f["acceso"], f["sev"]) == (acceso, sev), f"{f['acceso']} {f['sev']} {f['donde']} {f['nota']}")
            grave = f["sev"] in ("ALTA", "CRITICA")
            malos, pillados = malos + (sev == "ALTA"), pillados + (sev == "ALTA" and grave)
            buenos, falsas = buenos + (not sev), falsas + bool(not sev and f["sev"] not in ("", "?"))
            if acceso != "publica":
                comprueba(f"{app}: {clave[0]} {clave[1]} dice donde se comprueba", ":" in f["donde"], f["donde"])
    print(f"MEDIDA: {pillados}/{malos} fallos sembrados encontrados · {falsas}/{buenos} falsas alarmas en rutas buenas")
    comprueba("medida: todos los fallos sembrados y ninguna falsa alarma", pillados == malos and falsas == 0)


def casos_sueltos() -> None:
    an = analiza({"urls.py": "from django.urls import path\nurlpatterns = [path('x/<int:id>', v)]\n", "a.ts": "@Controller('gatos')\nexport class G {}\n",
                  "f/index.js": "exports.cobrar = functions.https.onCall(async (d, c) => 1);\n"})
    comprueba("Django, NestJS y Firebase salen como NO PROBADO", all(any(x in y for y in an["no_probado"]) for x in ("Django", "NestJS", "Firebase")), str(an["no_probado"]))
    comprueba("la funcion de Firebase sigue en la tabla, como NO PROBADO", [f["acceso"] for f in an["filas"]] == ["no probado"], str(an["filas"]))
    md = P.tabla_md(an)
    comprueba("la tabla nunca dice OK de lo que no se ha mirado", "NO PROBADO" in md and " OK" not in md)

    roto = analiza({"app.py": "from flask import Flask\napp = Flask(__name__)\n@app.get('/x')\ndef x(:\n"})
    comprueba("un .py que no se puede leer se dice", any("sintaxis" in x for x in roto["no_probado"]))

    nada = analiza({"s.js": "const express=require('express');const app=express();\nfunction checkAuth(req,res,next){ next(); }\napp.delete('/notas/:id', checkAuth, (req,res)=>{ db.run('DELETE FROM n WHERE id=?', req.params.id); res.end(); });\n"})
    f = nada["filas"][0]
    comprueba("un middleware que no corta a nadie no cuenta como sesion", f["acceso"] == "publica" and f["sev"] == "ALTA" and "no corta" in f["nota"], str(f))

    tarde = analiza({"s.js": "const express=require('express');const app=express();\napp.get('/pedidos/:id', (req,res)=>{ res.json(db.get(req.params.id)); });\napp.use(requireAuth);\napp.get('/facturas', (req,res)=>res.json([]));\n"})
    a = {f["ruta"]: f["acceso"] for f in tarde["filas"]}
    comprueba("app.use(auth) solo protege lo que viene despues", a == {"/pedidos/:id": "publica", "/facturas": "sesion"}, str(a))

    perdida = analiza({"s.js": "const express=require('express');const app=express();\napp.get('/pedidos/:id', requireAuth, ctrl.ver);\napp.delete('/cosas/:id', otro.borrar);\n"})
    s = {f["ruta"]: (f["acceso"], f["sev"]) for f in perdida["filas"]}
    comprueba("si no encuentra el codigo no dice que esta bien ni grita ALTA", s == {"/pedidos/:id": ("sesion", "MEDIA"), "/cosas/:id": ("no se sabe", "MEDIA")}, str(s))

    rls = analiza({"app/api/citas/[id]/route.ts": "export async function GET(req, { params }) {\n  const { data: { user } } = await supabase.auth.getUser();\n  if (!user) return new Response('', { status: 401 });\n  const { id } = await params;\n"
                                                  "  const { data } = await supabase.from('citas').select('*').eq('id', id).single();\n  return Response.json(data);\n}\n"})["filas"][0]
    comprueba("Supabase con el cliente del usuario baja a MEDIA (puede cubrirlo RLS)", (rls["acceso"], rls["sev"], rls["rls"]) == ("sesion", "MEDIA", True), str(rls))

    c = P.candidatos(analiza(APPS["Flask"][0]))
    comprueba("los candidatos llevan CWE, archivo:linea y arreglo", c and all(x["cwe"].startswith("CWE-") and ":" in x["donde"] and x["arreglo"] for x in c))


if __name__ == "__main__":
    if sys.stdout:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    medir()
    casos_sueltos()
    red_general()
    aiohttp_dudas()
    print(f"{TOTAL - FALLOS}/{TOTAL} comprobaciones bien")
    raise SystemExit(1 if FALLOS else 0)
