#!/bin/bash
set -euo pipefail

if [[ $# -lt 2 || $# -gt 3 || ! "$1" =~ ^[[:xdigit:]]{40}$ || ! "${3:-1}" =~ ^[1-9][0-9]*$ ]]; then
    echo "Uso: bash packaging/build-apt-site.sh FINGERPRINT DIRETORIO_NOVO [REVISAO_APT]" >&2
    exit 2
fi

repo_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
fingerprint="$1"
destination="$2"
if [[ -e "$destination" || -L "$destination" ]]; then
    echo "Informe um diretório de saída que ainda não exista." >&2
    exit 2
fi
destination_parent="$(cd -- "$(dirname -- "$destination")" && pwd)"
stage="$(mktemp -d "$destination_parent/.noc-tools-pages.XXXXXXXX")"
trap 'rm -rf -- "$stage"' EXIT

cp -a -- "$repo_dir/site/." "$stage/"
archive="$stage/apt/pilot"
mkdir -p -- "$archive/pool"
gpg --export-options export-minimal --export "$fingerprint" > "$archive/noc-tools-archive.gpg"
test -s "$archive/noc-tools-archive.gpg"
bash "$repo_dir/packaging/build-deb.sh" "$archive/pool" "$archive/noc-tools-archive.gpg" "${3:-1}"
rm -- "$archive/pool/noc-tools-updates.json"
package=("$archive/pool/"*.deb)
ln -- "${package[0]}" "$archive/noc-tools.deb"

(
    cd -- "$archive"
    apt-ftparchive packages pool > Packages
    gzip -n -k Packages
    apt-ftparchive \
        -o APT::FTPArchive::Release::Origin="NOC Tools" \
        -o APT::FTPArchive::Release::Label="NOC Tools Piloto" \
        release . > ../Release
    mv -- ../Release Release
    gpg --local-user "$fingerprint" --digest-algo SHA256 --clearsign --output InRelease Release
    gpgv --keyring "$archive/noc-tools-archive.gpg" InRelease
)

chmod 755 "$stage"
mv -T -- "$stage" "$destination"
printf 'Página e repositório prontos em %s\n' "$destination"
