"""22/12/2026: reglas nuevas de GitHub Actions. python test_reglas_workflows.py"""
import unittest

from nova_seguridad_reglas import analizar_workflows


def halla(texto: str, aguja: str) -> list:
    return [c for c in analizar_workflows([(".github/workflows/x.yml", ".yml", texto)]) if aguja in c["que"]]


OIDC = "id-token"
OTRO = "issue_comment"


class Workflows(unittest.TestCase):
    def test_oidc_global(self):
        self.assertTrue(halla("on: push\npermissions:\n  contents: read\n  id-token: write\njobs:\n  a:\n    x: 1\n", OIDC))
        self.assertTrue(halla("permissions: write-all\non: push\n", OIDC))
        self.assertTrue(halla("permissions: { contents: read, id-token: write }\non: push\n", OIDC))

    def test_oidc_solo_en_el_job(self):
        self.assertFalse(halla("on: push\npermissions:\n  contents: read\njobs:\n  publica:\n    permissions:\n"
                               "      id-token: write\n", OIDC))

    def test_oidc_no_pedido(self):
        self.assertFalse(halla("on: push\npermissions:\n  id-token: none\njobs:\n  a:\n    x: 1\n", OIDC))

    def test_disparadores(self):
        for t in ("on:\n  issue_comment:\n    types: [created]\n", "on: issue_comment\n", "on: [push, workflow_run]\n",
                  "on:\n  - push\n  - issue_comment\n"):
            self.assertTrue(halla(t, OTRO), t)

    def test_disparador_no_por_texto(self):
        for t in ("on: push\njobs:\n  a:\n    steps:\n      - run: echo issue_comment\n", "on: push\n# issue_comment:\n"):
            self.assertFalse(halla(t, OTRO), t)

    def test_cwe(self):
        t = "on: pull_request_target\njobs:\n  a:\n    steps:\n      - uses: actions/checkout@v4\n"
        cands = analizar_workflows([(".github/workflows/x.yml", ".yml", t)])
        self.assertTrue(cands and all(c["cwe"] == "CWE-829" for c in cands), cands)

if __name__ == "__main__":
    unittest.main()
