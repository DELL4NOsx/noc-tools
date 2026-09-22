#!/usr/bin/env bash

###############################################################################
# Project:
#   NOC Tools
#
# File:
#   noc.sh
#
# Description:
#   Entry point of the NOC Tools application.
#
# Author:
#   Dellanno Braga
#
# License:
#   GPLv3
###############################################################################

# =============================================================================
# Bootstrap
# =============================================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# shellcheck source=core/bootstrap.sh
if ! source "$SCRIPT_DIR/core/bootstrap.sh"; then
    echo "Error: NOC Tools initialization failed." >&2
    exit 1
fi
# shellcheck source=lib/repository.sh
source "$SCRIPT_DIR/lib/repository.sh"

# =============================================================================
# Main
# =============================================================================

print_help() {
    print_banner
    printf 'Usage:\n'
    printf '  noc.sh <command> [arguments]\n\n'
    printf 'Commands:\n'
    printf '  help                 Show this help\n'
    printf '  version              Show NOC Tools version\n'
    printf '  about                Show project information\n'
    printf '  doctor               Check runtime dependencies\n'
    printf '  ip [--no-public] [--save]  Show local and public IP information\n'
    printf '  ping <target> [--save] [--format text|json]\n'
    printf '                         Run an ICMP diagnostic\n'
    printf '  dns <domain-or-IP> [--save] [--format text|json]\n'
    printf '                         Query A records or reverse PTR for an IP\n'
    printf '  route <target> [--save]  Trace the network path\n'
    printf '  run ping <target> [--format text|json] [--save]\n'
    printf '                         Run an ICMP diagnostic\n'
    printf '  run dns <domain> [--format text|json] [--save]\n'
    printf '                         Run a DNS A-record diagnostic\n'
    printf '  run route <target> [--save]\n'
    printf '                         Trace the network path\n'
    printf '  test list             List stored diagnostic results\n'
    printf '  test show <id>        Show one stored result\n'
    printf '  test compare <id1> <id2>  Compare two stored results\n'
    printf '  backup export <file>  Export test history for transfer\n'
    printf '  backup import <file>  Import history without replacing existing tests\n'
}

print_version() {
    local version

    if ! version="$(get_version)"; then
        printf 'Error: unable to read the VERSION file.\n' >&2
        return 1
    fi

    printf '%s\n' "$version"
}

print_about() {
    local version

    if ! version="$(get_version)"; then
        printf 'Error: unable to read the VERSION file.\n' >&2
        return 1
    fi

    print_banner
    printf 'NOC Tools\n'
    printf 'Open Source Network Diagnostics CLI.\n'
    printf 'Version : %s\n' "$version"
    printf 'Status  : Early development\n'
    printf 'License : GPLv3\n'
}

print_doctor() {
    local dependency
    local result=0

    printf 'NOC Tools Doctor\n\n'

    for dependency in bash python3 ping dig; do
        if command -v "$dependency" >/dev/null 2>&1; then
            printf '%-8sOK\n' "$dependency"
        else
            printf '%-8sMISSING\n' "$dependency"
            result=1
        fi
    done

    if command -v ip >/dev/null 2>&1; then
        printf '%-8sOK (iproute2)\n' ip
    else
        printf '%-8sMISSING (install iproute2)\n' ip
        result=1
    fi
    if command -v curl >/dev/null 2>&1; then
        printf '%-8sOK (public IP lookup)\n' curl
    else
        printf '%-8sOPTIONAL (public IP lookup unavailable)\n' curl
    fi

    if command -v traceroute >/dev/null 2>&1 || command -v tracepath >/dev/null 2>&1; then
        printf '%-8sOK (traceroute/tracepath)\n' route
    else
        printf '%-8sMISSING (install traceroute or tracepath)\n' route
        result=1
    fi

    if ((result == 0)); then
        printf '\nResult: PASS\n'
    else
        printf '\nResult: FAIL\n'
    fi

    return "$result"
}

print_usage_error() {
    printf 'Error: %s\n' "$1" >&2
    printf 'Use "noc.sh help" to see available commands.\n' >&2
}

ask_to_save() {
    local answer
    read -e -r -p 'Salvar este teste no histórico? [s/N]: ' answer
    [[ "$answer" == s || "$answer" == S || "$answer" == sim || "$answer" == SIM ]]
}

interactive_menu() {
    local choice target test_id first_id second_id backup_file

    while true; do
        printf '\nNOC Tools — Menu\n\n'
        printf '1) Teste de ping\n'
        printf '2) Teste DNS\n'
        printf '3) Rota\n'
        printf '4) Ver IPs desta máquina\n'
        printf '5) Consultar histórico\n'
        printf '6) Mostrar teste\n'
        printf '7) Comparar testes\n'
        printf '8) Exportar backup\n'
        printf '9) Importar backup\n'
        printf '0) Sair\n\n'
        read -e -r -p 'Escolha: ' choice || return 0

        case "$choice" in
        1 | 2 | 3)
            case "$choice" in
            1) read -e -r -p 'IP ou hostname para ping: ' target || return 0 ;;
            2) read -e -r -p 'Domínio para consulta A ou IP para consulta reversa: ' target || return 0 ;;
            3) read -e -r -p 'IP ou hostname para rota: ' target || return 0 ;;
            esac
            if [[ -z "$target" ]]; then
                printf 'Destino não pode ficar vazio.\n'
                continue
            fi
            case "$choice" in
            1) "$SCRIPT_DIR/noc.sh" ping "$target" --prompt-save ;;
            2) "$SCRIPT_DIR/noc.sh" dns "$target" --prompt-save ;;
            3) "$SCRIPT_DIR/noc.sh" route "$target" --prompt-save ;;
            esac
            ;;
        4)
            "$SCRIPT_DIR/noc.sh" ip --prompt-save
            ;;
        5)
            "$SCRIPT_DIR/noc.sh" test list
            ;;
        6)
            read -e -r -p 'ID do teste: ' test_id || return 0
            "$SCRIPT_DIR/noc.sh" test show "$test_id"
            ;;
        7)
            read -e -r -p 'Primeiro ID: ' first_id || return 0
            read -e -r -p 'Segundo ID: ' second_id || return 0
            "$SCRIPT_DIR/noc.sh" test compare "$first_id" "$second_id"
            ;;
        8 | 9)
            read -e -r -p 'Caminho do arquivo: ' backup_file || return 0
            if [[ -z "$backup_file" ]]; then
                printf 'Caminho não pode ficar vazio.\n'
                continue
            fi
            if [[ "$choice" == 8 ]]; then
                "$SCRIPT_DIR/noc.sh" backup export "$backup_file"
            else
                "$SCRIPT_DIR/noc.sh" backup import "$backup_file"
            fi
            ;;
        0) return 0 ;;
        *) printf 'Opção inválida. Escolha um número do menu.\n' ;;
        esac
    done
}

if { (($# == 0)) || [[ "${1:-}" == --menu ]]; } && [[ -t 0 && -t 1 ]]; then
    interactive_menu
    exit $?
fi

command="${1:-help}"

# Short aliases keep routine operator commands compact. The original `run`
# form remains available for compatibility.
if [[ "$command" == "ping" || "$command" == "dns" || "$command" == "route" ]]; then
    diagnostic="$command"
    shift
    set -- run "$diagnostic" "$@"
    command=run
fi

if [[ "$command" == ip ]]; then
    include_public=yes
    save_result=0
    prompt_save=0
    shift
    while (($#)); do
        case "$1" in
        --no-public)
            include_public=no
            shift
            ;;
        --save)
            save_result=1
            shift
            ;;
        --prompt-save)
            prompt_save=1
            shift
            ;;
        *)
            print_usage_error 'usage: noc.sh ip [--no-public] [--save].'
            exit 2
            ;;
        esac
    done
    # shellcheck source=modules/ip/module.sh
    source "$PROJECT_ROOT/modules/ip/module.sh" || exit 1
    ip_started=$(monotonic_milliseconds)
    ip_output="$(run_ip_diagnostic "$include_public")"
    ip_status=$?
    ip_finished=$(monotonic_milliseconds)
    printf '%s\n' "$ip_output"
    if ((prompt_save)) && ask_to_save; then save_result=1; fi
    if ((save_result)); then
        ip_result=ERROR
        [[ $ip_status == 0 ]] && ip_result=PASS
        [[ $ip_status == 3 ]] && ip_result=FAIL
        saved_id=$(record_test_result ip local-machine "$ip_result" "$ip_output" "$((ip_finished - ip_started))" text) || exit 1
        printf '\nSaved test ID: %s\n' "$saved_id"
    fi
    exit "$ip_status"
fi

case "$command" in
help | --help | -h)
    if (($# > 1)); then
        print_usage_error "extra arguments are not allowed for '$1'."
        exit 2
    fi
    print_help
    ;;
version | --version | -v)
    if (($# > 1)); then
        print_usage_error "extra arguments are not allowed for '$1'."
        exit 2
    fi
    print_version || exit 1
    ;;
about)
    if (($# > 1)); then
        print_usage_error "extra arguments are not allowed for '$1'."
        exit 2
    fi
    print_about || exit 1
    ;;
doctor)
    if (($# > 1)); then
        print_usage_error "extra arguments are not allowed for '$1'."
        exit 2
    fi
    print_doctor || exit 1
    ;;
test)
    case "${2:-}" in
    list)
        (($# == 2)) || {
            print_usage_error 'usage: noc.sh test list.'
            exit 2
        }
        python3 -c 'import json,sys; rows=json.load(sys.stdin); print("ID  TIMESTAMP            TYPE  STATUS  DESTINATION"); [print("{id:<3} {timestamp:<20} {test_type:<5} {status:<7} {destination}".format(**r)) for r in rows]' < <(list_test_results)
        ;;
    show)
        if [[ $# -ne 3 || ! "$3" =~ ^[0-9]+$ ]]; then
            print_usage_error 'usage: noc.sh test show <id>.'
            exit 2
        fi
        show_json=$(show_test_result "$3") || {
            printf 'Test not found: %s\n' "$3" >&2
            exit 4
        }
        python3 "$PROJECT_ROOT/lib/present_result.py" show <<<"$show_json"
        ;;
    compare)
        if [[ $# -ne 4 || ! "$3" =~ ^[0-9]+$ || ! "$4" =~ ^[0-9]+$ ]]; then
            print_usage_error 'usage: noc.sh test compare <id1> <id2>.'
            exit 2
        fi
        compare_json=$(compare_test_results "$3" "$4") || {
            printf 'One or both tests were not found.\n' >&2
            exit 4
        }
        python3 "$PROJECT_ROOT/lib/present_result.py" compare <<<"$compare_json"
        ;;
    *)
        print_usage_error 'usage: noc.sh test {list|show|compare}.'
        exit 2
        ;;
    esac
    ;;
backup)
    case "${2:-}" in
    export)
        if [[ $# -ne 3 || -z "$3" ]]; then
            print_usage_error 'usage: noc.sh backup export <file>.'
            exit 2
        fi
        backup_count=$(export_test_results "$3") || {
            printf 'Backup failed; destination may already exist.\n' >&2
            exit 1
        }
        printf 'Exported %s test record(s) to %s\n' "$backup_count" "$3"
        ;;
    import)
        if [[ $# -ne 3 || -z "$3" ]]; then
            print_usage_error 'usage: noc.sh backup import <file>.'
            exit 2
        fi
        import_count=$(import_test_results "$3") || {
            printf 'Backup import failed; check the file format.\n' >&2
            exit 1
        }
        printf 'Imported %s test record(s) from %s\n' "$import_count" "$3"
        ;;
    *)
        print_usage_error 'usage: noc.sh backup {export|import} <file>.'
        exit 2
        ;;
    esac
    ;;
run)
    if (($# < 2)); then
        print_usage_error 'usage: noc.sh run <diagnostic> <argument>.'
        exit 2
    fi

    if [[ "$2" == "ping" ]]; then
        if (($# < 3)) || [[ -z "$3" || "$3" == -* ]]; then
            print_usage_error 'usage: noc.sh run ping <target> [--format text|json] [--save].'
            exit 2
        fi
        target="$3"

        ping_format="text"
        save_result=0
        prompt_save=0
        shift 3
        while (($#)); do
            case "$1" in
            --save)
                save_result=1
                shift
                ;;
            --prompt-save)
                prompt_save=1
                shift
                ;;
            --format)
                if (($# < 2)) || [[ "$2" != text && "$2" != json ]]; then
                    print_usage_error 'usage: noc.sh run ping <target> [--format text|json] [--save].'
                    exit 2
                fi
                ping_format="$2"
                shift 2
                ;;
            *)
                print_usage_error 'usage: noc.sh run ping <target> [--format text|json] [--save].'
                exit 2
                ;;
            esac
        done

        # shellcheck source=modules/ping/module.sh
        if ! source "$PROJECT_ROOT/modules/ping/module.sh"; then
            printf 'Error: unable to load the ping module.\n' >&2
            exit 1
        fi

        if ! declare -F run_ping_diagnostic >/dev/null; then
            printf 'Error: invalid ping module.\n' >&2
            exit 1
        fi

        ping_started=$(monotonic_milliseconds)
        ping_output="$(run_ping_diagnostic "$target" "$ping_format")"
        ping_status=$?
        ping_finished=$(monotonic_milliseconds)
        printf '%s\n' "$ping_output"
        if ((prompt_save)) && ask_to_save; then save_result=1; fi
        ping_result=ERROR
        [[ $ping_status == 0 ]] && ping_result=PASS
        [[ $ping_status == 3 ]] && ping_result=FAIL
        if ((save_result)); then
            saved_id=$(record_test_result ping "$target" "$ping_result" "$ping_output" "$((ping_finished - ping_started))" "$ping_format") || exit 1
            if [[ "$ping_format" == json ]]; then
                printf 'Saved test ID: %s\n' "$saved_id" >&2
            else
                printf '\nSaved test ID: %s\n' "$saved_id"
            fi
        fi
        exit "$ping_status"
    fi

    if [[ "$2" == "dns" ]]; then
        if (($# < 3)) || [[ -z "$3" || "$3" == [-+@]* ]]; then
            print_usage_error 'usage: noc.sh run dns <domain> [--format text|json] [--save].'
            exit 2
        fi
        target="$3"

        dns_format="text"
        save_result=0
        prompt_save=0
        shift 3
        while (($#)); do
            case "$1" in
            --save)
                save_result=1
                shift
                ;;
            --prompt-save)
                prompt_save=1
                shift
                ;;
            --format)
                if (($# < 2)) || [[ "$2" != text && "$2" != json ]]; then
                    print_usage_error 'usage: noc.sh run dns <domain> [--format text|json] [--save].'
                    exit 2
                fi
                dns_format="$2"
                shift 2
                ;;
            *)
                print_usage_error 'usage: noc.sh run dns <domain> [--format text|json] [--save].'
                exit 2
                ;;
            esac
        done

        # shellcheck source=modules/dns/module.sh
        if ! source "$PROJECT_ROOT/modules/dns/module.sh"; then
            printf 'Error: unable to load the DNS module.\n' >&2
            exit 1
        fi

        if ! declare -F run_dns_diagnostic >/dev/null; then
            printf 'Error: invalid DNS module.\n' >&2
            exit 1
        fi

        dns_started=$(monotonic_milliseconds)
        dns_output="$(run_dns_diagnostic "$target" "$dns_format")"
        dns_status=$?
        dns_finished=$(monotonic_milliseconds)
        printf '%s\n' "$dns_output"
        if ((prompt_save)) && ask_to_save; then save_result=1; fi
        dns_result=ERROR
        [[ $dns_status == 0 ]] && dns_result=PASS
        [[ $dns_status == 3 ]] && dns_result=FAIL
        if ((save_result)); then
            saved_id=$(record_test_result dns "$target" "$dns_result" "$dns_output" "$((dns_finished - dns_started))" "$dns_format") || exit 1
            if [[ "$dns_format" == json ]]; then
                printf 'Saved test ID: %s\n' "$saved_id" >&2
            else
                printf '\nSaved test ID: %s\n' "$saved_id"
            fi
        fi
        exit "$dns_status"
    fi

    if [[ "$2" == "route" ]]; then
        if (($# < 3)) || [[ -z "$3" || "$3" == -* ]]; then
            print_usage_error 'usage: noc.sh route <target> [--save].'
            exit 2
        fi
        target="$3"
        save_result=0
        prompt_save=0
        shift 3
        while (($#)); do
            if [[ "$1" == --save && $save_result == 0 ]]; then
                save_result=1
                shift
            elif [[ "$1" == --prompt-save && $prompt_save == 0 ]]; then
                prompt_save=1
                shift
            else
                print_usage_error 'usage: noc.sh route <target> [--save].'
                exit 2
            fi
        done
        # shellcheck source=modules/route/module.sh
        source "$PROJECT_ROOT/modules/route/module.sh" || exit 1
        route_started=$(monotonic_milliseconds)
        route_output="$(run_route_diagnostic "$target")"
        route_status=$?
        route_finished=$(monotonic_milliseconds)
        printf '%s\n' "$route_output"
        if ((prompt_save)) && ask_to_save; then save_result=1; fi
        route_result=ERROR
        [[ $route_status == 0 ]] && route_result=PASS
        [[ $route_status == 3 ]] && route_result=FAIL
        if ((save_result)); then
            saved_id=$(record_test_result route "$target" "$route_result" "$route_output" "$((route_finished - route_started))" text) || exit 1
            printf '\nSaved test ID: %s\n' "$saved_id"
        fi
        exit "$route_status"
    fi

    if [[ "$2" != "ping" && "$2" != "dns" && "$2" != "route" ]]; then
        print_usage_error "unknown diagnostic: '$2'."
        exit 2
    fi
    ;;
*)
    print_usage_error "unknown command: '$command'."
    exit 2
    ;;
esac
