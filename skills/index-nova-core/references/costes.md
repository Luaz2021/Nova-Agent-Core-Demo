# Eficiencia de costos, telemetria y barra de tokens (detalle de la Ley 18 de GEMINI.md)

- Cada llamada extra a herramientas cuesta `~2.052 + 0.1*P_0` tokens de KV-cache: agrupa lecturas en lotes paralelos y manda lo mecanico y barato
  (resumir, clasificar, extraer) a la Capa 0 (IA local), si esta instalada.
- **Freno real = el hook** (gasto ponderado, 2 fallos -> asesor), no un tope fijo de llamadas: en un ENCARGO terminas sin pedir "sigue" (Ley 1);
  si te atascas, para y explica. Auditorias de lectura: inventario completo, nunca recortado.
- **Archivos masivos y documentos:** prohibido `read_file`/`write_file` directo sobre `.ipynb` (> 100 lineas), `.jsonl`, datasets o
  `.pdf`/`.docx`/`.xlsx`/`.pptx` pesados. `.ipynb` siempre via micro-script Python; documentos del chat por `<NOVA_HOME>/nova_core/resumir.py`
  (o `conversor.py`) a 0 tokens.
- **Costo** (`antigravity/scripts/nova_cost_logger.py`) y telemetria (`antigravity/scripts/nova_turn_telemetry.py`):
  `Costo = Factor_Modelo (Hydrogen=1, Neon/Carbon=4, Opus=10; todo Gemini en 1 bolsa, Claude/GPT aparte) * SUM(in_k*1.0 + cache_k*0.1 + out_k*6.0)`.
- Prohibido cambiar de modelo con historial `> 30k` (invalida el KV-cache; el Orchestrator lo hace en cada relevo: solo para lo enorme).
- **Barra de 1 linea** (`Envio | Cache | Salida - llamadas | Buffer | Total tokens`): verde en la 1a respuesta, silencio hasta `200k`, avisos a
  `200k / 350k / 500k` (Ley 16; Antigravity compacta solo hacia ~100k).
- Prohibido mostrar bloques de codigo en el chat salvo que el usuario los pida.
