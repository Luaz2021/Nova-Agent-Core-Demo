r"""Tests de biblioteca_refs.py con carpetas temporales (nunca toca las fichas reales).
Ejecutar:
  <PYTHON> -m unittest "<...>\herramientas\diseno\test_biblioteca_refs.py" -v
"""

from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import biblioteca_refs as BR  # noqa: E402


PLANTILLA_BASE = {
    "_leeme": "Plantilla de prueba",
    "id": "snake_case_unico",
    "nombre": "Nombre",
    "fuente": "URL",
    "sector": "sector",
    "tono": "tono",
    "nivel": "premium",
    "una_frase": "Frase de prueba con mas de ocho palabras reales.",
    "rejilla": "3 columnas",
    "jerarquia": ["producto", "titular"],
    "capas": [{"orden": 1, "capa": "fondo", "parallax_px": 0, "nitidez": "nitida"}],
    "luz": "radial",
    "paleta": {"por_variante": [{"variante": "01", "fondo": "#111111", "fondo2": "#222222", "texto": "#ffffff", "acento": "#ff0000"}]},
    "tipografias": {"display": "Serif", "ui": "Sans"},
    "efectos": ["efecto_a"],
    "tiempos": [{"efecto": "efecto_a", "f_ini": 0, "f_fin": 3, "duracion_s": 0.1, "curva": "expo.out"}],
    "momento_firma": "Momento firma de prueba",
    "interaccion": ["rueda"],
    "reglas_fijas": ["una pantalla"],
    "disfraz": {"display": "serif"},
    "que_robar": "principio",
    "que_no_copiar": "marca y textos",
    "captura": "captura.jpg",
    "nota_usuario": None,
    "comentario_usuario": None,
    "interna_no_publicar": True,
}

GLOSARIO_BASE = {
    "terminos": [
        {
            "id": "efecto_a",
            "nombre_es": "Efecto A",
            "nombre_en": "effect a",
            "categoria": "movimiento",
            "que_es": "desc",
            "como_se_reconoce": "rec",
            "como_se_hace": "code",
            "ejemplo": "ej",
            "recetario": "receta_ok",
        },
        {
            "id": "efecto_b",
            "nombre_es": "Efecto B",
            "nombre_en": "effect b",
            "categoria": "transiciones",
            "que_es": "desc",
            "como_se_reconoce": "rec",
            "como_se_hace": "code",
            "ejemplo": "ej",
        },
    ]
}

RECETARIO_BASE = [{"id": "receta_ok", "nombre": "Receta OK"}]

REFERENCIAS_ANTIGUAS = [
    {
        "id": "web_antigua_cafe",
        "nombre": "Cafe Antiguo",
        "sector": "Cafe",
        "sectores_vecinos": ["tostador", "cafeteria"],
        "nivel": "premium",
        "momento_firma": "Granos flotando",
        "tecnicas": ["efecto_b"],
    },
    {
        "id": "web_antigua_moda",
        "nombre": "Moda Antigua",
        "sector": "Moda lujo",
        "sectores_vecinos": ["bolsos"],
        "nivel": "premium",
        "momento_firma": "Seda en diagonal",
        "tecnicas": ["efecto_a"],
    },
]


def _ficha_valida(fid: str, **cambios) -> dict:
    d = copy.deepcopy(PLANTILLA_BASE)
    d.pop("_leeme", None)
    d["id"] = fid
    d["nombre"] = f"Web {fid}"
    d.update(cambios)
    return d


class TestBibliotecaRefs(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.rutas = BR.Rutas(
            fichas=base / "fichas",
            glosario=base / "datos" / "glosario_efectos.json",
            glosario_d=base / "datos" / "glosario_efectos.d",
            referencias=base / "referencias" / "indice.json",
            recetario=base / "recetario" / "indice.json",
        )
        self.rutas.fichas.mkdir(parents=True)
        self.rutas.glosario.parent.mkdir(parents=True)
        self.rutas.glosario_d.mkdir(parents=True)
        self.rutas.referencias.parent.mkdir(parents=True)
        self.rutas.recetario.parent.mkdir(parents=True)

        BR._escribir_json(self.rutas.fichas / "_plantilla.json", PLANTILLA_BASE)
        BR._escribir_json(self.rutas.glosario, GLOSARIO_BASE)
        BR._escribir_json(self.rutas.recetario, RECETARIO_BASE)
        BR._escribir_json(self.rutas.referencias, REFERENCIAS_ANTIGUAS)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_nueva_y_duplicado(self) -> None:
        rc1 = BR.main(["nueva", "cafe_brasa"], self.rutas)
        self.assertEqual(rc1, 0)
        creada = self.rutas.fichas / "cafe_brasa.json"
        self.assertTrue(creada.is_file())
        datos = json.loads(creada.read_text(encoding="utf-8"))
        self.assertEqual(datos["id"], "cafe_brasa")

        # Si ya existe, se niega y no pisa contenido modificado
        datos["nombre"] = "Modificado"
        BR._escribir_json(creada, datos)
        rc2 = BR.main(["nueva", "cafe_brasa"], self.rutas)
        self.assertNotEqual(rc2, 0)
        datos_tras = json.loads(creada.read_text(encoding="utf-8"))
        self.assertEqual(datos_tras["nombre"], "Modificado")

    def test_validar_ok_ids_inexistentes_y_duracion_mal(self) -> None:
        BR._escribir_json(self.rutas.fichas / "ficha_ok.json", _ficha_valida("ficha_ok"))
        self.assertEqual(BR.main(["validar", "ficha_ok"], self.rutas), 0)

        # ID inexistente en efectos[] y tiempos[].efecto
        mala_ids = _ficha_valida(
            "ficha_mala_ids",
            efectos=["efecto_inventado"],
            tiempos=[{"efecto": "otro_inventado", "f_ini": 10, "f_fin": 13, "duracion_s": 0.1, "curva": "expo.out"}],
        )
        BR._escribir_json(self.rutas.fichas / "ficha_mala_ids.json", mala_ids)
        self.assertNotEqual(BR.main(["validar", "ficha_mala_ids"], self.rutas), 0)

        # Duracion mal: (20-10)/30 = 0.333 != 0.9
        mala_dur = _ficha_valida(
            "ficha_mala_dur",
            tiempos=[{"efecto": "efecto_a", "f_ini": 10, "f_fin": 20, "duracion_s": 0.9, "curva": "expo.out"}],
        )
        BR._escribir_json(self.rutas.fichas / "ficha_mala_dur.json", mala_dur)
        self.assertNotEqual(BR.main(["validar", "ficha_mala_dur"], self.rutas), 0)

        # Recetario inexistente en ficha
        mala_rec = _ficha_valida("ficha_mala_rec", recetario="no_existe")
        BR._escribir_json(self.rutas.fichas / "ficha_mala_rec.json", mala_rec)
        self.assertNotEqual(BR.main(["validar", "ficha_mala_rec"], self.rutas), 0)

    def test_efecto_nuevo_y_id_repetido(self) -> None:
        # Nuevo efecto en glosario_efectos.d
        rc = BR.main(["efecto-nuevo", "vapor_cafe"], self.rutas)
        self.assertEqual(rc, 0)
        ruta_ef = self.rutas.glosario_d / "vapor_cafe.json"
        self.assertTrue(ruta_ef.is_file())
        glos, errs = BR.cargar_glosario_efectivo(self.rutas)
        self.assertEqual(errs, [])
        self.assertIn("vapor_cafe", glos)

        # Una ficha que use el nuevo efecto valida OK
        BR._escribir_json(
            self.rutas.fichas / "con_nuevo.json",
            _ficha_valida("con_nuevo", efectos=["efecto_a", "vapor_cafe"]),
        )
        self.assertEqual(BR.main(["validar", "con_nuevo"], self.rutas), 0)

        # Repetir id de base o de .d -> falla
        self.assertNotEqual(BR.main(["efecto-nuevo", "efecto_a"], self.rutas), 0)
        self.assertNotEqual(BR.main(["efecto-nuevo", "vapor_cafe"], self.rutas), 0)

        # Si manualmente se mete un .d con id repetido de la base -> error al cargar glosario
        BR._escribir_json(self.rutas.glosario_d / "colision.json", {"id": "efecto_a", "nombre_es": "Pisa"})
        _, errs_dup = BR.cargar_glosario_efectivo(self.rutas)
        self.assertTrue(any("repetido" in e for e in errs_dup))
        self.assertNotEqual(BR.main(["validar", "con_nuevo"], self.rutas), 0)

    def test_indice_incluye_nuevas_sin_perder_viejas(self) -> None:
        refs_antes = self.rutas.referencias.read_text(encoding="utf-8")
        BR._escribir_json(self.rutas.fichas / "primera.json", _ficha_valida("primera", sector="floristeria"))
        self.assertEqual(BR.main(["indice"], self.rutas), 0)

        # Anadimos una segunda ficha y regeneramos
        BR._escribir_json(self.rutas.fichas / "segunda.json", _ficha_valida("segunda", sector="cafeteria"))
        self.assertEqual(BR.main(["indice"], self.rutas), 0)

        idx = json.loads((self.rutas.fichas / "_indice.json").read_text(encoding="utf-8"))
        self.assertIn("NO EDITAR A MANO", idx["_aviso"])
        self.assertEqual(idx["total_fichas"], 2)
        self.assertEqual(idx["total_referencias_antiguas"], 2)
        ids = {e["id"] for e in idx["entradas"]}
        self.assertEqual(ids, {"primera", "segunda", "web_antigua_cafe", "web_antigua_moda"})
        antiguas = [e for e in idx["entradas"] if e["origen"] == "referencias_antiguas"]
        self.assertEqual(len(antiguas), 2)
        # referencias/indice.json intacto
        self.assertEqual(self.rutas.referencias.read_text(encoding="utf-8"), refs_antes)

    def test_buscar_ordena_bien(self) -> None:
        BR._escribir_json(
            self.rutas.fichas / "f_match_total.json",
            _ficha_valida("f_match_total", sector="cafeteria especialidad", tono="calido artesanal", efectos=["efecto_a", "efecto_b"]),
        )
        BR._escribir_json(
            self.rutas.fichas / "f_match_parcial.json",
            _ficha_valida("f_match_parcial", sector="cafeteria", tono="minimalista", efectos=["efecto_b"]),
        )
        BR._escribir_json(
            self.rutas.fichas / "f_sin_match.json",
            _ficha_valida("f_sin_match", sector="ferreteria", tono="industrial", efectos=[]),
        )
        res = BR.buscar_referencias(self.rutas, sector="cafeteria", tono="calido", efectos=["efecto_a"], top=5)
        ids = [r[1]["id"] for r in res]
        self.assertEqual(ids[0], "f_match_total")
        self.assertIn("f_match_parcial", ids)
        self.assertNotIn("f_sin_match", ids)
        self.assertGreater(res[0][0], res[1][0])

    def test_nota_solo_toca_dos_campos_y_anade_jsonl(self) -> None:
        original = _ficha_valida("ficha_nota", extra_campo_raro="no_me_toques")
        ruta = self.rutas.fichas / "ficha_nota.json"
        BR._escribir_json(ruta, original)

        rc1 = BR.main(["nota", "ficha_nota", "9", "Brutal el barrido de tela"], self.rutas)
        self.assertEqual(rc1, 0)
        tras = json.loads(ruta.read_text(encoding="utf-8"))
        self.assertEqual(tras["nota_usuario"], 9)
        self.assertEqual(tras["comentario_usuario"], "Brutal el barrido de tela")
        # Ningun otro campo se ha tocado
        esperado = copy.deepcopy(original)
        esperado["nota_usuario"] = 9
        esperado["comentario_usuario"] = "Brutal el barrido de tela"
        self.assertEqual(tras, esperado)

        # Segunda nota: notas.jsonl crece (2 lineas)
        rc2 = BR.main(["nota", "ficha_nota", "9.5", "Tras pulir movil"], self.rutas)
        self.assertEqual(rc2, 0)
        lineas = (self.rutas.fichas / "notas.jsonl").read_text(encoding="utf-8").strip().splitlines()
        self.assertEqual(len(lineas), 2)
        self.assertEqual(json.loads(lineas[0])["nota_usuario"], 9)
        self.assertEqual(json.loads(lineas[1])["nota_usuario"], 9.5)

        # Nota fuera de rango falla
        self.assertNotEqual(BR.main(["nota", "ficha_nota", "11", "Demasiado"], self.rutas), 0)


if __name__ == "__main__":
    unittest.main()
