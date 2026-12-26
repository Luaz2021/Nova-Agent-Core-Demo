@echo off
chcp 65001 >nul
cd /d "%~dp0"
if defined NOVA_PYTHON (set "PY=%NOVA_PYTHON%") else (set "PY=python")
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
set PYTHONDONTWRITEBYTECODE=1
echo ============================================================
echo  CLONAR: analizar -^> crear -^> verificar, todo seguido
echo  (en local; lo que quede bajo el 90%% lo arregla Hydrogen y lo revisa Claude)
echo ============================================================
set URL=
set /p URL="URL de la web (Enter = la de url.txt): "
"%PY%" -u clonar.py %URL%
echo.
set "WS="
for /f "usebackq delims=" %%W in (`call "%PY%" rutas_clon.py`) do set "WS=%%W"
if exist "%WS%\ultimo_analisis.txt" for /f "usebackq delims=" %%C in ("%WS%\ultimo_analisis.txt") do start "" "%%C\construccion\revision.html"
pause
