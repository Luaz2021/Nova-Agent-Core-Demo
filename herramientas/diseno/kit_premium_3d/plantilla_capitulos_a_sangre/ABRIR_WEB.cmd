@echo off
rem Abre la web premium del reloj v2 con un servidor local oculto (puerto 8763). Con doble clic en index.html no carga bien.
set "PY=%NOVA_PYTHON%"
if "%PY%"=="" set "PY=python"
for %%I in ("%PY%") do set "PYW=%%~dpIpythonw.exe"
if not exist "%PYW%" set "PYW=%PY%"
netstat -ano | findstr "127.0.0.1:8763" | findstr LISTENING >nul || start "" /b "%PYW%" "%~dp0servir.py"
timeout /t 2 /nobreak >nul
start "" "http://127.0.0.1:8763/index.html"
