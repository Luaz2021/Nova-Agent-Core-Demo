# Plataformas: Android, escritorio Windows e iOS (QA nivel 3)

> **Esto es SOLO del nivel 3** (QA final, cuando el usuario lo pide). Los niveles 1 y 2 no lanzan nada de esto: no tocan
> moviles ni ventanas. Las tres herramientas siguen el convenio de n3 (`--salida DIR` escribe `<nombre>.json` y `.md`;
> primera linea `QA-N3 <NOMBRE>: OK|FALLA|INCOMPLETO`; codigos 0 / 1 / 2 / 3; el `.md` termina siempre en `## No cubierto`).
> Estan pensadas para equipos con poca RAM: **nunca arrancan un emulador**.

## Maestro desde Gherkin (`..\gherkin_a_flujos.py --maestro`)

```
python gherkin_a_flujos.py <proyecto> --maestro <proyecto>/qa_maestro [--app-id com.x.y]
```
Escribe un `<nombre>.yaml` por escenario `@movil` (y un `config.yaml` de workspace si no existia). **No toca el qa.json.**
El appId sale de `--app-id` o de `movil.paquete`; sin ninguno, error de config (codigo 3). Las variables van como `${VAR}`: el
valor nunca se escribe en el YAML; se pasa a Maestro con `-e VAR=valor`. Los pasos solo-web (`ir`, `espera_url`) saltan el
escenario con motivo. Los selectores se escapan (Maestro los toma como regex). Un YAML escrito a mano con el mismo nombre no se pisa.
Gramatica completa en la cabecera del script. *No se ha comprobado `config.yaml` (`flows: ["*"]`) contra una instalacion real de Maestro.*

## Android: `android.py` (MOV-05, MOV-06, MOV-07)

```
python android.py --proyecto P --salida DIR [--apk RUTA] [--flujos DIR] [--dispositivo SERIAL] [--permitir-avd] [--tope S]
```
Corre con el Python de Nova (solo libreria estandar). Config en `qa.json`:
```json
"movil": {"apk": "build/apk/app-release.apk", "paquete": "com.x.y", "maestro": "qa_maestro", "ios": false,
          "espera_s": 5, "permitir_avd": false}
```
Que hace:
1. Busca `adb` (PATH, luego `ANDROID_HOME`/`ANDROID_SDK_ROOT\platform-tools`). Sin adb: INCOMPLETO, "no cubierto: sin adb".
2. `adb devices`: solo cuentan los de estado `device`. **Se eligen primero los moviles fisicos** (serial que no empieza por `emulator-`);
   es el modo por defecto. Un AVD ya abierto se IGNORA (con aviso "hay un AVD abierto pero permitir_avd esta desactivado") salvo que
   se active `movil.permitir_avd: true` o `--permitir-avd` (imagen ATD sin ventana, alternativa opcional). Nunca se arranca un emulador,
   ni con esa opcion. `unauthorized` se avisa ("acepta la depuracion USB en el movil"). Varios usables: `--dispositivo` o el primero, con aviso.
3. Sin movil: INCOMPLETO con `no cubierto: conecta el móvil por USB con depuración USB activada` y, en el `.md`, los pasos:
   Ajustes > Acerca del telefono > tocar 7 veces "Numero de compilacion"; Ajustes > Opciones de desarrollador > Depuracion USB;
   conectar y aceptar la huella (RSA) del PC en el movil; comprobar con `adb devices`.
4. APK: `--apk` > `movil.apk` > el `.apk` mas reciente de `build\**`. Sin APK: INCOMPLETO "sin APK (flet build apk)".
5. `logcat -c`, `install -r` (si falla: FALLA MOV-05), abre con `monkey`, espera `espera_s`, comprueba primer plano y captura
   `capturas/inicio.png` (MOV-05).
6. Flujos Maestro (`--flujos` > `movil.maestro`): `maestro --device S test <carpeta> --format junit --output maestro.xml`, con `-e X=valor`
   solo para las `${X}` de los YAML que existen en el entorno (el informe, `maestro.log` y el JSON solo llevan nombres; los valores se
   borran de cualquier salida). Variable que falta: aviso y ese flujo queda INCOMPLETO (no se lanza). Fallos del junit: FALLA MOV-07.
7. `logcat -d` -> `logcat.txt` (lineas con `Bearer`, `token=`, `password` redactadas). `FATAL EXCEPTION` o `ANR in <paquete>`: FALLA MOV-06.
8. `--tope` (def. 900 s) total y limite por comando; si se pasa: INCOMPLETO.

Que necesita: **el movil real** (USB, depuracion USB activada, huella aceptada) o, si se permite, un AVD ya abierto; `adb` (Google.PlatformTools);
para MOV-07 `maestro` en el PATH (necesita Java, que ya esta) y los YAML (`gherkin_a_flujos.py --maestro`). Los valores de las variables
viajan en la linea de comandos de `maestro` (`-e`): es lo unico que ofrece Maestro, asi que no uses valores reales de produccion.

**Lo que NO cubre:** iOS (ver abajo); varios dispositivos o versiones de Android; permisos, sin red, boton atras, rotacion, segundo plano,
teclado, TalkBack (MOV-08 a MOV-12, MOV-14 a MOV-16, manuales); MOV-13 (solo hay una captura del dispositivo conectado, la valoracion es manual);
requisitos de tienda (MOV-23 a MOV-26). Variables definidas dentro del propio YAML (`env:`) no se reconocen: se tratan como faltantes si no estan en el entorno.

## Escritorio Windows: `escritorio.py` (ESC-04, ESC-06, ESC-07, ESC-09)

```
python escritorio.py --proyecto P --salida DIR [--exe RUTA] [--tope S]
```
Corre con el Python de qa-n3 (`pywinauto` esta en `requirements.txt`; **aun no esta instalado**: ejecuta `n3/instalar_entorno.py`). El import es
perezoso: sin pywinauto, INCOMPLETO con "sin pywinauto: reinstala el entorno con qa/n3/instalar_entorno.py". Config:
```json
"escritorio": {"exe": "dist/app.exe", "args": [], "titulo": "regex de la ventana", "espera_s": 20,
  "pantallas": [{"nombre": "inicio", "pasos": []},
                {"nombre": "ajustes", "pasos": [{"clic": "Ajustes"}, {"espera_texto": "Preferencias"}]}],
  "tamanos": [[1280, 800], [1920, 1080]]}
```
Pasos: `clic` (por titulo del control), `rellenar` + `valor` o `valor_env` (nombre de variable; el valor no se guarda), `espera_texto`.
Hace: abre el exe y espera la ventana (ESC-04, captura `inicio.png`); recorre las pantallas **en orden y sin reiniciar la app** (cada una parte
del estado que dejo la anterior) y captura cada una y a cada tamano (ESC-09); FALLA ESC-06 si un paso no encuentra su control; al final cierra la
ventana y exige que el proceso termine en <= 10 s (ESC-07; si no, FALLA y lo mata). El proceso se mata siempre. La logica de pywinauto esta tras
la clase `UiaReal` para poder simularla en los tests.

**Lo que NO cubre:** ESC-09 queda como captura: "OK" solo significa que se capturo, la valoracion visual es manual (la mira Nova o una persona).
Tampoco ESC-05, ESC-08 ni ESC-10 a ESC-22 (consola visible, segunda copia, escalado, instalador, teclado, contraste...). Solo se vigila el proceso
principal, no los hijos. Controles sin nombre accesible (UIA) no se pueden pulsar por titulo. **El adaptador real `UiaReal` no se ha probado contra
una app real en esta sesion** (no hay pywinauto instalado); los tests usan un adaptador falso.

## iOS: plantilla de CI (`../plantillas/ios_maestro_github.yml`)

Sin Mac no hay simulador de iOS. La unica via es un workflow de GitHub Actions en `macos-latest` (solo `workflow_dispatch`): construye la app,
arranca un simulador con `xcrun simctl`, instala Maestro y ejecuta `qa_maestro`, y sube junit, capturas y log como artefactos. **No esta activada
en ningun repositorio**: hay que copiarla a `.github/workflows/` del proyecto y ajustarla (ver su cabecera y `plantillas/LEEME.md`). Si
`movil.ios` es true, el informe de Android lo deja en `## No cubierto`: "iOS: solo por CI macOS con la plantilla".

**Lo que NO cubre:** nada se ejecuta en este PC; los minutos de macOS cuestan; la plantilla es un punto de partida sin probar (la compilacion de la
app para el simulador depende de Flet/Flutter y hay que adaptarla); MOV-27 sigue siendo manual hasta que alguien la use.

## Tests

`python n3/test_plataformas_movil.py` (adb, maestro y emulator FALSOS en una carpeta temporal al principio del PATH; el falso `emulator` deja una
marca y el test exige que no exista; adaptador falso de pywinauto) y `python test_gherkin_a_flujos.py`.
