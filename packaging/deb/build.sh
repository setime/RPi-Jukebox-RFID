#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
OUTPUT_DIR="${1:-${ROOT_DIR}/dist}"
WEBAPP_BUILD="${ROOT_DIR}/src/webapp/build"

if ! command -v dpkg-deb >/dev/null 2>&1; then
  echo "ERROR: dpkg-deb is required to build the Debian package." >&2
  exit 1
fi
if [[ ! -f "${WEBAPP_BUILD}/index.html" ]]; then
  echo "ERROR: Build the Web App before packaging; expected ${WEBAPP_BUILD}/index.html." >&2
  exit 1
fi

version=$(python3 "${ROOT_DIR}/src/jukebox/jukebox/version.py")
if [[ ! "${version}" =~ ^[0-9][0-9A-Za-z.+-]*$ ]]; then
  echo "ERROR: Invalid Jukebox version for Debian packaging: ${version}" >&2
  exit 1
fi
debian_version=$(python3 -c \
  'import sys; print(sys.argv[1].replace("-", "~") + "-1")' \
  "${version}")

build_dir=$(mktemp -d)
trap 'rm -rf "${build_dir}"' EXIT
package_root="${build_dir}/phoniebox"
application_root="${package_root}/opt/phoniebox"
debian_root="${package_root}/DEBIAN"

mkdir -p "${application_root}" "${debian_root}" "${OUTPUT_DIR}"
rsync -a \
  --exclude='/.git/' \
  --exclude='/.venv/' \
  --exclude='/shared/' \
  --exclude='/test/' \
  --exclude='/documentation/' \
  --exclude='/.github/' \
  --exclude='/docker/' \
  --exclude='/ci/' \
  --exclude='/packaging/' \
  --exclude='/src/webapp/node_modules/' \
  --exclude='/dist/' \
  --exclude='__pycache__/' \
  --exclude='*.pyc' \
  "${ROOT_DIR}/" "${application_root}/"
mkdir -p "${application_root}/ci/installation"
install -m 0644 "${ROOT_DIR}/ci/installation/zmq_smoke.py" \
  "${application_root}/ci/installation/zmq_smoke.py"

sed "s|@DEB_VERSION@|${debian_version}|" \
  "${ROOT_DIR}/packaging/deb/control.in" >"${debian_root}/control"
install -m 0755 "${ROOT_DIR}/packaging/deb/postinst" "${debian_root}/postinst"
install -m 0755 "${ROOT_DIR}/packaging/deb/postrm" "${debian_root}/postrm"

mkdir -p "${package_root}/usr/lib/systemd/user"
sed "s|%%INSTALLATION_PATH%%|/opt/phoniebox|g" \
  "${ROOT_DIR}/resources/default-services/jukebox-daemon.service" \
  >"${package_root}/usr/lib/systemd/user/jukebox-daemon.service"
chmod 0644 "${package_root}/usr/lib/systemd/user/jukebox-daemon.service"

output_file="${OUTPUT_DIR}/phoniebox_${debian_version}_arm64.deb"
dpkg-deb --build --root-owner-group "${package_root}" "${output_file}"
printf 'Built %s\n' "${output_file}"
