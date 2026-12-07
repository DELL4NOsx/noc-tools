#!/usr/bin/env bash

###############################################################################
# NOC Tools
# Smoke Tests
###############################################################################

TEST_SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if ! REPOSITORY_ROOT="$(git -C "$TEST_SCRIPT_DIR" rev-parse --show-toplevel 2>/dev/null)"; then
    printf 'Error: unable to resolve the Git repository root.\n' >&2
    exit 1
fi

ORIGINAL_PATH="$PATH"
BASH_PATH="$(command -v bash)"
TEMP_ROOT="$(mktemp -d /tmp/noc-tools-smoke.XXXXXX)" || {
    printf 'Error: unable to create temporary test directory.\n' >&2
    exit 1
}

case "$TEMP_ROOT" in
/tmp/noc-tools-smoke.*) ;;
*)
    printf 'Error: unexpected temporary directory: %s\n' "$TEMP_ROOT" >&2
    exit 1
    ;;
esac

trap 'rm -rf -- "$TEMP_ROOT"' EXIT

FAKE_BIN="$TEMP_ROOT/bin"
DOCTOR_MISSING_BIN="$TEMP_ROOT/doctor-missing-bin"
STDOUT_FILE="$TEMP_ROOT/stdout"
STDERR_FILE="$TEMP_ROOT/stderr"
mkdir -p "$FAKE_BIN" "$DOCTOR_MISSING_BIN"

cat >"$FAKE_BIN/ping" <<'EOF'
#!/usr/bin/env bash

packets_requested=3
while (($#)); do
    if [[ "$1" == -c && $# -ge 2 ]]; then
        packets_requested="$2"
        shift 2
    else
        shift
    fi
done

if [[ -n "${FAKE_PING_MARKER:-}" ]]; then
    printf 'executed\n' >"$FAKE_PING_MARKER"
fi

case "${FAKE_PING_MODE:-positive}" in
positive)
    printf 'PING example.test (192.0.2.1): 56 data bytes\n'
    printf '%s packets transmitted, %s received, 0%% packet loss\n' "$packets_requested" "$packets_requested"
    printf 'rtt min/avg/max/mdev = 1.000/2.000/3.000/0.500 ms\n'
    exit 0
    ;;
partial)
    printf 'PING example.test (192.0.2.1): 56 data bytes\n'
    printf '3 packets transmitted, 2 received, 33%% packet loss\n'
    exit 0
    ;;
escaped)
    printf 'PING "example.test"\\path (192.0.2.1): 56 data bytes\n'
    printf '3 packets transmitted, 3 received, 0%% packet loss\n'
    exit 0
    ;;
negative)
    printf 'PING example.test (192.0.2.1): 56 data bytes\n'
    printf '3 packets transmitted, 0 received, 100%% packet loss\n'
    exit 1
    ;;
error)
    printf 'ping: simulated operational error\n' >&2
    exit 2
    ;;
*)
    printf 'fake ping: unknown mode\n' >&2
    exit 2
    ;;
esac
EOF

cat >"$FAKE_BIN/dig" <<'EOF'
#!/usr/bin/env bash

if [[ "${FAKE_DIG_EXPECT_PTR:-0}" == 1 && " $* " != *' -x '* ]]; then
    printf 'expected reverse DNS query using -x\n' >&2
    exit 9
fi

case "${FAKE_DIG_MODE:-positive}" in
positive)
    printf '%s\n' ';; ->>HEADER<<- opcode: QUERY, status: NOERROR, id: 1'
    printf '%s\n' ';; flags: qr rd ra; QUERY: 1, ANSWER: 2, AUTHORITY: 0, ADDITIONAL: 1'
    printf '%s\n' ';; Query time: 12 msec'
    printf '%s\n' ';; SERVER: 192.0.2.53#53(192.0.2.53) (UDP)'
    exit 0
    ;;
nxdomain)
    printf '%s\n' ';; ->>HEADER<<- opcode: QUERY, status: NXDOMAIN, id: 1'
    printf '%s\n' ';; flags: qr rd ra; QUERY: 1, ANSWER: 0, AUTHORITY: 1, ADDITIONAL: 1'
    printf '%s\n' ';; Query time: 9 msec'
    printf '%s\n' ';; SERVER: 192.0.2.53#53(192.0.2.53) (UDP)'
    exit 0
    ;;
noanswer)
    printf '%s\n' ';; ->>HEADER<<- opcode: QUERY, status: NOERROR, id: 1'
    printf '%s\n' ';; flags: qr rd ra; QUERY: 1, ANSWER: 0, AUTHORITY: 0, ADDITIONAL: 1'
    printf '%s\n' ';; Query time: 7 msec'
    printf '%s\n' ';; SERVER: 192.0.2.53#53(192.0.2.53) (UDP)'
    exit 0
    ;;
servfail)
    printf '%s\n' ';; ->>HEADER<<- opcode: QUERY, status: SERVFAIL, id: 1'
    printf '%s\n' ';; flags: qr rd ra; QUERY: 1, ANSWER: 0, AUTHORITY: 0, ADDITIONAL: 1'
    printf '%s\n' ';; Query time: 4 msec'
    printf '%s\n' ';; SERVER: 192.0.2.53#53(192.0.2.53) (UDP)'
    exit 0
    ;;
error)
    printf 'dig: simulated operational error\n' >&2
    exit 9
    ;;
unparseable)
    printf 'simulated unparseable dig output\n'
    exit 0
    ;;
*)
    printf 'fake dig: unknown mode\n' >&2
    exit 9
    ;;
esac
EOF

cat >"$FAKE_BIN/traceroute" <<'EOF'
#!/usr/bin/env bash
if [[ " $* " != *' -m 30 '* ]]; then
    printf 'expected traceroute maximum of 30 hops\n' >&2
    exit 9
fi
printf 'traceroute to example.test (192.0.2.1), 30 hops max\n'
printf ' 1  192.0.2.254  1.000 ms\n'
printf ' 2  *\n'
if [[ "${FAKE_TRACE_ROUTE_MODE:-reached}" == reached ]]; then
    printf ' 3  192.0.2.1  3.000 ms\n'
elif [[ "${FAKE_TRACE_ROUTE_MODE:-reached}" == prefix-only ]]; then
    printf ' 3  192.0.2.10  3.000 ms\n'
else
    printf ' 3  192.0.2.253  3.000 ms\n'
fi
EOF

cat >"$FAKE_BIN/ip" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *'address show'*)
    printf '2: eth0 inet 192.0.2.10/24 scope global eth0\n'
    printf '3: wlan0 inet6 2001:db8::10/64 scope global dynamic wlan0\n'
    ;;
  *'-4 route show default'*) printf 'default via 192.0.2.1 dev eth0 proto dhcp src 192.0.2.10 metric 100\n' ;;
  *'-6 route show default'*) printf 'default via fe80::1 dev wlan0 proto ra src 2001:db8::10 metric 100\n' ;;
  *) exit 1 ;;
esac
EOF

cat >"$FAKE_BIN/curl" <<'EOF'
#!/usr/bin/env bash
case " $* " in
  *' --ipv4 '*) printf '198.51.100.25\n' ;;
  *' --ipv6 '*)
    if [[ "${FAKE_CURL_NO_IPV6:-0}" == 1 ]]; then exit 7; fi
    printf '2001:db8::25\n'
    ;;
  *) exit 1 ;;
esac
EOF

chmod 755 "$FAKE_BIN/ping" "$FAKE_BIN/dig" "$FAKE_BIN/traceroute" "$FAKE_BIN/ip" "$FAKE_BIN/curl"
ln -s "$BASH_PATH" "$DOCTOR_MISSING_BIN/bash"
ln -s "$(command -v dirname)" "$DOCTOR_MISSING_BIN/dirname"
ln -s "$FAKE_BIN/dig" "$DOCTOR_MISSING_BIN/dig"

CLI_STATUS=0
CLI_STDOUT=""
CLI_STDERR=""
tests=0
passed=0
failed=0
export NOC_DATA_DIR="$TEMP_ROOT/test-data"

run_cli() {
    : >"$STDOUT_FILE"
    : >"$STDERR_FILE"
    PATH="$FAKE_BIN:$ORIGINAL_PATH" "$REPOSITORY_ROOT/noc.sh" "$@" >"$STDOUT_FILE" 2>"$STDERR_FILE"
    CLI_STATUS=$?
    CLI_STDOUT="$(cat "$STDOUT_FILE")"
    CLI_STDERR="$(cat "$STDERR_FILE")"
}

run_cli_with_missing_ping() {
    : >"$STDOUT_FILE"
    : >"$STDERR_FILE"
    PATH="$DOCTOR_MISSING_BIN" "$BASH_PATH" "$REPOSITORY_ROOT/noc.sh" doctor >"$STDOUT_FILE" 2>"$STDERR_FILE"
    CLI_STATUS=$?
    CLI_STDOUT="$(cat "$STDOUT_FILE")"
    CLI_STDERR="$(cat "$STDERR_FILE")"
}

pass_test() {
    tests=$((tests + 1))
    passed=$((passed + 1))
    printf '[PASS] %s\n' "$1"
}

fail_test() {
    tests=$((tests + 1))
    failed=$((failed + 1))
    printf '[FAIL] %s\n' "$1"
    printf '  Expected: %s\n' "$2"
    printf '  Actual exit: %s\n' "$CLI_STATUS"
    printf '  Actual stdout: %s\n' "${CLI_STDOUT:-<empty>}"
    printf '  Actual stderr: %s\n' "${CLI_STDERR:-<empty>}"
}

assert_output() {
    local name="$1"
    local expected_status="$2"
    local expected_text
    local matches=0
    shift 2

    if ((CLI_STATUS != expected_status)); then
        matches=1
    fi

    for expected_text in "$@"; do
        if [[ "$CLI_STDOUT" != *"$expected_text"* ]]; then
            matches=1
        fi
    done

    if ((matches == 0)); then
        pass_test "$name"
    else
        fail_test "$name" "exit $expected_status and stdout containing: $*"
    fi
}

assert_json_output() {
    local name="$1"
    local expected_status="$2"
    local expected_text
    local matches=0
    shift 2

    if ((CLI_STATUS != expected_status)) || [[ "$CLI_STDOUT" != \{* || "$CLI_STDOUT" != *\} ]] || [[ -n "$CLI_STDERR" ]]; then
        matches=1
    fi

    for expected_text in "$@"; do
        if [[ "$CLI_STDOUT" != *"$expected_text"* ]]; then
            matches=1
        fi
    done

    if ((matches == 0)); then
        pass_test "$name"
    else
        fail_test "$name" "exit $expected_status, JSON-only stdout containing: $*"
    fi
}

assert_json_document() {
    local name="$1"
    local expected_status="$2"
    local expected_document="$3"
    local stable_document

    stable_document="$(sed -E '/^  "(error_code|started_at|finished_at|duration_ms)":/d' <<<"$CLI_STDOUT")"

    if ((CLI_STATUS == expected_status)) && [[ "$stable_document" == "$expected_document" && -z "$CLI_STDERR" ]]; then
        pass_test "$name"
    else
        fail_test "$name" "exit $expected_status and exact valid JSON document"
    fi
}

printf 'NOC Tools Smoke Tests\n\n'

run_cli version
if ((CLI_STATUS == 0)) && [[ "$CLI_STDOUT" == "0.1.0-dev" && -z "$CLI_STDERR" ]]; then
    pass_test 'version'
else
    fail_test 'version' 'exit 0, exact stdout 0.1.0-dev, empty stderr'
fi

run_cli help
assert_output 'help' 0 'help' 'version' 'about' 'doctor' 'run ping <destino>' 'run dns <domínio-ou-IP>'

run_cli about
assert_output 'about' 0 'NOC Tools'

run_cli unknown
if ((CLI_STATUS == 2)) && [[ -z "$CLI_STDOUT" && -n "$CLI_STDERR" ]]; then
    pass_test 'unknown command'
else
    fail_test 'unknown command' 'exit 2, empty stdout, nonempty stderr'
fi

run_cli version unexpected
if ((CLI_STATUS == 2)) && [[ -n "$CLI_STDERR" ]]; then
    pass_test 'extra arguments'
else
    fail_test 'extra arguments' 'exit 2 and nonempty stderr'
fi

run_cli doctor
assert_output 'doctor available' 0 'bash    OK' 'ping    OK' 'dig     OK' 'Resultado: PASS'

run_cli_with_missing_ping
assert_output 'doctor missing dependency' 1 'ping    AUSENTE' 'Resultado: FAIL'

FAKE_PING_MODE=positive run_cli run ping example.test
assert_output 'ping positive' 0 'Evidências:' 'Resultado: PASS'

FAKE_PING_MODE=positive run_cli ping example.test --count 7
assert_output 'ping custom packet count' 0 'Pacotes: 7' '7 packets transmitted, 7 received' 'Resultado: PASS'

run_cli ping example.test --count 0
if ((CLI_STATUS == 2)) && [[ "$CLI_STDERR" == *'entre 1 e 100'* ]]; then
    pass_test 'ping rejects packet counts outside the supported range'
else
    fail_test 'ping rejects packet counts outside the supported range' 'exit 2 and a clear count range message'
fi

FAKE_PING_MODE=partial run_cli run ping example.test
assert_output 'ping partial loss' 3 'Perda de pacotes: 33%' 'Resultado: FAIL'

FAKE_PING_MODE=negative run_cli run ping example.test
assert_output 'ping no reply' 3 'Evidências:' 'Resultado: FAIL'

FAKE_PING_MODE=error run_cli run ping example.test
assert_output 'ping operational error' 1 'Evidências:' 'Resultado: ERROR'

FAKE_PING_MODE=positive run_cli run ping example.test --format text
assert_output 'ping explicit text format' 0 'Evidências:' 'Resultado: PASS'

FAKE_PING_MODE=positive run_cli run ping example.test --format json
expected_json=$'{\n  "schema_version": "1.0",\n  "tool": "noc-tools",\n  "diagnostic": "ping",\n  "target": {"value": "example.test", "type": "hostname"},\n  "origin": {"kind": "operator-station"},\n  "status": "PASS",\n  "exit_code": 0,\n  "evidence": "PING example.test (192.0.2.1): 56 data bytes\\n3 packets transmitted, 3 received, 0% packet loss\\nrtt min/avg/max/mdev = 1.000/2.000/3.000/0.500 ms",\n  "interpretation": "O alvo respondeu a ICMP.",\n  "limitations": ["A disponibilidade de ICMP, por si só, não confirma a saúde geral do serviço."],\n  "metrics": {\n    "packets_sent": 3,\n    "packets_received": 3,\n    "packet_loss_percent": 0,\n    "latency_ms": {"min": 1.000, "avg": 2.000, "max": 3.000, "mdev": 0.500}\n  }\n}'
assert_json_document 'ping JSON PASS and valid document' 0 "$expected_json"
assert_json_output 'ping JSON includes common timing and error fields' 0 \
    '"error_code": null' '"started_at": "' '"finished_at": "' '"duration_ms": '

FAKE_PING_MODE=partial run_cli run ping example.test --format json
assert_json_output 'ping JSON partial loss' 3 '"status": "FAIL"' '"exit_code": 3' '"packet_loss_percent": 33'

FAKE_PING_MODE=error run_cli run ping example.test --format json
assert_json_output 'ping JSON operational error' 1 '"status": "ERROR"' '"exit_code": 1' \
    '"error_code": "COMMAND_FAILED"' '"evidence": "ping: simulated operational error"'

FAKE_PING_MODE=escaped run_cli run ping example.test --format json
expected_json=$'{\n  "schema_version": "1.0",\n  "tool": "noc-tools",\n  "diagnostic": "ping",\n  "target": {"value": "example.test", "type": "hostname"},\n  "origin": {"kind": "operator-station"},\n  "status": "PASS",\n  "exit_code": 0,\n  "evidence": "PING \\\"example.test\\\"\\\\path (192.0.2.1): 56 data bytes\\n3 packets transmitted, 3 received, 0% packet loss",\n  "interpretation": "O alvo respondeu a ICMP.",\n  "limitations": ["A disponibilidade de ICMP, por si só, não confirma a saúde geral do serviço."],\n  "metrics": {\n    "packets_sent": 3,\n    "packets_received": 3,\n    "packet_loss_percent": 0,\n    "latency_ms": null\n  }\n}'
assert_json_document 'ping JSON escapes evidence' 0 "$expected_json"

run_cli run ping example.test --format yaml
if ((CLI_STATUS == 2)) && [[ -z "$CLI_STDOUT" && -n "$CLI_STDERR" ]]; then
    pass_test 'ping invalid format'
else
    fail_test 'ping invalid format' 'exit 2, empty stdout, nonempty stderr'
fi

PING_MARKER="$TEMP_ROOT/ping-executed"
FAKE_PING_MARKER="$PING_MARKER" run_cli run ping -c
if ((CLI_STATUS == 2)) && [[ ! -e "$PING_MARKER" ]]; then
    pass_test 'ping invalid input'
else
    fail_test 'ping invalid input' 'exit 2 without executing ping'
fi

FAKE_DIG_MODE=positive run_cli run dns example.com
assert_output 'dns positive' 0 'Status DNS: NOERROR' 'Respostas: 2' 'Resultado: PASS'

FAKE_DIG_MODE=nxdomain run_cli run dns nonexistent.example
assert_output 'dns NXDOMAIN' 3 'Status DNS: NXDOMAIN' 'Respostas: 0' 'Resultado: FAIL'

FAKE_DIG_MODE=noanswer run_cli run dns example.com
assert_output 'dns no answer' 3 'Status DNS: NOERROR' 'Respostas: 0' 'Resultado: FAIL'

FAKE_DIG_MODE=servfail run_cli run dns example.com
assert_output 'dns SERVFAIL' 3 'Status DNS: SERVFAIL' 'Resultado: FAIL'

FAKE_DIG_MODE=error run_cli run dns example.com
assert_output 'dns operational error' 1 'Evidências:' 'Resultado: ERROR'

FAKE_DIG_MODE=unparseable run_cli run dns example.com
assert_output 'dns unparseable output' 1 'Evidências:' 'Resultado: ERROR'

FAKE_DIG_MODE=positive run_cli run dns example.com --format text
assert_output 'dns explicit text format' 0 'Evidências:' 'Resultado: PASS'

FAKE_DIG_MODE=positive run_cli run dns example.com --format json
assert_json_output 'dns JSON PASS and contract' 0 \
    '"schema_version": "1.0"' '"tool": "noc-tools"' '"diagnostic": "dns"' \
    '"target": {"value": "example.com", "type": "domain"}' \
    '"origin": {"kind": "operator-station"}' '"status": "PASS"' '"exit_code": 0' \
    '"record_type": "A"' '"resolver": "192.0.2.53#53(192.0.2.53)"' \
    '"dns_status": "NOERROR"' '"answer_count": 2' '"response_time_ms": 12' \
    '"error_code": null' '"started_at": "' '"finished_at": "' '"duration_ms": '

FAKE_DIG_MODE=noanswer run_cli run dns example.com --format json
assert_json_output 'dns JSON no answer' 3 '"status": "FAIL"' '"exit_code": 3' \
    '"dns_status": "NOERROR"' '"answer_count": 0'

FAKE_DIG_MODE=nxdomain run_cli run dns nonexistent.example --format json
assert_json_output 'dns JSON NXDOMAIN' 3 '"status": "FAIL"' '"dns_status": "NXDOMAIN"' '"answer_count": 0'

FAKE_DIG_MODE=servfail run_cli run dns example.com --format json
assert_json_output 'dns JSON SERVFAIL' 3 '"status": "FAIL"' '"dns_status": "SERVFAIL"' '"answer_count": 0'

FAKE_DIG_MODE=error run_cli run dns example.com --format json
assert_json_output 'dns JSON operational error' 1 '"status": "ERROR"' '"exit_code": 1' \
    '"error_code": "COMMAND_FAILED"' '"evidence": "dig: simulated operational error"' '"dns_status": null'

FAKE_DIG_MODE=unparseable run_cli run dns example.com --format json
assert_json_output 'dns JSON unparseable output' 1 '"status": "ERROR"' '"exit_code": 1' \
    '"evidence": "simulated unparseable dig output"'

run_cli run dns example.com --format yaml
if ((CLI_STATUS == 2)) && [[ -z "$CLI_STDOUT" && -n "$CLI_STDERR" ]]; then
    pass_test 'dns invalid format'
else
    fail_test 'dns invalid format' 'exit 2, empty stdout, nonempty stderr'
fi

run_cli run dns +short
if ((CLI_STATUS == 2)) && [[ -n "$CLI_STDERR" ]]; then
    pass_test 'dns invalid input'
else
    fail_test 'dns invalid input' 'exit 2 and nonempty stderr'
fi

FAKE_DIG_MODE=positive FAKE_DIG_EXPECT_PTR=1 run_cli dns 170.83.172.10 --format json
assert_json_output 'DNS uses PTR for IP input' 0 \
    '"target": {"value": "170.83.172.10", "type": "ipv4"}' \
    '"record_type": "PTR"' '"status": "PASS"'

FAKE_DIG_MODE=nxdomain FAKE_DIG_EXPECT_PTR=1 run_cli dns 170.83.172.10
assert_output 'DNS explains missing reverse record' 3 \
    'Endereço IP: 170.83.172.10' 'Tipo de consulta: PTR (consulta reversa)' \
    'Não há nome reverso (registro PTR) publicado para este endereço IP.'

run_cli ip
assert_output 'local and public IP information' 0 \
    'eth0 inet 192.0.2.10/24' 'wlan0 inet6 2001:db8::10/64' \
    'IPv4: 192.0.2.10' 'IPv6: 2001:db8::10' \
    'Endereços IP públicos (via ipify)' 'IPv4: 198.51.100.25' 'IPv6: 2001:db8::25' \
    'api.ipify.org via IPv4' 'api6.ipify.org via IPv6' 'Resultado: PASS'

FAKE_CURL_NO_IPV6=1 run_cli ip
assert_output 'public IPv4 remains available without public IPv6' 0 \
    'IPv4: 198.51.100.25' 'IPv6: indisponível (sem resposta IPv6)' 'Resultado: PASS'

run_cli ip --no-public
assert_output 'IP information can skip external lookup' 0 'Consulta de IP público ignorada' 'Resultado: PASS'

run_cli ping example.test
if ((CLI_STATUS == 0)) && [[ ! -e "$NOC_DATA_DIR/tests.db" ]]; then
    pass_test 'test not saved by default'
else
    fail_test 'test not saved by default' 'successful diagnostic without creating a database'
fi

run_cli ping example.test --save
assert_output 'ping optional save' 0 'Resultado: PASS' 'Teste salvo com ID: 1'

run_cli dns example.com --save
assert_output 'dns optional save' 0 'Resultado: PASS' 'Teste salvo com ID: 2'

run_cli test list
assert_output 'history list' 0 '1' 'ping' '2' 'dns' 'example.com'

LEGACY_DATABASE="$TEMP_ROOT/legacy-tests.db"
python3 - "$LEGACY_DATABASE" <<'PY'
import sqlite3
import sys
connection = sqlite3.connect(sys.argv[1])
connection.execute("""CREATE TABLE test_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT, timestamp TEXT NOT NULL,
    test_type TEXT NOT NULL, origin TEXT NOT NULL, destination TEXT NOT NULL,
    parameters TEXT NOT NULL, raw_result TEXT NOT NULL,
    normalized_result TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('PASS','FAIL','ERROR')),
    duration_ms INTEGER, observations TEXT NOT NULL)""")
connection.execute("""INSERT INTO test_results VALUES
    (9,'2026-01-01 12:00:00','ping','local','legacy.example','{}','',
     '{"status":"PASS"}','PASS',12,'')""")
connection.commit()
connection.close()
PY
NOC_DATABASE="$LEGACY_DATABASE" run_cli test show 9
assert_output 'existing pre-timestamp database migrates and remains readable' 0 \
    'Teste #9' 'legacy.example' 'Status      : PASS'

run_cli test show 1
assert_output 'history show' 0 'Teste #1' 'Data/hora' 'Destino' 'example.test' 'Status      : PASS' 'Início' 'Fim' 'Resultado bruto:' 'packet_loss_percent' 'latency_ms'
if [[ "$CLI_STDOUT" =~ [+-][0-9]{2}:[0-9]{2} ]]; then
    pass_test 'stored timestamps include timezone offset'
else
    fail_test 'stored timestamps include timezone offset' 'ISO timestamp with numeric UTC offset'
fi

run_cli test compare 1 2
assert_output 'history compare across test types' 0 'ID  TIPO' 'ping' 'dns' 'Status igual: sim' 'Não há métricas em comum'

BACKUP_FILE="$TEMP_ROOT/noc-tools-backup.json"
run_cli backup export "$BACKUP_FILE"
assert_output 'backup export' 0 'Exportados 2 registro(s) de teste'

NOC_DATA_DIR="$TEMP_ROOT/restored-data" run_cli backup import "$BACKUP_FILE"
assert_output 'backup import' 0 'Importados 2 registro(s) de teste'

NOC_DATA_DIR="$TEMP_ROOT/restored-data" run_cli backup import "$BACKUP_FILE"
assert_output 'repeated backup import skips duplicates' 0 'Importados 0 registro(s) de teste'

NOC_DATA_DIR="$TEMP_ROOT/restored-data" run_cli test list
assert_output 'backup history restored' 0 'example.test' 'example.com'

run_cli route example.test --save
assert_output 'route diagnostic and save' 0 'Diagnóstico de rota (traceroute)' 'Resultado: PASS' 'Teste salvo com ID: 3'

run_cli test show 3
assert_output 'route history retains 30-hop limit' 0 '"max_hops": 30'

FAKE_TRACE_ROUTE_MODE=no-destination run_cli route example.test
assert_output 'route with responding intermediate but missing destination' 3 \
    'Resultado: FAIL' 'o destino não foi observado na rota' 'não identifica, por si só'

FAKE_TRACE_ROUTE_MODE=prefix-only run_cli route example.test
assert_output 'route does not confuse destination with longer address prefix' 3 \
    'Resultado: FAIL' 'o destino não foi observado na rota'

run_cli ping example.test --format json --save
if ((CLI_STATUS == 0)) && [[ "$CLI_STDOUT" == \{* && "$CLI_STDOUT" == *\} && "$CLI_STDERR" == 'Teste salvo com ID: 4' ]]; then
    pass_test 'JSON stays clean when saving'
else
    fail_test 'JSON stays clean when saving' 'JSON document on stdout and saved ID on stderr'
fi

run_cli test compare 1 4
assert_output 'ping comparison includes normalized metrics' 0 \
    'Comparação de métricas' 'Perda de pacotes (%): 0 → 0' 'Latência (ms)' 'média: 2.0 → 2.0'

FAKE_DIG_MODE=noanswer run_cli dns example.com --save
assert_output 'DNS negative observation can be saved' 3 'Resultado: FAIL' 'Teste salvo com ID: 5'

run_cli test compare 2 5
assert_output 'DNS comparison includes normalized response metrics' 0 \
    'Status igual: não' 'Quantidade de respostas DNS: 2 → 0' \
    'Tempo de resposta DNS (ms): 12 → 7'

run_cli test show 4
assert_output 'JSON metrics retained in history' 0 '"packet_loss_percent": 0' '"latency_ms"' 'Métricas:'

run_cli ip --save
assert_output 'IP information can be saved' 0 'Teste salvo com ID: 6'

FAKE_PING_MODE=positive run_cli ping example.test --count 7 --save
assert_output 'custom ping count is saved in history' 0 'Pacotes: 7' 'Teste salvo com ID: 7'

run_cli test show 7
assert_output 'stored ping parameters retain selected count' 0 '"packet_count": 7'

run_cli test delete 7
if ((CLI_STATUS == 2)) && [[ "$CLI_STDERR" == *'test delete <id> --yes'* ]]; then
    pass_test 'history deletion requires explicit confirmation in non-interactive mode'
else
    fail_test 'history deletion requires explicit confirmation in non-interactive mode' 'exit 2 with explicit confirmation guidance'
fi

run_cli test delete 7 --yes
assert_output 'delete one history record' 0 'Teste #7 removido do histórico.'

run_cli test show 7
if ((CLI_STATUS == 4)) && [[ "$CLI_STDERR" == *'Teste não encontrado: 7'* ]]; then
    pass_test 'deleted record is no longer available'
else
    fail_test 'deleted record is no longer available' 'exit 4 and a not-found message on stderr'
fi

run_cli test list
assert_output 'deleting one record preserves other history' 0 'example.test' 'example.com'

run_cli test clear
if ((CLI_STATUS == 2)) && [[ "$CLI_STDERR" == *'test clear --confirm APAGAR'* ]]; then
    pass_test 'clear history requires explicit confirmation in non-interactive mode'
else
    fail_test 'clear history requires explicit confirmation in non-interactive mode' 'exit 2 with explicit confirmation guidance'
fi

run_cli test clear --confirm WRONG
if ((CLI_STATUS == 2)); then
    pass_test 'incorrect clear confirmation is rejected'
else
    fail_test 'incorrect clear confirmation is rejected' 'exit 2'
fi

run_cli test list
assert_output 'rejected clear confirmation preserves history' 0 'example.test' 'example.com'

run_cli test clear --confirm APAGAR
assert_output 'confirmed clear removes all history' 0 'Histórico limpo: 6 teste(s) removido(s).'

run_cli test list
assert_output 'history is empty after confirmed clear' 0 'ID  DATA/HORA'

run_cli monitor
if ((CLI_STATUS == 2)) && [[ "$CLI_STDERR" == *'terminal interativo'* ]]; then
    pass_test 'traffic monitor explains interactive-terminal requirement'
else
    fail_test 'traffic monitor explains interactive-terminal requirement' 'exit 2 and a clear interactive-terminal message'
fi

if PYTHONDONTWRITEBYTECODE=1 python3 "$TEST_SCRIPT_DIR/test_traffic_monitor.py"; then
    pass_test 'traffic monitor counter/parser unit tests'
else
    tests=$((tests + 1))
    failed=$((failed + 1))
    printf '[FAIL] traffic monitor counter/parser unit tests\n'
fi

printf '\nTests: %s\n' "$tests"
printf 'Passed: %s\n' "$passed"
printf 'Failed: %s\n' "$failed"

if ((failed == 0)); then
    printf '\nResultado: PASS\n'
    exit 0
fi

printf '\nResultado: FAIL\n'
exit 1
