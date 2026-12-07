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
    printf 'Uso:\n'
    printf '  noc.sh <command> [arguments]\n\n'
    printf 'Comandos:\n'
    printf '  help                 Exibir esta ajuda\n'
    printf '  version              Exibir a versão do NOC Tools\n'
    printf '  about                Exibir informações do projeto\n'
    printf '  doctor               Verificar dependências\n'
    printf '  monitor [interface]  Monitorar tráfego RX/TX em tempo real\n'
    printf '  ip [--no-public] [--save]  Exibir informações de IP locais e públicos\n'
    printf '  ping <destino> [--count N] [--save] [--format text|json]\n'
    printf '                         Executar um diagnóstico ICMP\n'
    printf '  dns <domínio-ou-IP> [--save] [--format text|json]\n'
    printf '                         Consultar registro A ou PTR reverso para um IP\n'
    printf '  route <destino> [--save]  Rastrear o caminho de rede\n'
    printf '  run ping <destino> [--count N] [--format text|json] [--save]\n'
    printf '                         Executar um diagnóstico ICMP\n'
    printf '  run dns <domínio-ou-IP> [--format text|json] [--save]\n'
    printf '                         Executar um diagnóstico DNS de registro A\n'
    printf '  run route <destino> [--save]\n'
    printf '                         Rastrear o caminho de rede\n'
    printf '  test list             Listar diagnósticos armazenados\n'
    printf '  test show <id>        Exibir um diagnóstico armazenado\n'
    printf '  test delete <id>      Excluir um diagnóstico (pede confirmação)\n'
    printf '  test clear            Apagar todo o histórico (confirmação explícita)\n'
    printf '  test compare <id1> <id2>  Comparar dois diagnósticos\n'
    printf '  backup export <arquivo>  Exportar histórico para transferência\n'
    printf '  backup import <arquivo>  Importar histórico sem substituir testes existentes\n'
}

print_version() {
    local version

    if ! version="$(get_version)"; then
        printf 'Erro: não foi possível ler o arquivo VERSION.\n' >&2
        return 1
    fi

    printf '%s\n' "$version"
}

print_about() {
    local version

    if ! version="$(get_version)"; then
        printf 'Erro: não foi possível ler o arquivo VERSION.\n' >&2
        return 1
    fi

    print_banner
    printf 'NOC Tools\n'
    printf 'CLI open source para diagnóstico de redes.\n'
    printf 'Versão  : %s\n' "$version"
    printf 'Estado  : Em desenvolvimento inicial\n'
    printf 'Licença : GPLv3\n'
}

print_doctor() {
    local dependency
    local result=0

    printf 'Verificação do NOC Tools\n\n'

    for dependency in bash python3 ping dig; do
        if command -v "$dependency" >/dev/null 2>&1; then
            printf '%-8sOK\n' "$dependency"
        else
            printf '%-8sAUSENTE\n' "$dependency"
            result=1
        fi
    done

    if command -v ip >/dev/null 2>&1; then
        printf '%-8sOK (iproute2)\n' ip
    else
        printf '%-8sAUSENTE (instale iproute2)\n' ip
        result=1
    fi
    if command -v curl >/dev/null 2>&1; then
        printf '%-8sOK (public IP lookup)\n' curl
    else
        printf '%-8sOPCIONAL (consulta de IP público indisponível)\n' curl
    fi

    if command -v traceroute >/dev/null 2>&1 || command -v tracepath >/dev/null 2>&1; then
        printf '%-8sOK (traceroute/tracepath)\n' route
    else
        printf '%-8sAUSENTE (instale traceroute ou tracepath)\n' route
        result=1
    fi

    if ((result == 0)); then
        printf '\nResultado: PASS\n'
    else
        printf '\nResultado: FAIL\n'
    fi

    return "$result"
}

print_usage_error() {
    printf 'Erro: %s\n' "$1" >&2
    printf 'Use "noc.sh help" para ver os comandos disponíveis.\n' >&2
}

ask_to_save() {
    local answer
    read -e -r -p 'Salvar este teste no histórico? [s/N]: ' answer
    [[ "$answer" == s || "$answer" == S || "$answer" == sim || "$answer" == SIM ]]
}

interactive_menu() {
    local choice target test_id first_id second_id backup_file
    local cyan='' blue='' orange='' red='' muted='' reset=''

    if [[ -t 1 && -z "${NO_COLOR:-}" ]]; then
        cyan=$'\033[1;36m'
        blue=$'\033[1;34m'
        orange=$'\033[1;33m'
        red=$'\033[1;31m'
        muted=$'\033[2m'
        reset=$'\033[0m'
    fi

    menu_pause() {
        printf '\n'
        read -r -p 'Pressione Enter para voltar ao menu...' _ || true
    }

    menu_run() {
        "$SCRIPT_DIR/noc.sh" "$@"
        menu_pause
    }

    while true; do
        if [[ -t 1 && "${TERM:-dumb}" != dumb ]]; then
            printf '\033[2J\033[H'
        fi
        printf '%s╭────────────────────────────────────────────────────────────╮%s\n' "$cyan" "$reset"
        printf '%s│  🐧 NOC TOOLS%s                                               %s│%s\n' \
            "$cyan" "$reset" "$cyan" "$reset"
        printf '%s│  %sDiagnóstico de rede · portátil · somente leitura%s           %s│%s\n' \
            "$cyan" "$muted" "$reset" "$cyan" "$reset"
        printf '%s╰────────────────────────────────────────────────────────────╯%s\n' "$cyan" "$reset"
        printf '\n%s┌─ EXECUTAR TESTE ──────────────────────────────────────────┐%s\n' "$muted" "$reset"
        printf '  %s[1]%s Ping       %s[2]%s DNS        %s[3]%s Rota       %s[4]%s IP local\n' \
            "$blue" "$reset" "$blue" "$reset" "$blue" "$reset" "$blue" "$reset"
        printf '  %s[12]%s Monitorar tráfego RX/TX\n' "$blue" "$reset"
        printf '%s└───────────────────────────────────────────────────────────┘%s\n' "$muted" "$reset"
        printf '\n%s┌─ HISTÓRICO E BACKUP ───────────────────────────────────────┐%s\n' "$muted" "$reset"
        printf '  %s[5]%s Listar    %s[6]%s Detalhes    %s[7]%s Comparar    %s[8]%s Exportar\n' \
            "$cyan" "$reset" "$cyan" "$reset" "$cyan" "$reset" "$cyan" "$reset"
        printf '  %s[9]%s Importar backup\n' "$cyan" "$reset"
        printf '  %s[13]%s Excluir teste    %s[14]%s Limpar histórico\n' "$orange" "$reset" "$red" "$reset"
        printf '%s└───────────────────────────────────────────────────────────┘%s\n' "$muted" "$reset"
        printf '\n%s[10]%s Verificar dependências   %s[11]%s Sobre e versão   %s[0]%s Sair\n\n' \
            "$orange" "$reset" "$orange" "$reset" "$red" "$reset"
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
            1) menu_run ping "$target" --prompt-save ;;
            2) menu_run dns "$target" --prompt-save ;;
            3) menu_run route "$target" --prompt-save ;;
            esac
            ;;
        4)
            menu_run ip --prompt-save
            ;;
        12)
            menu_run monitor
            ;;
        5)
            menu_run test list
            ;;
        6)
            read -e -r -p 'ID do teste: ' test_id || return 0
            menu_run test show "$test_id"
            ;;
        7)
            read -e -r -p 'Primeiro ID: ' first_id || return 0
            read -e -r -p 'Segundo ID: ' second_id || return 0
            menu_run test compare "$first_id" "$second_id"
            ;;
        8 | 9)
            read -e -r -p 'Caminho do arquivo: ' backup_file || return 0
            if [[ -z "$backup_file" ]]; then
                printf 'Caminho não pode ficar vazio.\n'
                continue
            fi
            if [[ "$choice" == 8 ]]; then
                menu_run backup export "$backup_file"
            else
                menu_run backup import "$backup_file"
            fi
            ;;
        13)
            read -e -r -p 'ID do teste a excluir: ' test_id || return 0
            menu_run test delete "$test_id"
            ;;
        14)
            menu_run test clear
            ;;
        10)
            menu_run doctor
            ;;
        11)
            menu_run about
            ;;
        0) return 0 ;;
        *)
            printf 'Opção inválida. Escolha um número do menu.\n'
            menu_pause
            ;;
        esac
    done
}

if { (($# == 0)) || [[ "${1:-}" == --menu ]]; } && [[ -t 0 && -t 1 ]]; then
    if python3 -c 'import curses' >/dev/null 2>&1; then
        if python3 "$SCRIPT_DIR/lib/tui.py" "$SCRIPT_DIR/noc.sh"; then
            exit 0
        fi
    fi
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
            print_usage_error 'uso: noc.sh ip [--no-public] [--save].'
            exit 2
            ;;
        esac
    done
    # shellcheck source=modules/ip/module.sh
    source "$PROJECT_ROOT/modules/ip/module.sh" || exit 1
    ip_started_at=$(local_timestamp)
    ip_started=$(monotonic_milliseconds)
    ip_output="$(run_ip_diagnostic "$include_public")"
    ip_status=$?
    ip_finished=$(monotonic_milliseconds)
    ip_finished_at=$(local_timestamp)
    printf '%s\n' "$ip_output"
    if ((prompt_save)) && ask_to_save; then save_result=1; fi
    if ((save_result)); then
        ip_result=ERROR
        [[ $ip_status == 0 ]] && ip_result=PASS
        [[ $ip_status == 3 ]] && ip_result=FAIL
        saved_id=$(record_test_result ip local-machine "$ip_result" "$ip_output" "$((ip_finished - ip_started))" text "$ip_started_at" "$ip_finished_at") || exit 1
        printf '\nTeste salvo com ID: %s\n' "$saved_id"
    fi
    exit "$ip_status"
fi

case "$command" in
help | --help | -h)
    if (($# > 1)); then
        print_usage_error "argumentos extras não são permitidos para '$1'."
        exit 2
    fi
    print_help
    ;;
version | --version | -v)
    if (($# > 1)); then
        print_usage_error "argumentos extras não são permitidos para '$1'."
        exit 2
    fi
    print_version || exit 1
    ;;
about)
    if (($# > 1)); then
        print_usage_error "argumentos extras não são permitidos para '$1'."
        exit 2
    fi
    print_about || exit 1
    ;;
doctor)
    if (($# > 1)); then
        print_usage_error "argumentos extras não são permitidos para '$1'."
        exit 2
    fi
    print_doctor || exit 1
    ;;
monitor)
    if (($# > 2)); then
        print_usage_error 'uso: noc.sh monitor [interface].'
        exit 2
    fi
    shift
    python3 "$SCRIPT_DIR/lib/traffic_monitor.py" "$@"
    exit $?
    ;;
test)
    case "${2:-}" in
    list)
        (($# == 2)) || {
            print_usage_error 'uso: noc.sh test list.'
            exit 2
        }
        python3 -c 'import json,sys; rows=json.load(sys.stdin); print("ID  DATA/HORA                 TIPO   STATUS  DESTINO"); [print("{id:<3} {timestamp:<25} {test_type:<6} {status:<7} {destination}".format(**r)) for r in rows]' < <(list_test_results)
        ;;
    show)
        if [[ $# -ne 3 || ! "$3" =~ ^[0-9]+$ ]]; then
            print_usage_error 'uso: noc.sh test show <id>.'
            exit 2
        fi
        show_json=$(show_test_result "$3") || {
            printf 'Teste não encontrado: %s\n' "$3" >&2
            exit 4
        }
        python3 "$PROJECT_ROOT/lib/present_result.py" show <<<"$show_json"
        ;;
    delete)
        if [[ $# -eq 4 && "$4" == --yes && "$3" =~ ^[0-9]+$ ]]; then
            : # Explicit non-interactive confirmation.
        elif [[ $# -eq 3 && "$3" =~ ^[0-9]+$ ]]; then
            if [[ ! -t 0 ]]; then
                print_usage_error 'exclusão requer terminal para confirmar; em automações use explicitamente: test delete <id> --yes.'
                exit 2
            fi
            read -r -p "Excluir o teste #$3 do histórico? [s/N]: " delete_answer
            case "$delete_answer" in
            s | S | sim | SIM) ;;
            *)
                printf 'Exclusão cancelada.\n'
                exit 0
                ;;
            esac
        else
            print_usage_error 'uso: noc.sh test delete <id> [--yes].'
            exit 2
        fi
        deleted_count=$(delete_test_result "$3") || exit 1
        if ((deleted_count == 0)); then
            printf 'Teste não encontrado: %s\n' "$3" >&2
            exit 4
        fi
        printf 'Teste #%s removido do histórico.\n' "$3"
        ;;
    clear)
        if [[ $# -eq 4 && "$3" == --confirm && "$4" == APAGAR ]]; then
            : # Explicit non-interactive confirmation.
        elif [[ $# -eq 2 ]]; then
            if [[ ! -t 0 ]]; then
                print_usage_error 'limpeza total requer confirmação; em automações use explicitamente: test clear --confirm APAGAR.'
                exit 2
            fi
            read -r -p 'Isso excluirá TODO o histórico. Digite APAGAR para confirmar: ' clear_answer
            if [[ "$clear_answer" != APAGAR ]]; then
                printf 'Limpeza cancelada; o histórico foi mantido.\n'
                exit 0
            fi
        else
            print_usage_error 'uso: noc.sh test clear [--confirm APAGAR].'
            exit 2
        fi
        cleared_count=$(clear_test_results) || exit 1
        printf 'Histórico limpo: %s teste(s) removido(s).\n' "$cleared_count"
        ;;
    compare)
        if [[ $# -ne 4 || ! "$3" =~ ^[0-9]+$ || ! "$4" =~ ^[0-9]+$ ]]; then
            print_usage_error 'uso: noc.sh test compare <id1> <id2>.'
            exit 2
        fi
        compare_json=$(compare_test_results "$3" "$4") || {
            printf 'Um ou ambos os testes não foram encontrados.\n' >&2
            exit 4
        }
        python3 "$PROJECT_ROOT/lib/present_result.py" compare <<<"$compare_json"
        ;;
    *)
        print_usage_error 'uso: noc.sh test {list|show|delete|clear|compare}.'
        exit 2
        ;;
    esac
    ;;
backup)
    case "${2:-}" in
    export)
        if [[ $# -ne 3 || -z "$3" ]]; then
            print_usage_error 'uso: noc.sh backup export <arquivo>.'
            exit 2
        fi
        backup_count=$(export_test_results "$3") || {
            printf 'Falha ao exportar backup; o arquivo de destino pode já existir.\n' >&2
            exit 1
        }
        printf 'Exportados %s registro(s) de teste para %s\n' "$backup_count" "$3"
        ;;
    import)
        if [[ $# -ne 3 || -z "$3" ]]; then
            print_usage_error 'uso: noc.sh backup import <arquivo>.'
            exit 2
        fi
        import_count=$(import_test_results "$3") || {
            printf 'Falha ao importar backup; verifique o formato do arquivo.\n' >&2
            exit 1
        }
        printf 'Importados %s registro(s) de teste de %s\n' "$import_count" "$3"
        ;;
    *)
        print_usage_error 'uso: noc.sh backup {export|import} <arquivo>.'
        exit 2
        ;;
    esac
    ;;
run)
    if (($# < 2)); then
        print_usage_error 'uso: noc.sh run <diagnóstico> <argumento>.'
        exit 2
    fi

    if [[ "$2" == "ping" ]]; then
        if (($# < 3)) || [[ -z "$3" || "$3" == -* ]]; then
            print_usage_error 'uso: noc.sh ping <destino> [--format text|json] [--save].'
            exit 2
        fi
        target="$3"

        ping_format="text"
        ping_count=3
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
            --count | -c)
                if (($# < 2)) || [[ ! "$2" =~ ^[0-9]{1,3}$ ]] || ((10#$2 < 1 || 10#$2 > 100)); then
                    print_usage_error 'a quantidade de pacotes deve ser um número entre 1 e 100.'
                    exit 2
                fi
                ping_count=$((10#$2))
                shift 2
                ;;
            --format)
                if (($# < 2)) || [[ "$2" != text && "$2" != json ]]; then
                    print_usage_error 'uso: noc.sh ping <destino> [--count N] [--format text|json] [--save].'
                    exit 2
                fi
                ping_format="$2"
                shift 2
                ;;
            *)
                print_usage_error 'uso: noc.sh ping <destino> [--count N] [--format text|json] [--save].'
                exit 2
                ;;
            esac
        done

        # shellcheck source=modules/ping/module.sh
        if ! source "$PROJECT_ROOT/modules/ping/module.sh"; then
            printf 'Erro: não foi possível carregar o módulo de ping.\n' >&2
            exit 1
        fi

        if ! declare -F run_ping_diagnostic >/dev/null; then
            printf 'Erro: módulo de ping inválido.\n' >&2
            exit 1
        fi

        ping_started_at=$(local_timestamp)
        ping_started=$(monotonic_milliseconds)
        ping_output="$(run_ping_diagnostic "$target" "$ping_format" "$ping_count")"
        ping_status=$?
        ping_finished=$(monotonic_milliseconds)
        ping_finished_at=$(local_timestamp)
        printf '%s\n' "$ping_output"
        if ((prompt_save)) && ask_to_save; then save_result=1; fi
        ping_result=ERROR
        [[ $ping_status == 0 ]] && ping_result=PASS
        [[ $ping_status == 3 ]] && ping_result=FAIL
        if ((save_result)); then
            saved_id=$(record_test_result ping "$target" "$ping_result" "$ping_output" "$((ping_finished - ping_started))" "$ping_format" "$ping_started_at" "$ping_finished_at" "$ping_count") || exit 1
            if [[ "$ping_format" == json ]]; then
                printf 'Teste salvo com ID: %s\n' "$saved_id" >&2
            else
                printf '\nTeste salvo com ID: %s\n' "$saved_id"
            fi
        fi
        exit "$ping_status"
    fi

    if [[ "$2" == "dns" ]]; then
        if (($# < 3)) || [[ -z "$3" || "$3" == [-+@]* ]]; then
            print_usage_error 'uso: noc.sh dns <domínio-ou-IP> [--format text|json] [--save].'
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
                    print_usage_error 'uso: noc.sh dns <domínio-ou-IP> [--format text|json] [--save].'
                    exit 2
                fi
                dns_format="$2"
                shift 2
                ;;
            *)
                print_usage_error 'uso: noc.sh dns <domínio-ou-IP> [--format text|json] [--save].'
                exit 2
                ;;
            esac
        done

        # shellcheck source=modules/dns/module.sh
        if ! source "$PROJECT_ROOT/modules/dns/module.sh"; then
            printf 'Erro: não foi possível carregar o módulo DNS.\n' >&2
            exit 1
        fi

        if ! declare -F run_dns_diagnostic >/dev/null; then
            printf 'Erro: módulo DNS inválido.\n' >&2
            exit 1
        fi

        dns_started_at=$(local_timestamp)
        dns_started=$(monotonic_milliseconds)
        dns_output="$(run_dns_diagnostic "$target" "$dns_format")"
        dns_status=$?
        dns_finished=$(monotonic_milliseconds)
        dns_finished_at=$(local_timestamp)
        printf '%s\n' "$dns_output"
        if ((prompt_save)) && ask_to_save; then save_result=1; fi
        dns_result=ERROR
        [[ $dns_status == 0 ]] && dns_result=PASS
        [[ $dns_status == 3 ]] && dns_result=FAIL
        if ((save_result)); then
            saved_id=$(record_test_result dns "$target" "$dns_result" "$dns_output" "$((dns_finished - dns_started))" "$dns_format" "$dns_started_at" "$dns_finished_at") || exit 1
            if [[ "$dns_format" == json ]]; then
                printf 'Teste salvo com ID: %s\n' "$saved_id" >&2
            else
                printf '\nTeste salvo com ID: %s\n' "$saved_id"
            fi
        fi
        exit "$dns_status"
    fi

    if [[ "$2" == "route" ]]; then
        if (($# < 3)) || [[ -z "$3" || "$3" == -* ]]; then
            print_usage_error 'uso: noc.sh route <destino> [--save].'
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
                print_usage_error 'uso: noc.sh route <destino> [--save].'
                exit 2
            fi
        done
        # shellcheck source=modules/route/module.sh
        source "$PROJECT_ROOT/modules/route/module.sh" || exit 1
        route_started_at=$(local_timestamp)
        route_started=$(monotonic_milliseconds)
        route_output="$(run_route_diagnostic "$target")"
        route_status=$?
        route_finished=$(monotonic_milliseconds)
        route_finished_at=$(local_timestamp)
        printf '%s\n' "$route_output"
        if ((prompt_save)) && ask_to_save; then save_result=1; fi
        route_result=ERROR
        [[ $route_status == 0 ]] && route_result=PASS
        [[ $route_status == 3 ]] && route_result=FAIL
        if ((save_result)); then
            saved_id=$(record_test_result route "$target" "$route_result" "$route_output" "$((route_finished - route_started))" text "$route_started_at" "$route_finished_at") || exit 1
            printf '\nTeste salvo com ID: %s\n' "$saved_id"
        fi
        exit "$route_status"
    fi

    if [[ "$2" != "ping" && "$2" != "dns" && "$2" != "route" ]]; then
        print_usage_error "diagnóstico desconhecido: '$2'."
        exit 2
    fi
    ;;
*)
    print_usage_error "comando desconhecido: '$command'."
    exit 2
    ;;
esac
