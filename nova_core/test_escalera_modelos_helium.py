"""19/12 (Claude): escalera del usuario (Hydrogen/Helium/Neon/Carbon) en nova_escalera._peldano_de_llamada y nova_cupo.familia.
Ejecutar: python test_escalera_modelos_helium.py   (codigo 0 si todo OK)"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nova_cupo as nc  # noqa: E402
import nova_escalera as ne  # noqa: E402

total = ok = 0


def check(nombre, cond, extra=""):
    global total, ok
    total += 1
    ok += bool(cond)
    print(("OK  " if cond else "MAL "), nombre, "" if cond else f"| {extra}")


def pel(modelo, **mas):
    return ne._peldano_de_llamada("invoke_subagent", {"TypeName": "programador", "Model": modelo, **mas})


for modelo, esperado in [
    ("Gemini Helium (Medium)", "flash"), ("Gemini Helium (Low)", "flash"), ("Gemini Helium (High)", "pro"),
    ("Gemini Hydrogen (Low)", "flash"), ("Gemini Hydrogen (High)", "flash"), ("gemini-4-hydrogen-xhigh", "pro"),
    ("Gemini 4 Neon (Medium)", "ventana"), ("Gemini 4 Neon (High)", "ventana"), ("Gemini 4 Carbon (High)", "carbon"),
    ("flash_lite", "flash"), ("gemini-3.5-flash-lite", ""), ("inherit", ""), ("", ""), ("Claude Sonnet", ""),
    ("flash", "flash"), ("pro", "pro"),
]:
    check(f"Model {modelo!r} -> {esperado!r}", pel(modelo) == esperado, pel(modelo))
check("JSON-texto como en los transcripts reales ('\"Gemini Helium (Medium)\"')", pel('"Gemini Helium (Medium)"') == "flash")
check("sin Model: igual que antes ('')", ne._peldano_de_llamada("invoke_subagent", {"TypeName": "lector"}) == "")
check("TypeName pro sigue mandando", ne._peldano_de_llamada("invoke_subagent", {"TypeName": "pro", "Model": "Gemini Neon"}) == "pro")
check("no afecta a otras herramientas", ne._peldano_de_llamada("run_command", {"Model": "Neon"}) == "")
check("rangos: neon pesa mas que helium medium", ne._RANGO[pel("Gemini 4 Neon (High)")] > ne._RANGO[pel("Gemini Helium (Medium)")])

check("cupo: helium -> bolsa gemini (familia gemini)", nc.familia("Gemini Helium (Medium)") == "gemini" and nc.familia("gemini-4-helium-high") == "gemini")
check("cupo: helium peso 1 en bolsa gemini", nc.PESO["gemini"] == 1 and nc.BOLSA["gemini"] == "gemini")
check("cupo: neon/carbon siguen pesados", nc.familia("Gemini 4 Neon (High)") == "pesado" and nc.familia("gemini-4-carbon") == "pesado")
check("cupo: hydrogen y claude sin cambios", nc.familia("gemini-4-hydrogen-low") == "gemini" and nc.familia("claude-opus-5-5") == "claude_opus")

print(f"\n{ok}/{total} OK")
sys.exit(0 if ok == total else 1)
