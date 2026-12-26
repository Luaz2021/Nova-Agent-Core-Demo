"""App de ejemplo FastAPI: solo /health. Sustituir por la app real."""
from fastapi import FastAPI

app = FastAPI(title="app")


@app.get("/health")
def health():
    return {"status": "ok"}
