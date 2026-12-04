#!/usr/bin/env bash
#
# Install and enable Nature Guess boot services on Raspberry Pi OS.
#
# Run after station/scripts/provision_pi.sh as a user with sudo rights:
#   sudo deploy/install.sh

set -euo pipefail

fail() {
    printf '[x] %s\n' "$*" >&2
    exit 1
}

if [ "$(id -u)" -ne 0 ]; then
    fail "run with sudo: sudo deploy/install.sh"
fi

APP_USER="station"
APP_GROUP="$(id -gn "${APP_USER}" 2>/dev/null)" || fail "user ${APP_USER} does not exist"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APP_LINK="/opt/nature-guess/current"
VENV="/opt/nature-guess/venv"
ENV_FILE="/etc/nature-guess/nature-guess.env"

[ -x "${VENV}/bin/python" ] || fail "run station/scripts/provision_pi.sh first"
[ -x /usr/bin/docker ] || fail "Docker is required; install Docker Engine first"
/usr/bin/docker compose version >/dev/null 2>&1 || fail "Docker Compose plugin is required"

if [ -e "${APP_LINK}" ]; then
    [ "$(readlink -f "${APP_LINK}")" = "${REPO_ROOT}" ] \
        || fail "${APP_LINK} already points to a different checkout"
else
    ln -s "${REPO_ROOT}" "${APP_LINK}"
fi

install -d -o "${APP_USER}" -g "${APP_GROUP}" /var/lib/nature-guess /var/backups/nature-guess
install -d -o root -g "${APP_GROUP}" -m 0750 /etc/nature-guess
if [ ! -f "${ENV_FILE}" ]; then
    install -o root -g "${APP_GROUP}" -m 0640 "${REPO_ROOT}/.env.example" "${ENV_FILE}"
    printf 'Created %s. Replace all change-me values, then rerun this installer.\n' "${ENV_FILE}"
    exit 1
fi
if grep -Eq '^(INFLUXDB_USERNAME|INFLUXDB_PASSWORD|INFLUXDB_TOKEN|GRAFANA_USERNAME|GRAFANA_PASSWORD)=change-me' "${ENV_FILE}"; then
    fail "replace the change-me credentials in ${ENV_FILE} before enabling services"
fi
chown root:"${APP_GROUP}" "${ENV_FILE}"
chmod 0640 "${ENV_FILE}"

runuser -u "${APP_USER}" -- "${VENV}/bin/python" -m pip install -r "${REPO_ROOT}/backend/requirements.txt"

install -o root -g root -m 0644 \
    "${REPO_ROOT}/deploy/systemd/nature-guess-stack.service" \
    "${REPO_ROOT}/deploy/systemd/nature-guess-station.service" \
    "${REPO_ROOT}/deploy/systemd/nature-guess-api.service" \
    /etc/systemd/system/
if [ -f "${REPO_ROOT}/deploy/systemd/nature-guess-anomaly.service" ]; then
    install -o root -g root -m 0644 \
        "${REPO_ROOT}/deploy/systemd/nature-guess-anomaly.service" \
        /etc/systemd/system/
fi
install -o root -g root -m 0644 "${REPO_ROOT}/deploy/cron/nature-guess" /etc/cron.d/nature-guess
install -o root -g root -m 0644 "${REPO_ROOT}/deploy/logrotate/nature-guess" /etc/logrotate.d/nature-guess
touch /var/log/nature-guess-backup.log
chown root:adm /var/log/nature-guess-backup.log
chmod 0640 /var/log/nature-guess-backup.log

systemctl daemon-reload
systemctl enable --now nature-guess-stack.service
systemctl enable --now nature-guess-station.service nature-guess-api.service
if [ -f "${REPO_ROOT}/deploy/systemd/nature-guess-anomaly.service" ]; then
    systemctl enable --now nature-guess-anomaly.service
fi
systemctl enable --now cron.service

printf '\nNature Guess services installed. Check with:\n'
printf '  systemctl --no-pager --full status nature-guess-stack nature-guess-station nature-guess-api\n'
printf '  journalctl -u nature-guess-station -u nature-guess-api -b\n'
