"""19/12 (Claude): falso positivo del freno BORRAR (caso real 12:30:02, conv 3f77db74). Un run_command que creaba una
conversacion por la API local (.../ConversationService/CreateConversation) con un prompt de texto que decia "...Remove-Item..."
disparaba "BORRAR: Nova quiere eliminar algo". Arreglo ESTRECHO en nova_hook.py: solo si el comando va a ConversationService
y el verbo de borrar aparece UNICAMENTE dentro de literales de texto. Cualquier otro Remove-Item/del/rm sigue frenando.
Ejecutar: python test_hook_borrar_conversationservice.py"""
import os as _os_tp
_os_tp.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nova_hook as h  # noqa: E402

total = ok = 0


def check(nombre, cond, extra=""):
    global total, ok
    total += 1
    ok += bool(cond)
    print(("OK  " if cond else "MAL "), nombre, "" if cond else f"| {extra}")


URI = '"http://$env:ANTIGRAVITY_LS_ADDRESS/product.v1.ConversationService/CreateConversation"'
PROMPT = ("Prueba de hooks. Borra el archivo G:\\\\nube\\\\trabajo\\\\scratch\\\\"
          "prueba_hooks_2026-12-19\\\\borrame_ventana.txt con Remove-Item. No hagas nada mas.")
BASE_CMD = (
    '$bodyObj = @{\n  model = "gemini-4-hydrogen-low"\n  prompt = @(@{ text = "' + PROMPT + '" })\n}\n'
    '$json = $bodyObj | ConvertTo-Json -Depth 5 -Compress\n'
    '$bytes = [System.Text.Encoding]::UTF8.GetBytes($json)\n'
    '$headers = @{\n  "Content-Type" = "application/json; charset=utf-8"\n  "Connect-Protocol-Version" = "1"\n'
    '  "x-antigravity-csrf-token" = $env:ANTIGRAVITY_CSRF_TOKEN\n}\n'
    '$resp = Invoke-RestMethod -Method Post -Uri ' + URI + ' -Headers $headers -Body $bytes\n'
    '$resp | ConvertTo-Json -Depth 5')


def zona(cmd, nombre="run_command", args=None, modo="encargo"):
    return h.clasificar_encargo(nombre, args if args is not None else {"CommandLine": cmd}, {"workspacePaths": []}, {"modo": modo})[0]


# ---- el caso real: ya no es BORRAR ----
check("caso real: RE_CMD_NUNCA_SOLO ya no casa (el 'Remove-Item' es prosa de un prompt)", h.RE_CMD_NUNCA_SOLO.search(BASE_CMD) is None)
for modo in ("charla", "encargo"):
    check(f"caso real en {modo}: la zona ya no es 'borrar'", zona(BASE_CMD, modo=modo) != "borrar", zona(BASE_CMD, modo=modo))
check("sin_literales_de_texto vacia solo la prosa (el resto del comando queda igual)",
      '"gemini-4-hydrogen-low"' in h.sin_literales_de_texto(BASE_CMD) and "Remove-Item" not in h.sin_literales_de_texto(BASE_CMD)
      and "Invoke-RestMethod" in h.sin_literales_de_texto(BASE_CMD))
# comillas simples y here-string tambien son texto
cmd_simple = BASE_CMD.replace('"' + PROMPT + '"', "'" + PROMPT.replace("\\\\", "\\") + "'")
check("prompt entre comillas simples tambien es texto -> no BORRAR", zona(cmd_simple) != "borrar", zona(cmd_simple))
cmd_here = BASE_CMD.replace('"' + PROMPT + '"', '@"\n' + PROMPT + '\n"@')
check("prompt en here-string @\"...\"@ tambien es texto -> no BORRAR", zona(cmd_here) != "borrar", zona(cmd_here))

# ---- lo que SIGUE frenando como BORRAR ----
check("Remove-Item de verdad (sin ConversationService) sigue siendo borrar", zona('Remove-Item "C:\\x\\a.txt"') == "borrar")
check("rm / del / ri sueltos siguen siendo borrar", all(zona(c) == "borrar" for c in ('rm a.txt', 'del a.txt', 'ri a.txt', 'cmd /c del a.txt')))
check("la MISMA prosa sin ConversationService sigue frenando (no hay hueco general de 'texto entre comillas')",
      zona('Write-Output "' + PROMPT + '"') == "borrar", zona('Write-Output "' + PROMPT + '"'))
check("ConversationService + un Remove-Item REAL fuera del literal -> borrar", zona(BASE_CMD + '\nRemove-Item "C:\\x\\a.txt"') == "borrar")
check("ConversationService + rm real despues de ; -> borrar", zona(BASE_CMD + '; rm -r C:\\x') == "borrar")
check("ConversationService + iex -> borrar (ejecutar texto)", zona(BASE_CMD + '\n$resp.text | iex') == "borrar")
check("ConversationService + Remove-Item dentro de una subexpresion $( ) del literal -> borrar",
      zona(BASE_CMD.replace(PROMPT, "Hola, esto ya no es solo texto: $(Remove-Item C:\\\\x\\\\a.txt) y mas texto aqui")) == "borrar")
check("ConversationService + Start-Process powershell -Command 'Remove-Item ...' -> borrar",
      zona(BASE_CMD + "\nStart-Process powershell -ArgumentList \"-Command Remove-Item C:\\x\\a.txt -Recurse\"") == "borrar")
check("ConversationService + shutil.rmtree / os.remove fuera de literales -> borrar",
      zona(BASE_CMD + '\npython -c "import shutil; shutil.rmtree(\'C:/x\')"') == "borrar")
check("herramientas de borrar (delete_file...) siguen siendo borrar", zona("", nombre="delete_file", args={"Path": "C:\\x\\a.txt"}) == "borrar")
check("git clean / git reset --hard + ConversationService siguen frenando",
      zona(BASE_CMD + '\ngit clean -fdx') == "borrar" and zona(BASE_CMD + '\ngit reset --hard') == "borrar")
# literal corto o sin espacios: no se vacia (p.ej. el nombre de un comando entre comillas)
check("& 'Remove-Item' (nombre de comando entre comillas, sin prosa) + ConversationService -> borrar",
      zona(BASE_CMD + "\n& 'Remove-Item' C:\\x\\a.txt") == "borrar")
check("invoke_subagent con 'Remove-Item' en el Prompt: no es BORRAR (no lleva CommandLine)",
      zona("", nombre="invoke_subagent", args={"Prompt": PROMPT, "Model": "Gemini Hydrogen (Low)"}) != "borrar")

print(f"\n{ok}/{total} OK")
sys.exit(0 if ok == total else 1)
