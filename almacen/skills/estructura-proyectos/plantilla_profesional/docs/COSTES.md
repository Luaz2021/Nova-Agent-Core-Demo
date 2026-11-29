# Costes · {{NOMBRE_PROYECTO}}

Solo en proyectos de CLIENTE (en pruebas, webs de amigos y propias el despliegue es a 0 € y esta hoja no hace falta).
Objetivo: que el presupuesto al cliente cubra TODO lo que el proyecto cuesta, incluidas las herramientas de IA, y
saber en cada momento cuánto se ha gastado frente a lo presupuestado.

**Presupuesto aprobado:** {{importe}} € · Documento: `documentos_generados\{{proyecto}}\presupuesto...pdf`
(lo genera Nova con `redactar.py`, tipo `presupuesto`) · Fecha de aprobación: {{AAAA-MM-DD}}

## 1. Costes del servicio (lo que el proyecto necesita para funcionar)
Preferible que estas cuentas estén **a nombre del cliente** (hosting, dominio, Cloudflare...): si no, al entregar hay
que traspasarlas. Si las paga el usuario, se refacturan.

| Concepto | Proveedor y plan | € / mes | € puntual | A nombre de | Lo paga | Desde |
|---|---|---|---|---|---|---|
| Hosting backend | {{...}} | | | {{cliente / el usuario}} | | |
| Base de datos | {{...}} | | | | | |
| Hosting front / CDN | {{...}} | | | | | |
| Dominio | {{...}} | | | | | |
| Cloudflare (plan) | {{Free / Pro}} | | | | | |
| Correo / avisos | {{...}} | | | | | |
| Copias de seguridad | {{...}} | | | | | |

## 2. Herramientas del usuario que se usan en el proyecto (se reparten entre proyectos)
Reparto: % del mes dedicado a este proyecto (o tokens reales de `scripts\nova_cost_logger.py`).

| Herramienta | € / mes total | % para este proyecto | € para este proyecto | Para qué se usa aquí |
|---|---|---|---|---|
| Claude | | | | |
| Google (Gemini / Antigravity) | | | | |
| Tripo | | | | |
| Higgsfield / Katana | | | | |
| {{otra}} | | | | |

## 3. Compras puntuales (licencias, fuentes de pago, fotos, plantillas...)
| Fecha | Qué | € | Licencia a nombre de |
|---|---|---|---|

## 4. Resumen
| | Presupuestado | Gastado hasta hoy | Previsto al terminar |
|---|---|---|---|
| Servicio (1) | | | |
| Herramientas (2) | | | |
| Compras (3) | | | |
| Horas del usuario | | | |
| **Total** | | | |

Aviso: si el gastado llega al **80 %** de lo presupuestado antes del último hito, avisar al usuario (Nova o Claude) para
hablar con el cliente ANTES de pasarse.

## 5. Costes mensuales después de la entrega
Lo que el cliente seguirá pagando cada mes (hosting, dominio, Cloudflare, mantenimiento) y quién lo paga. Se le explica
por escrito en la entrega.
