#!/bin/sh
# Stop and remove dbus-oig-mqtt service from Venus OS

SERVICE_NAME="dbus-oig-mqtt"
SCRIPT_DIR="/data/${SERVICE_NAME}"
SERVICE_LINK="/service/${SERVICE_NAME}"
RC_LOCAL="/data/rc.local"
RC_LINE="${SCRIPT_DIR}/install.sh"

# Remove /data/rc.local entry if present
if [ -f "${RC_LOCAL}" ]; then
    grep -vF "${RC_LINE}" "${RC_LOCAL}" > "${RC_LOCAL}.tmp" && mv "${RC_LOCAL}.tmp" "${RC_LOCAL}"
    chmod +x "${RC_LOCAL}"
fi

# Remove service symlink and stop supervised process
if [ -L "${SERVICE_LINK}" ]; then
    rm -f "${SERVICE_LINK}"
    svc -dx "${SCRIPT_DIR}/service" 2>/dev/null || true
fi

echo "Uninstalled ${SERVICE_NAME}."
