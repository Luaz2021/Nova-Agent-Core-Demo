@echo off
setlocal enabledelayedexpansion
title Instalador Oficial de Nova Agent Core

echo ==========================================================
echo    INSTALADOR OFICIAL EN 1 CLIC - NOVA AGENT
echo    Copiloto Tecnico Senior ^& Arquitectura de Software
echo ==========================================================
echo.

REM 1. Antigravity: Nova NO lo instala (v3.2). Solo mira si esta y, si no, da el enlace oficial.
REM    (Antes intentaba winget y un .exe con version fija: fallaba en muchos equipos y caducaba con cada version.)
REM    v3.4.2: ya NO cuenta la carpeta .gemini\antigravity (la crea la propia Nova y otras herramientas de Google:
REM    daba "detectado" sin Antigravity) ni la CLI agy (se instala aparte). Solo el programa instalado de verdad:
REM    el .exe en sus carpetas habituales o su entrada en "Aplicaciones instaladas" de Windows.
REM    Sin Antigravity se PARA: Nova vive dentro de Antigravity. Si lo tienes y no lo detecta: set NOVA_ANTIGRAVITY_OK=1
set "ANTIGRAVITY_FOUND=0"
powershell -NoProfile -Command "$exes = @((Join-Path $env:LOCALAPPDATA 'Programs\Antigravity\Antigravity.exe'), (Join-Path $env:LOCALAPPDATA 'Programs\Antigravity IDE\Antigravity IDE.exe'), (Join-Path $env:ProgramFiles 'Antigravity\Antigravity.exe')); if ($exes | Where-Object { Test-Path $_ }) { exit 0 }; $claves = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*', 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*', 'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*'; if (Get-ItemProperty $claves -ErrorAction SilentlyContinue | Where-Object { $_.DisplayName -like '*Antigravity*' }) { exit 0 }; exit 1"
if !errorlevel! equ 0 set "ANTIGRAVITY_FOUND=1"
if "%NOVA_ANTIGRAVITY_OK%"=="1" set "ANTIGRAVITY_FOUND=1"

if "!ANTIGRAVITY_FOUND!"=="1" (
    echo [OK] Google Antigravity detectado en el equipo.
) else (
    echo [ALTO] No encuentro Google Antigravity en este equipo, y Nova funciona DENTRO de Antigravity.
    echo        1. Descargalo e instalalo desde la pagina oficial:  https://antigravity.google/
    echo        2. Abrelo una vez, inicia sesion y cierralo.
    echo        3. Vuelve a ejecutar este instalador.
    echo        Si YA lo tienes instalado y no lo detecto, ejecuta antes:  set NOVA_ANTIGRAVITY_OK=1
    echo.
    pause
    exit /b 1
)

:DESCARGAR_CORE
set "INSTALL_SCRIPT=%~dp0adapters\windows\install.ps1"
if exist "!INSTALL_SCRIPT!" goto :CONFIGURAR_NOVA

if not defined NOVA_RAMA set "NOVA_RAMA=main"
set "NOVA_ROOT=%USERPROFILE%\.nova-agent"
set "NOVA_NUEVO=%USERPROFILE%\.nova-agent-nuevo"
echo.
echo [INFO] Descargando nucleo de Nova Agent en !NOVA_ROOT!...
if exist "!NOVA_NUEVO!" rmdir /s /q "!NOVA_NUEVO!"
where git >nul 2>&1
if !errorlevel! equ 0 (
    git clone --depth 1 -b !NOVA_RAMA! https://github.com/Luaz2021/Nova-Agent-Core-Demo.git "!NOVA_NUEVO!" >nul 2>&1
) else (
    echo [INFO] No hay git: descargo el ZIP oficial de GitHub...
    REM v3.4.2: la URL va ENTRE PARENTESIS. Sin ellos PowerShell no acepta el '+' ("ningun parametro de posicion
    REM acepta el argumento '+'") y en un Windows sin git NO se podia instalar Nova (decia "revisa tu conexion").
    powershell -NoProfile -Command "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; $zip = Join-Path $env:TEMP 'nova_core.zip'; $tmp = Join-Path $env:TEMP 'nova_core_zip'; if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }; $url = 'https://github.com/Luaz2021/Nova-Agent-Core-Demo/archive/refs/heads/' + $env:NOVA_RAMA + '.zip'; Invoke-WebRequest -Uri $url -OutFile $zip -UseBasicParsing; Expand-Archive -Path $zip -DestinationPath $tmp -Force; Move-Item (Get-ChildItem $tmp -Directory | Select-Object -First 1).FullName $env:NOVA_NUEVO; Remove-Item $zip -Force"
)
if not exist "!NOVA_NUEVO!\adapters\windows\install.ps1" (
    echo [ERROR] No se pudo descargar Nova ^(revisa tu conexion a internet o que GitHub este accesible^).
    echo         Tu instalacion anterior, si la habia, sigue intacta.
    pause
    exit /b 1
)
REM Solo ahora, con la descarga completa, se reemplaza la version anterior (las notas viven en .gemini, no aqui)
REM La anterior se aparta (no se borra): instalaciones viejas enlazaban sus skills aqui y podia haber cambios tuyos
if exist "!NOVA_ROOT!" (
    if exist "!NOVA_ROOT!-anterior" rmdir /s /q "!NOVA_ROOT!-anterior"
    move "!NOVA_ROOT!" "!NOVA_ROOT!-anterior" >nul
)
if exist "!NOVA_ROOT!" (
    echo [ERROR] No se pudo apartar la carpeta !NOVA_ROOT! ^(cierra Antigravity y repite^).
    pause
    exit /b 1
)
move "!NOVA_NUEVO!" "!NOVA_ROOT!" >nul
set "INSTALL_SCRIPT=!NOVA_ROOT!\adapters\windows\install.ps1"

:CONFIGURAR_NOVA
echo.
echo [INFO] Iniciando configuracion interactiva de Nova Agent...
powershell -NoProfile -ExecutionPolicy Bypass -File "!INSTALL_SCRIPT!"
set "RESULTADO=!errorlevel!"

echo.
echo Presiona cualquier tecla para salir...
pause >nul
exit /b !RESULTADO!
