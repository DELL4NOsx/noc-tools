#!/usr/bin/env python3
import hashlib
import errno
import json
import ipaddress
import os
import re
import shutil
import sqlite3
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile


def local_timestamp():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def normalized_record(test_type, destination, raw_result, status):
    try:
        result = json.loads(raw_result)
    except (json.JSONDecodeError, TypeError):
        result = None
    if isinstance(result, dict):
        return {
            "status": result.get("status", status),
            "metrics": result.get("metrics", {}),
            "interpretation": result.get("interpretation", ""),
            "limitations": result.get("limitations", []),
        }

    metrics = {}
    if test_type == "ping":
        loss = re.search(r"([0-9]+)%\s+packet loss", raw_result)
        sent = re.search(r"([0-9]+)\s+packets transmitted,\s+([0-9]+)\s+(?:packets\s+)?received", raw_result)
        latency = re.search(r"(?:rtt|round-trip)\s+min/avg/max/(?:mdev|stddev)\s*=\s*([0-9.]+)/([0-9.]+)/([0-9.]+)/([0-9.]+)\s+ms", raw_result)
        if loss:
            metrics["packet_loss_percent"] = int(loss.group(1))
        if sent:
            metrics["packets_sent"] = int(sent.group(1))
            metrics["packets_received"] = int(sent.group(2))
        if latency:
            metrics["latency_ms"] = {
                "min": float(latency.group(1)), "avg": float(latency.group(2)),
                "max": float(latency.group(3)), "deviation": float(latency.group(4)),
            }
    elif test_type == "dns":
        try:
            address = ipaddress.ip_address(destination)
            record_type = "PTR"
        except ValueError:
            address = None
            record_type = "A"
        del address
        status_match = re.search(r"status:\s*([A-Z]+),", raw_result)
        answer_match = re.search(r"ANSWER:\s*([0-9]+),", raw_result)
        resolver_match = re.search(r"SERVER:\s*([^\s]+)", raw_result)
        time_match = re.search(r"Query time:\s*([0-9]+)\s+msec", raw_result)
        metrics["record_type"] = record_type
        if status_match:
            metrics["dns_status"] = status_match.group(1)
        if answer_match:
            metrics["answer_count"] = int(answer_match.group(1))
        if resolver_match:
            metrics["resolver"] = resolver_match.group(1)
        if time_match:
            metrics["response_time_ms"] = int(time_match.group(1))
    elif test_type == "route":
        evidence = raw_result.split("Evidências:", 1)[-1]
        hops = re.findall(r"(?m)^\s*(\d+)\s+", evidence)
        unanswered = len(re.findall(r"(?m)^\s*\d+\s+\*", evidence))
        metrics["observed_hops"] = len(hops)
        metrics["unanswered_hops"] = unanswered
    return {
        "status": status,
        "exit_code": {"PASS": 0, "FAIL": 3, "ERROR": 1}[status],
        "error_code": "DIAGNOSTIC_ERROR" if status == "ERROR" else None,
        "metrics": metrics,
    }


def record_fingerprint(record):
    keys = ("timestamp", "test_type", "origin", "destination", "parameters",
            "raw_result", "normalized_result", "status", "duration_ms",
            "observations", "started_at", "finished_at")
    canonical = {key: record.get(key) for key in keys}
    canonical["started_at"] = canonical["started_at"] or canonical["timestamp"]
    canonical["finished_at"] = canonical["finished_at"] or canonical["timestamp"]
    return hashlib.sha256(json.dumps(canonical, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def open_database(database):
    Path(database).parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if database != ":memory:":
        try:
            descriptor = os.open(database, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            pass
        else:
            os.close(descriptor)
    connection = sqlite3.connect(database, timeout=10)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            initialize_schema(connection)
        return connection
    except Exception:
        connection.close()
        raise


def initialize_schema(connection):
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
            observations TEXT NOT NULL,
            started_at TEXT,
            finished_at TEXT
        )"""
    )
    columns = {row[1] for row in connection.execute("PRAGMA table_info(test_results)")}
    for column in ("started_at", "finished_at"):
        if column not in columns:
            connection.execute(f"ALTER TABLE test_results ADD COLUMN {column} TEXT")


def insert_result(connection, payload):
    finished_at = payload.get("finished_at") or local_timestamp()
    started_at = payload.get("started_at") or finished_at
    normalized = payload.get("normalized_result")
    if not normalized or "metrics" not in normalized:
        normalized = normalized_record(
            payload["test_type"], payload["destination"],
            payload.get("raw_result", ""), payload["status"]
        )
    timestamp = payload.get("timestamp") or finished_at
    cursor = connection.execute(
        """INSERT INTO test_results
        (timestamp,test_type,origin,destination,parameters,raw_result,
         normalized_result,status,duration_ms,observations,started_at,finished_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
        (timestamp, payload["test_type"], payload.get("origin", "local"),
         payload["destination"], json.dumps(payload.get("parameters", {})),
         payload.get("raw_result", ""),
         json.dumps(normalized),
         payload["status"], payload.get("duration_ms"),
         payload.get("observations", ""), started_at, finished_at),
    )
    return cursor.lastrowid


def export_backup(connection, destination):
    if [row[0] for row in connection.execute("PRAGMA quick_check")] != ["ok"]:
        raise SystemExit("O banco falhou na verificação de integridade.")
    rows = connection.execute("SELECT * FROM test_results ORDER BY id").fetchall()
    document = {"format": "noc-tools-backup", "version": 1, "tests": [dict(row) for row in rows]}
    destination = Path(destination)
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=destination.parent,
                                prefix=".noc-tools-backup-", delete=False) as backup_file:
            temporary = Path(backup_file.name)
            json.dump(document, backup_file, ensure_ascii=False, indent=2)
            backup_file.write("\n")
            backup_file.flush()
            os.fsync(backup_file.fileno())
        try:
            os.link(temporary, destination)
        except OSError as error:
            if error.errno not in (errno.EPERM, errno.EOPNOTSUPP, errno.EXDEV):
                raise
            # Removable filesystems such as FAT may not support hard links.
            descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            try:
                with os.fdopen(descriptor, "wb") as backup_file, temporary.open("rb") as source:
                    shutil.copyfileobj(source, backup_file)
                    backup_file.flush()
                    os.fsync(backup_file.fileno())
            except BaseException:
                destination.unlink(missing_ok=True)
                raise
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return len(rows)


def validate_backup_record(record):
    required = ("timestamp", "test_type", "origin", "destination", "parameters", "raw_result",
                "normalized_result", "status", "observations")
    if not isinstance(record, dict) or not all(isinstance(record.get(key), str) for key in required):
        raise SystemExit("O backup contém um registro incompleto ou inválido.")
    if record["status"] not in ("PASS", "FAIL", "ERROR"):
        raise SystemExit("O backup contém um status desconhecido.")
    try:
        for field in ("parameters", "normalized_result"):
            if not isinstance(json.loads(record[field]), dict):
                raise ValueError
    except ValueError:
        raise SystemExit("O backup contém dados de diagnóstico inválidos.") from None


def main():
    if len(sys.argv) < 3:
        raise SystemExit("usage: test_repository.py <database> <operation> [json]")
    database, operation = sys.argv[1:3]
    payload = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
    with closing(open_database(database)) as connection, connection:
        if operation == "save":
            print(insert_result(connection, payload))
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
        elif operation == "delete":
            cursor = connection.execute("DELETE FROM test_results WHERE id = ?", (int(payload["id"]),))
            print(cursor.rowcount)
        elif operation == "clear":
            count = connection.execute("SELECT COUNT(*) FROM test_results").fetchone()[0]
            connection.execute("DELETE FROM test_results")
            print(count)
        elif operation == "compare":
            rows = connection.execute(
                "SELECT * FROM test_results WHERE id IN (?,?) ORDER BY CASE id WHEN ? THEN 0 ELSE 1 END",
                (payload["id1"], payload["id2"], payload["id1"]),
            ).fetchall()
            if len(rows) != 2:
                raise SystemExit(4)
            comparisons = []
            first, second = (dict(row) for row in rows)
            for item in (first, second):
                item["normalized_result"] = json.loads(item["normalized_result"])
                item["parameters"] = json.loads(item["parameters"])
            first_metrics = first["normalized_result"].get("metrics", {})
            second_metrics = second["normalized_result"].get("metrics", {})
            for name in sorted(first_metrics.keys() & second_metrics.keys()):
                comparisons.append({"metric": name, "first": first_metrics[name], "second": second_metrics[name]})
            print(json.dumps({"first": first, "second": second,
                              "same_status": first["status"] == second["status"],
                              "metrics": comparisons}, ensure_ascii=False))
        elif operation == "export":
            print(export_backup(connection, payload["file"]))
        elif operation == "import":
            document = json.loads(Path(payload["file"]).read_text(encoding="utf-8"))
            if (not isinstance(document, dict) or document.get("format") != "noc-tools-backup"
                    or document.get("version") != 1 or not isinstance(document.get("tests"), list)):
                raise SystemExit("unsupported or invalid backup file")
            imported = 0
            known = {
                record_fingerprint(dict(row))
                for row in connection.execute("SELECT * FROM test_results").fetchall()
            }
            for result in document["tests"]:
                validate_backup_record(result)
                result.setdefault("started_at", result.get("timestamp"))
                result.setdefault("finished_at", result.get("timestamp"))
                fingerprint = record_fingerprint(result)
                if fingerprint in known:
                    continue
                connection.execute(
                    """INSERT INTO test_results
                    (timestamp,test_type,origin,destination,parameters,raw_result,
                     normalized_result,status,duration_ms,observations,started_at,finished_at)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (result["timestamp"], result["test_type"], result["origin"],
                     result["destination"], result["parameters"], result["raw_result"],
                     result["normalized_result"], result["status"],
                     result.get("duration_ms"), result.get("observations", ""),
                     result.get("started_at"), result.get("finished_at")),
                )
                known.add(fingerprint)
                imported += 1
            print(imported)
        else:
            raise SystemExit("unknown operation")


if __name__ == "__main__":
    main()
