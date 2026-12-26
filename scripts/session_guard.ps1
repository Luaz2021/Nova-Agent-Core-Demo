<#
.SYNOPSIS
    Guardian silencioso de sesion de Antigravity (Nova Session Guard v3.2, Windows).
    - Con Antigravity abierto mantiene vivos el Buffer Guardian, el Puente de adjuntos y Nova Voz (si esta).
    - Al abrir Antigravity: Nova Doctor en segundo plano y, si Nova Sync esta configurado, "sincroniza" (baja).
    - Mientras esta abierto: atiende los pedidos de sync de Nova (memory\pedir_sync.json), porque Antigravity no
      deja a Nova escribir en una unidad de red o de la nube. Solo ejecuta nova_sync.py con modos permitidos.
    - Al cerrar Antigravity: apaga los servicios y, si Nova Sync esta configurado, "sube los cambios".
    - v3.2: Nova Voz Live (si hay GEMINI_API_KEY) o la voz clasica, las dos con el MONITO FLOTANTE fuera de
      Antigravity. Al cerrar apaga tambien el monito y los paneles sidecar huerfanos.
    - v3.2: "abierto" = Antigravity CON VENTANA. Sus procesos auxiliares huerfanos (sidecars) seguian vivos tras
      cerrar y el guardian creia que seguia abierto: nunca apagaba servicios ni guardaba.
#>
$ErrorActionPreference = "SilentlyContinue"
$scriptDir = $PSScriptRoot
$agDir = Split-Path $scriptDir -Parent
$memDir = Join-Path $agDir "memory"
$syncPy = Join-Path $scriptDir "nova_sync.py"
$syncCfg = Join-Path (Split-Path $agDir -Parent) "config\nova_sync.json"
$pedidoSync = Join-Path $memDir "pedir_sync.json"
$resultadoSync = Join-Path $memDir "sync_resultado.txt"

# v3.4: UN SOLO guardian por instalacion. Antes cada actualizacion, el Doctor y el Inicio de Windows lanzaban otro y se
# acumulaban (se vieron 2 en un equipo real y 14 en pruebas). El candado va atado a ESTA carpeta: uno de otra instalacion
# (pruebas) no bloquea al bueno. Se suelta solo al cerrarse el proceso.
$huellaDir = [BitConverter]::ToString([Security.Cryptography.SHA1]::Create().ComputeHash([Text.Encoding]::UTF8.GetBytes($agDir.ToLower()))).Replace("-", "").Substring(0, 12)
$global:candadoGuardian = New-Object System.Threading.Mutex($false, "Local\NovaSessionGuard_$huellaDir")
$tengoCandado = $false
try { $tengoCandado = $global:candadoGuardian.WaitOne(0) } catch [System.Threading.AbandonedMutexException] { $tengoCandado = $true }
if (-not $tengoCandado) { exit 0 }   # ya hay un guardian vigilando esta Nova

function Test-AntigravityAbierto {
    @(Get-Process -Name "Antigravity" -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne [IntPtr]::Zero }).Count -gt 0
}

# v3.2 (17/11): Nova Voz Live (conversacion en tiempo real con Gemini Live) solo si hay clave de Gemini
function Test-ClaveGemini {
    foreach ($n in @("GEMINI_API_KEY", "GOOGLE_API_KEY")) {
        if ([Environment]::GetEnvironmentVariable($n, "Process")) { return $true }
        if ([Environment]::GetEnvironmentVariable($n, "User")) { return $true }
    }
    $sec = Join-Path (Split-Path $agDir -Parent) "config\secrets.env"
    if ((Test-Path $sec) -and (Select-String -Path $sec -Pattern '^\s*(GEMINI|GOOGLE)_API_KEY\s*=\s*\S' -Quiet)) { return $true }
    return $false
}

# Voz, aduana, monito flotante, puente y buffer: viven solo con Antigravity abierto
function Stop-ServiciosNova {
    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
        $_.CommandLine -like "*nova_buffer_guardian.py*" -or $_.CommandLine -like "*nova_puente_capturas.py*" -or
        ($_.Name -match '^pythonw?(\.exe)?$' -and ($_.CommandLine -like "*nova_voz.py*" -or
            $_.CommandLine -like "*nova_voz_live.py*" -or $_.CommandLine -like "*nova_widget.py*"))
    } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
}

# Paneles "sidecar" de Antigravity (Antigravity.exe en modo Node) que se quedan huerfanos al cerrarlo
function Stop-SidecarsHuerfanos {
    Get-CimInstance Win32_Process -Filter "Name='Antigravity.exe'" -ErrorAction SilentlyContinue | Where-Object {
        $_.CommandLine -like "*sidecar_sdk*" -and $_.CreationDate -lt (Get-Date).AddSeconds(-60)
    } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
}

. "$scriptDir\nova_python.ps1"
function Get-PyConsola { $p = Get-NovaPython; if ($p -and (Test-Path $p)) { return $p }; return "python.exe" }

function Invoke-NovaSync([string]$modo, [string[]]$extra = @()) {
    if (-not (Test-Path $syncPy)) { return }
    $py = Get-PyConsola
    $out = & $py "$syncPy" $modo @extra 2>&1 | Out-String
    Set-Content -Path $resultadoSync -Value ($out.TrimEnd() + "`r`n[FIN]") -Encoding UTF8
}

function Invoke-PedidoSync {
    if (-not (Test-Path $pedidoSync)) { return }
    $modo = $null; $extra = @()
    try {
        $j = Get-Content $pedidoSync -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($j.modo -in @("bajar", "subir", "espejo", "estado", "configurar")) { $modo = $j.modo }
        $a = @($j.args); $i = 0
        while ($i -lt $a.Count) {   # lista blanca de opciones (nunca --forzar desde el chat)
            if ($a[$i] -in @("--carpeta", "--nombre") -and ($i + 1) -lt $a.Count) { $extra += @($a[$i], [string]$a[$i + 1]); $i += 2; continue }
            if ($a[$i] -in @("--si", "--simular")) { $extra += $a[$i] }
            $i++
        }
    } catch {}
    Remove-Item $pedidoSync -Force -ErrorAction SilentlyContinue
    if ($modo) { Invoke-NovaSync $modo $extra }
}

while ($true) {
    # 1. Esperar a que Antigravity se abra
    $vueltas = 0
    while (-not (Test-AntigravityAbierto)) {
        if ($vueltas -eq 0) { Stop-ServiciosNova }               # restos de una sesion anterior
        if ($vueltas % 15 -eq 0) { Stop-SidecarsHuerfanos }      # cada ~30 s
        $vueltas++
        Start-Sleep -Seconds 2
    }

    # 2. Al abrir: Doctor (segundo plano) y "sincroniza" si Nova Sync esta configurado
    $doctorPs = "$scriptDir\nova_doctor.ps1"
    $doctorPy = "$scriptDir\nova_doctor.py"
    if (Test-Path $doctorPy) {   # v3.2: Doctor multiplataforma REPARANDO al abrir (llama tambien al de Windows)
        Start-Process -FilePath (Get-PyConsola) -ArgumentList "`"$doctorPy`" --reparar" -WindowStyle Hidden
    } elseif (Test-Path $doctorPs) {
        Start-Process -FilePath "powershell.exe" -ArgumentList "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$doctorPs`" -AlAbrir" -WindowStyle Hidden
    }
    if (Test-Path $syncCfg) { Invoke-NovaSync "bajar" }

    $vozScript  = "$agDir\herramientas\voz\nova_voz.py"
    $vozLiveScript = "$agDir\herramientas\voz\nova_voz_live.py"
    $vozApagada = "$agDir\voice_cache\voz_apagada.flag"
    $vozPyw = Get-NovaPython -W
    if (-not (Test-Path $vozPyw)) { $vozPyw = (Get-Command pythonw.exe -ErrorAction SilentlyContinue).Source }
    $bufferScript = "$scriptDir\nova_buffer_guardian.py"
    $puenteScript = "$scriptDir\nova_puente_capturas.py"
    $pywCmd = (Get-Command pythonw.exe -ErrorAction SilentlyContinue).Source
    if (-not $pywCmd) { $pywCmd = "pythonw.exe" }

    # 3. Mientras este abierto: servicios vivos (cada 15 s) y pedidos de sync (cada 3 s)
    $sinVentana = 0
    while ($sinVentana -lt 3) {   # 3 revisiones seguidas sin ventana (~9 s) = cerrado
        if (Test-AntigravityAbierto) { $sinVentana = 0 } else { $sinVentana++; Start-Sleep -Seconds 3; continue }
        # 09/11: el puente de adjuntos va PRIMERO (si el usuario sube algo nada mas abrir, que ya este escuchando) y con el
        # Python directo (el pythonw de WindowsApps es un lanzador intermedio y tarda mas en arrancar).
        if (Test-Path $puenteScript) {
            $runningPte = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '^pythonw?(\.exe)?$' -and $_.CommandLine -like "*nova_puente_capturas.py*--daemon*" }
            if (-not $runningPte) {
                $ptePyw = if ($vozPyw) { $vozPyw } else { $pywCmd }
                Start-Process -FilePath $ptePyw -ArgumentList "`"$puenteScript`" --daemon" -WindowStyle Hidden
            }
        }
        if (Test-Path $bufferScript) {
            # solo procesos de Python con el script en modo daemon (antes contaba cualquier proceso que nombrara el
            # script, p. ej. una consola que lo mencionaba, y entonces no lo relanzaba: 08/11 el puente estuvo parado)
            $runningBuf = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '^pythonw?(\.exe)?$' -and $_.CommandLine -like "*nova_buffer_guardian.py*--daemon*" }
            if (-not $runningBuf) {
                # 09/11: con el atajo pythonw de WindowsApps NO arrancaba desde el guardian (hoy 4 de 8 conversaciones
                # sin copia en memory\chat_logs). Python directo, como el puente de adjuntos.
                $bufPyw = if ($vozPyw) { $vozPyw } else { $pywCmd }
                Start-Process -FilePath $bufPyw -ArgumentList "`"$bufferScript`" --daemon" -WindowStyle Hidden
            }
        }
        # v3.2: con clave de Gemini -> NOVA VOZ LIVE (conversacion + monito flotante) y nova_voz.py solo como aduana.
        # Sin clave -> la voz clasica (nova_voz.py), tambien con el monito flotante.
        # v3.4.2: la ADUANA (adjuntos y claves) arranca SIEMPRE, aunque la voz este apagada o no instalada.
        # Antes, con voz_apagada.flag y sin Voz Live no se lanzaba nada y lo pegado en el chat iba a la nube sin aduana.
        # Si faltan las librerias de voz, nova_voz.py se queda solo en modo aduana por su cuenta.
        $live = $vozPyw -and (Test-Path $vozLiveScript) -and (Test-ClaveGemini)
        if ($vozPyw -and (Test-Path $vozScript)) {
            $runningVoz = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '^pythonw?(\.exe)?$' -and $_.CommandLine -like "*nova_voz.py*" }
            if (-not $runningVoz) {
                $soloAduana = $live -or (Test-Path $vozApagada)
                $argsVoz = if ($soloAduana) { "`"$vozScript`" --solo-aduana" } else { "`"$vozScript`"" }
                Start-Process -FilePath $vozPyw -ArgumentList $argsVoz -WindowStyle Hidden
            }
        }
        if ($live -and -not (Test-Path $vozApagada)) {
            $runningLive = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '^pythonw?(\.exe)?$' -and $_.CommandLine -like "*nova_voz_live.py*" }
            if (-not $runningLive) {
                Start-Process -FilePath $vozPyw -ArgumentList "`"$vozLiveScript`"" -WindowStyle Hidden
            }
        }
        for ($i = 0; $i -lt 5; $i++) { Invoke-PedidoSync; Start-Sleep -Seconds 3 }
    }

    # 4. Antigravity se CERRO -> apagar servicios
    Stop-ServiciosNova
    Stop-SidecarsHuerfanos
    Remove-Item $vozApagada -Force -ErrorAction SilentlyContinue
    $mcpScript = "$scriptDir\nova_mcp.py"
    if ($vozPyw -and (Test-Path $mcpScript)) {
        Start-Process -FilePath $vozPyw -ArgumentList "`"$mcpScript`" apagar" -WindowStyle Hidden -Wait
    }
    # v4: puente de contexto, revisor semanal (informe si el ultimo tiene 7+ dias) y copia de la ultima conversacion
    $sesionScript = "$scriptDir\nova_sesion.py"
    if ($vozPyw -and (Test-Path $sesionScript)) {
        Start-Process -FilePath $vozPyw -ArgumentList "`"$sesionScript`" --guardar" -WindowStyle Hidden -Wait
    }

    # 5. "Sube los cambios" al cerrar (solo si Nova Sync esta configurado)
    if (Test-Path $syncCfg) { Invoke-NovaSync "subir" }

    Start-Sleep -Seconds 5
}
