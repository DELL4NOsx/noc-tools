"""Opt-in web history in the same SQLite database used by the CLI."""

from collections import OrderedDict
from contextlib import closing
import json
import os
from pathlib import Path
import sys
from threading import Lock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lib"))
from test_repository import insert_result, open_database

PAGE_SIZE = 50
PENDING_LIMIT = 128


def database_path():
    data_home = os.getenv("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    data_dir = os.getenv("NOC_DATA_DIR") or str(Path(data_home) / "noc-tools")
    return os.getenv("NOC_DATABASE") or str(Path(data_dir) / "tests.db")


def display_origin(origin):
    return origin.get("source") or origin.get("hostname") or origin["kind"]


class History:
    def __init__(self, database):
        self.database = database
        self.pending = OrderedDict()
        self.lock = Lock()

    def remember(self, result):
        with self.lock:
            self.pending[result["id"]] = result
            if len(self.pending) > PENDING_LIMIT:
                self.pending.popitem(last=False)

    def save(self, payload):
        if not isinstance(payload, dict):
            raise ValueError("Envie os dados dos testes selecionados.")
        ids = payload.get("ids")
        reference, notes = payload.get("reference", ""), payload.get("notes", "")
        if not isinstance(ids, list) or not 1 <= len(ids) <= PENDING_LIMIT:
            raise ValueError("Selecione de 1 a 128 testes por vez.")
        if any(not isinstance(item, str) or len(item) != 36 for item in ids):
            raise ValueError("Identificador de teste inválido.")
        if not isinstance(reference, str) or len(reference) > 100 or not isinstance(notes, str) or len(notes) > 500:
            raise ValueError("A referência ou a observação ultrapassou o limite.")
        reference, notes = reference.strip(), notes.strip()
        with self.lock:
            pending = {key: self.pending.get(key) for key in ids}
        saved = {}
        with closing(open_database(self.database)) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            for key in dict.fromkeys(ids):
                row = connection.execute(
                    "SELECT id FROM test_results WHERE json_extract(parameters, '$.web_id') = ? LIMIT 1",
                    (key,),
                ).fetchone()
                if row:
                    saved[key] = row["id"]
                    continue
                result = pending[key]
                if result is None:
                    raise ValueError("Um teste não está mais na sessão do servidor. Exporte o TXT/JSON ou execute novamente.")
                saved[key] = insert_result(connection, {
                    "test_type": result["diagnostic"],
                    "origin": display_origin(result["origin"]),
                    "destination": result["target"]["value"],
                    "parameters": {**result["parameters"], "web_id": key, "referencia_os": reference},
                    "raw_result": result["evidence"],
                    "normalized_result": {
                        name: value for name, value in result.items() if name not in ("evidence", "parameters")
                    },
                    "status": result["status"],
                    "duration_ms": result["duration_ms"],
                    "observations": notes,
                    "started_at": result["started_at"],
                    "finished_at": result["finished_at"],
                })
        return saved

    def list(self, before, search):
        if not Path(self.database).is_file():
            return {"tests": [], "next": None}
        with closing(open_database(self.database)) as connection:
            rows = connection.execute(
                """SELECT id, timestamp, test_type, origin, destination, status,
                          json_extract(parameters, '$.referencia_os') AS reference,
                          json_extract(normalized_result, '$.error_code') AS error_code
                   FROM test_results
                   WHERE (? IS NULL OR id < ?)
                     AND (? = '' OR instr(lower(destination), lower(?)) > 0
                                 OR instr(lower(coalesce(json_extract(parameters, '$.referencia_os'), '')), lower(?)) > 0)
                   ORDER BY id DESC LIMIT ?""",
                (before, before, search, search, search, PAGE_SIZE + 1),
            ).fetchall()
        return {
            "tests": [dict(row) for row in rows[:PAGE_SIZE]],
            "next": rows[PAGE_SIZE - 1]["id"] if len(rows) > PAGE_SIZE else None,
        }

    def get(self, test_id):
        if not Path(self.database).is_file():
            return None
        with closing(open_database(self.database)) as connection:
            row = connection.execute("SELECT * FROM test_results WHERE id = ?", (test_id,)).fetchone()
        if row is None:
            return None
        parameters = json.loads(row["parameters"])
        parameters.pop("web_id", None)
        reference = parameters.pop("referencia_os", "")
        result = json.loads(row["normalized_result"])
        result.update(
            id=str(row["id"]),
            diagnostic=row["test_type"],
            target={"value": row["destination"]},
            parameters=parameters,
            evidence=row["raw_result"],
            status=row["status"],
            duration_ms=row["duration_ms"],
            started_at=row["started_at"] or row["timestamp"],
            finished_at=row["finished_at"] or row["timestamp"],
        )
        result.setdefault("origin", {"kind": "cli-history", "source": row["origin"]})
        result.setdefault("limitations", [])
        return {"id": row["id"], "reference": reference, "notes": row["observations"], "result": result}
