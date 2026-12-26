' Lanza el centinela (equipo despierto en tareas largas) sin ventana (Windows). En macOS y Linux: python nova_lanzar.py despierta
Set WshShell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
nova = WshShell.ExpandEnvironmentStrings("%USERPROFILE%") & "\.gemini"
pyw = nova & "\nova_env\Scripts\pythonw.exe"
If Not fso.FileExists(pyw) Then pyw = "pythonw.exe"
WshShell.Run """" & pyw & """ """ & nova & "\antigravity\scripts\nova_lanzar.py"" despierta --avisar", 0, False
