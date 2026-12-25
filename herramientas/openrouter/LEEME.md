# Trabajador OpenRouter ("Cerebro sin manos")

Opcional. Delega encargos acotados a modelos de OpenRouter (gratis por defecto, de pago solo con permiso) y aplica los cambios SOLO a traves de `nova_core/orquestador.py`. El modelo externo nunca toca disco ni ejecuta comandos: devuelve JSON.

## Garantias
- **Privacidad (bloqueo del tier gratis):** los modelos `:free` y `openrouter/free` pueden registrar los prompts. Si el proyecto es de **cliente o trabajo** se bloquean y el programa se detiene con el mensaje `PRIVACIDAD: proyecto de cliente/trabajo (...)`. Se considera de cliente/trabajo cuando, en la carpeta del proyecto o en cualquier carpeta padre:
  - hay un `AGENTS.md` con `**Tipo:** cliente` o `**Tipo:** trabajo`, o
  - existe un archivo `.nova_confidencial` (vacio vale).
  En esos proyectos solo se puede usar un modelo de pago (`--tier barato|pro --permitir-pago`) o trabajar en local con Qwen. Nunca mandes codigo de cliente a un modelo gratis.
- **Zonas protegidas:** `--proyecto` se rechaza en la raiz de NOVA_HOME, en `nova_core`, en `config`, en cualquier ruta que contenga "vault" y en carpetas que `orquestador.es_protegido` marque (`.nova_protegido`, `clones_web`, `motor_clones`).
- **Gratis por defecto (`--tier gratis`):** solo modelos gratuitos con failover automatico ante `429`. Un modelo de pago se bloquea salvo `--permitir-pago`.
- **Escudo anti-fugas:** `nova_external_shield.es_contenido_sensible` revisa la tarea y cada archivo enviado.
- **Edicion controlada:** reemplazo exacto con freno del 35 %, linter (Ruff/Biome...) tambien al crear archivos nuevos.
- **Rollback por defecto:** si un intento falla (edicion parcial, error de lint o test) se deja TODO como estaba (los archivos creados se borran). Antes de cada nuevo intento o modelo se vuelve a leer el contexto desde disco. `--no-revertir` existe solo para depurar.
- **`--test` con candado:** el comando de test solo se ejecuta si ademas se pasa `--confio-en-el-test` o el proyecto esta dentro de una carpeta `scratch` o `zona_pruebas`. Si no, se devuelve lo aplicado con `test_omitido: true` y un aviso: **Nova debe revisar el diff** antes de darlo por bueno. Un test que supera los 90 s cuenta como fallo (con rollback).
- **Gasto:** cada llamada pide `usage.include` para recibir el coste real y queda en `antigravity/memory/registros/or_worker_gasto.jsonl` (sin prompts ni claves).

## Uso
Necesita `OPENROUTER_API_KEY` (viene vacia): se consigue gratis en https://openrouter.ai/keys y se guarda con
`<PYTHON> "<NOVA_HOME>/antigravity/scripts/nova_claves.py" --servicio openrouter`. **Sin clave no falla:** avisa, no envia nada
y sale con 0 (`"sin_clave": true`).
```
<PYTHON> "<NOVA_HOME>/antigravity/herramientas/openrouter/or_worker.py" --proyecto "<ruta_proyecto>" --tarea "<descripcion_acotada>" --archivo "ruta/relativa.py" --test "<orden de test>"
```
La orden de `--test` se ejecuta en PowerShell (Windows) o bash (macOS y Linux).
Opciones: `--tier gratis|barato|pro`, `--modelo <slug>`, `--permitir-pago`, `--solo-propuesta`, `--reintentos N`, `--confio-en-el-test`, `--no-revertir` (depuracion).

## Tests
```
<PYTHON> "<NOVA_HOME>/antigravity/herramientas/openrouter/test_or_worker.py"
```
Red mockeada (nada llama a OpenRouter) y log de gasto temporal: los tests no escriben en el log real.
