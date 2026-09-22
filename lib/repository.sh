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
    local test_type="$1" destination="$2" status="$3" raw_result="$4" duration_ms="${5:-}" format="${6:-text}"
    export NOC_RECORD_TYPE="$test_type" NOC_RECORD_DESTINATION="$destination"
    export NOC_RECORD_STATUS="$status" NOC_RECORD_RAW="$raw_result"
    export NOC_RECORD_DURATION="$duration_ms"
    export NOC_RECORD_FORMAT="$format"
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
}
try:
    parsed = json.loads(payload["raw_result"])
    if isinstance(parsed, dict):
        payload["normalized_result"] = parsed
except json.JSONDecodeError:
    pass
subprocess.run([sys.executable, sys.argv[1], sys.argv[2], "save", json.dumps(payload)], check=True)
PY
}

monotonic_milliseconds() {
    python3 -c 'import time; print(time.monotonic_ns() // 1_000_000)'
}
