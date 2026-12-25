# -*- coding: utf-8 -*-
"""Suite generica pytest + httpx para los endpoints declarados en qa.json. La lanza endpoints.py; no se usa suelta.

Lee su configuracion de un JSON cuya ruta esta en la variable QA_N3_CFG (sin secretos) y los tokens de las variables
QA_N3_TOK_<ROL>. Cada comprobacion deja una linea en el archivo de hallazgos (cfg["hallazgos"]) para que endpoints.py
arme el informe por id de la lista api_backend; los FALLA ademas hacen fallar el test (junit).
Orden fijo y sin azar: lo que se envia es siempre lo mismo.
"""
import json
import os
import re
import time

import httpx
import pytest

CFG = json.load(open(os.environ["QA_N3_CFG"], encoding="utf-8"))
BASE = CFG["base"].rstrip("/")
LOCAL = bool(CFG["local"])
ENDP = CFG["endpoints"]
PRIV = set(CFG.get("privadas") or [])
ANON = ("anonimo", "publico", "")
ESCRIBEN = ("POST", "PUT", "PATCH", "DELETE")
ORIGEN_HOSTIL = "http://otro-origen.invalid"
TIMEOUT = float(CFG.get("timeout", 15))
TRANSPORTE = ("ReadError", "WriteError", "RemoteProtocolError")


def _env(rol):
    return os.environ.get("QA_N3_TOK_" + re.sub(r"\W", "_", str(rol)).upper())


def rec(id_, res, que, **kw):
    """res: ok | falla | aviso | nocubierto | tiempo."""
    with open(CFG["hallazgos"], "a", encoding="utf-8") as f:
        f.write(json.dumps({"id": id_, "res": res, "que": que, **kw}, ensure_ascii=False) + "\n")


def chk(id_, ok, que_falla, que_ok="", **kw):
    if ok:
        rec(id_, "ok", que_ok or "ok", **kw)
    else:
        rec(id_, "falla", que_falla, **kw)
        pytest.fail(f"{id_}: {que_falla}")


def etq(e):
    return f"{e['metodo']} {e['ruta']}"


def roles_de(e):
    return e.get("roles") or ["anonimo"]


def esperados(e):
    v = e.get("espera", 200)
    return [int(x) for x in (v if isinstance(v, list) else [v])]


def es_privada(e):
    return not any(r in ANON for r in roles_de(e)) or e["ruta"].split("?")[0] in PRIV


def rol_probar(e):
    """Primer rol con token entre los del endpoint (o anonimo si lo admite); None si no hay."""
    for r in roles_de(e):
        if r in ANON or _env(r):
            return r
    return None


def cabeceras(rol, extra=None):
    h = dict(extra or {})
    if rol not in ANON and _env(rol):
        h["Authorization"] = "Bearer " + _env(rol)
    return h


_cli = None


def cliente():
    global _cli
    if _cli is None:
        _cli = httpx.Client(base_url=BASE, timeout=TIMEOUT, follow_redirects=False)
    return _cli


def llamar(e, headers=None, cuerpo="__valido__", raw=None, metodo=None, sin_cuerpo=False):
    """(respuesta|None, ms, error). cuerpo='__valido__' usa el cuerpo declarado del endpoint."""
    m = (metodo or e["metodo"]).upper()
    h = dict(headers or {})
    kw = {}
    if raw is not None:
        h.setdefault("Content-Type", "application/json")
        kw["content"] = raw
    elif not sin_cuerpo:
        c = e.get("cuerpo") if cuerpo == "__valido__" else cuerpo
        if c is not None and m in ESCRIBEN:
            kw["json"] = c
    t0 = time.perf_counter()
    try:
        r = cliente().request(m, e["ruta"], headers=h, **kw)
    except httpx.HTTPError as ex:
        return None, (time.perf_counter() - t0) * 1000, ex.__class__.__name__
    return r, (time.perf_counter() - t0) * 1000, None


def bloqueado_remoto(e):
    return (not LOCAL) and e["metodo"] in ESCRIBEN


def respuesta_util(id_, e, r, err, que, **kw):
    """Comprueba que hubo respuesta y que no fue 429 (rate limit: la prueba no concluye). Devuelve r o salta."""
    if err:
        chk(id_, False, f"{etq(e)} {que}: sin respuesta ({err})", endpoint=etq(e), **kw)
    if r.status_code == 429:
        rec(id_, "nocubierto", f"{etq(e)} {que}: el servidor respondio 429 (rate limit); prueba no concluyente", endpoint=etq(e), **kw)
        pytest.skip("429")
    return r


def clase(c):
    return "5xx" if c >= 500 else "2xx" if 200 <= c < 300 else "4xx" if 400 <= c < 500 else "otro"


# ------------------------------------------------------------------ (a) respuesta esperada, nunca 5xx, JSON valido
CASOS_A = [(e, r) for e in ENDP for r in roles_de(e)]


@pytest.mark.parametrize("e,rol", CASOS_A, ids=[f"{etq(e)}|{r}" for e, r in CASOS_A])
def test_a_respuesta(e, rol):
    if bloqueado_remoto(e):
        rec("API-02", "nocubierto", f"{etq(e)}: escribe y el servidor no es local; no se llama", endpoint=etq(e))
        pytest.skip("remoto")
    if rol not in ANON and not _env(rol):
        rec("API-02", "nocubierto", f"{etq(e)} como {rol}: sin token para ese rol", endpoint=etq(e), rol=rol)
        pytest.skip("sin token")
    r, ms, err = llamar(e, cabeceras(rol))
    r = respuesta_util("API-02", e, r, err, f"como {rol}", rol=rol)
    rec("tiempo", "tiempo", etq(e), endpoint=etq(e), rol=rol, ms=round(ms, 1), codigo=r.status_code)
    chk("API-02", r.status_code < 500 and r.status_code in esperados(e),
        f"{etq(e)} como {rol}: dio {r.status_code}, se esperaba {'/'.join(map(str, esperados(e)))}"
        + (" (error del servidor)" if r.status_code >= 500 else ""),
        endpoint=etq(e), rol=rol, codigo=r.status_code)
    if "json" in r.headers.get("content-type", "").lower() and r.content:
        try:
            r.json()
            rec("API-07", "ok", f"{etq(e)} como {rol}: JSON valido", endpoint=etq(e))
        except ValueError:
            chk("API-07", False, f"{etq(e)} como {rol}: dice ser JSON pero el cuerpo no se puede leer", endpoint=etq(e))


# ------------------------------------------------------------------ (b) sin token en ruta privada
PRIVADAS = [e for e in ENDP if es_privada(e)]


@pytest.mark.parametrize("e", PRIVADAS, ids=[etq(e) for e in PRIVADAS])
def test_b_sin_token(e):
    if bloqueado_remoto(e):
        rec("API-09", "nocubierto", f"{etq(e)}: escribe y el servidor no es local", endpoint=etq(e))
        pytest.skip("remoto")
    r, _, err = llamar(e, {})
    r = respuesta_util("API-09", e, r, err, "sin token")
    chk("API-09", r.status_code in (401, 403),
        f"{etq(e)} es privada y SIN token respondio {r.status_code} (debia ser 401/403)", que_ok=f"{etq(e)} sin token -> {r.status_code}",
        endpoint=etq(e), codigo=r.status_code)


# ------------------------------------------------------------------ (c) token manipulado y token basura
def manipular(tok):
    cs = list(tok)
    for i in {0, len(cs) // 2, len(cs) - 1}:
        cs[i] = "A" if cs[i] != "A" else "B"
    return "".join(cs)


CASOS_C = [(e, v) for e in PRIVADAS for v in ("manipulado", "basura")]


@pytest.mark.parametrize("e,var", CASOS_C, ids=[f"{etq(e)}|{v}" for e, v in CASOS_C])
def test_c_token_malo(e, var):
    if bloqueado_remoto(e):
        rec("API-09", "nocubierto", f"{etq(e)}: escribe y el servidor no es local", endpoint=etq(e))
        pytest.skip("remoto")
    rol = next((r for r in roles_de(e) if r not in ANON and _env(r)), None)
    if var == "manipulado" and rol is None:
        rec("API-09", "nocubierto", f"{etq(e)}: sin token real que manipular", endpoint=etq(e))
        pytest.skip("sin token")
    tok = manipular(_env(rol)) if var == "manipulado" else "token-basura-qa-0000"
    r, _, err = llamar(e, {"Authorization": "Bearer " + tok})
    r = respuesta_util("API-09", e, r, err, f"con token {var}")
    chk("API-09", r.status_code in (401, 403),
        f"{etq(e)} con token {var} respondio {r.status_code} (debia ser 401/403)", que_ok=f"{etq(e)} token {var} -> {r.status_code}",
        endpoint=etq(e), codigo=r.status_code)


# ------------------------------------------------------------------ (e) autorizacion por rol
ROLES_TOKEN = sorted({r for e in ENDP for r in roles_de(e) if r not in ANON and _env(r)}
                     | {r for r in CFG.get("roles_cuentas", []) if _env(r)})
CASOS_E = [(e, r) for e in ENDP if es_privada(e) and e.get("autorizacion", True) and not any(x in ANON for x in roles_de(e))
           for r in ROLES_TOKEN if r not in roles_de(e)]


@pytest.mark.parametrize("e,rol", CASOS_E, ids=[f"{etq(e)}|{r}" for e, r in CASOS_E])
def test_e_autorizacion(e, rol):
    if bloqueado_remoto(e):
        pytest.skip("remoto")
    r, _, err = llamar(e, cabeceras(rol))
    r = respuesta_util("API-10", e, r, err, f"como {rol}", rol=rol)
    chk("API-10", r.status_code in (401, 403),
        f"{etq(e)} solo esta declarado para {'/'.join(roles_de(e))} y el rol {rol} recibio {r.status_code} (debia ser 401/403)",
        que_ok=f"{etq(e)} como {rol} -> {r.status_code}", endpoint=etq(e), rol=rol, codigo=r.status_code)


# ------------------------------------------------------------------ (g) doble envio (despues de (a): el estado ya existe)
CASOS_G = [e for e in ENDP if e["metodo"] == "POST" and isinstance(e.get("cuerpo"), dict) and any(200 <= c < 300 for c in esperados(e))]


@pytest.mark.parametrize("e", CASOS_G, ids=[etq(e) for e in CASOS_G])
def test_g_doble_envio(e):
    if not LOCAL:
        rec("API-13", "nocubierto", f"{etq(e)}: escribe y el servidor no es local", endpoint=etq(e))
        pytest.skip("remoto")
    rol = rol_probar(e)
    if rol is None:
        rec("API-13", "nocubierto", f"{etq(e)}: ningun rol con token", endpoint=etq(e))
        pytest.skip("sin token")
    r1, _, e1 = llamar(e, cabeceras(rol))
    r2, _, e2 = llamar(e, cabeceras(rol))
    if e1 or e2:
        chk("API-13", False, f"{etq(e)}: sin respuesta en el doble envio ({e1 or e2})", endpoint=etq(e))
    if 429 in (r1.status_code, r2.status_code):
        rec("API-13", "nocubierto", f"{etq(e)}: 429 en el doble envio; no concluyente", endpoint=etq(e))
        pytest.skip("429")
    c1, c2 = r1.status_code, r2.status_code
    if clase(c1) == "5xx" or clase(c2) == "5xx":
        chk("API-13", False, f"{etq(e)}: el doble envio dio {c1} y {c2} (error del servidor)", endpoint=etq(e))
    if not (200 <= c1 < 300):
        rec("API-13", "nocubierto", f"{etq(e)}: el primer envio dio {c1} (el cuerpo ya estaba usado); no concluyente", endpoint=etq(e))
    elif 200 <= c2 < 300:
        rec("API-13", "aviso", f"{etq(e)}: el mismo cuerpo enviado dos veces dio {c1} y {c2}: posible registro duplicado, revisar a mano",
            endpoint=etq(e))
    else:
        rec("API-13", "ok", f"{etq(e)}: segundo envio idéntico rechazado ({c2})", endpoint=etq(e))


# ------------------------------------------------------------------ (d) entradas malas
def variantes(cuerpo):
    """[(nombre, tipo, ('nobody',)|('json', obj)|('raw', bytes))] siempre en el mismo orden."""
    v = [("sin cuerpo", "estructura", ("nobody",)),
         ("cuerpo {}", "vacio", ("json", {})),
         ("null", "estructura", ("raw", b"null")),
         ("JSON roto", "roto", ("raw", b'{"a": ')),
         ("lista en vez de objeto", "estructura", ("json", [cuerpo]))]
    for campo, val in cuerpo.items():
        def con(x, c=campo):
            d = dict(cuerpo)
            d[c] = x
            return ("json", d)
        if isinstance(val, str):
            v += [(f"{campo}=100000 caracteres", "largo", con("A" * 100000)),
                  (f"{campo}=emoji", "texto", con("\U0001F600 reserva \U0001F389")),
                  (f"{campo}=ñandú", "texto", con("ñandú Ñ")),
                  (f"{campo}=numero", "tipo", con(12345))]
        elif isinstance(val, bool):
            v += [(f"{campo}=texto", "tipo", con("si"))]
        elif isinstance(val, (int, float)):
            v.append((f"{campo}=negativo", "numero", con(-1)))
            if isinstance(val, int):
                v.append((f"{campo}=decimal", "numero", con(1.5)))
            v.append((f"{campo}=texto", "tipo", con("abc")))
        else:
            v += [(f"{campo}=texto", "tipo", con("texto"))]
        v.append((f"{campo}=null", "nulo", con(None)))
        d = {k: x for k, x in cuerpo.items() if k != campo}
        v.append((f"sin {campo}", "quitado", ("json", d)))
    return v


CASOS_D = [(e, n, t, p) for e in ENDP if e["metodo"] in ("POST", "PUT", "PATCH") and isinstance(e.get("cuerpo"), dict)
           for n, t, p in variantes(e["cuerpo"])]


@pytest.mark.parametrize("e,nombre,tipo,payload", CASOS_D, ids=[f"{etq(e)}|{n}" for e, n, _, _ in CASOS_D])
def test_d_entrada_mala(e, nombre, tipo, payload):
    if not LOCAL:
        rec("API-11", "nocubierto", f"{etq(e)}: escribe y el servidor no es local", endpoint=etq(e))
        pytest.skip("remoto")
    rol = rol_probar(e)
    if rol is None:
        rec("API-11", "nocubierto", f"{etq(e)}: ningun rol con token", endpoint=etq(e))
        pytest.skip("sin token")
    h = cabeceras(rol)

    def enviar():
        if payload[0] == "nobody":
            return llamar(e, h, sin_cuerpo=True)
        if payload[0] == "raw":
            return llamar(e, h, raw=payload[1])
        return llamar(e, h, cuerpo=payload[1])

    r, _, err = enviar()
    id_ = "API-12" if tipo == "quitado" else "API-11"
    if err in TRANSPORTE and tipo == "largo":
        # un servidor que rechaza el cuerpo enorme sin leerlo puede cortar la conexion antes de que el cliente lea el 4xx
        r, _, err = enviar()
        if err in TRANSPORTE:
            rec(id_, "aviso", f"{etq(e)} [{nombre}]: el servidor cerro la conexion ({err}) en vez de contestar un 4xx; "
                f"suele pasar si rechaza el cuerpo sin leerlo", endpoint=etq(e), variante=nombre)
            return
    r = respuesta_util(id_, e, r, err, f"[{nombre}]")
    c = r.status_code
    k = clase(c)
    donde = dict(endpoint=etq(e), variante=nombre, codigo=c)
    if k == "5xx":
        chk(id_, False, f"{etq(e)} [{nombre}]: respondio {c} (error del servidor); la entrada del usuario nunca debe dar 500", **donde)
    if tipo == "roto" and k == "2xx":
        chk(id_, False, f"{etq(e)} [{nombre}]: acepto un JSON roto con {c}", **donde)
    if k == "2xx" and tipo in ("largo", "numero", "tipo", "vacio", "estructura"):
        rec(id_, "aviso", f"{etq(e)} [{nombre}]: se acepto con {c} (se esperaba rechazo 4xx)", **donde)
    else:
        rec(id_, "ok", f"{etq(e)} [{nombre}] -> {c}", **donde)


# ------------------------------------------------------------------ (f) CORS
def _cors_mal(h):
    acao = h.get("access-control-allow-origin", "")
    acac = h.get("access-control-allow-credentials", "").lower() == "true"
    if acao == "*" and acac:
        return "fallo", "Access-Control-Allow-Origin * junto con Allow-Credentials true"
    if acao == ORIGEN_HOSTIL and acac:
        return "fallo", f"refleja cualquier origen ({ORIGEN_HOSTIL}) con Allow-Credentials true"
    if acao == ORIGEN_HOSTIL:
        return "aviso", f"refleja cualquier origen ({ORIGEN_HOSTIL}) sin credenciales"
    return None, ""


RUTAS_CORS = list(dict.fromkeys(e["ruta"].split("?")[0] for e in ENDP))[:10]
CASOS_F = [(r, m) for r in RUTAS_CORS for m in ("OPTIONS", "GET")]


@pytest.mark.parametrize("ruta,metodo", CASOS_F, ids=[f"{m} {r}" for r, m in CASOS_F])
def test_f_cors(ruta, metodo):
    e = next(x for x in ENDP if x["ruta"].split("?")[0] == ruta)
    h = {"Origin": ORIGEN_HOSTIL}
    if metodo == "OPTIONS":
        h.update({"Access-Control-Request-Method": e["metodo"], "Access-Control-Request-Headers": "authorization,content-type"})
    else:
        rol = rol_probar(e)
        if rol is None:
            rec("API-18", "nocubierto", f"{ruta}: ningun rol con token para la peticion real", endpoint=ruta)
            pytest.skip("sin token")
        h = cabeceras(rol, h)
    r, _, err = llamar({"metodo": metodo, "ruta": ruta}, h, sin_cuerpo=True, metodo=metodo)
    if err:
        chk("API-18", False, f"{metodo} {ruta} con Origin ajeno: sin respuesta ({err})", endpoint=ruta)
    estado, que = _cors_mal({k.lower(): v for k, v in r.headers.items()})
    if estado == "fallo":
        chk("API-18", False, f"{metodo} {ruta}: {que}", endpoint=ruta)
    elif estado == "aviso":
        rec("API-18", "aviso", f"{metodo} {ruta}: {que}", endpoint=ruta)
    else:
        rec("API-18", "ok", f"{metodo} {ruta}: sin CORS peligroso", endpoint=ruta)
