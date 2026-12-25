# Protocolo rojo / azul (genérico) · 16/12/2026

Cómo trabajan juntos el atacante y el defensor en un lab de pentest local (`<lab>` = `C:\Lab\pentest\<proyecto>` en Windows, `~/Lab/pentest/<proyecto>` en macOS y Linux).
Reglas de fondo: `REGLAS_PENTEST.md` (mismo directorio).

## 1. Papeles

| Papel | Quién | Qué hace | Qué NO hace |
|---|---|---|---|
| **Rojo** (atacante) | Claude en una **sesión nueva**, o Nova en una **conversación nueva** | Ataca el lab, reproduce y escribe tickets | No ve informes de auditoría, ni el código de los arreglos antes de volver a atacar, ni la rama azul |
| **Neon** (orquestador azul y revisor) | Nova con Gemini Neon, **conversación nueva** | Lee los tickets, prioriza, reparte a Carbon, **revisa cada parche** (diff y tests) y decide si va a reataque | No programa los parches; no aprueba su propio trabajo |
| **Parcheador** | Subagente de Neon con **Gemini Neon (High)**. **Carbon SOLO para parcheo en vivo durante una sesión de pentest** (Carbon como jefe con subagentes gasta la cuota en minutos) | Arregla UN ticket cada vez, con su test, en la rama azul | No toca el lab, ni `deploy/`, ni cambia el modelo de datos, el login o lo legal sin OK |
| **El usuario** | — | Da los OK, actualiza la copia del código del lab y pasa el turno | — |
| **Claude principal** (si hay cuota) | Esta conversación | Segunda opinión de los parches gordos y del cierre | — |

Rojo y azul **no comparten conversación**. La única vía entre ellos es el **buzón** (archivos).

## 2. El buzón (cómo se comunican)

Nadie habla con nadie directamente: cada uno deja archivos y el usuario pasa el turno («mira el buzón»).

```
<lab>/
  rojo/A_informe_completo/INFORME_ROJO_<fecha>.md    ← solo rojo (y el usuario)
  rojo/trabajo/                                      ← scripts t_*.py y evidencias del rojo
  buzon/para_azul/R-XX.md                            ← TICKET del rojo para el azul
  buzon/para_azul/R-XX_reataque.md                   ← resultado del reataque
  buzon/para_rojo/R-XX_listo.md                      ← aviso del azul: «listo para reatacar»
  azul/1_informe_arreglos/A-XX.md                    ← solo azul: qué se cambió y por qué
  cierre/ACTA_<fecha>.md                             ← tabla final, la firma el usuario
```

**Lo que cruza el buzón es mínimo, para que el rojo siga a ciegas:**
- rojo → azul: el ticket completo (qué pasa, cómo reproducirlo, evidencia sin secretos, script `t_*.py`).
- azul → rojo: SOLO `R-XX`, rama y commit, y «listo para reatacar». **Nunca cómo se ha arreglado.**

## 3. Ciclo

1. **Rojo** ataca y deja el informe + un ticket por hallazgo en `buzon/para_azul/`.
2. **El usuario** abre una conversación nueva de Nova (Neon) con el prompt de Neon (abajo).
3. **Neon** ordena los tickets (crítica → baja), separa los que necesitan decisión del usuario y reparte los demás a
   Carbon, de uno en uno.
4. **Carbon** arregla en la rama `azul/<fecha>` del repo del proyecto (NO en el lab), un commit por ticket con su
   test, y se lo devuelve a Neon.
5. **Neon** revisa el diff y ejecuta la suite. Si vale: `azul/1_informe_arreglos/A-XX.md` y
   `buzon/para_rojo/R-XX_listo.md`. Si no: vuelve a Carbon.
6. **El usuario** actualiza la copia del lab desde la rama azul (`git archive azul/<fecha>`, ver la guía del lab).
7. **Rojo** (sesión NUEVA otra vez, o la misma si no ha visto nada del azul) vuelve a lanzar SOLO los scripts de
   los tickets listos y deja `R-XX_reataque.md`: **OK** (ya no se reproduce), **FALLA** (con la evidencia nueva)
   o **NO CONCLUYENTE** (no se pudo probar: sesión rota, 500, script que no arranca). NO CONCLUYENTE no cierra el ticket.
8. Repetir 3-7 hasta que no queden críticas ni altas abiertas. Luego **cierre**: acta con la tabla
   R-XX → A-XX → reataque, lo aceptado como riesgo (con motivo y quién lo acepta) y lo pendiente.

## 4. Plantillas

**Ticket (rojo → azul), `buzon/para_azul/R-XX.md`:**
```
# R-XX · <GRAVEDAD> · <título corto>
Nivel: <0-8> · Dónde: <endpoint o archivo:línea>
Qué pasa: <2-3 líneas>
Reproducir: docker compose exec ataque python3 /trabajo/t_<script>.py   (esperado ahora: VULNERABLE)
Evidencia: rojo/trabajo/evidencias/<archivo>   (petición, respuesta y con qué usuario; sin tokens ni contraseñas)
Control: <qué se probó que NO debía fallar, y no falló>
Arreglo sugerido: <opcional, 1-3 líneas>
```

**Listo (azul → rojo), `buzon/para_rojo/R-XX_listo.md`:**
```
R-XX listo para reatacar · rama azul/<fecha> · commit <hash> · <fecha y hora>
```

**Reataque (rojo → azul), `buzon/para_azul/R-XX_reataque.md`:**
```
R-XX · reataque <fecha> · commit probado <hash> · OK | FALLA | NO CONCLUYENTE
<si FALLA: qué se reproduce ahora y evidencia nueva>
<si NO CONCLUYENTE: qué impidió probarlo; el ticket sigue abierto>
```

---

## 5. Prompt para NEON (pegar en una conversación NUEVA de Antigravity)

```
Eres NEON, orquestador y revisor del equipo AZUL en el lab de pentest de <PROYECTO>.
Lee primero: ~/.gemini/antigravity/herramientas/seguridad/PROTOCOLO_ROJO_AZUL.md
y REGLAS_PENTEST.md (mismo directorio).

Datos de esta ronda:
- Lab: <lab>   · Tickets: buzon/para_azul/R-*.md
- Repo del proyecto: <RUTA_REPO>   · Rama base: <RAMA_BASE>   · Rama azul: azul/<AAAA-MM-DD>
- Suite: <COMANDO_TESTS>
- Decisiones reservadas al usuario: cambios del modelo de datos o del esquema, login y sesiones, legal/RGPD, despliegue.

Tu trabajo:
1. Lee TODOS los tickets y haz una tabla: R-XX, gravedad, ¿lo puede arreglar Carbon solo? (sí / necesita
   decisión del usuario y por qué). Enséñamela antes de empezar y espera mi OK.
2. Crea la rama azul desde la rama base. Reparte a Carbon (subagente) UN ticket cada vez, de más grave a menos,
   con el prompt de Carbon del protocolo rellenado.
3. Revisa cada parche tú: diff mirado, que haya buscado el mismo fallo en las rutas hermanas, suite ejecutada de verdad y el script del ticket entendido. Si no vale,
   devuélvelo a Carbon con el motivo. No apruebes nada sin haber ejecutado la suite.
4. Por cada parche aprobado: azul/1_informe_arreglos/A-XX.md (qué y por qué) y buzon/para_rojo/R-XX_listo.md
   (SOLO rama, commit y "listo"; nunca cómo se arregló).
5. Nada de push, ni de tocar el lab, ni deploy/, ni el servidor real. Nada de leer rojo/trabajo/ más allá del
   script y la evidencia de cada ticket.
6. Al acabar: resumen con la tabla R-XX → commit → estado, lo que espera decisión del usuario, y la suite final.
```

## 6. Prompt para el PARCHEADOR (Neon High; Carbon solo en vivo). Lo rellena Neon para cada ticket

```
Eres el PARCHEADOR del equipo AZUL. Arreglas UN solo hallazgo.

Ticket: <pegar R-XX.md completo>
Repo: <RUTA_REPO>   · Rama: azul/<AAAA-MM-DD> (ya creada; no cambies de rama)
Suite: <COMANDO_TESTS>

Reglas:
- Arregla SOLO este ticket, con el cambio más pequeño que lo resuelva de verdad (en el servidor, nunca solo en
  la interfaz). Edita solo los trozos afectados; no reescribas archivos enteros.
- Busca el MISMO fallo en el resto del código (rutas hermanas, otros métodos, la API y la web). Si sale en más sitios con el
  mismo arreglo, arréglalos en este commit y dilo; si piden otro arreglo, no los toques: díselo a Neon para un ticket nuevo.
- Escribe un test que FALLE antes del arreglo y PASE después (el caso del ticket), más un caso normal que siga
  funcionando.
- La suite completa en verde antes de entregar.
- Un commit: "fix(R-XX): <qué>". Nada de push.
- NO toques: deploy/, el esquema de la base de datos, el login/sesiones, textos legales, dependencias (salvo que
  el ticket sea de dependencias), ni el lab. Si el arreglo bueno exige tocar algo de eso: PARA y explícaselo a Neon.
- Ni secretos ni datos reales en código, tests o mensajes.

Entrega a Neon: commit, archivos tocados, dónde más buscaste el mismo fallo y qué salió, el test nuevo, la salida de la suite (recuento) y cualquier duda.
```
