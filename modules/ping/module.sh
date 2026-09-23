#!/usr/bin/env bash

###############################################################################
# NOC Tools
# Ping Diagnostic Module
###############################################################################

json_escape() {
    local value="$1"
    local character
    local character_code
    local index

    for ((index = 0; index < ${#value}; index++)); do
        character="${value:index:1}"

        case "$character" in
        '"') printf '\\"' ;;
        \\) printf '%s%s' "$character" "$character" ;;
        $'\b') printf '\\b' ;;
        $'\f') printf '\\f' ;;
        $'\n') printf '\\n' ;;
        $'\r') printf '\\r' ;;
        $'\t') printf '\\t' ;;
        *)
            printf -v character_code '%d' "'$character"
            if ((character_code < 32)); then
                printf '\\u%04x' "$character_code"
            else
                printf '%s' "$character"
            fi
            ;;
        esac
    done
}

print_json_number_or_null() {
    local value="$1"

    if [[ -n "$value" ]]; then
        printf '%s' "$value"
    else
        printf 'null'
    fi
}

get_ping_target_type() {
    local target="$1"

    if [[ "$target" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ ]]; then
        printf 'ipv4'
    elif [[ "$target" == *:* ]]; then
        printf 'ipv6'
    else
        printf 'hostname'
    fi
}

print_ping_json() {
    local target="$1"
    local status="$2"
    local exit_code="$3"
    local evidence="$4"
    local interpretation="$5"
    local limitation="$6"
    local packets_sent="$7"
    local packets_received="$8"
    local packet_loss="$9"
    local latency_min="${10}"
    local latency_avg="${11}"
    local latency_max="${12}"
    local latency_mdev="${13}"
    local target_type

    target_type="$(get_ping_target_type "$target")"

    printf '{\n'
    printf '  "schema_version": "1.0",\n'
    printf '  "tool": "noc-tools",\n'
    printf '  "diagnostic": "ping",\n'
    printf '  "target": {"value": "'
    json_escape "$target"
    printf '", "type": "%s"},\n' "$target_type"
    printf '  "origin": {"kind": "operator-station"},\n'
    printf '  "status": "%s",\n' "$status"
    printf '  "exit_code": %s,\n' "$exit_code"
    printf '  "error_code": %s,\n' "${PING_ERROR_CODE:-null}"
    printf '  "started_at": "%s",\n' "$PING_STARTED_AT"
    printf '  "finished_at": "%s",\n' "$(local_timestamp)"
    printf '  "duration_ms": %s,\n' "$(($(monotonic_milliseconds) - PING_STARTED_MONO))"
    printf '  "evidence": "'
    json_escape "$evidence"
    printf '",\n'
    printf '  "interpretation": "'
    json_escape "$interpretation"
    printf '",\n'
    printf '  "limitations": ["'
    json_escape "$limitation"
    printf '"],\n'
    printf '  "metrics": {\n'
    printf '    "packets_sent": '
    print_json_number_or_null "$packets_sent"
    printf ',\n    "packets_received": '
    print_json_number_or_null "$packets_received"
    printf ',\n    "packet_loss_percent": '
    print_json_number_or_null "$packet_loss"
    printf ',\n    "latency_ms": '
    if [[ -n "$latency_min" ]]; then
        printf '{"min": %s, "avg": %s, "max": %s, "mdev": %s}' \
            "$latency_min" "$latency_avg" "$latency_max" "$latency_mdev"
    else
        printf 'null'
    fi
    printf '\n  }\n}\n'
}

run_ping_diagnostic() {
    local target="$1"
    local format="${2:-text}"
    local packet_count="${3:-3}"
    local ping_output
    local ping_status
    local packet_loss
    local packet_loss_value
    local packets_sent=""
    local packets_received=""
    local latency_min=""
    local latency_avg=""
    local latency_max=""
    local latency_mdev=""

    PING_STARTED_AT="$(local_timestamp)"
    PING_STARTED_MONO="$(monotonic_milliseconds)"
    PING_ERROR_CODE=null

    if ! command -v ping >/dev/null 2>&1; then
        if [[ "$format" == "json" ]]; then
            PING_ERROR_CODE='"DEPENDENCY_MISSING"'
            print_ping_json "$target" "ERROR" 1 "" \
                "O diagnóstico de ping não pôde ser concluído com confiabilidade." \
                "A dependência obrigatória ping não está disponível." \
                "" "" "" "" "" "" ""
        else
            printf 'Erro: dependência obrigatória não encontrada: ping.\n' >&2
        fi
        return 1
    fi

    ping_output="$(LC_ALL=C ping -c "$packet_count" -W 2 "$target" 2>&1)"
    ping_status=$?

    if [[ "$format" == "text" ]]; then
        printf 'Diagnóstico de ping — NOC Tools\n\n'
        printf 'Destino: %s\n' "$target"
        printf 'Pacotes: %s\n\n' "$packet_count"
        printf 'Evidências:\n%s\n' "$ping_output"
    fi

    if ((ping_status != 0 && ping_status != 1)); then
        if [[ "$format" == "json" ]]; then
            PING_ERROR_CODE='"COMMAND_FAILED"'
            print_ping_json "$target" "ERROR" 1 "$ping_output" \
                "O diagnóstico de ping não pôde ser concluído com confiabilidade." \
                "Falhas operacionais impedem um resultado confiável do diagnóstico." \
                "" "" "" "" "" "" ""
        else
            printf '\nResultado: ERROR\n\n'
            printf 'Interpretação:\n'
            printf 'Não foi possível concluir o diagnóstico de ping com confiabilidade.\n'
        fi
        return 1
    fi

    if [[ "$ping_output" =~ ([0-9]+)%[[:space:]]+packet[[:space:]]+loss ]]; then
        packet_loss="${BASH_REMATCH[1]}"
        packet_loss_value=$((10#$packet_loss))
    else
        if [[ "$format" == "json" ]]; then
            PING_ERROR_CODE='"OUTPUT_PARSE_ERROR"'
            print_ping_json "$target" "ERROR" 1 "$ping_output" \
                "A saída do diagnóstico de ping não pôde ser interpretada com confiabilidade." \
                "As informações sobre perda de pacotes são necessárias para classificar o resultado." \
                "" "" "" "" "" "" ""
        else
            printf '\nResultado: ERROR\n\n'
            printf 'Interpretação:\n'
            printf 'Não foi possível interpretar a saída do ping com confiabilidade.\n'
        fi
        return 1
    fi

    if ((packet_loss_value > 100)); then
        if [[ "$format" == "json" ]]; then
            PING_ERROR_CODE='"OUTPUT_PARSE_ERROR"'
            print_ping_json "$target" "ERROR" 1 "$ping_output" \
                "A saída do diagnóstico de ping não pôde ser interpretada com confiabilidade." \
                "As informações sobre perda de pacotes estão fora do intervalo válido." \
                "" "" "" "" "" "" ""
        else
            printf '\nResultado: ERROR\n\n'
            printf 'Interpretação:\n'
            printf 'Não foi possível interpretar a saída do ping com confiabilidade.\n'
        fi
        return 1
    fi

    if [[ "$ping_output" =~ ([0-9]+)[[:space:]]+packets[[:space:]]+transmitted,[[:space:]]+([0-9]+)[[:space:]]+(packets[[:space:]]+)?received ]]; then
        packets_sent=$((10#${BASH_REMATCH[1]}))
        packets_received=$((10#${BASH_REMATCH[2]}))
    fi

    if [[ "$ping_output" =~ rtt[[:space:]]+min/avg/max/mdev[[:space:]]*=[[:space:]]*([0-9.]+)/([0-9.]+)/([0-9.]+)/([0-9.]+)[[:space:]]+ms ]]; then
        latency_min="${BASH_REMATCH[1]}"
        latency_avg="${BASH_REMATCH[2]}"
        latency_max="${BASH_REMATCH[3]}"
        latency_mdev="${BASH_REMATCH[4]}"
    fi

    if ((packet_loss_value == 0)); then
        if [[ "$format" == "json" ]]; then
            print_ping_json "$target" "PASS" 0 "$ping_output" \
                "O alvo respondeu a ICMP." \
                "A disponibilidade de ICMP, por si só, não confirma a saúde geral do serviço." \
                "$packets_sent" "$packets_received" "$packet_loss_value" \
                "$latency_min" "$latency_avg" "$latency_max" "$latency_mdev"
        else
            printf '\nPerda de pacotes: %s%%\n' "$packet_loss"
            printf '\nResultado: PASS\n\n'
            printf 'Interpretação:\n'
            printf 'O destino respondeu ao ICMP.\n'
        fi
        return 0
    fi

    if [[ "$format" == "json" ]]; then
        print_ping_json "$target" "FAIL" 3 "$ping_output" \
            "Foi detectada perda de pacotes durante o diagnóstico ICMP." \
            "O ICMP pode ser filtrado ou desabilitado independentemente de outros serviços." \
            "$packets_sent" "$packets_received" "$packet_loss_value" \
            "$latency_min" "$latency_avg" "$latency_max" "$latency_mdev"
    else
        printf '\nPerda de pacotes: %s%%\n' "$packet_loss"
        printf '\nResultado: FAIL\n\n'
        printf 'Interpretação:\n'
        printf 'Foi detectada perda de pacotes durante o diagnóstico ICMP.\n'
        printf 'Isso não significa necessariamente que o host esteja offline; o ICMP pode ser filtrado.\n'
    fi
    return 3
}
