@echo off
rem Abre la plantilla con un servidor local (puerto 8764). Con doble clic en index.html tambien carga, pero asi va igual que publicada.
cd /d "%~dp0"
set "PY=%NOVA_PYTHON%"
if "%PY%"=="" set "PY=python"
start "" "http://127.0.0.1:8764/index.html"
"%PY%" -m http.server 8764 --bind 127.0.0.1
