# ==============================================================================
# INSTALADOR INTERACTIVO DE NOVA AGENT v3.4 - WINDOWS (POWERSHELL)
# Zero-Tokens | Escaner de Hardware | IA local opcional (Ollama) | Reglas automaticas (hooks)
# Creado por Saul Alexander Martinez Rivas (@Luaz2021)
# ==============================================================================
# v3.2: "Continue" (antes SilentlyContinue escondia los fallos: herramientas y clonador no se instalaban y nadie lo veia)
$ErrorActionPreference = "Continue"
# La carpeta del usuario sale de USERPROFILE, la misma que usan Python y el Doctor. ($HOME de PowerShell sale de HOMEDRIVE +
# HOMEPATH: en equipos de empresa es otra carpeta, y en las pruebas con una casa falsa apuntaba a la de verdad.)
$casa = $env:USERPROFILE
$pruebas = [bool]$env:NOVA_PRUEBAS   # casa falsa: ni Inicio de Windows, ni servicios, ni portapapeles, ni reinicio de Antigravity
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path

# 0. Requisito: Python 3.10 o superior (hooks, redactor, biblioteca de webs, actualizador)
function Find-NovaPython {
    $cands = @()
    if ($env:NOVA_PYTHON) { $cands += $env:NOVA_PYTHON }
    # Sin esto, el lanzador 'py' nuevo descarga e instala un Python por su cuenta cuando no ve ninguno
    $env:PYTHON_MANAGER_AUTOMATIC_INSTALL = "false"
    $py = if ($cands) { $null } else { Get-Command py -ErrorAction SilentlyContinue }
    if ($py) { $p = (& py -3 -c "import sys; print(sys.executable)" 2>$null); if ($p) { $cands += $p.Trim() } }
    foreach ($n in @("python", "python3")) {
        $c = Get-Command $n -ErrorAction SilentlyContinue
        if ($c -and $c.Source -notmatch "WindowsApps") { $cands += $c.Source }
    }
    $cands += (Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe" -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | ForEach-Object { $_.FullName })
    $cands += (Get-ChildItem "$env:LOCALAPPDATA\Python\pythoncore-3*\python.exe" -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | ForEach-Object { $_.FullName })
    foreach ($c in $cands) {
        if ($c -and (Test-Path $c)) {
            & $c -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" 2>$null
            if ($LASTEXITCODE -eq 0) { return $c }
        }
    }
    return $null
}
$novaPython = Find-NovaPython
if (-not $novaPython) {
    Write-Host "[AVISO] Nova necesita Python 3.10 o superior y no lo encuentro." -ForegroundColor Yellow
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        $askPy = Read-Host "Lo instalo ahora con winget (Python 3.12 oficial)? (s/n) [s]"
        if (-not $askPy -or $askPy.ToLower() -ne "n") {
            winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
            $novaPython = Find-NovaPython
        }
    }
    if (-not $novaPython) {
        Write-Host "[ERROR] Instala Python desde https://www.python.org/downloads/ (marca 'Add python.exe to PATH') y repite." -ForegroundColor Red
        exit 1
    }
}

# v3.4.2: la version sale del manifest (antes iba escrita a mano y se quedaba vieja)
$inicioInstalacion = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()  # v3.4.3: el bot mira que Nova reciba un mensaje DESPUES de esto
$versionNova = try { (Get-Content (Join-Path $PSScriptRoot "..\..\manifest_master.json") -Raw -Encoding UTF8 | ConvertFrom-Json).Version } catch { "" }
if (-not $versionNova) { $versionNova = "?" }

if (-not $pruebas) { Clear-Host }
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "   BIENVENIDO AL INSTALADOR OFICIAL DE NOVA AGENT v$versionNova" -ForegroundColor Cyan
Write-Host "   Arquitecta de Software & Copiloto Tecnico Senior       " -ForegroundColor Gray
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host ""

# 1. Solo tu nombre (v3.4.3), y solo la primera vez. La profesion, el informe mensual y lo opcional te los pregunta Nova.
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
$perfilPy = Join-Path $repoRoot "adapters\perfil.py"
$nombre = "$(& $novaPython $perfilPy --nombre)".Trim()
$yaEstaba = [bool]$nombre
if ($yaEstaba) {
    Write-Host "Hola de nuevo, $nombre. Tu perfil, tu memoria y tus claves se quedan como estan." -ForegroundColor Green
} else {
    $nombre = if ($env:NOVA_NOMBRE) { $env:NOVA_NOMBRE } else { Read-Host "Como te llamas o como quieres que te llame Nova? [Desarrollador]" }
    if ([string]::IsNullOrWhiteSpace($nombre)) { $nombre = "Desarrollador" }
}

# 2. ESCANER DE HARDWARE INTELIGENTE (0 TOKENS) Y DECISION DE IA LOCAL
Write-Host ""
Write-Host "----------------------------------------------------------" -ForegroundColor DarkCyan
Write-Host "[ESCANER DE HARDWARE NOVA] Analizando especificaciones de tu PC..." -ForegroundColor Cyan

$cpuObj = Get-CimInstance Win32_Processor | Select-Object -First 1
$cpuName = if ($cpuObj.Name) { $cpuObj.Name.Trim() } else { "CPU Estandar" }
$cpuCores = if ($cpuObj.NumberOfLogicalProcessors) { $cpuObj.NumberOfLogicalProcessors } else { 4 }

$csObj = Get-CimInstance Win32_ComputerSystem
$ramGB = if ($csObj.TotalPhysicalMemory) { [math]::Round($csObj.TotalPhysicalMemory / 1GB, 1) } else { 8.0 }

$sysDrive = $env:SystemDrive
$diskObj = Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='$sysDrive'"
$freeDiskGB = if ($diskObj.FreeSpace) { [math]::Round($diskObj.FreeSpace / 1GB, 1) } else { 20.0 }

$gpus = Get-CimInstance Win32_VideoController
$bestGpuName = "Grafica Integrada"
$bestVramGB = 0.0
$hasDedicatedGpu = $false

foreach ($g in $gpus) {
    $gName = $g.Name
    $vram = if ($g.AdapterRAM -gt 0) { [math]::Round($g.AdapterRAM / 1GB, 1) } else { 0.0 }
    if ($gName -match "NVIDIA|RTX|GTX|Radeon RX|Arc A") {
        $hasDedicatedGpu = $true
        $bestGpuName = $gName
        if ($vram -lt 4.0 -and $gName -match "RTX|RX 6|RX 7") { $vram = 6.0 }
        $bestVramGB = $vram
        break
    } elseif ($bestGpuName -eq "Grafica Integrada") {
        $bestGpuName = $gName
    }
}

Write-Host "  - Procesador : $cpuName ($cpuCores hilos)" -ForegroundColor Gray
Write-Host "  - Memoria RAM: $ramGB GB" -ForegroundColor Gray
Write-Host "  - Tarjeta GPU: $bestGpuName" -ForegroundColor Gray
Write-Host "  - Disco Libre: $freeDiskGB GB disponibles en $sysDrive" -ForegroundColor Gray

# v3.4.3: la IA local te la ofrece Nova en el chat (nova_bot.py instalar ia-local)
if ($ramGB -lt 11.5 -or $freeDiskGB -lt 15.0) {
    $hwTier = "BASICO_CLOUD_ONLY"
    Write-Host "  - Veredicto  : MODO NUBE (sin IA local: protegemos tu RAM y tu bateria)" -ForegroundColor Yellow
} elseif ($ramGB -ge 15.0) {
    $hwTier = "OPTIMO_GPU"
    Write-Host "  - Veredicto  : apto para IA local (Nova te la ofrecera en el chat)" -ForegroundColor Green
} else {
    $hwTier = "GAMA_MEDIA"
    Write-Host "  - Veredicto  : apto para IA local ligera (Nova te la ofrecera en el chat)" -ForegroundColor Cyan
}
Write-Host "----------------------------------------------------------" -ForegroundColor DarkCyan

Write-Host ""
Write-Host "[INFO] Configurando a Nova para $nombre..." -ForegroundColor Cyan

# 3. Copiar Nova a .gemini. Lo hace el mismo programa que actualiza (igual en Windows, macOS y Linux): comprueba la huella de
#    cada archivo, guarda copia de lo que cambia, respeta lo que hayas retocado o sea tuyo y, si algo falla, lo deshace.
$geminiDir = Join-Path $casa ".gemini"
$novaLocalMemory = "$geminiDir\antigravity\memory"
$novaLocalScripts = "$geminiDir\antigravity\scripts"
$novaCore = "$geminiDir\nova_core"
& $novaPython (Join-Path $repoRoot "scripts\actualizar_nova.py") --instalar "$repoRoot"
if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERROR] Nova no se ha instalado (mira el motivo arriba). Lo que tuvieras sigue como estaba." -ForegroundColor Red
    exit 1
}

# 4. Perfil con la ficha del equipo (si ya existia, no se cambia nada de lo que hayas puesto tu)
$env:NOVA_NOMBRE = $nombre; $env:NOVA_SO = "Windows"; $env:NOVA_CPU = "$cpuName"; $env:NOVA_RAM = "$ramGB"
$env:NOVA_GPU = "$bestGpuName"; $env:NOVA_DISCO = "$freeDiskGB"; $env:NOVA_TIER = $hwTier
& $novaPython $perfilPy

# Reglas automaticas (hooks): el sistema vigila las leyes, no el modelo
& $novaPython "$novaCore\instalar_hooks.py"

# Guardian de sesion en Inicio de Windows + Doctor + arranque inmediato
$startupDir = [Environment]::GetFolderPath("Startup")
if ((-not $pruebas) -and (Test-Path "$novaLocalScripts\start_session_guard.vbs")) {
    Copy-Item "$novaLocalScripts\start_session_guard.vbs" (Join-Path $startupDir "Nova_SessionGuard.vbs") -Force
    Start-Process -FilePath "wscript.exe" -ArgumentList "`"$novaLocalScripts\start_session_guard.vbs`""
}
# v3.2: Doctor multiplataforma (enlaces viejos, carpeta rota de la v3.1, hooks, navegador) + Doctor de Windows
if ($pruebas) {
    Write-Host "[PRUEBAS] Sin Doctor, servicios ni Antigravity." -ForegroundColor Yellow
} elseif (Test-Path "$novaLocalScripts\nova_doctor.py") {
    & $novaPython "$novaLocalScripts\nova_doctor.py" --reparar
} elseif (Test-Path "$novaLocalScripts\nova_doctor.ps1") {
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$novaLocalScripts\nova_doctor.ps1" -SinServicios -SinAviso
}
# v3.4: el resultado del Doctor se ENSENA claro (antes, si el Python de Nova quedaba sin librerias, nadie se enteraba
# y luego no arrancaban ni el guardian de tokens, ni la voz, ni la aduana de claves)
$estadoDoctor = "$geminiDir\antigravity\memory\doctor_estado.json"
$novaLista = $false
$doctorSinDatos = -not (Test-Path $estadoDoctor)  # v3.4.2: sin estado = SIN COMPROBAR, nunca "completada"
if (Test-Path $estadoDoctor) {
    try {
        $ed = Get-Content $estadoDoctor -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($ed.ok) {
            $novaLista = $true
            Write-Host "[OK] Nova Doctor: Python propio de Nova, librerias y reglas automaticas listos." -ForegroundColor Green
        } else {
            Write-Host ""
            Write-Host "[ATENCION] La instalacion NO ha quedado completa:" -ForegroundColor Red
            foreach ($f in @($ed.fallos)) { Write-Host "   - $f" -ForegroundColor Red }
            Write-Host "   Reparalo (coteja con GitHub, repara y comprueba, hasta 3 rondas):" -ForegroundColor Yellow
            Write-Host "     & `"$novaPython`" `"$novaLocalScripts\nova_reparar.py`"" -ForegroundColor Yellow
            Write-Host "   Si aun queda algo, envia al creador el informe que deja en memory\registros\reparacion_<fecha>.md" -ForegroundColor Yellow
        }
    } catch {}
}

# v3.4.3: SOLO LO BASICO. La IA local, el pack de voz, las claves y los permisos del IDE ya no se preguntan aqui (eran
# 8 preguntas seguidas en la consola y el que no programa se perdia): te los ofrece Nova en el chat, de uno en uno, y
# los instala su bot con tu permiso (nova_bot.py extras / instalar / claves).

# Primer mensaje para Antigravity (al portapapeles)
$promptCorto = if ($yaEstaba) { "Hola Nova, soy $nombre. Acabo de actualizarte: dime en 3 lineas que hay de nuevo." }
               else { "Hola Nova, soy $nombre. Acabo de instalarte: presentate en 3 lineas y ofreceme lo opcional de uno en uno." }
$welcomeFilePath = "$geminiDir\antigravity\primer_mensaje.txt"
Set-Content -Path $welcomeFilePath -Value $promptCorto -Encoding UTF8
if (-not $pruebas) { try { Set-Clipboard -Value $promptCorto } catch {} }

# Mapa de lo instalado, ya con los hooks registrados (se queda en este equipo)
& $novaPython "$novaLocalScripts\actualizar_nova.py" --mapa

# 9. COMPROBACION DE PUNTA A PUNTA (v3.4.3): el hook frena de verdad y Antigravity carga a Nova (cerrarlo, abrirlo y
#    esperar tu primer mensaje). Lo hace el bot (igual en Windows, macOS y Linux).
Write-Host ""
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "   ULTIMO PASO: COMPROBAR QUE ANTIGRAVITY YA ES NOVA" -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "Tu primer mensaje ya esta copiado (Ctrl + V en el chat de Antigravity):" -ForegroundColor Gray
Write-Host "   $promptCorto" -ForegroundColor White
$estadoVerif = 3
if ((-not $pruebas) -and (Test-Path "$novaLocalScripts\nova_bot.py")) {
    & $novaPython "$novaLocalScripts\nova_bot.py" verificar --desde $inicioInstalacion
    $estadoVerif = $LASTEXITCODE
}

# El cartel dice la VERDAD (v3.4.2): Doctor + hook + Antigravity
if (((-not $novaLista) -and (-not $doctorSinDatos)) -or $estadoVerif -eq 1) {
    $colorFin = "Red"; $textoFin = "INSTALACION INCOMPLETA (mira los fallos de arriba)"
} elseif ($novaLista -and $estadoVerif -eq 0) {
    $colorFin = "Green"; $textoFin = "INSTALACION COMPLETADA: Antigravity ya es Nova"
} else {
    $colorFin = "Yellow"; $textoFin = "INSTALADA, SIN COMPROBAR DEL TODO (mira arriba)"
}
Write-Host ""
Write-Host "==========================================================================" -ForegroundColor $colorFin
Write-Host "   NOVA AGENT v$versionNova - $textoFin ($nombre)" -ForegroundColor $colorFin
Write-Host "   Arquitectura creada por Saul Alexander Martinez Rivas (@Luaz2021)" -ForegroundColor Cyan
Write-Host "==========================================================================" -ForegroundColor $colorFin
Write-Host "LO OPCIONAL (te lo ofrece Nova en el chat, de uno en uno, y lo instala su bot con tu permiso):" -ForegroundColor Yellow
Write-Host "  - Tus claves de API ........ 'Nova, configura mis claves'  (ventana que las comprueba)" -ForegroundColor White
Write-Host "  - IA local (Ollama) ........ 'Nova, instala la IA local'" -ForegroundColor White
Write-Host "  - Pack de voz (Ayla) ....... 'Nova, instala la voz'  (GPU NVIDIA; aceptas tu la licencia)" -ForegroundColor White
Write-Host "ATAJOS: 'hola' (retoma la sesion) ? '/ayuda' | 'Nuevo proyecto: [idea]' | 'Nova, revisate' | '/actualizar-nova'" -ForegroundColor Gray
Write-Host "CREADOR: '/creador [mensaje]' | '/reportar-fallo' | '/compartir-skill' | '/enviar-informe' (tu lo revisas)" -ForegroundColor Gray
if (-not ($novaLista -and $estadoVerif -eq 0)) {
    Write-Host "[!] Si algo no quedo bien, reparalo con:" -ForegroundColor Yellow
    Write-Host "     & `"$novaPython`" `"$novaLocalScripts\nova_reparar.py`"" -ForegroundColor Yellow
}
Write-Host "==========================================================================" -ForegroundColor $colorFin
if ($colorFin -eq "Red") { exit 1 }
exit 0
