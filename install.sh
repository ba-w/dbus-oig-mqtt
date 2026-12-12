#!/bin/sh
set -e

SERVICE_NAME="dbus-oig-mqtt"
SCRIPT_DIR="/data/${SERVICE_NAME}"
SERVICE_DIR="${SCRIPT_DIR}/service"
SERVICE_LINK="/service/${SERVICE_NAME}"
RC_LOCAL="/data/rc.local"
RC_LINE="${SCRIPT_DIR}/install.sh"

chmod +x "${SCRIPT_DIR}/${SERVICE_NAME}.py"
chmod +x "${SERVICE_DIR}/run"
chmod +x "${SCRIPT_DIR}/install.sh"
chmod +x "${SCRIPT_DIR}/uninstall.sh"
chmod +x "${SCRIPT_DIR}/restart.sh"

if [ ! -L "${SERVICE_LINK}" ] && [ ! -e "${SERVICE_LINK}" ]; then
    ln -s "${SERVICE_DIR}" "${SERVICE_LINK}"
fi

if [ ! -f "${RC_LOCAL}" ]; then
    printf "#!/bin/sh\n" > "${RC_LOCAL}"
    chmod +x "${RC_LOCAL}"
fi

if ! grep -qF "${RC_LINE}" "${RC_LOCAL}" 2>/dev/null; then
    printf "%s\n" "${RC_LINE}" >> "${RC_LOCAL}"
fi

echo "Installed and started ${SERVICE_NAME}."
