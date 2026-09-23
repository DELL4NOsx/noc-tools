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
    printf '", "type": "%s"},\n' "$dns_target_type"
    printf '  "origin": {"kind": "operator-station"},\n'
    printf '  "status": "%s",\n' "$status"
    printf '  "exit_code": %s,\n' "$exit_code"
    printf '  "error_code": %s,\n' "${DNS_ERROR_CODE:-null}"
    printf '  "started_at": "%s",\n' "$DNS_STARTED_AT"
    printf '  "finished_at": "%s",\n' "$(local_timestamp)"
    printf '  "duration_ms": %s,\n' "$(($(monotonic_milliseconds) - DNS_STARTED_MONO))"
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
    printf '    "record_type": "%s",\n' "$dns_record_type"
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
    local dns_target_type=domain
    local dns_record_type=A
    local detected_ip_type=""
    local dig_output
    local dig_status
    local dns_status=""
    local nxdomain_interpretation="O resolvedor DNS informa que o domínio consultado não existe."
    local answer_count=""
    local resolver=""
    local response_time_ms=""
    local -a dig_args=(+time=2 +tries=1)

    DNS_STARTED_AT="$(local_timestamp)"
    DNS_STARTED_MONO="$(monotonic_milliseconds)"
    DNS_ERROR_CODE=null

    detected_ip_type="$(python3 -c 'import ipaddress,sys; address=ipaddress.ip_address(sys.argv[1]); print("ipv4" if address.version == 4 else "ipv6")' "$domain" 2>/dev/null)"
    if [[ -n "$detected_ip_type" ]]; then
        dns_target_type="$detected_ip_type"
        dns_record_type=PTR
        dig_args+=(-x "$domain")
        nxdomain_interpretation="Nenhum nome reverso (registro PTR) foi encontrado para este IP."
    else
        dig_args+=("$domain" A)
    fi

    if ! command -v dig >/dev/null 2>&1; then
        if [[ "$format" == "json" ]]; then
            DNS_ERROR_CODE='"DEPENDENCY_MISSING"'
            print_dns_json "$domain" "ERROR" 1 "" \
                "O diagnóstico DNS não pôde ser concluído com confiabilidade." \
                "A dependência obrigatória dig não está disponível." \
                "" "" "" ""
        else
            printf 'Erro: dependência obrigatória não encontrada: dig.\n' >&2
        fi
        return 1
    fi

    dig_output="$(LC_ALL=C dig "${dig_args[@]}" 2>&1)"
    dig_status=$?

    if [[ "$format" == "text" ]]; then
        printf 'Diagnóstico DNS — NOC Tools\n\n'
        if [[ "$dns_record_type" == PTR ]]; then
            printf 'Endereço IP: %s\n' "$domain"
            printf 'Tipo de consulta: PTR (consulta reversa)\n\n'
        else
            printf 'Domínio: %s\n' "$domain"
            printf 'Tipo de consulta: A\n\n'
        fi
        printf 'Evidências:\n%s\n' "$dig_output"
    fi

    if ((dig_status != 0)); then
        if [[ "$format" == "json" ]]; then
            DNS_ERROR_CODE='"COMMAND_FAILED"'
            print_dns_json "$domain" "ERROR" 1 "$dig_output" \
                "O diagnóstico DNS não pôde ser concluído com confiabilidade." \
                "Falhas operacionais impedem um resultado confiável do diagnóstico." \
                "" "" "" ""
        else
            printf '\nResultado: ERROR\n\n'
            printf 'Interpretação:\n'
            printf 'Não foi possível concluir o diagnóstico DNS com confiabilidade.\n'
        fi
        return 1
    fi

    if [[ "$dig_output" =~ status:[[:space:]]*([A-Z]+), ]]; then
        dns_status="${BASH_REMATCH[1]}"
    else
        if [[ "$format" == "json" ]]; then
            DNS_ERROR_CODE='"OUTPUT_PARSE_ERROR"'
            print_dns_json "$domain" "ERROR" 1 "$dig_output" \
                "A saída do diagnóstico DNS não pôde ser interpretada com confiabilidade." \
                "O status DNS é necessário para classificar o resultado." \
                "" "" "" ""
        else
            printf '\nResultado: ERROR\n\n'
            printf 'Interpretação:\n'
            printf 'Não foi possível concluir o diagnóstico DNS com confiabilidade.\n'
        fi
        return 1
    fi

    if [[ "$dig_output" =~ ANSWER:[[:space:]]*([0-9]+), ]]; then
        answer_count=$((10#${BASH_REMATCH[1]}))
    else
        if [[ "$format" == "json" ]]; then
            DNS_ERROR_CODE='"OUTPUT_PARSE_ERROR"'
            print_dns_json "$domain" "ERROR" 1 "$dig_output" \
                "A saída do diagnóstico DNS não pôde ser interpretada com confiabilidade." \
                "A quantidade de respostas é necessária para classificar o resultado." \
                "" "$dns_status" "" ""
        else
            printf '\nResultado: ERROR\n\n'
            printf 'Interpretação:\n'
            printf 'Não foi possível concluir o diagnóstico DNS com confiabilidade.\n'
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
                "A consulta DNS foi concluída com sucesso e retornou uma resposta do tipo $dns_record_type." \
                "O resultado reflete uma consulta $dns_record_type usando o resolvedor configurado no sistema." \
                "$resolver" "$dns_status" "$answer_count" "$response_time_ms"
        else
            printf '\nStatus DNS: %s\n' "$dns_status"
            printf 'Respostas: %s\n' "$answer_count"
            printf '\nResultado: PASS\n\n'
            printf 'Interpretação:\n'
            if [[ "$dns_record_type" == PTR ]]; then
                printf 'A consulta reversa retornou um registro PTR para este endereço IP.\n'
            else
                printf 'A consulta DNS foi concluída e retornou um registro A.\n'
            fi
        fi
        return 0
    fi

    if [[ "$dns_status" == "NOERROR" ]]; then
        if [[ "$format" == "json" ]]; then
            print_dns_json "$domain" "FAIL" 3 "$dig_output" \
                "A consulta DNS foi concluída, mas não retornou uma resposta do tipo $dns_record_type." \
                "O nome pode existir sem um registro $dns_record_type publicado." \
                "$resolver" "$dns_status" "$answer_count" "$response_time_ms"
        else
            printf '\nStatus DNS: %s\n' "$dns_status"
            printf 'Respostas: %s\n' "$answer_count"
            printf '\nResultado: FAIL\n\n'
            printf 'Interpretação:\n'
            if [[ "$dns_record_type" == PTR ]]; then
                printf 'Não há registro PTR publicado para este endereço IP.\n'
            else
                printf 'A consulta DNS foi concluída, mas não retornou registro A.\n'
                printf 'O domínio pode existir sem um registro A publicado.\n'
            fi
        fi
        return 3
    fi

    if [[ "$dns_status" == "NXDOMAIN" ]]; then
        if [[ "$format" == "json" ]]; then
            print_dns_json "$domain" "FAIL" 3 "$dig_output" \
                "$nxdomain_interpretation" \
                "O resultado depende do resolvedor configurado no sistema." \
                "$resolver" "$dns_status" "$answer_count" "$response_time_ms"
        else
            printf '\nStatus DNS: %s\n' "$dns_status"
            printf 'Respostas: %s\n' "$answer_count"
            printf '\nResultado: FAIL\n\n'
            printf 'Interpretação:\n'
            if [[ "$dns_record_type" == PTR ]]; then
                printf 'Não há nome reverso (registro PTR) publicado para este endereço IP.\n'
            else
                printf 'O resolvedor DNS informa que o domínio consultado não existe.\n'
            fi
        fi
        return 3
    fi

    if [[ "$format" == "json" ]]; then
        print_dns_json "$domain" "FAIL" 3 "$dig_output" \
            "O resolvedor retornou um status de falha DNS: $dns_status." \
            "O resultado depende do resolvedor configurado no sistema." \
            "$resolver" "$dns_status" "$answer_count" "$response_time_ms"
    else
        printf '\nStatus DNS: %s\n' "$dns_status"
        printf 'Respostas: %s\n' "$answer_count"
        printf '\nResultado: FAIL\n\n'
        printf 'Interpretação:\n'
        printf 'O resolvedor retornou um status de falha DNS: %s.\n' "$dns_status"
    fi
    return 3
}
