#!/usr/bin/env sh
# ==============================================================================
# INSTALADOR OFICIAL EN 1 LINEA - NOVA AGENT (MACOS / LINUX)
# Detecta Antigravity, ofrece descarga oficial e instala Nova
# ==============================================================================
set -e

echo "=========================================================="
echo "   INSTALADOR OFICIAL - NOVA AGENT (UNIX)                 "
echo "   Copiloto Tecnico Senior & Arquitectura de Software     "
echo "=========================================================="
echo ""

# v3.4.2: solo cuenta el PROGRAMA instalado. Ya no vale ~/.gemini/antigravity (la crea la propia Nova y otras
# herramientas de Google: daba "detectado" sin Antigravity) ni la CLI agy (se instala aparte).
# Sin Antigravity se PARA. Si lo tienes y no lo detecta:  NOVA_ANTIGRAVITY_OK=1 sh instalar_nova.sh
ANTIGRAVITY_FOUND=0
case "$(uname -s)" in
    Darwin*)
        for app in "/Applications/Antigravity.app" "$HOME/Applications/Antigravity.app" \
                   "/Applications/Antigravity IDE.app" "$HOME/Applications/Antigravity IDE.app"; do
            [ -d "$app" ] && ANTIGRAVITY_FOUND=1
        done
        ;;
    *)
        command -v antigravity >/dev/null 2>&1 && ANTIGRAVITY_FOUND=1
        for p in /opt/Antigravity /opt/antigravity /usr/share/antigravity /usr/lib/antigravity \
                 "$HOME/.local/share/antigravity" /var/lib/flatpak/app/com.google.Antigravity \
                 "$HOME/.local/share/flatpak/app/com.google.Antigravity"; do
            [ -e "$p" ] && ANTIGRAVITY_FOUND=1
        done
        for d in /usr/share/applications "$HOME/.local/share/applications"; do
            ls "$d"/*ntigravity*.desktop >/dev/null 2>&1 && ANTIGRAVITY_FOUND=1
        done
        ;;
esac
[ "${NOVA_ANTIGRAVITY_OK:-0}" = "1" ] && ANTIGRAVITY_FOUND=1

if [ "$ANTIGRAVITY_FOUND" -eq 1 ]; then
    echo "[OK] Google Antigravity detectado en el sistema."
else
    # v3.2: Nova NO instala Antigravity: solo da el enlace oficial
    echo "[ALTO] No encuentro Google Antigravity en este equipo, y Nova funciona DENTRO de Antigravity."
    echo "       1. Descargalo e instalalo desde la pagina oficial:  https://antigravity.google/"
    echo "       2. Abrelo una vez, inicia sesion y cierralo."
    echo "       3. Vuelve a ejecutar este instalador."
    echo "       Si YA lo tienes instalado y no lo detecto, pon NOVA_ANTIGRAVITY_OK=1 delante:"
    echo "         curl -fsSL https://raw.githubusercontent.com/Luaz2021/Nova-Agent-Core-Demo/main/instalar_nova.sh | NOVA_ANTIGRAVITY_OK=1 bash"
    exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" 2>/dev/null && pwd || echo "")"
if [ ! -d "$SCRIPT_DIR/adapters" ]; then
    INSTALL_ROOT="$HOME/.nova-agent"
    NUEVO="$HOME/.nova-agent-nuevo"
    if ! command -v git >/dev/null 2>&1; then
        echo "[ERROR] Falta git, que se usa para descargar Nova."
        case "$(uname -s)" in
            Darwin*) echo "        Instalalo con:  xcode-select --install   (o  brew install git)" ;;
            *) echo "        Instalalo con:  sudo apt install git   (Debian/Ubuntu)  o  sudo dnf install git  (Fedora)" ;;
        esac
        exit 1
    fi
    echo "[INFO] Descargando nucleo de Nova en $INSTALL_ROOT..."
    rm -rf "$NUEVO"
    if ! git clone --depth 1 -b "${NOVA_RAMA:-main}" https://github.com/Luaz2021/Nova-Agent-Core-Demo.git "$NUEVO" >/dev/null 2>&1; then
        rm -rf "$NUEVO"
        echo "[ERROR] No se pudo descargar Nova (revisa tu conexion a internet o que github.com este accesible)."
        echo "        Tu instalacion anterior, si la habia, sigue intacta."
        exit 1
    fi
    # Solo con la descarga completa se reemplaza la version anterior (las notas viven en ~/.gemini, no aqui)
    # La anterior se aparta (no se borra): instalaciones viejas enlazaban sus skills aqui y podia haber cambios tuyos
    if [ -d "$INSTALL_ROOT" ]; then
        rm -rf "$INSTALL_ROOT-anterior"
        mv "$INSTALL_ROOT" "$INSTALL_ROOT-anterior"
    fi
    mv "$NUEVO" "$INSTALL_ROOT"
    SCRIPT_DIR="$INSTALL_ROOT"
fi

OS_NAME="$(uname -s)"
case "$OS_NAME" in
    Darwin*) INSTALADOR="$SCRIPT_DIR/adapters/macos/install.sh" ;;
    Linux*) INSTALADOR="$SCRIPT_DIR/adapters/linux/install.sh" ;;
    *)
        echo "[ERROR] Sistema operativo no reconocido: $OS_NAME"
        exit 1
        ;;
esac
# Con 'curl | sh' la entrada es el propio script: las preguntas se leen del terminal. Sin terminal, valores por defecto
if [ -t 0 ]; then
    sh "$INSTALADOR"
elif (: < /dev/tty) 2>/dev/null; then
    sh "$INSTALADOR" < /dev/tty
else
    sh "$INSTALADOR" < /dev/null
fi
