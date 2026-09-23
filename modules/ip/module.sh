#!/usr/bin/env bash

run_ip_diagnostic() {
    local include_public="${1:-yes}"
    local addresses=""
    local route_v4=""
    local route_v6=""
    local public_v4=""
    local public_v6=""
    local public_v4_status="não solicitado"
    local public_v6_status="não solicitado"

    if ! command -v ip >/dev/null 2>&1; then
        printf 'ERROR: dependência obrigatória não encontrada: ip (iproute2).\n'
        return 1
    fi

    addresses="$(ip -o address show up scope global 2>/dev/null | awk '{ iface=$2; sub(/@.*/, "", iface); print iface, $3, $4 }')"
    if [[ -z "$addresses" ]]; then
        printf 'Informações de IP — NOC Tools\n\nNenhum endereço IP ativo fora do loopback foi encontrado.\n\nResultado: FAIL\n'
        return 3
    fi

    route_v4="$(ip -4 route show default 2>/dev/null | awk '{ for (i=1; i<=NF; i++) if ($i == "src") { print $(i+1); exit } }')"
    route_v6="$(ip -6 route show default 2>/dev/null | awk '{ for (i=1; i<=NF; i++) if ($i == "src") { print $(i+1); exit } }')"
    if [[ -z "$route_v4" ]]; then
        route_v4="$(
            ip -4 route show default 2>/dev/null | awk '{ for (i=1; i<=NF; i++) if ($i == "dev") { print $(i+1); exit } }' | while read -r interface; do
                awk -v interface="$interface" '$1 == interface && $2 == "inet" { split($3, address, "/"); print address[1]; exit }' <<<"$addresses"
            done
        )"
    fi
    if [[ -z "$route_v6" ]]; then
        route_v6="$(
            ip -6 route show default 2>/dev/null | awk '{ for (i=1; i<=NF; i++) if ($i == "dev") { print $(i+1); exit } }' | while read -r interface; do
                awk -v interface="$interface" '$1 == interface && $2 == "inet6" { split($3, address, "/"); print address[1]; exit }' <<<"$addresses"
            done
        )"
    fi

    if [[ "$include_public" == yes ]]; then
        if command -v curl >/dev/null 2>&1; then
            public_v4="$(curl --ipv4 --fail --silent --show-error --max-time 5 https://api.ipify.org 2>/dev/null)"
            if [[ -n "$public_v4" ]] && python3 -c 'import ipaddress,sys; address=ipaddress.ip_address(sys.argv[1]); sys.exit(0 if address.version == 4 else 1)' "$public_v4" >/dev/null 2>&1; then
                public_v4_status=available
            else
                public_v4=""
                public_v4_status="indisponível (sem resposta IPv4)"
            fi
            public_v6="$(curl --ipv6 --fail --silent --show-error --max-time 5 https://api6.ipify.org 2>/dev/null)"
            if [[ -n "$public_v6" ]] && python3 -c 'import ipaddress,sys; address=ipaddress.ip_address(sys.argv[1]); sys.exit(0 if address.version == 6 else 1)' "$public_v6" >/dev/null 2>&1; then
                public_v6_status=available
            else
                public_v6=""
                public_v6_status="indisponível (sem resposta IPv6)"
            fi
        else
            public_v4_status="indisponível (curl não está instalado)"
            public_v6_status="indisponível (curl não está instalado)"
        fi
    fi

    printf 'Informações de IP — NOC Tools\n\n'
    printf 'Endereços IP locais:\n%s\n' "$addresses"
    printf '\nEndereço de origem selecionado para tráfego de saída:\n'
    printf '  IPv4: %s\n' "${route_v4:-indisponível}"
    printf '  IPv6: %s\n' "${route_v6:-indisponível}"
    if [[ "$include_public" == yes ]]; then
        printf '\nEndereços IP públicos (via ipify):\n'
        printf '  IPv4: %s\n' "${public_v4:-$public_v4_status}"
        printf '  IPv6: %s\n' "${public_v6:-$public_v6_status}"
        printf 'As consultas contatam api.ipify.org via IPv4 e api6.ipify.org via IPv6; esses serviços podem observar os IPs públicos usados nas requisições.\n'
    else
        printf '\nConsulta de IP público ignorada (--no-public).\n'
    fi
    printf '\nResultado: PASS\n'
    return 0
}
