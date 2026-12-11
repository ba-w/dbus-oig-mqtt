#!/usr/bin/env python3
import json
import logging
import sys
import time
import paho.mqtt.client as mqtt
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

sys.path.insert(0, "/data/dbus-oig-mqtt")
sys.path.insert(1, "/opt/victronenergy/dbus-modem")
sys.path.insert(2, "/opt/victronenergy/velib_python")

import config
from vedbus import VeDbusService

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

dbus_service = None
last_message_time = 0.0


def init_dbus():
    DBusGMainLoop(set_as_default=True)
    svc = VeDbusService(config.SERVICE_NAME, register=False)

    svc.add_path("/Mgmt/ProcessName", __file__)
    svc.add_path("/Mgmt/ProcessVersion", "1.0")
    svc.add_path("/Mgmt/Connection", "MQTT OpenInverterGateway")
    svc.add_path("/DeviceInstance", config.DEVICE_INSTANCE)
    svc.add_path("/ProductId", 0xA144)
    svc.add_path("/ProductName", config.CUSTOM_NAME)
    svc.add_path("/CustomName", config.CUSTOM_NAME)
    svc.add_path("/FirmwareVersion", 1)
    svc.add_path("/HardwareVersion", 1)
    svc.add_path("/Connected", 1)
    svc.add_path("/Position", config.POSITION)
    svc.add_path("/MaxApparentPower", config.MAX_POWER)
    svc.add_path("/Ac/Power", 0.0, writeable=True)
    svc.add_path("/Ac/Energy/Forward", None, writeable=True)

    for phase in ("L1", "L2", "L3"):
        svc.add_path(f"/Ac/{phase}/Power", 0.0 if phase == config.PHASE else None, writeable=True)
        svc.add_path(f"/Ac/{phase}/Voltage", None, writeable=True)
        svc.add_path(f"/Ac/{phase}/Current", 0.0 if phase == config.PHASE else None, writeable=True)

    svc.register()
    return svc


def set_zero_power():
    """Reset power and current to 0 (e.g. at night when InverterStatus == -1)."""
    if dbus_service is None:
        return
    dbus_service["/Ac/Power"] = 0.0
    dbus_service[f"/Ac/{config.PHASE}/Power"] = 0.0
    dbus_service[f"/Ac/{config.PHASE}/Current"] = 0.0


def on_connect(client, userdata, flags, rc, properties=None):
    logging.info("MQTT connected (rc=%s), subscribing to %s", rc, config.MQTT_TOPIC)
    client.subscribe(config.MQTT_TOPIC)


def on_message(client, userdata, msg):
    global dbus_service, last_message_time
    if dbus_service is None:
        return

    try:
        data = json.loads(msg.payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return

    if not isinstance(data, dict):
        return

    last_message_time = time.monotonic()
    dbus_service["/Connected"] = 1

    # Inverter is offline at night (InverterStatus == -1)
    status = data.get("InverterStatus")
    if status is not None and int(status) == -1:
        set_zero_power()
        return

    # AC power (prefer OutputPower, fallback to L1ThreePhaseGridOutputPower)
    raw_power = data.get("OutputPower", data.get("L1ThreePhaseGridOutputPower"))
    power = round(float(raw_power), 1) if raw_power is not None else 0.0

    # Grid voltage
    raw_voltage = data.get("L1ThreePhaseGridVoltage")
    voltage = round(float(raw_voltage), 1) if raw_voltage is not None else None

    # Calculate current from power and voltage
    current = round(power / voltage, 2) if (voltage and voltage > 0) else 0.0

    dbus_service["/Ac/Power"] = power
    dbus_service[f"/Ac/{config.PHASE}/Power"] = power
    dbus_service[f"/Ac/{config.PHASE}/Current"] = current
    if voltage is not None:
        dbus_service[f"/Ac/{config.PHASE}/Voltage"] = voltage

    # Total generated energy in kWh
    if data.get("TotalGenerateEnergy") is not None:
        dbus_service["/Ac/Energy/Forward"] = round(float(data["TotalGenerateEnergy"]), 2)


def check_timeout():
    """Avoid stale power readings if the gateway stops publishing."""
    if last_message_time > 0 and (time.monotonic() - last_message_time) > config.MESSAGE_TIMEOUT:
        set_zero_power()
    return True


def main():
    global dbus_service
    dbus_service = init_dbus()

    # Support both paho-mqtt v1 and v2 across Venus OS versions
    if hasattr(mqtt, "CallbackAPIVersion"):
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    else:
        client = mqtt.Client()

    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(config.MQTT_HOST, config.MQTT_PORT, keepalive=60)
    client.loop_start()

    GLib.timeout_add_seconds(15, check_timeout)

    loop = GLib.MainLoop()
    try:
        loop.run()
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
