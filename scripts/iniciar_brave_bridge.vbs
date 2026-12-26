' Lanza el puente Nova <-> navegador en segundo plano (Windows). En macOS y Linux: python nova_lanzar.py brave
' v4: con el Python de Nova, no con el "pythonw" del PATH. Si no arranca, avisa y deja el motivo en
' %USERPROFILE%\.gemini\antigravity\memory\registros\brave.log
Set WshShell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
nova = WshShell.ExpandEnvironmentStrings("%USERPROFILE%") & "\.gemini"
pyw = nova & "\nova_env\Scripts\pythonw.exe"
If Not fso.FileExists(pyw) Then pyw = "pythonw.exe"
On Error Resume Next
WshShell.Run """" & pyw & """ """ & nova & "\antigravity\scripts\nova_lanzar.py"" brave --avisar", 0, False
If Err.Number <> 0 Then MsgBox "Nova no encuentra su Python. Pasa el Doctor: nova_doctor.py --reparar", 48, "Nova"
