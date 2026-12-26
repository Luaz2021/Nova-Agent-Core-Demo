"""Tests de anteproyecto.py (unittest, sin red, sin depender de mmdc: se fuerza el modo basico con NOVA_MMDC="")."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import anteproyecto as ap  # noqa: E402

# ------------------------------------------------------------------------------------------------ fixture completa
DIAG = {
    "actividad": """```mermaid
flowchart TD
  %% diagrama: actividad
  inicio((Inicio)) --> pedir[El cliente reserva]
  pedir --> valido{¿Hay hueco?}
  valido -- Sí --> guardar[Se guarda]
  valido -- No --> avisar[Se avisa]
  guardar --> fin((Fin))
  avisar --> fin
```""",
    "c4_contexto": """```mermaid
C4Context
  %% diagrama: c4_contexto
  title Contexto del sistema
  Person(cliente, "Cliente", "Reserva mesas")
  System(app, "Reservas", "Lo que construimos")
  Rel(cliente, app, "Usa", "HTTPS")
```""",
    "c4_contenedores": """```mermaid
C4Container
  %% diagrama: c4_contenedores
  title Contenedores
  Person(cliente, "Cliente")
  System_Boundary(sis, "Reservas") {
    Container(web, "Web", "HTML/JS", "Pantallas")
    ContainerDb(bd, "Base de datos", "PostgreSQL", "Datos")
  }
  Rel(cliente, web, "Usa", "HTTPS")
  Rel(web, bd, "Lee y escribe", "SQL")
```""",
    "c4_componentes": """```mermaid
C4Component
  %% diagrama: c4_componentes
  title Componentes de la API
  Container_Boundary(api, "API") {
    Component(rutas, "Rutas", "FastAPI", "Entrada HTTP")
    Component(servicio, "Servicio", "Python", "Reglas")
  }
  Rel(rutas, servicio, "Usa")
```""",
    "er": """```mermaid
erDiagram
  %% diagrama: er
  CLIENTE ||--o{ RESERVA : hace
  CLIENTE {
    int id PK
    string email UK "dato personal"
  }
  RESERVA {
    int id PK
    int cliente_id FK
    varchar(20) estado
  }
```""",
    "casos_uso": """```mermaid
flowchart LR
  %% diagrama: casos_uso
  cliente[/Cliente/]
  subgraph sistema[Reservas]
    cu1([Reservar])
  end
  cliente --> cu1
```""",
    "clases": """```mermaid
classDiagram
  %% diagrama: clases
  class Cliente {
    +int id
  }
  class Reserva {
    +confirmar()
  }
  Cliente "1" --> "*" Reserva : hace
```""",
    "secuencia": """```mermaid
sequenceDiagram
  %% diagrama: secuencia
  actor U as Cliente
  participant A as API
  U->>A: Reserva
  alt hay hueco
    A-->>U: Confirmada
  else no hay
    A-->>U: Rechazada
  end
```""",
    "estados": """```mermaid
stateDiagram-v2
  %% diagrama: estados
  [*] --> Pendiente
  Pendiente --> Confirmada : confirmar
  Confirmada --> [*]
```""",
    "despliegue": """```mermaid
flowchart LR
  %% diagrama: despliegue
  navegador[Navegador]
  subgraph hosting[Servidor]
    api[API]
  end
  navegador -->|HTTPS| api
```""",
}


PLAN = """## {n}. Plan de pruebas

- **Usuarios a la vez, un día normal:** 5
- **Usuarios a la vez, en el peor momento:** 40
- **Datos que guarda:** personales
- **Login o roles:** no
- **Varios clientes en la misma app:** no
- **Se compra o se reserva algo:** sí
- **Expuesta a internet:** sí
- **Fechas de mucho uso:** ninguna

| Prueba | Decisión | Por qué | Capa | Cuándo se repite |
|---|---|---|---|---|
| Carga ligera | SÍ | básico | 04 QA | en cada QA final |
| Revisión de seguridad | SÍ | guarda datos | 04 QA | en cada versión |
| Pentest | SÍ | guarda datos | 05 | al tocar login |
| Estrés | SÍ | reservas a la vez | 05 | antes de una campaña |

"""


def doc_completo(tam: str = "M", secuencias: int = 1, quitar=(), por_que: bool = True, plan: bool = True) -> str:
    def d(t: str) -> str:
        return DIAG[t] if t not in quitar else ""

    partes = [f"""# Anteproyecto · Demo

- Proyecto: Demo · Fecha: 2026-12-19 · Tamaño: {tam}
- Estado: borrador
- Parte de: docs/01-PRD.md

<!-- comentario con {{{{ y [PENDIENTE que se ignora -->

## 1. Resumen y alcance

Una web para reservar mesas.

## 2. Lógica de negocio

### Actores
| Actor | Qué quiere | Qué puede hacer |
|---|---|---|
| Cliente | Reservar | Reservar y cancelar |

### Procesos
1. El cliente reserva.

{d("actividad")}

### Reglas de negocio
- RN-01: Una mesa no se reserva dos veces a la misma hora.

### Casos límite
- CL-01: Doble clic → solo se crea una reserva.
"""]
    if tam in ("M", "L"):
        partes.append("""### Glosario (lenguaje ubicuo)
| Término | Significado |
|---|---|
| Reserva | Mesa apartada para una hora |
""")
    partes.append("""## 3. Requisitos

| Id | Requisito | Prioridad | Escenario (Gherkin) |
|---|---|---|---|
| RF-01 | Reservar mesa | Debe | El cliente reserva |
""")
    if tam in ("M", "L"):
        partes.append("""**No funcionales (medibles):**

| Id | Requisito | Umbral |
|---|---|---|
| RNF-01 | Rendimiento | p95 < 300 ms |
""")
    col = "Por qué" if por_que else "Motivo"
    partes.append(f"""## 4. Recomendación de stack

| Pieza | Elección | {col} | Descartado |
|---|---|---|---|
| Interfaz | HTML | Simple de mantener | SPA |

## 5. Arquitectura

**Estilo:** monolito modular · **Por qué:** equipo pequeño.

{d("c4_contexto")}

{d("c4_contenedores") if tam in ("M", "L") else ""}

{d("c4_componentes") if tam == "L" else ""}

## 6. Modelo de datos

{d("er")}

- **Datos personales:** email, 30 días tras la baja.
""")
    if tam in ("M", "L"):
        secs = "\n\n".join(d("secuencia") for _ in range(secuencias))
        partes.append(f"""## 7. Diagramas UML

### Casos de uso
{d("casos_uso")}

### Clases (dominio)
{d("clases")}

### Secuencia
{secs}

### Estados
{d("estados")}

### Despliegue
{d("despliegue")}
""")
    n = 8 if tam in ("M", "L") else 7
    partes.append(f"""## {n}. Arquitectura de data analytics y privacidad

- **Preguntas de negocio:** cuántas reservas hay por semana.

## {n + 1}. Riesgos

| Id | Riesgo | Probabilidad | Impacto | Puntuación | Mitigación |
|---|---|---|---|---|---|
| R-01 | Caída | 2 | 3 | 6 | Copias |

""")
    if plan:
        partes.append(PLAN.replace("{n}", str(n + 2)))
    n += 1 if plan else 0
    partes.append(f"""## {n + 2}. Estimación

""")
    if tam in ("M", "L"):
        partes.append("""| Tarea | Optimista | Probable | Pesimista | Esperado (E) |
|---|---|---|---|---|
| Web | 10 | 14 | 24 | 15 |
""")
    else:
        partes.append("""| Tarea | Horas (rango) |
|---|---|
| Web | 10-20 |
""")
    partes.append(f"""## {n + 3}. Decisiones abiertas y validación

- Confirmar horario de apertura con el cliente.
""")
    return "\n".join(partes)


PRD = """# PRD · Demo Reservas

- Proyecto: Demo · Fecha: 2026-12-19 · Tamaño: M

## Problema
Los clientes llaman por teléfono para reservar y se pierden reservas.

## Usuarios y roles
| Rol | Qué necesita | Qué puede hacer |
|---|---|---|
| Cliente | Reservar sin llamar | Ver y cancelar lo suyo |
| {{admin}} | SECRETO_FILA | SECRETO_FILA |

## Requisitos funcionales
- RF-01: El sistema permite a Cliente reservar una mesa.
- RF-02: El sistema permite a Cliente cancelar su reserva.
- RF-03: El sistema permite a {{rol}} SECRETO_RF.

## Requisitos no funcionales (medibles)
| Id | Requisito | Métrica | Umbral | Cómo se mide |
|---|---|---|---|---|
| RNF-01 | Rendimiento | p95 | < 300 ms | k6 |
| RNF-02 | Disponibilidad | % mes | ≥ {{99,5}} % | SECRETO_RNF |

## Fuera de alcance
- Pagos online
- {{SECRETO_FUERA}}

## Riesgos y dudas abiertas
| Riesgo / duda | Impacto | Quién lo resuelve | Estado |
|---|---|---|---|
| Horario de apertura sin confirmar | medio | El usuario | abierta |
| {{SECRETO_DUDA}} | {{alto}} | {{el usuario}} | {{abierta}} |
"""

ACEPTACION = """# Aceptación · Demo

# RF-01
@web @rol:cliente
Escenario: El cliente reserva una mesa
  Dado que soy "cliente"
"""


class Base(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.raiz = Path(self._t.name)
        p = mock.patch.dict(os.environ, {"NOVA_MMDC": ""})
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(self._t.cleanup)

    def escribir_doc(self, texto: str) -> Path:
        d = self.raiz / "docs" / ap.DOC
        d.parent.mkdir(parents=True, exist_ok=True)
        d.write_text(texto, encoding="utf-8", newline="\n")
        return d

    def secciones(self, texto: str) -> list[str]:
        return re.findall(r"^## (.+)$", texto, flags=re.M)


class TestGenerar(Base):
    def test_01_tamanos(self):
        textos = {}
        for tam in "SML":
            r = self.raiz / tam
            textos[tam] = ap.generar(r, tam).read_text(encoding="utf-8")
            t = textos[tam]
            self.assertNotIn("<!-- tam", t)
            self.assertNotIn("<!-- /tam", t)
            nums = [int(x) for x in re.findall(r"^## (\d+)\.", t, flags=re.M)]
            self.assertEqual(nums, list(range(1, len(nums) + 1)), f"numeración en {tam}")
            res = ap.comprobar(r / "docs" / ap.DOC)  # la plantilla filtrada parsea
            self.assertEqual(res["tamano"], tam)
        self.assertNotIn("Diagramas UML", textos["S"])
        self.assertNotIn("diagrama: c4_contenedores", textos["S"])
        self.assertNotIn("diagrama: clases", textos["S"])
        self.assertEqual(len(self.secciones(textos["S"])), 11)
        self.assertIn("Diagramas UML", textos["M"])
        self.assertIn("diagrama: c4_contenedores", textos["M"])
        self.assertNotIn("diagrama: c4_componentes", textos["M"])
        self.assertIn("diagrama: c4_componentes", textos["L"])
        self.assertEqual(len(self.secciones(textos["M"])), 12)
        self.assertIn("Horas (rango)", textos["S"])
        self.assertNotIn("Pesimista", textos["S"])
        self.assertIn("Pesimista", textos["M"])
        self.assertNotIn("Glosario", textos["S"])
        self.assertIn("Glosario", textos["M"])

    def test_02_bloques_de_la_plantilla_son_validos(self):
        for tam in "SML":
            r = self.raiz / ("p" + tam)
            ruta = ap.generar(r, tam)
            res = ap.comprobar(ruta)
            self.assertGreaterEqual(len(res["diagramas"]), 3)
            for d in res["diagramas"]:
                self.assertEqual(d["errores"], [], f"{tam}: {d}")

    def test_03_esqueleto_no_completo_con_linea(self):
        ruta = ap.generar(self.raiz, "M")
        res = ap.comprobar(ruta)
        self.assertFalse(res["completo"])
        lineas = ruta.read_text(encoding="utf-8").splitlines()
        n = next(i for i, ln in enumerate(lineas, 1) if "Qué se construye" in ln)
        self.assertTrue(any(f"línea {n}:" in f and "{{" in f for f in res["faltas"]), res["faltas"][:5])
        self.assertTrue(any("EJEMPLO" in f for f in res["faltas"]))
        self.assertFalse(any("falta la sección" in f for f in res["faltas"]), res["faltas"])

    def test_07_prellenado_desde_prd(self):
        (self.raiz / "docs").mkdir()
        (self.raiz / "docs" / "01-PRD.md").write_text(PRD, encoding="utf-8")
        (self.raiz / "docs" / "01-aceptacion.md").write_text(ACEPTACION, encoding="utf-8")
        t = ap.generar(self.raiz, "M").read_text(encoding="utf-8")
        self.assertIn("# Anteproyecto · Demo Reservas", t)
        self.assertIn("Parte de: docs/01-PRD.md", t)
        self.assertIn("| Cliente | Reservar sin llamar | Ver y cancelar lo suyo |", t)
        self.assertIn("| RF-01 | El sistema permite a Cliente reservar una mesa. | {{prioridad}} | "
                      "El cliente reserva una mesa |", t)
        self.assertIn("| RF-02 | El sistema permite a Cliente cancelar su reserva. | {{prioridad}} | {{escenario}} |", t)
        self.assertIn("| RNF-01 | Rendimiento | < 300 ms |", t)
        self.assertIn("**Fuera del alcance:** Pagos online", t)
        self.assertIn("Los clientes llaman por teléfono", t)
        self.assertIn("- Horario de apertura sin confirmar", t)
        self.assertNotIn("SECRETO", t)

    def test_07b_encargo_con_traductor(self):
        class Falso:
            @staticmethod
            def traducir(txt):
                return "TRADUCIDO: " + txt

        def imp(nombre):
            return Falso if nombre == "nova_traductor" else None

        with mock.patch.object(ap, "_importar", side_effect=imp):
            t = ap.generar(self.raiz, "S", encargo="quiero una web").read_text(encoding="utf-8")
        self.assertIn("> TRADUCIDO: quiero una web", t)
        # sin traductor: el texto tal cual
        with mock.patch.object(ap, "_importar", return_value=None):
            t = ap.generar(self.raiz / "otro", "S", encargo="quiero una web").read_text(encoding="utf-8")
        self.assertIn("> quiero una web", t)

    def test_08_no_pisa_y_forzar_mueve_a_backups(self):
        ruta = ap.generar(self.raiz, "M")
        ruta.write_text(ruta.read_text(encoding="utf-8") + "\nMARCA_VIEJA\n", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            ap.generar(self.raiz, "M")
        self.assertIn("MARCA_VIEJA", ruta.read_text(encoding="utf-8"))
        ap.generar(self.raiz, "M", forzar=True)
        self.assertNotIn("MARCA_VIEJA", ruta.read_text(encoding="utf-8"))
        backups = list((self.raiz / "_backups").glob("ANTEPROYECTO_*.md"))
        self.assertEqual(len(backups), 1)
        self.assertIn("MARCA_VIEJA", backups[0].read_text(encoding="utf-8"))

    def test_tamano_no_valido(self):
        with self.assertRaises(ValueError):
            ap.generar(self.raiz, "X")


class TestComprobar(Base):
    def test_04_documento_completo_y_variantes(self):
        d = self.escribir_doc(doc_completo("M"))
        res = ap.comprobar(d)
        self.assertEqual(res["faltas"], [])
        self.assertTrue(res["completo"], res)
        self.assertEqual(res["validador"], "basico")
        # sin estados
        res = ap.comprobar(self.escribir_doc(doc_completo("M", quitar={"estados"})))
        self.assertFalse(res["completo"])
        self.assertTrue(any("estados" in f for f in res["faltas"]), res["faltas"])
        # sin columna "Por qué"
        res = ap.comprobar(self.escribir_doc(doc_completo("M", por_que=False)))
        self.assertTrue(any("Por qué" in f for f in res["faltas"]), res["faltas"])
        # tipo de marcador desconocido
        t = doc_completo("M").replace("diagrama: clases", "diagrama: inventado")
        res = ap.comprobar(self.escribir_doc(t))
        self.assertTrue(any("desconocido" in f and "inventado" in f for f in res["faltas"]), res["faltas"])
        self.assertTrue(any("«clases»" in f for f in res["faltas"]), res["faltas"])
        # tipo mermaid que no casa con el marcador
        t = doc_completo("M").replace("%% diagrama: estados", "%% diagrama: clases")
        res = ap.comprobar(self.escribir_doc(t))
        self.assertFalse(res["completo"])

    def test_04b_s_y_l_completos(self):
        self.assertTrue(ap.comprobar(self.escribir_doc(doc_completo("S")))["completo"])
        self.assertTrue(ap.comprobar(self.escribir_doc(doc_completo("L", secuencias=2)))["completo"])

    def test_04c_pendientes_y_riesgos_pert(self):
        t = doc_completo("M").replace("Confirmar horario", "[PENDIENTE] Confirmar horario")
        res = ap.comprobar(self.escribir_doc(t))
        self.assertTrue(any("[PENDIENTE]" in f for f in res["faltas"]))
        t = doc_completo("M").replace("| Id | Riesgo | Probabilidad |", "| Id | Riesgo | Prob |")
        self.assertTrue(any("Probabilidad" in f for f in ap.comprobar(self.escribir_doc(t))["faltas"]))
        t = doc_completo("M").replace("Pesimista", "Peor")
        self.assertTrue(any("Pesimista" in f for f in ap.comprobar(self.escribir_doc(t))["faltas"]))
        t = doc_completo("M").replace("%% diagrama: er", "%% diagrama: er\n  %% EJEMPLO: cambiar")
        self.assertTrue(any("EJEMPLO" in f for f in ap.comprobar(self.escribir_doc(t))["faltas"]))

    def test_plan_de_pruebas_obligatorio_en_m_y_l(self):
        for tam in "ML":
            res = ap.comprobar(self.escribir_doc(doc_completo(tam, secuencias=2, plan=False)))
            self.assertEqual(res["faltas"], ["falta la sección «Plan de pruebas»"], tam)
        res = ap.comprobar(self.escribir_doc(doc_completo("M").replace("momento:** 40", "momento:** {{número}}")))
        self.assertTrue(any("pregúntale al usuario" in x for x in res["faltas"]), res["faltas"])

    def test_plan_de_pruebas_en_s_solo_se_recomienda(self):
        for doc in (doc_completo("S", plan=False), doc_completo("S").replace("momento:** 40", "momento:** {{número}}")):
            res = ap.comprobar(self.escribir_doc(doc))
            self.assertTrue(res["completo"], res["faltas"])
            self.assertTrue(any("recomendado, no bloquea" in x for x in res["avisos"]))

    def test_lo_ya_validado_sin_plan_sigue_valiendo(self):
        d = self.escribir_doc(doc_completo("M", plan=False))
        (d.parent / ap.SELLO).write_text(json.dumps({"sha256": ap.huella(d), "tamano": "M"}), encoding="utf-8")
        self.assertEqual(ap.estado(self.raiz), "")
        # validado como S y ahora es M: si para lo demas esta completo, tampoco se le pide el plan
        (d.parent / ap.SELLO).write_text(json.dumps({"sha256": ap.huella(d), "tamano": "S"}), encoding="utf-8")
        with mock.patch.object(ap, "_tamano_qa", return_value="M"):
            self.assertEqual(ap.estado(self.raiz), "")

    def test_cmd_plan(self):
        d = ap.generar(self.raiz, "M")
        self.assertEqual(ap.main(["plan", str(self.raiz)]), 1)  # sin datos: pregunta y no toca nada
        t = d.read_text(encoding="utf-8")
        ini = t.index("Plan de pruebas")
        for a, b in (("un día normal:** {{número}}", "un día normal:** 5"), ("peor momento:** {{número}}", "peor momento:** 9"),
                     ("{{ninguno / personales / sensibles (salud, menores) / pagos}}", "ninguno"),
                     ("{{cuáles o ninguna}}", "ninguna")):
            self.assertIn(a, t[ini:])
            t = t.replace(a, b)
        d.write_text(t[:ini] + t[ini:].replace("{{sí / no}}", "no"), encoding="utf-8", newline="\n")
        self.assertEqual(ap.main(["plan", str(self.raiz)]), 0)
        self.assertIn("| Pentest | {{", d.read_text(encoding="utf-8"))
        self.assertEqual(ap.main(["plan", str(self.raiz), "--escribir"]), 0)
        t = d.read_text(encoding="utf-8")
        self.assertIn("| Pentest | NO |", t)
        self.assertFalse(any("plan de pruebas" in x for x in ap.comprobar(d)["faltas"]))
        # validado por el usuario: no se toca
        d.write_text(t.replace("| Pentest | NO |", "| Pentest | SÍ |"), encoding="utf-8", newline="\n")
        (d.parent / ap.SELLO).write_text(json.dumps({"sha256": ap.huella(d), "tamano": "M"}), encoding="utf-8")
        antes = d.read_bytes()
        self.assertEqual(ap.main(["plan", str(self.raiz), "--escribir"]), 2)
        self.assertEqual(d.read_bytes(), antes)

    def test_06_l_exige_dos_secuencias(self):
        res = ap.comprobar(self.escribir_doc(doc_completo("L", secuencias=1)))
        self.assertFalse(res["completo"])
        self.assertTrue(any("secuencia" in f and "2" in f for f in res["faltas"]), res["faltas"])

    def test_seccion_vacia(self):
        t = doc_completo("M").replace("Una web para reservar mesas.\n", "")
        res = ap.comprobar(self.escribir_doc(t))
        self.assertTrue(any("vacía" in f and "Resumen" in f for f in res["faltas"]), res["faltas"])


class TestValidador(unittest.TestCase):
    def errores(self, codigo: str) -> list[str]:
        return ap.validar_mermaid(codigo, usar_mmdc=False)

    def test_05_detecta_errores(self):
        casos = {
            "tipo desconocido": "grafico TD\n  A --> B",
            "paréntesis": "flowchart TD\n  A((Inicio) --> B",
            "subgraph sin end": "flowchart TD\n  subgraph s[Uno]\n    A --> B",
            "alt sin end": "sequenceDiagram\n  A->>B: hola\n  alt caso\n    B-->>A: ok",
            "relación ER": "erDiagram\n  USUARIO ||--o{ PEDIDO",
            "macro C4": "C4Context\n  Inventada(a, \"b\")",
            "comillas impares": "flowchart TD\n  A[\"hola] --> B",
            "dirección": "flowchart XX\n  A --> B",
            "línea de secuencia": "sequenceDiagram\n  esto no es nada",
            "atributo ER": "erDiagram\n  U {\n    esto es demasiado largo y raro\n  }",
        }
        for nombre, codigo in casos.items():
            self.assertTrue(self.errores(codigo), nombre)

    def test_05_acepta_validos(self):
        validos = [
            '%%{init: {"theme": "dark"}}%%\nflowchart LR\n  A --> B',
            "flowchart TD\n  subgraph s[Uno]\n    A --> B\n  end",
            "sequenceDiagram\n  A->>B: hola\n  alt caso\n    B-->>A: ok\n  else otro\n    B--)A: asinc\n  end",
            'erDiagram\n  A ||--o{ B : tiene\n  A {\n    int id PK\n    string x UK,FK "c"\n  }',
            'C4Context\n  Person(a, "A")\n  System_Boundary(s, "S") {\n    System(x, "X")\n  }\n  Rel(a, x, "usa")',
            "stateDiagram-v2\n  [*] --> A\n  state B {\n    [*] --> C\n  }",
            '---\ntitle: algo\n---\nflowchart TD\n  A["texto (raro"] --> B',
        ]
        for codigo in validos:
            self.assertEqual(self.errores(codigo), [], codigo)

    def test_lineas_del_documento(self):
        e = ap.validar_mermaid("flowchart TD\n  A((x) --> B", linea_base=10, usar_mmdc=False)
        self.assertTrue(any(x.startswith("línea 12:") for x in e), e)

    def test_plantuml(self):
        self.assertEqual(ap.validar_plantuml("@startuml\nA -> B\n@enduml"), [])
        self.assertTrue(ap.validar_plantuml("A -> B"))
        self.assertTrue(ap.validar_plantuml("@enduml\n@startuml"))


class TestPuerta(Base):
    def test_09_puerta(self):
        self.assertEqual(ap.estado(self.raiz), "sin_anteproyecto")
        # incompleto: el esqueleto
        ap.generar(self.raiz, "M")
        self.assertEqual(ap.estado(self.raiz), "incompleto")
        ok, txt = ap.sellar(self.raiz)
        self.assertFalse(ok)
        self.assertIn("no está completo", txt)
        self.assertFalse((self.raiz / "docs" / ap.SELLO).exists())
        # completo sin sello
        doc = self.escribir_doc(doc_completo("M"))
        self.assertEqual(ap.estado(self.raiz), "sin_aprobar")
        self.assertNotEqual(ap.freno(self.raiz), "")
        self.assertEqual(len(ap.freno(self.raiz).splitlines()), 2)
        # sellar
        ok, txt = ap.sellar(self.raiz, conv="abcdefghijk")
        self.assertTrue(ok, txt)
        sello = json.loads((self.raiz / "docs" / ap.SELLO).read_text(encoding="utf-8"))
        self.assertEqual(sello["anteproyecto"], ap.DOC)
        self.assertEqual(sello["tamano"], "M")
        self.assertEqual(sello["conv"], "abcdefgh")
        self.assertEqual(sello["origen"], "usuario")
        self.assertEqual(sello["sha256"], ap.huella(doc))
        self.assertEqual(ap.estado(self.raiz), "")
        self.assertEqual(ap.freno(self.raiz), "")
        self.assertEqual(ap.faltas_puerta(self.raiz), [])
        self.assertEqual(ap.sellar(self.raiz), (False, "ya estaba validado"))
        # solo CRLF <-> LF: sigue validado
        doc.write_bytes(doc.read_bytes().replace(b"\n", b"\r\n"))
        self.assertEqual(ap.estado(self.raiz), "")
        # cambio real: cambiado
        doc.write_text(doc.read_text(encoding="utf-8") + "\n- Otra duda más.\n", encoding="utf-8", newline="\n")
        self.assertEqual(ap.estado(self.raiz), "cambiado")
        self.assertTrue(ap.faltas_puerta(self.raiz))

    def test_09b_freno_en_s_no_bloquea(self):
        self.escribir_doc(doc_completo("S"))
        self.assertEqual(ap.estado(self.raiz), "sin_aprobar")
        self.assertEqual(ap.freno(self.raiz), "")
        self.assertEqual(ap.faltas_puerta(self.raiz), [])
        ok, f = ap.puede_programar(self.raiz)
        self.assertTrue(ok)

    def test_09c_puede_programar(self):
        self.escribir_doc(doc_completo("M"))
        with mock.patch.object(ap, "_importar", return_value=None):
            ok, f = ap.puede_programar(self.raiz)
            self.assertFalse(ok)
            self.assertTrue(any(x.startswith("aviso:") for x in f))
            ap.sellar(self.raiz)
            ok, f = ap.puede_programar(self.raiz)
            self.assertTrue(ok)
            self.assertTrue(all(x.startswith("aviso:") for x in f))

    def test_tamano_de(self):
        d = doc_completo("M")
        self.assertEqual(ap.tamano_de(self.raiz, doc_texto=d), "M")
        self.assertEqual(ap.tamano_de(self.raiz, doc_texto=d, arg="l"), "L")
        self.assertEqual(ap.tamano_de(self.raiz, doc_texto="sin tamaño aquí", arg="x") in (None, "S", "M", "L"), True)

    def test_ruta_doc_en_raiz(self):
        (self.raiz / ap.DOC).write_text("x", encoding="utf-8")
        self.assertEqual(ap.ruta_doc(self.raiz), self.raiz / ap.DOC)


class TestAprobacion(unittest.TestCase):
    def test_10_es_aprobacion(self):
        si = ["apruebo el anteproyecto", "Apruebo el anteproyecto.", "APRUEBO EL ANTEPROYECTO", "anteproyecto aprobado",
              "Anteproyecto validado, adelante", "valido el anteproyecto", "Válido el anteproyecto", "ok al anteproyecto",
              "visto bueno al anteproyecto", "Vale, lo he leído. Apruebo el anteproyecto",
              "no pasa nada, apruebo el anteproyecto"]
        no = ["no apruebo el anteproyecto", "todavía no valido el anteproyecto", "Todavia no valido el anteproyecto",
              "aún no apruebo el anteproyecto", "nunca apruebo el anteproyecto", "apruebo el PRD",
              "dame el anteproyecto", "¿apruebo el anteproyecto?", "", "tampoco valido el anteproyecto"]
        for t in si:
            self.assertTrue(ap.es_aprobacion(t), t)
        for t in no:
            self.assertFalse(ap.es_aprobacion(t), t)
        self.assertTrue(ap.RE_APROBAR.search("apruebo el anteproyecto"))


class TestExportar(Base):
    def test_11_exportar(self):
        doc = self.escribir_doc(doc_completo("M"))
        res = ap.exportar_diagramas(doc)
        esperado = [f"{i:02d}_{t}.mmd" for i, t in
                    enumerate(re.findall(r"%% diagrama: (\w+)", doc.read_text(encoding="utf-8")), 1)]
        self.assertEqual([Path(r["mmd"]).name for r in res], esperado)
        self.assertEqual(esperado[0], "01_actividad.mmd")
        for r in res:
            self.assertTrue(Path(r["mmd"]).is_file())
            self.assertIsNone(r["png"])
        self.assertTrue((doc.parent / "diagramas" / "01_actividad.mmd").read_text(encoding="utf-8")
                        .startswith("flowchart TD"))
        res = ap.exportar_diagramas(doc, self.raiz / "salida")
        self.assertTrue((self.raiz / "salida" / esperado[-1]).is_file())


class TestCLI(Base):
    def cli(self, *args):
        env = dict(os.environ, NOVA_MMDC="", PYTHONIOENCODING="utf-8")
        return subprocess.run([sys.executable, str(AQUI / "anteproyecto.py"), *map(str, args)],
                              capture_output=True, text=True, encoding="utf-8", env=env, timeout=120)

    def test_12_comprobar(self):
        a = self.raiz / "a"
        r = self.cli("nuevo", a, "--tamano", "M")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = self.cli("nuevo", a, "--tamano", "M")
        self.assertEqual(r.returncode, 2)
        r = self.cli("comprobar", a)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("INCOMPLETO", r.stdout)
        r = self.cli("comprobar", a, "--json")
        self.assertEqual(r.returncode, 1)
        self.assertFalse(json.loads(r.stdout)["completo"])
        r = self.cli("estado", a)
        self.assertEqual(r.returncode, 1)
        b = self.raiz / "b"
        (b / "docs").mkdir(parents=True)
        (b / "docs" / ap.DOC).write_text(doc_completo("M"), encoding="utf-8")
        r = self.cli("comprobar", b)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("COMPLETO", r.stdout)
        r = self.cli("comprobar", b / "docs" / ap.DOC)
        self.assertEqual(r.returncode, 0)
        r = self.cli("diagramas", b / "docs" / ap.DOC)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((b / "docs" / "diagramas" / "01_actividad.mmd").is_file())

ER_COH = """```mermaid
erDiagram
  %% diagrama: er
  CITA {
    int id PK
    string canal
    string estado_actual "solicitada|presupuestada|en_reparacion|cancelada"
  }
```"""
EST_COH = """```mermaid
stateDiagram-v2
  %% diagrama: estados
  [*] --> Solicitada
  Solicitada --> Presupuestada
  Presupuestada --> EnReparacion
  Solicitada --> Cancelada
  Cancelada --> [*]
```"""
KPI_COH = """| KPI | Fórmula | Fuente | Frecuencia | Responsable |
|---|---|---|---|---|
| Canal | citas web / citas | CITA.canal | mensual | Dueño |
| Altas | citas nuevas | `cita` (`id`, `canal`) | mensual | Dueño |
"""


class TestCoherencia(Base):
    def avisos(self, texto: str) -> list[str]:
        return ap._coherencia(ap._analizar(texto))

    def test_coherente_sin_avisos(self):
        txt = f"## 2. Negocio\n\n### Reglas de negocio\n- RN-01: la cita pasa a estado solicitada.\n\n" \
              f"{ER_COH}\n\n{EST_COH}\n\n{KPI_COH}"
        self.assertEqual(self.avisos(txt), [])

    def test_incoherente_avisa(self):
        er = ER_COH.replace("string canal\n", "")
        est = EST_COH.replace("Cancelada --> [*]", "Cancelada --> Rechazada\n  Rechazada --> [*]")
        txt = (f"## 2. Negocio\n\n### Casos límite\n- CL-01: el mecánico la marca como no presentado.\n\n"
               f"{er}\n\n{est}\n\n{KPI_COH}")
        av = "\n".join(self.avisos(txt))
        self.assertIn("CITA.canal", av)
        self.assertIn("«rechazada» del diagrama de estados no está en el enumerado", av)
        self.assertIn("«no_presentado»", av)
        self.assertNotIn("«solicitada»", av)

    def test_enumerado_con_estado_de_mas(self):
        er = ER_COH.replace("cancelada\"", "cancelada|archivada\"")
        av = "\n".join(self.avisos(f"{er}\n\n{EST_COH}"))
        self.assertIn("«archivada» de CITA.estado_actual no está en el diagrama de estados", av)

    def test_sin_modelo_no_avisa(self):
        self.assertEqual(self.avisos(f"{KPI_COH}\n{EST_COH}"), [])

    def test_avisos_no_bloquean_y_salen_en_json(self):
        doc = doc_completo("M") + f"\n\n## Anexo\n\n{ER_COH.replace('string canal', 'string otro')}\n\n{KPI_COH}\n"
        d = self.escribir_doc(doc)
        res = ap.comprobar(d)
        self.assertTrue(res["completo"], res)
        self.assertTrue(any("CITA.canal" in x for x in res["coherencia"]), res["coherencia"])
        r = subprocess.run([sys.executable, str(AQUI / "anteproyecto.py"), "comprobar", str(d), "--json"],
                           capture_output=True, text=True, encoding="utf-8", timeout=120,
                           env=dict(os.environ, NOVA_MMDC="", PYTHONIOENCODING="utf-8"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(json.loads(r.stdout)["coherencia"])
        r = subprocess.run([sys.executable, str(AQUI / "anteproyecto.py"), "comprobar", str(d)],
                           capture_output=True, text=True, encoding="utf-8", timeout=120,
                           env=dict(os.environ, NOVA_MMDC="", PYTHONIOENCODING="utf-8"))
        self.assertIn("Coherencia (", r.stdout)
        self.assertIn("COMPLETO", r.stdout)

    def test_documento_completo_de_prueba_sin_avisos(self):
        self.assertEqual(self.avisos(doc_completo("M")), [])

    # Dos anteproyectos de prueba (negocios inventados) congelados.
    FIXTURES = Path(__file__).resolve().parent / "fixtures"

    def test_real_fisio(self):
        f = self.FIXTURES / "anteproyecto_fisio_2026-12-19.md"
        av = self.avisos(f.read_text(encoding="utf-8"))
        self.assertEqual(len(av), 1, av)
        self.assertIn("CITA.canal", av[0])

    def test_real_taller(self):
        f = self.FIXTURES / "anteproyecto_taller_2026-12-20.md"
        av = "\n".join(self.avisos(f.read_text(encoding="utf-8")))
        self.assertIn("«rechazada»", av)
        self.assertIn("no_presentad", av)


class TestRegresionSinMmdc(Base):
    def test_sin_mmdc_dice_que_no_valido(self):
        d = self.escribir_doc(doc_completo("M"))
        res = ap.comprobar(d)
        self.assertFalse(res["diagramas_validados"])
        self.assertFalse(any(x["validado"] for x in res["diagramas"]))
        self.assertTrue(any("NO se han validado" in x for x in res["avisos"]), res["avisos"])
        r = subprocess.run([sys.executable, str(AQUI / "anteproyecto.py"), "comprobar", str(d)], capture_output=True,
                           text=True, encoding="utf-8", timeout=120,
                           env=dict(os.environ, NOVA_MMDC="", PYTHONIOENCODING="utf-8"))
        self.assertIn("NO VALIDADO", r.stdout)
        self.assertIn("COMPLETO (diagramas NO validados", r.stdout)
        ok, txt = ap.sellar(self.raiz)
        self.assertTrue(ok, txt)
        self.assertIn("NO validados", txt)

    def test_c4_roto_aunque_mmdc_lo_trague(self):
        roto = 'C4Context\n  Person(a, "A"\n  Rel(a,b,"x")'
        with mock.patch.object(ap, "_render_validar", return_value=([""], "")):
            self.assertTrue(ap.validar_mermaid(roto))

    def test_mensaje_mermaid_linea_del_documento(self):
        codigo = "flowchart TD\n  %% diagrama: actividad\n  A((x) --> B"
        err = "Parse error on line 2:\nflowchart TD A((x) --> B\n------^\nExpecting 'PE', got 'TEXT'\nParser.parseError (https://x/y.mjs:1:2)"
        m = ap._mensaje_mermaid(err, codigo, 10)
        self.assertTrue(m.startswith("línea 13: mermaid: Parse error"), m)
        self.assertIn("Expecting 'PE'", m)
        self.assertNotIn("https://", m)

    def test_el_sello_dice_todo_lo_que_falta(self):
        ruta = ap.generar(self.raiz, "M")
        ok, txt = ap.sellar(self.raiz)
        self.assertFalse(ok)
        for f in ap.comprobar(ruta)["faltas"]:
            n = re.match(r"línea (\d+):", f)
            if n:
                self.assertRegex(txt, rf"\b{n.group(1)}\b")
        falta = self.escribir_doc(doc_completo("M", quitar={"estados", "clases", "er"}))
        msg = " ".join(ap.faltas_puerta(self.raiz))
        for t in ("estados", "clases", "er"):
            self.assertIn(t, msg)
        self.assertTrue(falta.is_file())

    def test_qa_json_manda_sobre_el_documento(self):
        d = self.escribir_doc(doc_completo("S"))
        self.assertTrue(ap.comprobar(d)["completo"])
        self.assertTrue(ap.sellar(self.raiz)[0])
        with mock.patch.object(ap, "_tamano_qa", return_value="M"):
            res = ap.comprobar(d)
            self.assertEqual(res["tamano"], "M")
            self.assertFalse(res["completo"])
            self.assertTrue(any("qa.json" in x for x in res["avisos"]))
            self.assertEqual(ap.estado(self.raiz), "incompleto")  # sellado como S ya no vale en M


@unittest.skipUnless(shutil.which("mmdc") and shutil.which("node"), "mermaid-cli no instalado")
class TestMermaidReal(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._t.cleanup)
        self.raiz = Path(self._t.name) / "Mi Proyecto & Cía (v1)"
        (self.raiz / "docs").mkdir(parents=True)
        p = mock.patch.dict(os.environ, {"NOVA_CACHE_MERMAID": str(Path(self._t.name) / "cache mmd.json")})
        p.start()
        self.addCleanup(p.stop)
        os.environ.pop("NOVA_MMDC", None)
        self.doc = self.raiz / "docs" / ap.DOC

    def test_valida_rotos_cache_y_exporta(self):
        self.doc.write_text(doc_completo("L", secuencias=2), encoding="utf-8")
        res = ap.comprobar(self.doc)
        self.assertTrue(res["diagramas_validados"], res["avisos"])
        self.assertTrue(res["completo"], res["diagramas"])
        with mock.patch.object(ap, "_renderizar", side_effect=AssertionError("debía usar la caché")):
            self.assertTrue(ap.comprobar(self.doc, plazo=1)["diagramas_validados"])
        png = ap.exportar_diagramas(self.doc)
        self.assertEqual([r["error"] for r in png if r["error"]], [])
        self.assertTrue(all(Path(r["png"]).stat().st_size > 1000 for r in png))
        roto = doc_completo("M").replace("Pendiente --> Confirmada : confirmar", "Pendiente --> --> Confirmada")
        self.doc.write_text(roto, encoding="utf-8")
        res = ap.comprobar(self.doc)
        self.assertFalse(res["completo"])
        malos = [d for d in res["diagramas"] if d["errores"]]
        self.assertEqual([d["tipo"] for d in malos], ["estados"])
        lineas = roto.splitlines()
        n = next(i for i, ln in enumerate(lineas, 1) if "--> -->" in ln)
        self.assertTrue(malos[0]["errores"][0].startswith(f"línea {n}: mermaid:"), malos[0]["errores"])

    def test_plazo_agotado_no_se_da_por_bueno(self):
        self.doc.write_text(doc_completo("M"), encoding="utf-8")
        res = ap.comprobar(self.doc, plazo=0.2)
        self.assertFalse(res["diagramas_validados"])
        self.assertTrue(any("NO se han validado" in x for x in res["avisos"]), res["avisos"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
