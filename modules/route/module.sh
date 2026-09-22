#!/usr/bin/env bash

run_route_diagnostic() {
    local target="$1" output status tool

    if command -v traceroute >/dev/null 2>&1; then
        tool=traceroute
        output="$(LC_ALL=C traceroute -n -m 12 -w 1 -q 1 "$target" 2>&1)"
        status=$?
    elif command -v tracepath >/dev/null 2>&1; then
        tool=tracepath
        output="$(LC_ALL=C tracepath -n -m 12 "$target" 2>&1)"
        status=$?
    else
        printf 'ERROR: route diagnostic requires traceroute or tracepath.\n'
        return 1
    fi

    printf 'Route diagnostic (%s)\n\nTarget: %s\n\nEvidence:\n%s\n' "$tool" "$target" "$output"
    if ((status != 0)); then
        printf '\nResult: ERROR\n'
        return 1
    fi
    if [[ "$tool" == traceroute ]] && ! [[ "$output" =~ (^|$'\n')[[:space:]]*[0-9]+[[:space:]] ]]; then
        printf '\nResult: FAIL\n'
        return 3
    fi
    printf '\nResult: PASS\n'
    return 0
}
