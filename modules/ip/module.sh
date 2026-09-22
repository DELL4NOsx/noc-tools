#!/usr/bin/env bash

run_ip_diagnostic() {
    local include_public="${1:-yes}"
    local addresses=""
    local route_v4=""
    local route_v6=""
    local public_v4=""
    local public_v6=""
    local public_v4_status="not requested"
    local public_v6_status="not requested"

    if ! command -v ip >/dev/null 2>&1; then
        printf 'ERROR: required dependency not found: ip (iproute2).\n'
        return 1
    fi

    addresses="$(ip -o address show up scope global 2>/dev/null | awk '{ iface=$2; sub(/@.*/, "", iface); print iface, $3, $4 }')"
    if [[ -z "$addresses" ]]; then
        printf 'NOC Tools IP Information\n\nNo active non-loopback IP addresses were found.\n\nResult: FAIL\n'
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
                public_v4_status="unavailable (no IPv4 response)"
            fi
            public_v6="$(curl --ipv6 --fail --silent --show-error --max-time 5 https://api6.ipify.org 2>/dev/null)"
            if [[ -n "$public_v6" ]] && python3 -c 'import ipaddress,sys; address=ipaddress.ip_address(sys.argv[1]); sys.exit(0 if address.version == 6 else 1)' "$public_v6" >/dev/null 2>&1; then
                public_v6_status=available
            else
                public_v6=""
                public_v6_status="unavailable (no IPv6 response)"
            fi
        else
            public_v4_status="unavailable (curl is not installed)"
            public_v6_status="unavailable (curl is not installed)"
        fi
    fi

    printf 'NOC Tools IP Information\n\n'
    printf 'Local IP addresses:\n%s\n' "$addresses"
    printf '\nSelected source address for outbound traffic:\n'
    printf '  IPv4: %s\n' "${route_v4:-unavailable}"
    printf '  IPv6: %s\n' "${route_v6:-unavailable}"
    if [[ "$include_public" == yes ]]; then
        printf '\nPublic IP addresses (via ipify):\n'
        printf '  IPv4: %s\n' "${public_v4:-$public_v4_status}"
        printf '  IPv6: %s\n' "${public_v6:-$public_v6_status}"
        printf 'The lookups contact api.ipify.org over IPv4 and api6.ipify.org over IPv6; these services can observe the public IPs making the requests.\n'
    else
        printf '\nPublic IP lookup: skipped (--no-public).\n'
    fi
    printf '\nResult: PASS\n'
    return 0
}
