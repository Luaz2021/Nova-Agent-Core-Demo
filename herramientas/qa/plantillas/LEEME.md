# Plantillas del QA

- `ios_maestro_github.yml`: workflow de GitHub Actions (macOS, solo `workflow_dispatch`) que arranca un simulador de iOS,
  instala Maestro y ejecuta `qa_maestro`. **No esta activada en ningun repositorio.** Para usarla: copiarla a
  `.github/workflows/` del proyecto, ajustar `BUNDLE_ID`, el paso de compilacion (Flet o Flutter) y los secretos, y lanzarla
  a mano desde la pestana Actions. Sin ella, el informe de Android dice "iOS: no cubierto".
- Los flujos YAML se generan con `python gherkin_a_flujos.py <proyecto> --maestro qa_maestro --app-id com.x.y`.
- Mas detalle (Android, escritorio e iOS): `n3/PLATAFORMAS.md`.
