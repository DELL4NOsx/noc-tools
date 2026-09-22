#!/usr/bin/env python3
import json
import sqlite3
import sys
from pathlib import Path


def main():
    if len(sys.argv) < 3:
        raise SystemExit("usage: test_repository.py <database> <operation> [json]")
    database, operation = sys.argv[1:3]
    payload = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
    Path(database).parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(database) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute(
            """CREATE TABLE IF NOT EXISTS test_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                test_type TEXT NOT NULL,
                origin TEXT NOT NULL,
                destination TEXT NOT NULL,
                parameters TEXT NOT NULL,
                raw_result TEXT NOT NULL,
                normalized_result TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('PASS','FAIL','ERROR')),
                duration_ms INTEGER,
                observations TEXT NOT NULL
            )"""
        )
        if operation == "save":
            cursor = connection.execute(
                """INSERT INTO test_results
                (timestamp,test_type,origin,destination,parameters,raw_result,
                 normalized_result,status,duration_ms,observations)
                VALUES (datetime('now'),?,?,?,?,?,?,?,?,?)""",
                (payload["test_type"], payload.get("origin", "local"),
                 payload["destination"], json.dumps(payload.get("parameters", {})),
                 payload.get("raw_result", ""),
                 json.dumps(payload.get("normalized_result", {})),
                 payload["status"], payload.get("duration_ms"),
                 payload.get("observations", "")),
            )
            print(cursor.lastrowid)
        elif operation == "list":
            rows = connection.execute(
                "SELECT id,timestamp,test_type,origin,destination,status,duration_ms "
                "FROM test_results ORDER BY id DESC"
            ).fetchall()
            print(json.dumps([dict(row) for row in rows]))
        elif operation == "show":
            row = connection.execute("SELECT * FROM test_results WHERE id = ?", (payload["id"],)).fetchone()
            if row is None:
                raise SystemExit(4)
            result = dict(row)
            result["parameters"] = json.loads(result["parameters"])
            result["normalized_result"] = json.loads(result["normalized_result"])
            print(json.dumps(result))
        elif operation == "compare":
            rows = connection.execute("SELECT * FROM test_results WHERE id IN (?,?) ORDER BY id", (payload["id1"], payload["id2"])).fetchall()
            if len(rows) != 2:
                raise SystemExit(4)
            print(json.dumps({"first": dict(rows[0]), "second": dict(rows[1]), "same_status": rows[0]["status"] == rows[1]["status"]}))
        elif operation == "export":
            rows = connection.execute("SELECT * FROM test_results ORDER BY id").fetchall()
            document = {
                "format": "noc-tools-backup",
                "version": 1,
                "tests": [dict(row) for row in rows],
            }
            with Path(payload["file"]).open("x", encoding="utf-8") as backup_file:
                backup_file.write(json.dumps(document, ensure_ascii=False, indent=2) + "\n")
            print(len(rows))
        elif operation == "import":
            document = json.loads(Path(payload["file"]).read_text(encoding="utf-8"))
            if document.get("format") != "noc-tools-backup" or document.get("version") != 1 or not isinstance(document.get("tests"), list):
                raise SystemExit("unsupported or invalid backup file")
            imported = 0
            for result in document["tests"]:
                connection.execute(
                    """INSERT INTO test_results
                    (timestamp,test_type,origin,destination,parameters,raw_result,
                     normalized_result,status,duration_ms,observations)
                    VALUES (?,?,?,?,?,?,?,?,?,?)""",
                    (result["timestamp"], result["test_type"], result["origin"],
                     result["destination"], result["parameters"], result["raw_result"],
                     result["normalized_result"], result["status"],
                     result.get("duration_ms"), result.get("observations", "")),
                )
                imported += 1
            print(imported)
        else:
            raise SystemExit("unknown operation")


if __name__ == "__main__":
    main()
