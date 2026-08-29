#!/usr/bin/env bash

###############################################################################
# NOC Tools
# DNS Diagnostic Module
###############################################################################

dns_json_escape() {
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

print_dns_json_string_or_null() {
    local value="$1"

    if [[ -n "$value" ]]; then
        printf '"'
        dns_json_escape "$value"
        printf '"'
    else
        printf 'null'
    fi
}

print_dns_json_number_or_null() {
    local value="$1"

    if [[ -n "$value" ]]; then
        printf '%s' "$value"
    else
        printf 'null'
    fi
}

print_dns_json() {
    local domain="$1"
    local status="$2"
    local exit_code="$3"
    local evidence="$4"
    local interpretation="$5"
    local limitation="$6"
    local resolver="$7"
    local dns_status="$8"
    local answer_count="$9"
    local response_time_ms="${10}"

    printf '{\n'
    printf '  "schema_version": "1.0",\n'
    printf '  "tool": "noc-tools",\n'
    printf '  "diagnostic": "dns",\n'
    printf '  "target": {"value": "'
    dns_json_escape "$domain"
    printf '", "type": "domain"},\n'
    printf '  "origin": {"kind": "operator-station"},\n'
    printf '  "status": "%s",\n' "$status"
    printf '  "exit_code": %s,\n' "$exit_code"
    printf '  "evidence": "'
    dns_json_escape "$evidence"
    printf '",\n'
    printf '  "interpretation": "'
    dns_json_escape "$interpretation"
    printf '",\n'
    printf '  "limitations": ["'
    dns_json_escape "$limitation"
    printf '"],\n'
    printf '  "metrics": {\n'
    printf '    "record_type": "A",\n'
    printf '    "resolver": '
    print_dns_json_string_or_null "$resolver"
    printf ',\n    "dns_status": '
    print_dns_json_string_or_null "$dns_status"
    printf ',\n    "answer_count": '
    print_dns_json_number_or_null "$answer_count"
    printf ',\n    "response_time_ms": '
    print_dns_json_number_or_null "$response_time_ms"
    printf '\n  }\n}\n'
}

run_dns_diagnostic() {
    local domain="$1"
    local format="${2:-text}"
    local dig_output
    local dig_status
    local dns_status=""
    local answer_count=""
    local resolver=""
    local response_time_ms=""

    if ! command -v dig >/dev/null 2>&1; then
        if [[ "$format" == "json" ]]; then
            print_dns_json "$domain" "ERROR" 1 "" \
                "O diagnóstico DNS não pôde ser concluído com confiabilidade." \
                "A dependência obrigatória dig não está disponível." \
                "" "" "" ""
        else
            printf 'Error: required dependency not found: dig.\n' >&2
        fi
        return 1
    fi

    dig_output="$(LC_ALL=C dig +time=2 +tries=1 "$domain" A 2>&1)"
    dig_status=$?

    if [[ "$format" == "text" ]]; then
        printf 'NOC Tools DNS Diagnostic\n\n'
        printf 'Domain: %s\n' "$domain"
        printf 'Record type: A\n\n'
        printf 'Evidence:\n%s\n' "$dig_output"
    fi

    if ((dig_status != 0)); then
        if [[ "$format" == "json" ]]; then
            print_dns_json "$domain" "ERROR" 1 "$dig_output" \
                "O diagnóstico DNS não pôde ser concluído com confiabilidade." \
                "Falhas operacionais impedem um resultado confiável do diagnóstico." \
                "" "" "" ""
        else
            printf '\nResult: ERROR\n\n'
            printf 'Interpretation:\n'
            printf 'The DNS diagnostic could not be completed reliably.\n'
        fi
        return 1
    fi

    if [[ "$dig_output" =~ status:[[:space:]]*([A-Z]+), ]]; then
        dns_status="${BASH_REMATCH[1]}"
    else
        if [[ "$format" == "json" ]]; then
            print_dns_json "$domain" "ERROR" 1 "$dig_output" \
                "A saída do diagnóstico DNS não pôde ser interpretada com confiabilidade." \
                "O status DNS é necessário para classificar o resultado." \
                "" "" "" ""
        else
            printf '\nResult: ERROR\n\n'
            printf 'Interpretation:\n'
            printf 'The DNS diagnostic could not be completed reliably.\n'
        fi
        return 1
    fi

    if [[ "$dig_output" =~ ANSWER:[[:space:]]*([0-9]+), ]]; then
        answer_count=$((10#${BASH_REMATCH[1]}))
    else
        if [[ "$format" == "json" ]]; then
            print_dns_json "$domain" "ERROR" 1 "$dig_output" \
                "A saída do diagnóstico DNS não pôde ser interpretada com confiabilidade." \
                "A quantidade de respostas é necessária para classificar o resultado." \
                "" "$dns_status" "" ""
        else
            printf '\nResult: ERROR\n\n'
            printf 'Interpretation:\n'
            printf 'The DNS diagnostic could not be completed reliably.\n'
        fi
        return 1
    fi

    if [[ "$dig_output" =~ SERVER:[[:space:]]*([^[:space:]]+) ]]; then
        resolver="${BASH_REMATCH[1]}"
    fi

    if [[ "$dig_output" =~ Query[[:space:]]+time:[[:space:]]*([0-9]+)[[:space:]]+msec ]]; then
        response_time_ms=$((10#${BASH_REMATCH[1]}))
    fi

    if [[ "$dns_status" == "NOERROR" ]] && ((answer_count > 0)); then
        if [[ "$format" == "json" ]]; then
            print_dns_json "$domain" "PASS" 0 "$dig_output" \
                "A consulta DNS foi concluída com sucesso e retornou um registro A." \
                "O resultado reflete apenas a consulta A usando o resolvedor configurado no sistema." \
                "$resolver" "$dns_status" "$answer_count" "$response_time_ms"
        else
            printf '\nDNS status: %s\n' "$dns_status"
            printf 'Answers: %s\n' "$answer_count"
            printf '\nResult: PASS\n\n'
            printf 'Interpretation:\n'
            printf 'The DNS query completed successfully and returned an A record.\n'
        fi
        return 0
    fi

    if [[ "$dns_status" == "NOERROR" ]]; then
        if [[ "$format" == "json" ]]; then
            print_dns_json "$domain" "FAIL" 3 "$dig_output" \
                "A consulta DNS foi concluída com sucesso, mas não retornou um registro A." \
                "O domínio pode existir sem um registro A." \
                "$resolver" "$dns_status" "$answer_count" "$response_time_ms"
        else
            printf '\nDNS status: %s\n' "$dns_status"
            printf 'Answers: %s\n' "$answer_count"
            printf '\nResult: FAIL\n\n'
            printf 'Interpretation:\n'
            printf 'The DNS query completed successfully, but no A record was returned.\n'
            printf 'The domain may exist without an A record.\n'
        fi
        return 3
    fi

    if [[ "$dns_status" == "NXDOMAIN" ]]; then
        if [[ "$format" == "json" ]]; then
            print_dns_json "$domain" "FAIL" 3 "$dig_output" \
                "O resolvedor DNS informa que o domínio consultado não existe." \
                "O resultado depende do resolvedor configurado no sistema." \
                "$resolver" "$dns_status" "$answer_count" "$response_time_ms"
        else
            printf '\nDNS status: %s\n' "$dns_status"
            printf 'Answers: %s\n' "$answer_count"
            printf '\nResult: FAIL\n\n'
            printf 'Interpretation:\n'
            printf 'The DNS resolver reports that the queried domain does not exist.\n'
        fi
        return 3
    fi

    if [[ "$format" == "json" ]]; then
        print_dns_json "$domain" "FAIL" 3 "$dig_output" \
            "O resolvedor retornou um status de falha DNS: $dns_status." \
            "O resultado depende do resolvedor configurado no sistema." \
            "$resolver" "$dns_status" "$answer_count" "$response_time_ms"
    else
        printf '\nDNS status: %s\n' "$dns_status"
        printf 'Answers: %s\n' "$answer_count"
        printf '\nResult: FAIL\n\n'
        printf 'Interpretation:\n'
        printf 'The resolver returned a DNS failure status: %s.\n' "$dns_status"
    fi
    return 3
}
