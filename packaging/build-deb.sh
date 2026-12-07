#!/bin/bash
set -euo pipefail

repo_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
output_dir="${1:-$repo_dir/dist}"
mkdir -p -- "$output_dir"
output_dir="$(cd -- "$output_dir" && pwd)"
version="$(python3 -c 'import json, re, sys
with open(sys.argv[1], encoding="utf-8") as source:
    version = json.load(source)["current"]
if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?", version):
    sys.exit("Versão do manifesto inválida.")
print(version)' "$repo_dir/web/releases.json")"
deb_version="${version/-/\~}"

stage="$(mktemp -d)"
trap 'rm -rf -- "$stage"' EXIT
chmod 755 "$stage"
app="$stage/usr/lib/noc-tools"
install -d "$stage/DEBIAN" "$app/web" "$stage/usr/bin" "$stage/usr/share/applications" \
    "$stage/usr/share/pixmaps" "$stage/usr/share/doc/noc-tools"
cp -R -- "$repo_dir/core" "$repo_dir/modules" "$app/"
install -m 755 "$repo_dir/noc.sh" "$app/noc.sh"
install -m 644 "$repo_dir/VERSION" "$app/VERSION"
install -d "$app/lib"
install -m 644 "$repo_dir/lib/"{repository.sh,present_result.py,test_repository.py,traffic_monitor.py,tui.py} "$app/lib/"
install -m 644 "$repo_dir/web/"{app.js,diagnostics.py,favicon.ico,history.py,index.html,looking_glass.py,noc-tools-icon.png,releases.json,server.py,style.css} "$app/web/"
install -m 644 "$repo_dir/LICENSE" "$stage/usr/share/doc/noc-tools/copyright"
install -m 755 "$repo_dir/packaging/noc-tools" "$stage/usr/bin/noc-tools"
install -m 644 "$repo_dir/packaging/noc-tools.desktop" "$stage/usr/share/applications/"
install -m 644 "$repo_dir/web/noc-tools-icon.png" "$stage/usr/share/pixmaps/noc-tools.png"

cat > "$stage/DEBIAN/control" <<EOF
Package: noc-tools
Version: $deb_version
Architecture: all
Maintainer: NOC Tools contributors <DELL4NOsx@users.noreply.github.com>
Depends: bash, python3, ca-certificates, curl, dnsutils, iproute2, iputils-ping, traceroute, util-linux, xdg-utils
Recommends: mtr | mtr-tiny
Section: net
Priority: optional
Homepage: https://github.com/DELL4NOsx/noc-tools
Description: Diagnósticos de rede e evidências na estação do operador
 Interface local para executar testes de rede e manter histórico de evidências.
EOF

dpkg-deb --root-owner-group --build "$stage" "$output_dir/noc-tools_${deb_version}_all.deb"
install -m 644 "$repo_dir/web/releases.json" "$output_dir/noc-tools-updates.json"
