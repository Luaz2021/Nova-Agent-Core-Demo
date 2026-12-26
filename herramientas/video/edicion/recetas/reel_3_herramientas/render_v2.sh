#!/bin/bash
# Renderiza los planos del reel v2 (EEVEE, 16 muestras) y los pasa a mp4 (modos sin_nada, con_las_3, gris, set) + still de viewport.
# Uso: bash render_v2.sh            (todo)      bash render_v2.sh set gris   (solo esos modos)
R="$(cd "$(dirname "$0")/.." && pwd)"   # carpeta del proyecto (como parents[1] en los .py; ver LEEME)
# NOVA_BLENDER = ruta de Blender (la dice: blender_gn_builder.py --donde). Sin ella, el que este en el PATH.
BL="${NOVA_BLENDER:-blender}"; export MSYS_NO_PATHCONV=1
command -v "$BL" >/dev/null || { echo "No encuentro Blender: pon su ruta en NOVA_BLENDER"; exit 1; }
W="$(cd "$R" && { pwd -W 2>/dev/null || pwd; })"   # en Windows (Git Bash), la ruta que entiende Blender
modo(){ # modo
  rm -rf "$R/render/v2_$1"; mkdir -p "$R/render/v2_$1"
  "$BL" -b --factory-startup --python "$R/blender/escena_v2.py" -- --modo $1 --muestras 16 --salida "$W/render/v2_$1" > "$R/render/v2_$1.log" 2>&1
  ffmpeg -v error -y -framerate 30 -i "$R/render/v2_$1/f_%04d.png" -c:v libx264 -crf 16 -pix_fmt yuv420p "$R/render/v2_$1.mp4" && echo "OK $1 $(date +%T)" || echo "FALLO $1"
}
if [ $# -gt 0 ]; then LISTA="$@"; else LISTA="sin_nada con_las_3 gris set viewport"; fi
for m in $LISTA; do
  if [ "$m" = viewport ]; then
    mkdir -p "$R/render/v2_viewport"
    "$BL" -b --factory-startup --python "$R/blender/escena_v2.py" -- --modo viewport --still 11.5 --salida "$W/render/v2_viewport" > "$R/render/v2_viewport.log" 2>&1 && echo "OK viewport (render/v2_viewport/still_11.5.png)" || echo "FALLO viewport"
  else modo $m; fi
done
echo FIN
