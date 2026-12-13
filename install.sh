#!/bin/sh
set -e

SERVICE_NAME="dbus-oig-mqtt"
SCRIPT_DIR="/data/${SERVICE_NAME}"
RC_LOCAL="/data/rc.local"

mkdir -p "/var/log/${SERVICE_NAME}" "${SCRIPT_DIR}/service/log"

if [ ! -f "${SCRIPT_DIR}/service/log/run" ]; then
    printf "#!/bin/sh\nexec multilog t s25000 n4 /var/log/%s\n" "${SERVICE_NAME}" > "${SCRIPT_DIR}/service/log/run"
fi

chmod +x "${SCRIPT_DIR}/${SERVICE_NAME}.py"
chmod +x "${SCRIPT_DIR}/service/run"
chmod +x "${SCRIPT_DIR}/service/log/run"
chmod +x "${SCRIPT_DIR}/install.sh"
chmod +x "${SCRIPT_DIR}/uninstall.sh"
chmod +x "${SCRIPT_DIR}/restart.sh"

if [ ! -L "/service/${SERVICE_NAME}" ] && [ ! -e "/service/${SERVICE_NAME}" ]; then
    ln -s "${SCRIPT_DIR}/service" "/service/${SERVICE_NAME}"
fi

if [ ! -f "${RC_LOCAL}" ]; then
    printf "#!/bin/sh\n" > "${RC_LOCAL}"
    chmod +x "${RC_LOCAL}"
fi

if ! grep -qF "${SCRIPT_DIR}/install.sh" "${RC_LOCAL}" 2>/dev/null; then
    printf "%s\n" "${SCRIPT_DIR}/install.sh" >> "${RC_LOCAL}"
fi

echo "Installed and started ${SERVICE_NAME}."
