r"""
TEST de movil_expo.py, de su enganche en qa.py y de las reglas MOVIL_* (24/12/2026). Las herramientas de Node son falsas: no instala
ni descarga nada. Uso: <PYTHON> test_movil_expo.py
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI / "n3"), str(AQUI), str(AQUI.parent / "seguridad" / "multilenguaje")]
import android as AN  # noqa: E402  (n3 y multilenguaje tienen cada uno su comun.py: primero este y luego se olvida)

del sys.modules["comun"]
sys.path[:] = [x for x in sys.path if x != str(AQUI / "n3")]
import comun as CM  # noqa: E402
import movil_expo as M  # noqa: E402
import qa as Q  # noqa: E402
import reglas_node as RN  # noqa: E402

TOTAL = FALLOS = 0


def comprueba(nombre: str, cond: bool, detalle="") -> None:
    global TOTAL, FALLOS
    TOTAL += 1
    FALLOS += not cond
    print(("OK  " if cond else "MAL ") + nombre + ("" if cond or detalle == "" else f" -> {detalle}"))


def pon(base: Path, archivos: dict) -> Path:
    for k, v in archivos.items():
        (base / k).parent.mkdir(parents=True, exist_ok=True)
        (base / k).write_text(v if isinstance(v, str) else json.dumps(v), encoding="utf-8")
    return base


def paquete(nombre: str, binario: str) -> dict:
    return {f"mobile/node_modules/{nombre}/package.json": {"bin": {binario: "bin/x.js"}}, f"mobile/node_modules/{nombre}/bin/x.js": ""}


BASE = {"package.json": {"name": "raiz"}, "mobile/package.json": {"dependencies": {"expo": "58", "react": "19", "react-native": "0.88"}},
        "mobile/tsconfig.json": "{}", "mobile/eslint.config.js": "", "mobile/src/a.tsx": "export const a = 1", "mobile/src/__tests__/a.test.tsx": "",
        **paquete("typescript", "tsc"), **paquete("eslint", "eslint"), **paquete("jest", "jest")}


def falso(tsc=(0, ""), lint=None, jest=None, rc_jest=0, cob=None, vistos=None):
    def correr(cmd, cwd, tope):
        if vistos is not None:
            vistos.append(cmd)
        if "typescript" in cmd[1]:
            return tsc
        if "eslint" in cmd[1]:
            return lint if isinstance(lint, tuple) else (0, json.dumps([{"filePath": "a.tsx", "errorCount": 0, "warningCount": 0, "messages": []}] if lint is None else lint))
        sal = Path(next(x for x in cmd if x.startswith("--outputFile=")).split("=", 1)[1])
        if jest is not False:
            sal.write_text(json.dumps(jest or {"numTotalTests": 3, "numFailedTests": 0}))
        if cob is not None:
            (sal.parent / "coverage-summary.json").write_text(json.dumps({"total": {"lines": {"pct": cob}}}))
        return rc_jest, "salida de jest"
    return correr


def front(t: Path) -> None:
    p = pon(t / "p", BASE)
    mob = p / "mobile"
    comprueba("encuentra el front dentro del monorepo y no la raiz", M.carpetas(p) == [mob], M.carpetas(p))

    def est(que, **k):
        extra = {x: k.pop(x) for x in ("tocados", "cobertura") if x in k}
        return next((f for f in M.revisar(mob, correr=falso(**k), node="node", **extra) if f["que"] == que), {}).get("estado")
    comprueba("todo bien: OK", M.resultado(M.revisar(mob, correr=falso(), node="node")) == "OK")
    comprueba("error de tipos: FALLA", est("tipos", tsc=(2, "src/a.tsx(1,2): error TS2322: no cuadra")) == "FALLA")
    comprueba("tsc se cuelga: INCOMPLETO, nunca OK", est("tipos", tsc=(None, "agoto")) == "INCOMPLETO")
    comprueba("error de lint: FALLA", est("lint", lint=[{"filePath": "a.tsx", "errorCount": 1, "warningCount": 0, "messages": [{"severity": 2, "ruleId": "x", "line": 1}]}]) == "FALLA")
    comprueba("lint sin archivos o ilegible: INCOMPLETO", est("lint", lint=[]) == "INCOMPLETO" and est("lint", lint=(2, "Oops")) == "INCOMPLETO")
    comprueba("test roto: FALLA", est("tests", jest={"numTotalTests": 3, "numFailedTests": 1}, rc_jest=1) == "FALLA")
    comprueba("jest acaba mal aunque no cuente fallos: FALLA", est("tests", jest={"numTotalTests": 3, "numFailedTests": 0}, rc_jest=1) == "FALLA")
    comprueba("jest no arranca: FALLA", est("tests", jest=False, rc_jest=1) == "FALLA")
    comprueba("cero tests ejecutados o todos saltados: INCOMPLETO", est("tests", jest={"numTotalTests": 0}) == "INCOMPLETO" and est("tests", jest={"numTotalTests": 2, "numPendingTests": 2}) == "INCOMPLETO")
    comprueba("cobertura por debajo FALLA, por encima OK, sin dato INCOMPLETO", [est("cobertura", cobertura=60, cob=c) for c in (42.3, 60, None)] == ["FALLA", "OK", "INCOMPLETO"])
    v = []
    M.revisar(mob, [mob / "src/a.tsx"], correr=falso(vistos=v), node="node")
    comprueba("con archivos tocados: solo sus tests", any("--findRelatedTests" in c for c in v))
    comprueba("no usa npx ni npm (podrian descargar)", all(c[0] == "node" and "npx" not in " ".join(c[:2]) for c in v))
    (mob / "src/__tests__/a.test.tsx").unlink()
    comprueba("front sin ningun test: INCOMPLETO", est("tests") == "INCOMPLETO")
    sin = pon(t / "sin", {"package.json": BASE["mobile/package.json"], "tsconfig.json": "{}"})
    comprueba("sin node_modules: INCOMPLETO y dice npm ci", M.revisar(sin, node="node")[0]["estado"] == "INCOMPLETO" and "npm ci" in M.revisar(sin, node="node")[0]["detalle"])
    comprueba("web normal: no es Expo", M.main([str(pon(t / "web", {"package.json": {"dependencies": {"react": "19", "vite": "7"}}}))]) == 3)

    # ---- enganche en qa.py
    comprueba("qa.py: Expo es 'expo' y no 'web'", Q.detectar_plataformas(p) == {"expo"}, Q.detectar_plataformas(p))
    comprueba("qa.py: una web con React sigue siendo 'web'", Q.detectar_plataformas(t / "web") == {"web"})
    real, EXPO = Q._run, Q.EXPO
    try:
        for nombre, tocado, tsc, espera in (("toca el front y esta bien", "mobile/src/a.tsx", (0, ""), (0, 3)), ("toca el front y no compila", "mobile/src/a.tsx", (2, "a.tsx(1,1): error TS1: x"), (1, 2)), ("solo toca el back", "backend/A.java", (0, ""), (0, 0))):
            pon(p, {"mobile/src/__tests__/a.test.tsx": "", "backend/A.java": ""})
            f = falso(tsc=tsc)
            Q._run = lambda cmd, cwd, tope, env=None, f=f: f(cmd, cwd, tope)
            r = Q.Res()
            Q.paso_expo(p, [p / tocado], r)
            comprueba(f"qa.py nivel 1: {nombre}", (len(r.errores), len(r.pasos)) == espera, (r.errores, r.pasos, r.incompleto))
    finally:
        Q._run, Q.EXPO = real, EXPO

    # ---- APK de Expo
    comprueba("APK: sin compilar lo dice", AN.elegir_apk(p, None, None)[0] is None)
    pon(p, {"mobile/android/app/build/outputs/apk/release/app-release.apk": "x"})
    comprueba("APK: lo encuentra donde lo deja Expo, dentro de mobile/", (AN.elegir_apk(p, None, None)[0] or Path()).name == "app-release.apk")


MALO = {
    "MOVIL_TOKEN_SIN_CIFRAR": ["await AsyncStorage.setItem('access_token', valor)", "AsyncStorage.setItem(CLAVE, JSON.stringify({ refreshToken }))", "storage_mmkv.set('jwt', x)",
                               "type S = { token: string }\nexport const s = create(persist(() => ({}), { name: 's', storage: createJSONStorage(() => AsyncStorage) }))"],
    "MOVIL_TOKEN_EN_LOG": ["console.log('sesion', accessToken)", "console.log(`clave ${password}`)", "console.error(config.headers.Authorization)"],
    "MOVIL_HTTP_SIN_CIFRAR": ["const u = 'http://api.ejemplo.es/v1'"],
    "MOVIL_WEBVIEW_ABIERTA": ["const w = <WebView originWhitelist={['*']} />", "const w = <WebView allowUniversalAccessFromFileURLs />"],
}
BUENO = ["await SecureStore.setItemAsync('access_token', valor)", "AsyncStorage.setItem('tema', 'oscuro')", "console.log('Token caducado, entra otra vez')", "console.log('coche', matricula)",
         "const u = 'http://10.0.2.2:8080'", "const u = 'http://192.168.1.5:8080'", "const u = 'https://api.ejemplo.es'", "// console.log(token)", "const w = <WebView originWhitelist={['https://ejemplo.es']} />",
         "type S = { tema: string }\nexport const s = create(persist(() => ({}), { name: 's', storage: createJSONStorage(() => AsyncStorage) }))"]


def reglas(t: Path) -> None:
    def mira(nombre, codigo, app="{}"):
        p = pon(t / nombre, {"package.json": {"dependencies": {"expo": "58"}}, "package-lock.json": "{}", "src/x.tsx": codigo, "app.json": app})
        pr = CM.Proyecto(p)
        RN.revisar(pr, {"node", "expo", "react-native"})
        return {h.regla for h in pr.hallazgos if h.regla.startswith("MOVIL_")}
    for regla, casos in MALO.items():
        for i, c in enumerate(casos):
            x = mira(f"{regla}{i}", c)
            comprueba(f"{regla}: {c[:60]!r}", x == {regla}, x)
    for i, c in enumerate(BUENO):
        x = mira(f"bien{i}", c)
        comprueba(f"sin falsa alarma: {c[:60]!r}", not x, x)
    comprueba("app.json que admite trafico sin cifrar", mira("cleartext", "", '{"expo": {"android": {"usesCleartextTraffic": true}}}') == {"MOVIL_HTTP_SIN_CIFRAR"})


def main() -> int:
    with tempfile.TemporaryDirectory() as t:
        front(Path(t).resolve())
        reglas(Path(t).resolve())
    print(f"{TOTAL - FALLOS}/{TOTAL} comprobaciones bien")
    return 1 if FALLOS else 0


if __name__ == "__main__":
    if sys.stdout:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
