' Lanza el vigilante de codigo sin ventana (Windows). En macOS y Linux: python nova_lanzar.py vigia
Set WshShell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
nova = WshShell.ExpandEnvironmentStrings("%USERPROFILE%") & "\.gemini"
pyw = nova & "\nova_env\Scripts\pythonw.exe"
If Not fso.FileExists(pyw) Then pyw = "pythonw.exe"
WshShell.Run """" & pyw & """ """ & nova & "\antigravity\scripts\nova_lanzar.py"" vigia --avisar", 0, False
