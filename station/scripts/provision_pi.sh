#!/usr/bin/env bash
#
# Provision the Raspberry Pi 5 host for the Nature Guess station (issue #5).
#
# Installs the system packages, enables I2C, creates the Python virtual
# environment at /opt/nature-guess/venv and installs station/requirements.txt.
# The script is idempotent: running it twice leaves the machine in the same
# state, so it is safe to re-run after pulling new requirements.
#
# Usage
#   ./station/scripts/provision_pi.sh            install / update
#   ./station/scripts/provision_pi.sh --freeze   also write requirements.lock.txt
#   ./station/scripts/provision_pi.sh --help
#
# Run it as a normal user with sudo rights, not as root: it calls sudo itself so
# the virtual environment ends up owned by the person who will run the station.
#
# See docs/raspberry-pi-setup.md for the manual steps (flashing, wiring, network)
# that this script deliberately does not touch.

set -euo pipefail

VENV_PATH="/opt/nature-guess/venv"
FREEZE=0
REBOOT_NEEDED=0
RELOCATE_NEEDED=0

usage() {
    sed -n '3,20p' "$0" | sed 's/^# \{0,1\}//'
}

for arg in "$@"; do
    case "$arg" in
        --freeze) FREEZE=1 ;;
        -h|--help) usage; exit 0 ;;
        *) echo "unknown option: $arg (try --help)" >&2; exit 2 ;;
    esac
done

log()  { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m[!]\033[0m %s\n' "$*"; }
fail() { printf '\033[1;31m[x]\033[0m %s\n' "$*" >&2; exit 1; }

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
REQUIREMENTS="${REPO_ROOT}/station/requirements.txt"
LOCK_FILE="${REPO_ROOT}/station/requirements.lock.txt"

# --- Pre-flight checks -------------------------------------------------------

if [ "$(id -u)" -eq 0 ]; then
    fail "do not run this script as root; run it as your normal user (it uses sudo itself)."
fi

command -v sudo >/dev/null 2>&1 || fail "sudo is required but was not found."

if [ ! -r "${REQUIREMENTS}" ]; then
    fail "cannot read ${REQUIREMENTS}; run this script from a clone of the repository."
fi

# The Pi 5 needs the 64-bit image; armv7l means the wrong image was flashed and
# every Python wheel below would fail to build.
ARCH="$(uname -m)"
if [ "${ARCH}" != "aarch64" ]; then
    warn "expected aarch64 (64-bit Raspberry Pi OS), found ${ARCH}."
    warn "32-bit images cannot install the Pi 5 GPIO dependencies; continuing anyway."
fi

if [ ! -f /etc/rpi-issue ]; then
    warn "this does not look like Raspberry Pi OS; raspi-config steps will be skipped."
fi

# --- System packages ---------------------------------------------------------

log "updating the package index"
sudo apt-get update -qq

log "installing base packages"
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq \
    git \
    python3-venv \
    python3-dev \
    python3-pip \
    i2c-tools \
    build-essential

# gpiozero and lgpio talk to the kernel through libgpiod. The package was
# renamed between Debian releases, so try the known names in order instead of
# pinning the script to one OS version.
if dpkg -s libgpiod2 >/dev/null 2>&1 || dpkg -s libgpiod3 >/dev/null 2>&1; then
    log "libgpiod already installed"
else
    for pkg in libgpiod2 libgpiod3 gpiod; do
        if sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "${pkg}" 2>/dev/null; then
            log "installed ${pkg}"
            break
        fi
    done
fi

# With a new Python (3.13 on trixie) pip finds no ready-made lgpio and builds
# it, which needs swig and the headers of the C library, from the Raspberry Pi
# repository. Older releases do not need them, so failing here is not fatal.
if ! sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq swig liblgpio-dev; then
    warn "could not install swig and liblgpio-dev; if lgpio fails to build below, that is why."
fi

# --- I2C ---------------------------------------------------------------------

if command -v raspi-config >/dev/null 2>&1; then
    if [ "$(sudo raspi-config nonint get_i2c)" = "0" ]; then
        log "I2C is already enabled"
    else
        log "enabling I2C"
        sudo raspi-config nonint do_i2c 0
        REBOOT_NEEDED=1
    fi
else
    warn "raspi-config not found; add 'dtparam=i2c_arm=on' to /boot/firmware/config.txt by hand."
fi

# /dev/i2c-1 belongs to the i2c group.
if ! id -nG "${USER}" | tr ' ' '\n' | grep -qx i2c; then
    log "adding ${USER} to the i2c group"
    sudo usermod -aG i2c "${USER}"
    RELOCATE_NEEDED=1
fi

# --- Python virtual environment ---------------------------------------------

log "preparing the virtual environment at ${VENV_PATH}"
sudo mkdir -p "$(dirname "${VENV_PATH}")"
sudo chown "${USER}:$(id -gn "${USER}")" "$(dirname "${VENV_PATH}")"

if [ ! -x "${VENV_PATH}/bin/python" ]; then
    python3 -m venv "${VENV_PATH}"
else
    log "reusing the existing virtual environment"
fi

log "upgrading pip, wheel and setuptools"
"${VENV_PATH}/bin/python" -m pip install --quiet --upgrade pip wheel setuptools

log "installing station/requirements.txt"
"${VENV_PATH}/bin/python" -m pip install --quiet -r "${REQUIREMENTS}"

if [ "${FREEZE}" -eq 1 ]; then
    "${VENV_PATH}/bin/python" -m pip freeze --exclude-editable > "${LOCK_FILE}"
    log "wrote ${LOCK_FILE} (commit it to pin the versions verified on this Pi)"
fi

# --- Summary -----------------------------------------------------------------

echo
log "installed versions"
"${VENV_PATH}/bin/python" - <<'PY'
import platform
print(f"  python  {platform.python_version()}")
for name in ("gpiozero", "lgpio", "smbus2", "adafruit_dht", "board"):
    try:
        module = __import__(name)
        version = getattr(module, "__version__", "unknown")
        print(f"  {name:<8}{version}")
    except Exception as exc:  # noqa: BLE001 - report, do not abort the summary
        print(f"  {name:<8}IMPORT FAILED ({exc})")
PY

echo
if [ "${REBOOT_NEEDED}" -eq 1 ]; then
    warn "I2C was just enabled: reboot before running the checks (sudo reboot)."
fi
if [ "${RELOCATE_NEEDED}" -eq 1 ]; then
    warn "you were added to the i2c group: log out and back in (or reboot)."
fi

cat <<EOF

Next step, once the sensors are wired (see docs/raspberry-pi-setup.md):

  ${VENV_PATH}/bin/python ${REPO_ROOT}/station/scripts/check_env.py

EOF
