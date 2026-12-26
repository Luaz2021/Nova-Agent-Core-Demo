<#
.SYNOPSIS
    Git Clone Sentinel Wrapper (Windows)
    Intercepta 'git clone' para escanear automaticamente proyectos de terceros en <400ms a 0 tokens.
    Todo el trabajo lo hace git_clone_sentinel.py, comun a Windows, macOS y Linux.
    Ubicacion: <NOVA_HOME>\antigravity\herramientas\seguridad\git_clone_sentinel.ps1
#>

$NovaCentinela = Join-Path $PSScriptRoot "git_clone_sentinel.py"
$NovaBuscarPython = Join-Path $PSScriptRoot "..\..\scripts\nova_python.ps1"

function git-clone-guard {
    # Sin param(): asi las opciones de git (-b, --depth...) pasan tal cual. En el sandbox de Antigravity el atajo python.exe
    # no funciona: hace falta la ruta completa del Python de este equipo.
    . $NovaBuscarPython
    & (Get-NovaPython) $NovaCentinela @args
}

# Alias opcional
Set-Alias -Name git-safe -Value git-clone-guard
