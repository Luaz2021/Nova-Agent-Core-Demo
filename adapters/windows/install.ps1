# ==============================================================================
# INSTALADOR INTERACTIVO DE NOVA AGENT v3.4 - WINDOWS (POWERSHELL)
# Zero-Tokens | Escaner de Hardware | IA local opcional (Ollama) | Reglas automaticas (hooks)
# Creado por Saul Alexander Martinez Rivas (@Luaz2021)
# ==============================================================================
# v3.2: "Continue" (antes SilentlyContinue escondia los fallos: herramientas y clonador no se instalaban y nadie lo veia)
$ErrorActionPreference = "Continue"

# 0. Requisito: Python 3.10 o superior (hooks, redactor, biblioteca de webs, actualizador)
function Find-NovaPython {
    $cands = @()
    $py = Get-Command py -ErrorAction SilentlyContinue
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

Clear-Host
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "   BIENVENIDO AL INSTALADOR OFICIAL DE NOVA AGENT v$versionNova" -ForegroundColor Cyan
Write-Host "   Arquitecta de Software & Copiloto Tecnico Senior       " -ForegroundColor Gray
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host ""

# 1. Solo tu nombre (v3.4.3). La profesion, el informe mensual y lo opcional te los pregunta Nova en el chat.
$nombre = Read-Host "Como te llamas o como quieres que te llame Nova? [Desarrollador]"
if ([string]::IsNullOrWhiteSpace($nombre)) { $nombre = "Desarrollador" }
$profesion = ""
$profOpcion = ""
$telemetryEnabled = $false   # el informe mensual es OPT-IN: Nova te lo propone en el chat y por defecto es NO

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

$quiereIA = $false   # v3.4.3: la IA local te la ofrece Nova en el chat (nova_bot.py instalar ia-local)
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

# 3. Creacion de directorios de usuario
$geminiDir = "$HOME\.gemini"
$novaLocalSkills = "$geminiDir\antigravity\skills"
$novaConfigSkills = "$geminiDir\config\skills"
$novaLocalMemory = "$geminiDir\antigravity\memory"
$novaLocalScripts = "$geminiDir\antigravity\scripts"
$novaCore = "$geminiDir\nova_core"
$novaAlmacen = "$geminiDir\antigravity\almacen"
New-Item -ItemType Directory -Path $novaCore -Force | Out-Null
New-Item -ItemType Directory -Path $novaAlmacen -Force | Out-Null
New-Item -ItemType Directory -Path $novaLocalSkills -Force | Out-Null
New-Item -ItemType Directory -Path $novaConfigSkills -Force | Out-Null
New-Item -ItemType Directory -Path $novaLocalMemory -Force | Out-Null
New-Item -ItemType Directory -Path $novaLocalScripts -Force | Out-Null

# 4. Guardar Perfil de Usuario Personalizado con Ficha de Hardware e IA Local
$perfilData = @{
    nombre = $nombre
    profesion = $profesion
    sistema_operativo = "Windows"
    fecha_instalacion = (Get-Date -Format "yyyy-MM-dd HH:mm:ss")
    pedagogia_calibrada = if ($profOpcion -eq "5") { "producto_llave_en_mano" } elseif ($profOpcion -eq "1") { "mentor_didactico" } else { "socio_trinchera" }
    telemetry_opt_in = $telemetryEnabled
    extras_ofrecidos = $false   # v3.4.3: Nova ofrece en el chat las claves, la IA local y la voz (luego lo pone a true)
    hardware = @{
        cpu = $cpuName
        ram_gb = $ramGB
        gpu = $bestGpuName
        free_disk_gb = $freeDiskGB
        tier = $hwTier
    }
    ia_local = @{
        instalada = $false
        modelo = "ninguno"
        modelo_vl = "ninguno"
        regla_activacion = "solo_tareas_masivas_mayor_1500_tokens"
    }
} | ConvertTo-Json -Depth 4

# UTF-8 SIN BOM (con BOM, algunos lectores JSON fallan)
[System.IO.File]::WriteAllText("$novaLocalMemory\perfil_usuario.json", $perfilData, (New-Object System.Text.UTF8Encoding $false))

# 5. Skills: COPIA REAL en ~/.gemini (v3.2). Antes eran Junctions a la carpeta desde la que se ejecuto el instalador:
#    si el usuario lo lanzaba desde Descargas y luego borraba esa carpeta, las skills quedaban rotas y el actualizador
#    escribia a traves del enlace dentro de la descarga ("no reconoce la carpeta donde esta instalado").
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$repoSkills = Join-Path $repoRoot "skills"
if (Test-Path $repoSkills) {
    # v3.3: skills\ del repo = solo los 9 indices -> config\skills (Antigravity los lee en cada mensaje). El resto de
    #       skills vive en antigravity\almacen\skills (se copia abajo con el almacen).
    Write-Host "[INFO] Copiando los indices de skills..." -ForegroundColor Cyan
    Get-ChildItem -Path $repoSkills -Directory | ForEach-Object {
        foreach ($targetDir in @($novaConfigSkills)) {
            $dest = Join-Path $targetDir $_.Name
            $it = Get-Item -LiteralPath $dest -Force -ErrorAction SilentlyContinue
            if ($it -and ($it.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
                cmd /c rmdir "$dest" | Out-Null   # quita solo el enlace viejo (no toca el destino)
            }
            robocopy "$($_.FullName)" "$dest" /E /R:1 /W:1 /NFL /NDL /NJH /NJS /NP | Out-Null
        }
    }
    Write-Host "[OK] Skills copiadas en tu carpeta de Nova." -ForegroundColor Green
}

# 6. Copiar scripts (con subcarpetas), nucleo (hooks, redactor) y biblioteca de webs
$repoScripts = Join-Path $repoRoot "scripts"
if (Test-Path $repoScripts) { Copy-Item -Path "$repoScripts\*" -Destination $novaLocalScripts -Recurse -Force }
$repoCore = Join-Path $repoRoot "nova_core"
if (Test-Path $repoCore) { Copy-Item -Path "$repoCore\*" -Destination $novaCore -Recurse -Force }
$repoAlmacen = Join-Path $repoRoot "almacen"
if (Test-Path $repoAlmacen) { Copy-Item -Path "$repoAlmacen\*" -Destination $novaAlmacen -Recurse -Force }
# v3.3: sub-agentes (asesor de la piramide) -> config\agents
$repoAgents = Join-Path $repoRoot "agents"
if (Test-Path $repoAgents) {
    New-Item -ItemType Directory -Path "$geminiDir\config\agents" -Force | Out-Null
    Copy-Item -Path "$repoAgents\*" -Destination "$geminiDir\config\agents" -Recurse -Force
}
foreach ($extra in @("herramientas", "clonador")) {
    $src = Join-Path $repoRoot $extra
    # v3.2: antes la ruta tenia un caracter invisible (BEL) en lugar de "\a" y herramientas/clonador NUNCA se instalaban
    $dstExtra = Join-Path $geminiDir (Join-Path "antigravity" $extra)
    if (Test-Path $src) { New-Item -ItemType Directory -Path $dstExtra -Force | Out-Null; Copy-Item -Path "$src\*" -Destination $dstExtra -Recurse -Force }
}
Copy-Item (Join-Path $repoRoot "manifest_master.json") "$geminiDir\antigravity\manifest_master.json" -Force
Get-ChildItem -Path $novaLocalScripts, $novaCore, $novaAlmacen -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force

# 7. Plantillas de Memoria
$templatesDir = Join-Path $repoRoot "memory_templates"
if (Test-Path $templatesDir) {
    if (-not (Test-Path "$novaLocalMemory\tasks.md")) {
        Copy-Item "$templatesDir\tasks.template.md" "$novaLocalMemory\tasks.md" -Force
    }
    if (-not (Test-Path "$novaLocalMemory\napkin.md")) {
        Copy-Item "$templatesDir\napkin.template.md" "$novaLocalMemory\napkin.md" -Force
    }
    Copy-Item "$templatesDir\napkin.template.md" "$novaLocalMemory\napkin_oficial.md" -Force
}

# 8. Inyeccion UNICA de GEMINI.md y AYUDA.md (Eliminando duplicado legacy en ~/.gemini/GEMINI.md)
$geminiRules = Join-Path $repoRoot "GEMINI.md"
$ayudaFile = Join-Path $repoRoot "AYUDA.md"
if (Test-Path $geminiRules) {
    Copy-Item $geminiRules "$geminiDir\config\GEMINI.md" -Force
    if (Test-Path "$geminiDir\GEMINI.md") {
        Remove-Item "$geminiDir\GEMINI.md" -Force -ErrorAction SilentlyContinue
    }
    Write-Host "[OK] Reglas GEMINI.md configuradas con inyeccion unica (~3.200 tokens ahorrados)." -ForegroundColor Green
}
if (Test-Path $ayudaFile) {
    Copy-Item $ayudaFile "$geminiDir\config\AYUDA.md" -Force
}

# Reglas automaticas (hooks): el sistema vigila las leyes, no el modelo
& $novaPython "$novaCore\instalar_hooks.py"

# Guardian de sesion en Inicio de Windows + Doctor + arranque inmediato
$startupDir = [Environment]::GetFolderPath("Startup")
if (Test-Path "$novaLocalScripts\start_session_guard.vbs") {
    Copy-Item "$novaLocalScripts\start_session_guard.vbs" (Join-Path $startupDir "Nova_SessionGuard.vbs") -Force
    Start-Process -FilePath "wscript.exe" -ArgumentList "`"$novaLocalScripts\start_session_guard.vbs`""
}
# v3.2: Doctor multiplataforma (enlaces viejos, carpeta rota de la v3.1, hooks, navegador) + Doctor de Windows
if (Test-Path "$novaLocalScripts\nova_doctor.py") {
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
$promptCorto = "Hola Nova, soy $nombre. Acabo de instalarte: presentate en 3 lineas y ofreceme lo opcional de uno en uno."
$welcomeFilePath = "$geminiDir\antigravity\primer_mensaje.txt"
Set-Content -Path $welcomeFilePath -Value $promptCorto -Encoding UTF8
try { Set-Clipboard -Value $promptCorto } catch {}

# 9. COMPROBACION DE PUNTA A PUNTA (v3.4.3): el hook frena de verdad y Antigravity carga a Nova (cerrarlo, abrirlo y
#    esperar tu primer mensaje). Lo hace el bot (igual en Windows, macOS y Linux).
Write-Host ""
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "   ULTIMO PASO: COMPROBAR QUE ANTIGRAVITY YA ES NOVA" -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "Tu primer mensaje ya esta copiado (Ctrl + V en el chat de Antigravity):" -ForegroundColor Gray
Write-Host "   $promptCorto" -ForegroundColor White
$estadoVerif = 3
if (Test-Path "$novaLocalScripts\nova_bot.py") {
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
