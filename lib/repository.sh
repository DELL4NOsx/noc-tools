#!/usr/bin/env bash

NOC_DATA_DIR="${NOC_DATA_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/noc-tools}"
NOC_DATABASE="${NOC_DATABASE:-$NOC_DATA_DIR/tests.db}"

save_test_result() {
    local payload="$1"
    python3 "$PROJECT_ROOT/lib/test_repository.py" "$NOC_DATABASE" save "$payload"
}

list_test_results() {
    python3 "$PROJECT_ROOT/lib/test_repository.py" "$NOC_DATABASE" list
}

show_test_result() {
    python3 "$PROJECT_ROOT/lib/test_repository.py" "$NOC_DATABASE" show "{\"id\":$1}"
}

delete_test_result() {
    python3 "$PROJECT_ROOT/lib/test_repository.py" "$NOC_DATABASE" delete "{\"id\":$1}"
}

clear_test_results() {
    python3 "$PROJECT_ROOT/lib/test_repository.py" "$NOC_DATABASE" clear
}

compare_test_results() {
    python3 "$PROJECT_ROOT/lib/test_repository.py" "$NOC_DATABASE" compare "{\"id1\":$1,\"id2\":$2}"
}

export_test_results() {
    run_backup_operation export "$1"
}

import_test_results() {
    run_backup_operation import "$1"
}

run_backup_operation() {
    local operation="$1" backup_file="$2"
    NOC_BACKUP_FILE="$backup_file" python3 - "$PROJECT_ROOT/lib/test_repository.py" "$NOC_DATABASE" "$operation" <<'PY'
import json
import os
import subprocess
import sys

payload = json.dumps({"file": os.environ["NOC_BACKUP_FILE"]})
subprocess.run([sys.executable, sys.argv[1], sys.argv[2], sys.argv[3], payload], check=True)
PY
}

record_test_result() {
    local test_type="$1" destination="$2" status="$3" raw_result="$4" duration_ms="${5:-}" format="${6:-text}" started_at="${7:-}" finished_at="${8:-}" packet_count="${9:-3}"
    export NOC_RECORD_TYPE="$test_type" NOC_RECORD_DESTINATION="$destination"
    export NOC_RECORD_STATUS="$status" NOC_RECORD_RAW="$raw_result"
    export NOC_RECORD_DURATION="$duration_ms"
    export NOC_RECORD_FORMAT="$format"
    export NOC_RECORD_PACKET_COUNT="$packet_count"
    export NOC_RECORD_STARTED="$started_at" NOC_RECORD_FINISHED="$finished_at"
    python3 - "$PROJECT_ROOT/lib/test_repository.py" "$NOC_DATABASE" <<'PY'
import json
import os
import subprocess
import sys

payload = {
    "test_type": os.environ["NOC_RECORD_TYPE"],
    "destination": os.environ["NOC_RECORD_DESTINATION"],
    "status": os.environ["NOC_RECORD_STATUS"],
    "raw_result": os.environ["NOC_RECORD_RAW"],
    "parameters": {"format": os.environ["NOC_RECORD_FORMAT"]},
    "duration_ms": os.environ.get("NOC_RECORD_DURATION") or None,
    "normalized_result": {"status": os.environ["NOC_RECORD_STATUS"]},
    "started_at": os.environ.get("NOC_RECORD_STARTED") or None,
    "finished_at": os.environ.get("NOC_RECORD_FINISHED") or None,
}
if payload["test_type"] == "ping":
    payload["parameters"].update({"packet_count": int(os.environ["NOC_RECORD_PACKET_COUNT"]), "per_packet_timeout_seconds": 2})
elif payload["test_type"] == "dns":
    import ipaddress
    try:
        ipaddress.ip_address(payload["destination"])
        query_type = "PTR"
    except ValueError:
        query_type = "A"
    payload["parameters"].update({"query_type": query_type, "resolver": "system-configured"})
elif payload["test_type"] == "route":
    import re
    tool = re.search(r"Diagnóstico de rota \(([^)]+)\)", payload["raw_result"])
    payload["parameters"].update({"max_hops": 30, "tool": tool.group(1) if tool else None})
elif payload["test_type"] == "ip":
    payload["parameters"].update({"public_lookup": "Consulta de IP público ignorada" not in payload["raw_result"]})
try:
    parsed = json.loads(payload["raw_result"])
    if isinstance(parsed, dict):
        payload["normalized_result"] = {
            "status": parsed.get("status", payload["status"]),
            "exit_code": parsed.get("exit_code"),
            "error_code": parsed.get("error_code"),
            "metrics": parsed.get("metrics", {}),
            "interpretation": parsed.get("interpretation", ""),
            "limitations": parsed.get("limitations", []),
        }
except json.JSONDecodeError:
    pass
payload["normalized_result"].setdefault("exit_code", {"PASS": 0, "FAIL": 3, "ERROR": 1}[payload["status"]])
payload["normalized_result"].setdefault("error_code", "DIAGNOSTIC_ERROR" if payload["status"] == "ERROR" else None)
subprocess.run([sys.executable, sys.argv[1], sys.argv[2], "save", json.dumps(payload)], check=True)
PY
}

monotonic_milliseconds() {
    python3 -c 'import time; print(time.monotonic_ns() // 1_000_000)'
}

local_timestamp() {
    python3 -c 'from datetime import datetime; print(datetime.now().astimezone().isoformat(timespec="seconds"))'
}
