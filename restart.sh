#!/bin/sh
# Restart dbus-oig-mqtt service via daemontools

SERVICE_LINK="/service/dbus-oig-mqtt"

if [ -e "${SERVICE_LINK}" ]; then
    svc -t "${SERVICE_LINK}"
    echo "Restarted dbus-oig-mqtt."
else
    echo "Service link ${SERVICE_LINK} not found. Run install.sh first."
    exit 1
fi
