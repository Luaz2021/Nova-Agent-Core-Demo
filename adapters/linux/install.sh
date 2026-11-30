#!/usr/bin/env sh
# ==============================================================================
# INSTALADOR INTERACTIVO DE NOVA AGENT - LINUX Y MACOS (SH) (la version sale de manifest_master.json)
# Zero-Tokens | Escaner de Hardware | IA local opcional (Ollama) | Reglas automaticas (hooks)
# Creado por Saul Alexander Martinez Rivas (@Luaz2021)
# (adapters/linux/install.sh y adapters/macos/install.sh son el mismo script)
# ==============================================================================
set -e

if [ "$(id -u)" -eq 0 ]; then
    echo "[ERROR] No ejecutes este instalador con sudo. Corre como usuario normal."
    exit 1
fi

OS_NAME="$(uname -s)"
case "$OS_NAME" in
    Darwin*) SO="macOS" ;;
    *) SO="Linux" ;;
esac

# ---------------------------------------------------------------- 0. Requisitos: Python >= 3.10
PY=""
for cand in python3 python; do
    if command -v "$cand" >/dev/null 2>&1 && "$cand" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
        PY="$(command -v "$cand")"
        break
    fi
done
if [ -z "$PY" ]; then
    echo "[ERROR] Nova necesita Python 3.10 o superior y no lo encuentro."
    if [ "$SO" = "macOS" ]; then
        echo "        Instalalo con:  brew install python   (o desde https://www.python.org/downloads/)"
    else
        echo "        Instalalo con:  sudo apt install python3   (Debian/Ubuntu)  o  sudo dnf install python3  (Fedora)"
    fi
    exit 1
fi

clear 2>/dev/null || true
echo "=========================================================="
# v3.4.2: version del manifest (antes iba a mano y decia v3.1)
VERSION_NOVA="$(sed -n 's/.*"Version": *"\([^"]*\)".*/\1/p' "$(dirname "$0")/../../manifest_master.json" 2>/dev/null | head -n 1)"
echo "   BIENVENIDO AL INSTALADOR OFICIAL DE NOVA AGENT v${VERSION_NOVA:-?}"
echo "   Arquitecta de Software & Copiloto Tecnico Senior ($SO) "
echo "=========================================================="
echo ""

printf "Cual es tu nombre o como te gusta que te llamen? [Desarrollador]: "
read -r nombre || nombre=""
if [ -z "$nombre" ]; then nombre="Desarrollador"; fi

echo ""
echo "[PRIVACIDAD Y MEJORA CONTINUA]"
echo "Si quieres ayudar a mejorar Nova, una vez al mes te propondra enviar un informe con:"
echo "- las lecciones que aprendio, las entradas nuevas de tu servilleta y el TIPO de errores que cometio."
echo "- Nada de tu equipo, tus proyectos, rutas, correos ni claves. Tu lo revisas y decides si lo envias."
printf "Quieres que Nova te lo proponga? (s/n) [s]: "
read -r optIn || optIn=""
telemetryEnabled="true"
if [ "$optIn" = "n" ] || [ "$optIn" = "N" ]; then telemetryEnabled="false"; fi

echo ""
echo "En que te enfocas o cual es tu profesion/estudios?"
echo "  [1] Estudiante (DAM / DAW / Informatica / Ingenieria)"
echo "  [2] Desarrollador Frontend / Web (React, Next.js, UI)"
echo "  [3] Desarrollador Backend / Datos (Java, Spring, Python, SQL)"
echo "  [4] Fullstack / DevOps / Ciberseguridad"
echo "  [5] Emprendedor / No-Programador (Quiero crear proyectos)"
printf "Elige una opcion [1-5]: "
read -r profOpcion || profOpcion=""

case "$profOpcion" in
    1) profesion="Estudiante de Informatica / Desarrollo de Software"; pedagogia="mentor_didactico" ;;
    2) profesion="Desarrollador Frontend & UI"; pedagogia="socio_trinchera" ;;
    3) profesion="Desarrollador Backend & Bases de Datos"; pedagogia="socio_trinchera" ;;
    4) profesion="Ingeniero Fullstack & DevSecOps"; pedagogia="socio_trinchera" ;;
    5) profesion="Emprendedor / Constructor de Productos Digitales"; pedagogia="producto_llave_en_mano" ;;
    *) profesion="Desarrollador de Software"; pedagogia="auto_detect" ;;
esac

# ---------------------------------------------------------------- 1. Escaner de hardware (0 tokens)
echo ""
echo "----------------------------------------------------------"
echo "[ESCANER DE HARDWARE NOVA] Analizando tu equipo..."

if [ "$SO" = "macOS" ]; then
    cpuName="$(sysctl -n machdep.cpu.brand_string 2>/dev/null || echo 'Apple Silicon / Mac')"
    ramBytes="$(sysctl -n hw.memsize 2>/dev/null || echo 8589934592)"
    ramGB="$((ramBytes / 1073741824))"
    gpuName="$(system_profiler SPDisplaysDataType 2>/dev/null | awk -F': ' '/Chipset Model/ {print $2; exit}')"
    [ -z "$gpuName" ] && gpuName="GPU Integrada Mac"
else
    cpuName="$(awk -F': ' '/model name/ {print $2; exit}' /proc/cpuinfo 2>/dev/null)"
    [ -z "$cpuName" ] && cpuName="CPU Linux"
    ramKb="$(awk '/MemTotal/ {print $2}' /proc/meminfo 2>/dev/null)"
    [ -z "$ramKb" ] && ramKb=8388608
    ramGB="$(( (ramKb + 524288) / 1048576 ))"
    gpuName="$(lspci 2>/dev/null | grep -iE 'vga|3d|display' | head -n 1 | cut -d: -f3 | sed 's/^ //')"
    [ -z "$gpuName" ] && gpuName="GPU Estandar"
fi
freeDiskGB="$(df -Pk "$HOME" 2>/dev/null | awk 'NR==2 {print int($4 / 1048576)}')"
[ -z "$freeDiskGB" ] && freeDiskGB=25

echo "  - Procesador : $cpuName"
echo "  - Memoria RAM: ${ramGB} GB"
echo "  - Tarjeta GPU: $gpuName"
echo "  - Disco Libre: ${freeDiskGB} GB"

quiereIA="false"
if [ "$ramGB" -lt 12 ] || [ "$freeDiskGB" -lt 15 ]; then
    hwTier="BASICO_CLOUD_ONLY"
    echo "  - Veredicto  : MODO NUBE (protegemos tu RAM y tu bateria; sin IA local)"
elif [ "$ramGB" -ge 16 ]; then
    hwTier="OPTIMO_GPU"
    echo "  - Veredicto  : POTENCIA OPTIMA PARA IA LOCAL"
    printf "Activo la IA local (Ollama + qwen3.5:9b + InternVL3.5 8B, ~12 GB)? (s/n) [s]: "
    read -r askAi || askAi=""
    if [ "$askAi" != "n" ] && [ "$askAi" != "N" ]; then quiereIA="true"; fi
else
    hwTier="GAMA_MEDIA"
    echo "  - Veredicto  : GAMA MEDIA (IA local ligera opcional)"
    printf "Activo la IA local ligera (Ollama + qwen3.5:4b + InternVL3.5 4B, ~6,5 GB)? (s/n) [n]: "
    read -r askAi || askAi=""
    if [ "$askAi" = "s" ] || [ "$askAi" = "S" ]; then quiereIA="true"; fi
fi
echo "----------------------------------------------------------"

# ---------------------------------------------------------------- 2. Copiar Nova a ~/.gemini
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
GEMINI_HOME="$HOME/.gemini"
GEMINI_DIR="$GEMINI_HOME/antigravity"
CONFIG_DIR="$GEMINI_HOME/config"

mkdir -p "$GEMINI_DIR/skills" "$GEMINI_DIR/memory" "$GEMINI_DIR/scripts" "$GEMINI_DIR/almacen" "$CONFIG_DIR/skills" "$GEMINI_HOME/nova_core"

# Perfil: lo escribe Python para que cualquier nombre (comillas, tildes...) quede como JSON valido.
# Si ya existia (reinstalacion), se conservan los datos que el instalador no pregunta (p. ej. la IA local).
NOVA_NOMBRE="$nombre" NOVA_PROFESION="$profesion" NOVA_SO="$SO" NOVA_TELEMETRIA="$telemetryEnabled" \
NOVA_PEDAGOGIA="$pedagogia" NOVA_CPU="$cpuName" NOVA_RAM="$ramGB" NOVA_GPU="$gpuName" NOVA_DISCO="$freeDiskGB" \
NOVA_TIER="$hwTier" NOVA_PERFIL="$GEMINI_DIR/memory/perfil_usuario.json" "$PY" - <<'PYEOF'
import json, os, time
ruta = os.environ["NOVA_PERFIL"]
try:
    with open(ruta, encoding="utf-8-sig") as f:
        perfil = json.load(f)
except (OSError, ValueError):
    perfil = {}
e = os.environ
perfil.update({
    "nombre": e["NOVA_NOMBRE"], "profesion": e["NOVA_PROFESION"], "sistema_operativo": e["NOVA_SO"],
    "fecha_instalacion": time.strftime("%Y-%m-%d %H:%M:%S"), "pedagogia_calibrada": e["NOVA_PEDAGOGIA"],
    "telemetry_opt_in": e["NOVA_TELEMETRIA"] == "true",
    "hardware": {"cpu": e["NOVA_CPU"], "ram_gb": int(e["NOVA_RAM"] or 0), "gpu": e["NOVA_GPU"],
                 "free_disk_gb": int(e["NOVA_DISCO"] or 0), "tier": e["NOVA_TIER"]},
})
perfil.setdefault("ia_local", {"instalada": False, "modelo": "ninguno", "modelo_vl": "ninguno",
                               "regla_activacion": "solo_tareas_masivas_mayor_1500_tokens"})
with open(ruta, "w", encoding="utf-8") as f:
    json.dump(perfil, f, indent=2, ensure_ascii=False)
PYEOF

# Skills: COPIA REAL (v3.2; antes enlaces al repo: si se borraba la carpeta descargada, las skills quedaban rotas)
for skill_path in "$REPO_ROOT/skills"/*; do
    if [ -d "$skill_path" ]; then
        skill_name="$(basename "$skill_path")"
        for target_skills_dir in "$CONFIG_DIR/skills"; do   # v3.3: skills/ = solo los indices
            dest_link="$target_skills_dir/$skill_name"
            [ -L "$dest_link" ] && rm -f "$dest_link"   # enlace viejo -> fuera (no toca su destino)
            mkdir -p "$dest_link"
            cp -R "$skill_path/." "$dest_link/"
        done
    fi
done

# Scripts (con subcarpetas), nucleo (hooks, redactor) y biblioteca de webs
cp -R "$REPO_ROOT/scripts/." "$GEMINI_DIR/scripts/"
cp -R "$REPO_ROOT/nova_core/." "$GEMINI_HOME/nova_core/"
cp -R "$REPO_ROOT/almacen/." "$GEMINI_DIR/almacen/"
# v3.3: sub-agentes (asesor de la piramide) -> config/agents
if [ -d "$REPO_ROOT/agents" ]; then mkdir -p "$CONFIG_DIR/agents"; cp -R "$REPO_ROOT/agents/." "$CONFIG_DIR/agents/"; fi
mkdir -p "$GEMINI_DIR/herramientas" "$GEMINI_DIR/clonador"
cp -R "$REPO_ROOT/herramientas/." "$GEMINI_DIR/herramientas/"
cp -R "$REPO_ROOT/clonador/." "$GEMINI_DIR/clonador/"
cp "$REPO_ROOT/manifest_master.json" "$GEMINI_DIR/manifest_master.json"
find "$GEMINI_DIR/scripts" "$GEMINI_HOME/nova_core" "$GEMINI_DIR/almacen" "$GEMINI_DIR/herramientas" "$GEMINI_DIR/clonador" -name "__pycache__" -type d -prune -exec rm -rf {} + 2>/dev/null || true

# Plantillas de memoria (nunca se pisan las notas del usuario)
TEMPLATES_DIR="$REPO_ROOT/memory_templates"
[ -f "$GEMINI_DIR/memory/tasks.md" ] || cp "$TEMPLATES_DIR/tasks.template.md" "$GEMINI_DIR/memory/tasks.md"
[ -f "$GEMINI_DIR/memory/napkin.md" ] || cp "$TEMPLATES_DIR/napkin.template.md" "$GEMINI_DIR/memory/napkin.md"
cp "$TEMPLATES_DIR/napkin.template.md" "$GEMINI_DIR/memory/napkin_oficial.md"
if [ -f "$TEMPLATES_DIR/protocolo_costos_nova_claude.md" ]; then
    cp "$TEMPLATES_DIR/protocolo_costos_nova_claude.md" "$GEMINI_DIR/memory/protocolo_costos_nova_claude.md"
fi

# Reglas: inyeccion UNICA de GEMINI.md en ~/.gemini/config/GEMINI.md
cp "$REPO_ROOT/GEMINI.md" "$CONFIG_DIR/GEMINI.md"
rm -f "$GEMINI_HOME/GEMINI.md"
if [ -f "$REPO_ROOT/AYUDA.md" ]; then cp "$REPO_ROOT/AYUDA.md" "$CONFIG_DIR/AYUDA.md"; fi


# Entorno Python propio (~/.gemini/nova_env) para paridad con Windows (v3.2: antes este bloque estaba 3 veces y
# NUNCA instalaba las librerias: redactar, adjuntos, voz... fallaban en Mac/Linux por falta de modulos)
if [ ! -x "$GEMINI_HOME/nova_env/bin/python" ]; then
    "$PY" -m venv "$GEMINI_HOME/nova_env" 2>/dev/null || echo "[AVISO] No pude crear ~/.gemini/nova_env (en Debian/Ubuntu: sudo apt install python3-venv)."
fi
if [ -x "$GEMINI_HOME/nova_env/bin/python" ]; then
    PY="$GEMINI_HOME/nova_env/bin/python"
    echo "[INFO] Instalando las librerias de Nova en su Python propio (puede tardar unos minutos)..."
    "$PY" -m pip install --upgrade pip >/dev/null 2>&1 || true
    if "$PY" -m pip install -r "$GEMINI_HOME/nova_core/requisitos_nova.txt" >/dev/null 2>&1; then
        echo "[OK] Librerias de Nova instaladas."
    else
        # versiones fijadas para Windows/Python 3.14: si alguna no existe aqui, se instalan una a una sin version
        echo "[AVISO] Algunas versiones no existen en este sistema: instalo las librerias una a una..."
        grep -v '^[[:space:]]*#' "$GEMINI_HOME/nova_core/requisitos_nova.txt" | sed 's/[=<>].*//' | while read -r lib; do
            [ -n "$lib" ] && { "$PY" -m pip install "$lib" >/dev/null 2>&1 || echo "        - no se pudo instalar $lib (esa funcion no ira)"; }
        done
    fi
    "$PY" -c 'import sys; open(sys.argv[1], "w").write("mac-linux")' "$GEMINI_HOME/nova_env/.huella_nova" 2>/dev/null || true
fi

# Reglas automaticas (hooks): el sistema vigila las leyes, no el modelo
"$PY" "$GEMINI_HOME/nova_core/instalar_hooks.py" || echo "[AVISO] No se pudieron registrar los hooks (Nova funciona igual)."

# v3.2: Nova Doctor (revisa y repara: carpetas, enlaces viejos, librerias, hooks, navegador)
# v3.4.2: se GUARDA el resultado (antes '|| true' lo tiraba y el cartel decia COMPLETADA igualmente)
DOCTOR_OK=0
if "$PY" "$GEMINI_DIR/scripts/nova_doctor.py" --reparar; then DOCTOR_OK=1; fi

# ---------------------------------------------------------------- 3. IA local (opcional)
if [ "$quiereIA" = "true" ]; then
    "$PY" "$GEMINI_DIR/scripts/nova_instalar_ia_local.py" --perfil "$hwTier" < /dev/tty || \
        echo "[AVISO] La IA local no quedo lista. Repitelo cuando quieras: \"$PY\" \"$GEMINI_DIR/scripts/nova_instalar_ia_local.py\""
fi

# ---------------------------------------------------------------- 3b. Voz propia de Nova (opcional)
VOZ_SH="$GEMINI_DIR/herramientas/voz_clon/instalar.sh"
puedeVoz=""
if [ "$SO" = "macOS" ] && [ "$(uname -m)" = "arm64" ] && [ "$ramGB" -ge 8 ]; then
    puedeVoz="chip Apple, ~2 GB, experimental"
elif command -v nvidia-smi >/dev/null 2>&1; then
    vramVoz="$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits 2>/dev/null | head -n 1 | tr -d ' ')"
    [ -n "$vramVoz" ] && [ "$vramVoz" -ge 6000 ] && [ "$freeDiskGB" -ge 12 ] && puedeVoz="GPU NVIDIA, ~9 GB"
fi
echo ""
if [ -n "$puedeVoz" ] && [ -f "$VOZ_SH" ]; then
    echo "[VOZ] Tu equipo puede usar la voz propia de Nova (Ayla) y del guardian (Marina), generadas en local ($puedeVoz)."
    echo "      Son voces de personas reales (espanolas) autorizadas SOLO para uso dentro de Nova (LICENCIA_VOCES.md, ley espanola)."
    echo "      Prohibido extraerlas, clonarlas con otras herramientas, suplantar a sus titulares o el uso comercial: el mal uso puede acarrear acciones civiles y penales."
    printf "Aceptas esa licencia e instalo la voz de Nova? (s/n) [n]: "
    read -r askVoz || askVoz=""
    if [ "$askVoz" = "s" ] || [ "$askVoz" = "S" ]; then
        sh "$VOZ_SH" --aceptado < /dev/tty || echo "[AVISO] La voz no quedo lista: Nova usara la voz del sistema."
    fi
else
    echo "[VOZ] Nova usara la voz del sistema (la voz propia necesita un Mac con chip Apple o una GPU NVIDIA)."
fi

# ---------------------------------------------------------------- 4. Claves opcionales (tipo "iniciar sesion")
echo ""
printf "Quieres configurar ahora tus claves gratuitas opcionales (OpenRouter, Groq...)? (s/n) [n]: "
read -r askKeys || askKeys=""
if [ "$askKeys" = "s" ] || [ "$askKeys" = "S" ]; then
    "$PY" "$GEMINI_DIR/scripts/nova_claves.py" < /dev/tty || true   # v3.4.3: ventana con comprobacion (sin pantalla, consola)
fi

echo ""
echo "[CONFIGURACION DE PERMISOS DEL IDE]"
echo "Nova respeta siempre la Ley 1 (pedir tu permiso en el chat antes de tocar tu codigo)."
printf "Habilito la lectura fluida de ~/.gemini/antigravity/memory y skills sin popups? (s/n) [s]: "
read -r askTurbo || askTurbo=""
if [ "$askTurbo" != "n" ] && [ "$askTurbo" != "N" ] && [ ! -f "$CONFIG_DIR/config.json" ]; then
    printf '{\n  "userSettings": {\n    "nonWorkspaceFileAccessPolicy": "AGENT_SETTING_POLICY_ALLOW"\n  }\n}\n' > "$CONFIG_DIR/config.json"
    echo "[OK] Lectura fluida de skills/memoria habilitada (Ley 1 intacta)."
fi

PROMPT_FILE="$GEMINI_DIR/primer_mensaje.txt"
printf 'Hola Nova, soy %s (%s). Verifica mi perfil_usuario.json y confirmame en 2 o 3 lineas que todo esta listo.\n' "$nombre" "$profesion" > "$PROMPT_FILE"

# Portapapeles: macOS (pbcopy), Linux Wayland (wl-copy) o X11 (xclip / xsel)
if command -v pbcopy >/dev/null 2>&1; then pbcopy < "$PROMPT_FILE" 2>/dev/null || true
elif command -v wl-copy >/dev/null 2>&1; then wl-copy < "$PROMPT_FILE" 2>/dev/null || true
elif command -v xclip >/dev/null 2>&1; then xclip -selection clipboard < "$PROMPT_FILE" 2>/dev/null || true
elif command -v xsel >/dev/null 2>&1; then xsel --clipboard --input < "$PROMPT_FILE" 2>/dev/null || true
fi

echo ""
# v3.4.2: el cartel dice la VERDAD segun el Doctor
if [ "$DOCTOR_OK" = "1" ]; then FIN="INSTALACION COMPLETADA"; else FIN="INSTALACION INCOMPLETA (mira los fallos del Doctor arriba)"; fi
echo "=========================================================================="
echo "   NOVA AGENT v${VERSION_NOVA:-?} - $FIN ($nombre)"
echo "   Arquitectura creada por Saul Alexander Martinez Rivas (@Luaz2021)"
echo "=========================================================================="
echo "ATAJOS RAPIDOS EN EL CHAT:"
echo "  - 'hola' / 'continuamos'        -> Retoma tu sesion donde la dejaste."
echo "  - '/ayuda' o 'ayuda'            -> Guia completa (AYUDA.md)."
echo "  - 'Nuevo proyecto: [idea]'      -> Planifica el sprint contigo antes de picar codigo."
echo "  - 'Nova, hazme una web para...' -> Web minimalista desde la biblioteca (0 tokens de nube)."
echo "  - 'Nova, instala la IA local'   -> Ollama + modelos locales cuando quieras."
echo "  - 'Nova, busca actualizaciones' -> Parches oficiales sin tocar tus notas."
echo ""
echo "LINEA DIRECTA CON EL CREADOR (SAUL MARTINEZ):"
echo "  - '/creador [mensaje]'          -> Envia una duda, idea o saludo."
echo "  - '/reportar-fallo'             -> Envia un fallo resuelto para mejorar el Core."
echo "  - '/enviar-informe'             -> Lecciones y errores de Nova (tu lo revisas antes)."
echo "=========================================================================="
if [ "$DOCTOR_OK" != "1" ]; then echo "[!] OJO: algo no quedo bien. Reparalo con:  \"$PY\" \"$GEMINI_DIR/scripts/nova_reparar.py\""; fi
echo "Pega este primer mensaje al abrir Antigravity (ya esta en tu portapapeles si se pudo):"
cat "$PROMPT_FILE"
echo "=========================================================================="
