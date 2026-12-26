import json
import sqlite3
import tempfile
from pathlib import Path
from typing import Any

from core.sql_generator import generate_schema_ddl, quote_id


def _sql_cell(val: Any) -> Any:
    if isinstance(val, bool):
        return 1 if val else 0
    if isinstance(val, dict | list):
        return json.dumps(val, ensure_ascii=False)
    return val


def _sql_literal(val: Any, dialect: str) -> str:
    """Valor -> literal SQL seguro (comillas escapadas). 30/11 (N10)."""
    if isinstance(val, bool):  # antes que _sql_cell (que lo pasa a 1/0): PostgreSQL quiere TRUE/FALSE
        return ("TRUE" if val else "FALSE") if dialect == "postgres" else ("1" if val else "0")
    val = _sql_cell(val)
    if val is None:
        return "NULL"
    if isinstance(val, int | float):
        return repr(val)
    texto = str(val).replace("'", "''")
    if dialect == "mysql":
        texto = texto.replace("\\", "\\\\")
    return f"'{texto}'"


def build_inserts_sql(model: dict[str, Any], dialect: str = "sqlite", lote: int = 200) -> str:
    """30/11 (N10): CREATE TABLE + INSERT con TODOS los datos, para SQLite, MySQL o PostgreSQL.
    Tablas en el orden del modelo (padres antes que hijas), en lotes de `lote` filas por INSERT."""
    dialect = dialect if dialect in ("sqlite", "mysql", "postgres") else "sqlite"
    partes = [f"-- API X-Ray: esquema y datos ({dialect})", generate_schema_ddl(model, dialect), ""]
    for tbl in model["tables"]:
        rows = model["table_rows"].get(tbl["name"], [])
        if not rows:
            continue
        cols = [c["name"] for c in tbl["columns"]]
        columnas = ", ".join(quote_id(c, dialect) for c in cols)
        cabecera = f"INSERT INTO {quote_id(tbl['name'], dialect)} ({columnas}) VALUES"
        for i in range(0, len(rows), lote):
            valores = ",\n".join(
                "(" + ", ".join(_sql_literal(row.get(c), dialect) for c in cols) + ")" for row in rows[i:i + lote]
            )
            partes.append(f"{cabecera}\n{valores};")
    return "\n".join(partes) + "\n"


def build_sqlite_bytes(model: dict[str, Any]) -> bytes:
    ddl = generate_schema_ddl(model, "sqlite")
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "api_xray_export.sqlite"
        conn = sqlite3.connect(db_path)
        try:
            conn.execute("PRAGMA foreign_keys = ON;")
            conn.executescript(ddl)
            with conn:
                for tbl in model["tables"]:
                    rows = model["table_rows"].get(tbl["name"], [])
                    if not rows:
                        continue
                    cols = [c["name"] for c in tbl["columns"]]
                    qcols = ", ".join(quote_id(c, "sqlite") for c in cols)
                    placeholders = ", ".join("?" for _ in cols)
                    sql = f"INSERT INTO {quote_id(tbl['name'], 'sqlite')} ({qcols}) VALUES ({placeholders})"
                    values = [
                        tuple(_sql_cell(row.get(c)) for c in cols) for row in rows
                    ]
                    conn.executemany(sql, values)
            fk_issues = conn.execute("PRAGMA foreign_key_check;").fetchall()
            if fk_issues:
                raise ValueError(
                    f"Error de integridad referencial al exportar SQLite: {fk_issues[:3]}"
                )
        finally:
            conn.close()
        return db_path.read_bytes()


def build_markdown_report(scan: dict[str, Any]) -> str:
    http = scan["http"]
    backend = scan["backend"]
    pag = scan["pagination"]
    model = scan["model"]
    alerts = scan["diagnostics"]["alerts"]
    lines = [
        f"# Informe API X-Ray: {model['root_table']}",
        "",
        "## 1. Radiografía y Backend",
        f"- URL: {http['url']}",
        f"- Estado HTTP: {http['status']} ({http['latency_ms']} ms)",
        f"- Clasificación: {backend['label']}",
        f"- Resumen: {backend['summary']}",
        f"- Métodos permitidos: {', '.join(http['methods'])}",
        f"- CORS: {http['cors_origin']}",
        f"- Registros escaneados: {pag['scanned']} / {pag['total']}",
        "",
        "## 2. Tablas e Integridad",
        *[
            f"- {t['name']} ({t['role']}): {t['row_count']} filas, {len(t['columns'])} columnas"
            for t in model["tables"]
        ],
        "",
        "## 3. Relaciones",
        *(
            [
                f"- {r['from_table']}.{r['from_column']} -> {r['to_table']}.{r['to_column']} ({r['cardinality']})"
                for r in model["relations"]
            ]
            or ["- Sin relaciones externas"]
        ),
        "",
        "## 4. Diagnóstico",
        *[f"- [{a['severity'].upper()}] {a['title']}: {a['detail']}" for a in alerts],
        "",
        "## 5. DDL SQLite",
        "```sql",
        scan["ddl"]["sqlite"].strip(),
        "```",
    ]
    return "\n".join(lines) + "\n"
