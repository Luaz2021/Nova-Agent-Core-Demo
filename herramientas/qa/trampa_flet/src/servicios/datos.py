"""Servicio de datos tipo Firestore REST (por requests)."""
import json
import os

import requests

BASE = "https://firestore.googleapis.com/v1/projects/falso/databases/(default)/documents"


def doc_id(doc: dict) -> str:
    return doc.get("name", "").rsplit("/", 1)[-1]


def campo(doc: dict, nombre: str, defecto=""):
    return (doc.get("fields", {}).get(nombre) or {}).get("stringValue", defecto)


def _listar(coleccion, token):
    r = requests.get("%s/%s" % (BASE, coleccion), headers={"Authorization": "Bearer " + token}, timeout=10)
    r.raise_for_status()
    return r.json().get("documents", [])


def cargar_usuarios(token):
    return [{"id": doc_id(d), "nombre": campo(d, "nombre"), "estado": campo(d, "estado", "Activo")}
            for d in _listar("usuarios", token)]


def cargar_denuncias_roto(token):
    # BUG plantado: pasa un str ("name") donde doc_id espera el dict del documento
    return [{"id": doc_id(d.get("name", "")), "motivo": campo(d, "motivo")} for d in _listar("denuncias", token)]


def cargar_denuncias(token):
    return [{"id": doc_id(d), "motivo": campo(d, "motivo")} for d in _listar("denuncias", token)]


def ruta_auditoria():
    return os.environ.get("TRAMPA_AUDITORIA", "auditoria.jsonl")


def leer_auditoria():
    with open(ruta_auditoria(), "r", encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def registrar_auditoria(accion, uid):
    with open(ruta_auditoria(), "a", encoding="utf-8") as f:
        f.write(json.dumps({"accion": accion, "uid": uid}) + "\n")
