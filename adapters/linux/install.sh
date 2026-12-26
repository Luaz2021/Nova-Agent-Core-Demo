#!/usr/bin/env sh
# ==============================================================================
# INSTALADOR INTERACTIVO DE NOVA AGENT - LINUX Y MACOS (SH) (la version sale de manifest_master.json)
# Zero-Tokens | Escaner de Hardware | IA local opcional (Ollama) | Reglas automaticas (hooks)
# Creado por Saul Alexander Martinez Rivas (@Luaz2021)
# (adapters/macos/install.sh solo llama a este: es el mismo para los dos sistemas)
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
for cand in ${NOVA_PYTHON:+"$NOVA_PYTHON"} python3 python; do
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

INICIO_INSTALACION="$(date +%s)"   # v3.4.3: el bot mira que Nova reciba un mensaje DESPUES de esto
[ -n "${NOVA_PRUEBAS:-}" ] || clear 2>/dev/null || true
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
echo "=========================================================="
# v3.4.2: version del manifest (antes iba a mano y decia v3.1)
VERSION_NOVA="$(sed -n 's/.*"Version": *"\([^"]*\)".*/\1/p' "$REPO_ROOT/manifest_master.json" 2>/dev/null | head -n 1)"
echo "   BIENVENIDO AL INSTALADOR OFICIAL DE NOVA AGENT v${VERSION_NOVA:-?}"
echo "   Arquitecta de Software & Copiloto Tecnico Senior ($SO) "
echo "=========================================================="
echo ""

# v3.4.3: solo tu nombre, y solo la primera vez. La profesion, el informe mensual y lo opcional te los pregunta Nova.
nombre="$("$PY" "$REPO_ROOT/adapters/perfil.py" --nombre)"
YA_ESTABA=0
if [ -n "$nombre" ]; then
    YA_ESTABA=1
    echo "Hola de nuevo, $nombre. Tu perfil, tu memoria y tus claves se quedan como estan."
elif [ -n "${NOVA_NOMBRE:-}" ]; then
    nombre="$NOVA_NOMBRE"
else
    printf "Como te llamas o como quieres que te llame Nova? [Desarrollador]: "
    read -r nombre || nombre=""
fi
if [ -z "$nombre" ]; then nombre="Desarrollador"; fi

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

# v3.4.3: la IA local te la ofrece Nova en el chat (nova_bot.py instalar ia-local)
if [ "$ramGB" -lt 12 ] || [ "$freeDiskGB" -lt 15 ]; then
    hwTier="BASICO_CLOUD_ONLY"
    echo "  - Veredicto  : MODO NUBE (sin IA local: protegemos tu RAM y tu bateria)"
elif [ "$ramGB" -ge 16 ]; then
    hwTier="OPTIMO_GPU"
    echo "  - Veredicto  : apto para IA local (Nova te la ofrecera en el chat)"
else
    hwTier="GAMA_MEDIA"
    echo "  - Veredicto  : apto para IA local ligera (Nova te la ofrecera en el chat)"
fi
echo "----------------------------------------------------------"

# ---------------------------------------------------------------- 2. Copiar Nova a ~/.gemini
GEMINI_HOME="$HOME/.gemini"
GEMINI_DIR="$GEMINI_HOME/antigravity"

# Lo hace el mismo programa que actualiza (igual en Windows, macOS y Linux): comprueba la huella de cada archivo, guarda
# copia de lo que cambia, respeta lo que hayas retocado o sea tuyo y, si algo falla, lo deshace.
if ! "$PY" "$REPO_ROOT/scripts/actualizar_nova.py" --instalar "$REPO_ROOT"; then
    echo "[ERROR] Nova no se ha instalado (mira el motivo arriba). Lo que tuvieras sigue como estaba."
    exit 1
fi

# Perfil con la ficha del equipo (si ya existia, no se cambia nada de lo que hayas puesto tu)
NOVA_NOMBRE="$nombre" NOVA_SO="$SO" NOVA_CPU="$cpuName" NOVA_RAM="$ramGB" NOVA_GPU="$gpuName" NOVA_DISCO="$freeDiskGB" \
NOVA_TIER="$hwTier" "$PY" "$REPO_ROOT/adapters/perfil.py"

# Entorno Python propio (~/.gemini/nova_env) para paridad con Windows (v3.2: antes este bloque estaba 3 veces y
# NUNCA instalaba las librerias: redactar, adjuntos, voz... fallaban en Mac/Linux por falta de modulos)
if [ -z "${NOVA_PRUEBAS:-}" ] && [ ! -x "$GEMINI_HOME/nova_env/bin/python" ]; then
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
if [ -n "${NOVA_PRUEBAS:-}" ]; then
    echo "[PRUEBAS] Sin Doctor, librerias ni Antigravity."
    DOCTOR_OK=1
elif "$PY" "$GEMINI_DIR/scripts/nova_doctor.py" --reparar; then DOCTOR_OK=1; fi

# Guardian de sesion (lo que en Windows hace session_guard.ps1): arranca y apaga las piezas de Nova con Antigravity
if [ -z "${NOVA_PRUEBAS:-}" ]; then
    "$PY" "$GEMINI_DIR/scripts/nova_sesion.py" --instalar || echo "[AVISO] Sin guardian de sesion: Nova funciona, pero sus piezas no arrancan solas."
fi

# ---------------------------------------------------------------- 3. Lo opcional, ahora lo ofrece Nova
# v3.4.3: SOLO LO BASICO. La IA local, el pack de voz, las claves y los permisos del IDE ya no se preguntan aqui:
# te los ofrece Nova en el chat, de uno en uno, y los instala su bot con tu permiso (nova_bot.py).

PROMPT_FILE="$GEMINI_DIR/primer_mensaje.txt"
if [ "$YA_ESTABA" = "1" ]; then
    printf 'Hola Nova, soy %s. Acabo de actualizarte: dime en 3 lineas que hay de nuevo.\n' "$nombre" > "$PROMPT_FILE"
else
    printf 'Hola Nova, soy %s. Acabo de instalarte: presentate en 3 lineas y ofreceme lo opcional de uno en uno.\n' "$nombre" > "$PROMPT_FILE"
fi
# Portapapeles: macOS (pbcopy), Linux Wayland (wl-copy) o X11 (xclip / xsel)
if [ -n "${NOVA_PRUEBAS:-}" ]; then :
elif command -v pbcopy >/dev/null 2>&1; then pbcopy < "$PROMPT_FILE" 2>/dev/null || true
elif command -v wl-copy >/dev/null 2>&1; then wl-copy < "$PROMPT_FILE" 2>/dev/null || true
elif command -v xclip >/dev/null 2>&1; then xclip -selection clipboard < "$PROMPT_FILE" 2>/dev/null || true
elif command -v xsel >/dev/null 2>&1; then xsel --clipboard --input < "$PROMPT_FILE" 2>/dev/null || true
fi

# Mapa de lo instalado, ya con los hooks registrados (se queda en este equipo)
"$PY" "$GEMINI_DIR/scripts/actualizar_nova.py" --mapa || true

# ---------------------------------------------------------------- 4. Comprobacion de punta a punta (v3.4.3)
# El hook frena de verdad y Antigravity carga a Nova (cerrarlo, abrirlo y esperar tu primer mensaje). Lo hace el bot.
echo ""
echo "=========================================================="
echo "   ULTIMO PASO: COMPROBAR QUE ANTIGRAVITY YA ES NOVA"
echo "=========================================================="
echo "Tu primer mensaje (pegalo en el chat de Antigravity; ya esta copiado si se pudo):"
cat "$PROMPT_FILE"
VERIF=3
if [ -z "${NOVA_PRUEBAS:-}" ] && [ -f "$GEMINI_DIR/scripts/nova_bot.py" ]; then
    if "$PY" "$GEMINI_DIR/scripts/nova_bot.py" verificar --desde "$INICIO_INSTALACION"; then VERIF=0; else VERIF=$?; fi
fi

# El cartel dice la VERDAD (v3.4.2): Doctor + hook + Antigravity
if [ "$DOCTOR_OK" != "1" ] || [ "$VERIF" = "1" ]; then FIN="INSTALACION INCOMPLETA (mira los fallos de arriba)"
elif [ "$VERIF" = "0" ]; then FIN="INSTALACION COMPLETADA: Antigravity ya es Nova"
else FIN="INSTALADA, SIN COMPROBAR DEL TODO (mira arriba)"; fi
echo ""
echo "=========================================================================="
echo "   NOVA AGENT v${VERSION_NOVA:-?} - $FIN ($nombre)"
echo "   Arquitectura creada por Saul Alexander Martinez Rivas (@Luaz2021)"
echo "=========================================================================="
echo "LO OPCIONAL (te lo ofrece Nova en el chat, de uno en uno, y lo instala su bot con tu permiso):"
echo "  - Tus claves de API ........ 'Nova, configura mis claves'  (ventana que las comprueba)"
echo "  - IA local (Ollama) ........ 'Nova, instala la IA local'"
echo "  - Pack de voz (Ayla) ....... 'Nova, instala la voz'  (chip Apple o GPU NVIDIA; aceptas tu la licencia)"
echo "ATAJOS: 'hola' (retoma la sesion) | '/ayuda' | 'Nuevo proyecto: [idea]' | 'Nova, revisate' | '/actualizar-nova'"
echo "CREADOR: '/creador [mensaje]' | '/reportar-fallo' | '/enviar-informe' (tu lo revisas)"
if [ "$DOCTOR_OK" != "1" ] || [ "$VERIF" != "0" ]; then
    echo "[!] Si algo no quedo bien, reparalo con:  \"$PY\" \"$GEMINI_DIR/scripts/nova_reparar.py\""
fi
echo "=========================================================================="
if [ "$DOCTOR_OK" != "1" ] || [ "$VERIF" = "1" ]; then exit 1; fi
