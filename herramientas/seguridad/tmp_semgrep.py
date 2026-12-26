"""22/12/2026: carpeta temporal de Semgrep, una sola para nova_seguridad, revisor_construccion y multilenguaje."""
from __future__ import annotations

import hashlib
import os
import re
import tempfile
from pathlib import Path


def tmp_semgrep_por_defecto() -> Path:
    """Temporal de Semgrep SIN espacios ni ruta corta 8.3. 22/12: semgrep-core 1.187 falla ("missing output") tanto con
    espacios como con `ANAMAR~1`. Si %TEMP% es una ruta limpia, se usa; si no, carpeta privada (solo este usuario) en ProgramData."""
    try:
        base = Path(tempfile.gettempdir())
        if not re.search(r"[ ~]", str(base)):
            d = base / "nova_semgrep_tmp"
            d.mkdir(parents=True, exist_ok=True)
            return d
        if os.name != "nt":  # macOS y Linux: /tmp nunca lleva espacios
            return Path(tempfile.mkdtemp(prefix="nova_semgrep_", dir="/tmp"))
        marca = hashlib.sha256(str(Path.home()).lower().encode("utf-8")).hexdigest()[:10]
        d = Path(os.environ.get("PROGRAMDATA") or "C:/ProgramData") / f"nova_semgrep_{marca}"
        if not d.is_dir():
            os.mkdir(d, 0o700)  # en Windows, Python 3.13+ lo traduce a permisos solo para este usuario y administradores
        return d
    except OSError:
        return Path("C:/Users/Public/nova_semgrep_tmp" if os.name == "nt" else "/tmp/nova_semgrep_tmp")
