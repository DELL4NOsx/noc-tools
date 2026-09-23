#!/usr/bin/env bash

run_route_diagnostic() {
    local target="$1" output status tool resolved_target="" hop_output destination_reached=no

    if command -v traceroute >/dev/null 2>&1; then
        tool=traceroute
        output="$(LC_ALL=C traceroute -n -m 12 -w 1 -q 1 "$target" 2>&1)"
        status=$?
    elif command -v tracepath >/dev/null 2>&1; then
        tool=tracepath
        output="$(LC_ALL=C tracepath -n -m 12 "$target" 2>&1)"
        status=$?
    else
        printf 'ERROR: o diagnóstico de rota requer traceroute ou tracepath.\n'
        return 1
    fi

    if [[ "$output" =~ \(([0-9a-fA-F:.]+)\) ]]; then
        resolved_target="${BASH_REMATCH[1]}"
    else
        resolved_target="$target"
    fi
    hop_output="$(sed -n '2,$p' <<<"$output")"
    if python3 -c 'import re,sys; sys.exit(0 if re.search(r"(^|\s)" + re.escape(sys.argv[1]) + r"(\s|$)", sys.stdin.read(), re.M) else 1)' \
        "$resolved_target" <<<"$hop_output"; then
        destination_reached=yes
    fi

    printf 'Diagnóstico de rota (%s)\n\nDestino: %s\n\nEvidências:\n%s\n' "$tool" "$target" "$output"
    if ((status != 0)); then
        printf '\nResultado: ERROR\n'
        return 1
    fi
    if [[ "$tool" == traceroute ]] && ! [[ "$output" =~ (^|$'\n')[[:space:]]*[0-9]+[[:space:]] ]]; then
        printf '\nResultado: FAIL\n'
        printf 'Interpretação: nenhuma resposta de salto foi observada.\n'
        return 3
    fi
    if [[ "$destination_reached" != yes ]]; then
        printf '\nResultado: FAIL\n'
        printf 'Interpretação: o destino não foi observado na rota; isso não identifica, por si só, onde está a falha.\n'
        return 3
    fi
    printf '\nResultado: PASS\n'
    printf 'Interpretação: o destino respondeu ao rastreamento de rota.\n'
    return 0
}
