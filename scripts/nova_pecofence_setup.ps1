# ==============================================================================
# ORDEN DEL ESCRITORIO CON PECOFENCE (solo Windows; lo pide el usuario)
# Instala DayuanJiang.PecoFence y estructura 5 cajas simetricas sin overflow:
# 1. Programacion & IA | 2. Juegos, DJ & Web | 3. Carpetas & Documentos |
# 4. Temporal (Borrar al final) | 5. Sistema
#   nova_pecofence_setup.ps1          instala PecoFence con winget (acepta sus condiciones) y ordena el escritorio
#   nova_pecofence_setup.ps1 -Abrir   solo lo abre, si ya esta instalado
# Antes de tocar nada guarda el estado del escritorio: pecofence-cli snapshot (before-nova-setup).
# ==============================================================================
param([switch]$Abrir)

$ErrorActionPreference = "Stop"

# 1. Instalar PecoFence si no existe
$pkgList = Get-ChildItem -Path "$env:LOCALAPPDATA\Microsoft\WinGet\Packages" -Filter "DayuanJiang.PecoFence*" -Directory -ErrorAction SilentlyContinue
if ($Abrir -and -not $pkgList) { Write-Output "PecoFence no esta instalado."; exit 1 }
if (-not $pkgList) {
    Write-Output "[NOVA] Instalando DayuanJiang.PecoFence via winget..."
    winget install --id DayuanJiang.PecoFence --accept-package-agreements --accept-source-agreements
    $pkgList = Get-ChildItem -Path "$env:LOCALAPPDATA\Microsoft\WinGet\Packages" -Filter "DayuanJiang.PecoFence*" -Directory
}

$pkgDir = $pkgList[0].FullName
$cli = (Get-ChildItem -Path $pkgDir -Filter "pecofence-cli.exe" -Recurse)[0].FullName
$exe = (Get-ChildItem -Path $pkgDir -Filter "pecofence.exe" -Recurse)[0].FullName

# 2. Arrancar proceso persistente
if (-not (Get-Process -Name "pecofence" -ErrorAction SilentlyContinue)) {
    Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = "`"$exe`"" } | Out-Null
    Start-Sleep -Seconds 3
}

if ($Abrir) { Write-Output "PecoFence abierto."; exit 0 }

# 3. Snapshot de seguridad + Tema Dark Acrylic
& $cli snapshot save before-nova-setup --ascii | Out-Null
& $cli settings set theme dark --ascii | Out-Null
& $cli fence set inbox desktopLayout false --ascii | Out-Null
& $cli fence rename inbox "Sistema" --ascii | Out-Null

# 4. Detectar o crear las 4 cajas virtuales
$fences = & $cli fence list --compact --ascii | ConvertFrom-Json
$virtuals = @($fences | Where-Object { $_.kind -eq "virtual" })

$titles = @("Programacion & IA", "Carpetas & Documentos", "Temporal (Borrar al final)", "Juegos, DJ & Web")
$fenceIds = @{}

for ($i = 0; $i -lt $titles.Count; $i++) {
    $t = $titles[$i]
    $existing = $virtuals | Where-Object { $_.title -eq $t }
    if ($existing) {
        $fenceIds[$t] = $existing.id
        continue
    }
    if ($i -lt $virtuals.Count) {
        $id = $virtuals[$i].id
        & $cli fence rename $id $t --ascii | Out-Null
        $fenceIds[$t] = $id
        continue
    }
    $created = & $cli fence create --title $t --rect 24,500,580,480 --compact --ascii | ConvertFrom-Json
    $fenceIds[$t] = $created.fence.id
}

# 5. Clasificar items automaticamente por patrones de nombre y tipo
$items = & $cli item list --compact --ascii | ConvertFrom-Json
$devPatterns  = "Antigravity|Eclipse|NetBeans|PyCharm|WebStorm|DBeaver|Docker|MongoDB|Postman|Laragon|VirtualBox|Responsively|Git|Code|Cursor|Android Studio|IntelliJ"
$gamePatterns = "Steam|Play Games|Discord|NVIDIA|VirtualDJ|Serato|Mixxx|TikTok|QuickTime|Brave|Edge|Chrome|Google Drive|Google Docs|Google Sheets|Google Slides|Epic|Riot|Battle\.net|Spotify|VLC|BlueStacks|VALORANT|Twitch|OBS|CapCut|Corel|Inkscape|ASIO4ALL"
$tempFolderPatterns = "pruebas|temp|temporal|scratch|test"

$toDev   = @($items | Where-Object { $_.kind -in @("programs", "shortcuts") -and $_.fileName -match $devPatterns } | ForEach-Object { $_.id })
$toGames = @($items | Where-Object { $_.kind -in @("programs", "shortcuts") -and $_.fileName -notmatch $devPatterns -and $_.fileName -match $gamePatterns } | ForEach-Object { $_.id })
$toSys   = @($items | Where-Object { $_.kind -in @("programs", "shortcuts") -and $_.fileName -notmatch $devPatterns -and $_.fileName -notmatch $gamePatterns } | ForEach-Object { $_.id })
$toTemp  = @($items | Where-Object { $_.kind -in @("documents", "images", "music", "video", "archives") -or ($_.kind -eq "folders" -and $_.fileName -match $tempFolderPatterns) } | ForEach-Object { $_.id })
$toDocs  = @($items | Where-Object { $_.kind -eq "folders" -and $_.fileName -notmatch $tempFolderPatterns } | ForEach-Object { $_.id })

if ($toDev.Count -gt 0)   { & $cli item move @toDev   --to $fenceIds["Programacion & IA"] --ascii | Out-Null }
if ($toGames.Count -gt 0) { & $cli item move @toGames --to $fenceIds["Juegos, DJ & Web"] --ascii | Out-Null }
if ($toSys.Count -gt 0)   { & $cli item move @toSys   --to inbox --ascii | Out-Null }
if ($toDocs.Count -gt 0)  { & $cli item move @toDocs  --to $fenceIds["Carpetas & Documentos"] --ascii | Out-Null }
if ($toTemp.Count -gt 0)  { & $cli item move @toTemp  --to $fenceIds["Temporal (Borrar al final)"] --ascii | Out-Null }

# 6. Calcular geometria adaptable a la resolucion del monitor principal
$monitors = & $cli monitor list --compact --ascii | ConvertFrom-Json
$primary = ($monitors | Where-Object { $_.primary })[0]
$workW = $primary.workArea.w
$colW = 640
$leftX = 24
$rightX = $workW - $colW - 24

& $cli fence move $fenceIds["Programacion & IA"] --rect "$leftX,20,$colW,420" --ascii | Out-Null
& $cli fence fit  $fenceIds["Programacion & IA"] --ascii | Out-Null
$fDev = (& $cli fence list --compact --ascii | ConvertFrom-Json) | Where-Object { $_.id -eq $fenceIds["Programacion & IA"] }
$yGames = $fDev.rect.y + $fDev.rect.h + 16
& $cli fence move $fenceIds["Juegos, DJ & Web"] --rect "$leftX,$yGames,$colW,500" --ascii | Out-Null
& $cli fence fit  $fenceIds["Juegos, DJ & Web"] --ascii | Out-Null

& $cli fence move $fenceIds["Carpetas & Documentos"] --rect "$rightX,20,$colW,320" --ascii | Out-Null
& $cli fence fit  $fenceIds["Carpetas & Documentos"] --ascii | Out-Null
$fDocs = (& $cli fence list --compact --ascii | ConvertFrom-Json) | Where-Object { $_.id -eq $fenceIds["Carpetas & Documentos"] }
$yTemp = $fDocs.rect.y + $fDocs.rect.h + 16
& $cli fence move $fenceIds["Temporal (Borrar al final)"] --rect "$rightX,$yTemp,$colW,300" --ascii | Out-Null
& $cli fence fit  $fenceIds["Temporal (Borrar al final)"] --ascii | Out-Null
$fTemp = (& $cli fence list --compact --ascii | ConvertFrom-Json) | Where-Object { $_.id -eq $fenceIds["Temporal (Borrar al final)"] }
$ySys = $fTemp.rect.y + $fTemp.rect.h + 16
& $cli fence move inbox --rect "$rightX,$ySys,$colW,260" --ascii | Out-Null
& $cli fence fit  inbox --ascii | Out-Null

& $cli fence list --fields id,title,rect,fit,itemCount --pretty --ascii
& $cli status --pretty --ascii
