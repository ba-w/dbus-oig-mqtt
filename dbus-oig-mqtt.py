#!/usr/bin/env python3
import configparser
import json
import logging
import os
import sys
import time
import dbus
import paho.mqtt.client as mqtt
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

sys.path.insert(0, "/opt/victronenergy/dbus-modem")
sys.path.insert(1, "/opt/victronenergy/velib_python")

from settingsdevice import SettingsDevice
from vedbus import VeDbusService

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

BASE_DIR = os.path.dirname(os.path.realpath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.ini")

fmt_w = lambda p, v: f"{v:.1f}W" if v is not None else "--"
fmt_v = lambda p, v: f"{v:.1f}V" if v is not None else "--"
fmt_a = lambda p, v: f"{v:.1f}A" if v is not None else "--"
fmt_kwh = lambda p, v: f"{v:.2f}kWh" if v is not None else "--"


def load_config():
    cfg = configparser.ConfigParser()
    if not cfg.read(CONFIG_PATH):
        raise FileNotFoundError(f"Configuration file not found: {CONFIG_PATH}")

    phase = cfg.get("PVINVERTER", "phase", fallback="L1").strip().upper()
    if phase not in ("L1", "L2", "L3"):
        raise ValueError(f"Invalid phase '{phase}' in config.ini (expected L1, L2, or L3)")

    # Support product_name (with fallback to custom_name for backwards compatibility)
    product_name = cfg.get(
        "PVINVERTER",
        "product_name",
        fallback=cfg.get("PVINVERTER", "custom_name", fallback="Growatt PV"),
    ).strip()

    return {
        "mqtt_host": cfg.get("MQTT", "host", fallback="127.0.0.1").strip(),
        "mqtt_port": cfg.getint("MQTT", "port", fallback=1883),
        "mqtt_topic": cfg.get("MQTT", "topic", fallback="growatt/solar").strip(),
        "mqtt_user": cfg.get("MQTT", "username", fallback="").strip(),
        "mqtt_pass": cfg.get("MQTT", "password", fallback="").strip(),
        "service_name": cfg.get("PVINVERTER", "service_name", fallback="com.victronenergy.pvinverter.oig_mqtt").strip(),
        "device_instance": cfg.getint("PVINVERTER", "device_instance", fallback=52),
        "product_name": product_name,
        "phase": phase,
        "position": cfg.getint("PVINVERTER", "position", fallback=0),
        "max_power": cfg.getint("PVINVERTER", "max_power", fallback=3000),
        "message_timeout": cfg.getint("PVINVERTER", "message_timeout", fallback=120),
    }


CONFIG = load_config()
dbus_service = None
last_message_time = 0.0


def init_dbus():
    DBusGMainLoop(set_as_default=True)
    svc = VeDbusService(CONFIG["service_name"], register=False)

    svc.add_path("/Mgmt/ProcessName", __file__)
    svc.add_path("/Mgmt/ProcessVersion", "1.0")
    svc.add_path("/Mgmt/Connection", "MQTT OpenInverterGateway")
    svc.add_path("/DeviceInstance", CONFIG["device_instance"])
    svc.add_path("/ProductId", 0xA144)
    svc.add_path("/ProductName", CONFIG["product_name"])
    svc.add_path("/Connected", 1)
    svc.add_path("/Position", CONFIG["position"])
    svc.add_path("/MaxApparentPower", CONFIG["max_power"], gettextcallback=fmt_w)
    svc.add_path("/Ac/Power", 0.0, writeable=True, gettextcallback=fmt_w)
    svc.add_path("/Ac/Energy/Forward", None, writeable=True, gettextcallback=fmt_kwh)

    phase = CONFIG["phase"]
    svc.add_path(f"/Ac/{phase}/Power", 0.0, writeable=True, gettextcallback=fmt_w)
    svc.add_path(f"/Ac/{phase}/Voltage", None, writeable=True, gettextcallback=fmt_v)
    svc.add_path(f"/Ac/{phase}/Current", None, writeable=True, gettextcallback=fmt_a)

    settings_path = f"/Settings/Devices/oig_mqtt_{CONFIG['device_instance']}/CustomName"
    settings = SettingsDevice(
        bus=dbus.SystemBus(),
        supportedSettings={
            "custom_name": [settings_path, "", 0, 0],
        },
        eventCallback=lambda setting, old, new: svc.__setitem__("/CustomName", new),
    )

    svc.add_path(
        "/CustomName",
        settings["custom_name"],
        writeable=True,
        onchangecallback=lambda p, v: settings.__setitem__("custom_name", v) or True,
    )

    svc.register()
    return svc


def set_offline_values():
    """Reset power and current when inverter is offline or stale."""
    if dbus_service is None:
        return
    phase = CONFIG["phase"]
    dbus_service["/Ac/Power"] = 0.0
    dbus_service[f"/Ac/{phase}/Power"] = 0.0
    dbus_service[f"/Ac/{phase}/Current"] = None


def on_connect(client, userdata, flags, rc, properties=None):
    logging.info("MQTT connected (rc=%s), subscribing to %s", rc, CONFIG["mqtt_topic"])
    client.subscribe(CONFIG["mqtt_topic"])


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

    # Inverter is off / offline (e.g. at night when InverterStatus == -1)
    status = data.get("InverterStatus")
    if status is not None and int(status) == -1:
        set_offline_values()
        return

    # AC power (prefer OutputPower, fallback to L1ThreePhaseGridOutputPower)
    raw_power = data.get("OutputPower", data.get("L1ThreePhaseGridOutputPower"))
    power = round(float(raw_power), 1) if raw_power is not None else 0.0

    # Grid voltage (single-phase inverter reports L1 in JSON)
    raw_voltage = data.get("L1ThreePhaseGridVoltage")
    voltage = round(float(raw_voltage), 1) if raw_voltage is not None else None

    # Grid current (single-phase inverter reports L1 in JSON, mapped to configured Victron phase)
    raw_current = data.get(
        "L1ThreePhaseGridOutputCurrent",
        data.get("OutputCurrent"),
    )
    current = round(float(raw_current), 1) if raw_current is not None else None

    phase = CONFIG["phase"]
    dbus_service["/Ac/Power"] = power
    dbus_service[f"/Ac/{phase}/Power"] = power
    if voltage is not None:
        dbus_service[f"/Ac/{phase}/Voltage"] = voltage
    if current is not None:
        dbus_service[f"/Ac/{phase}/Current"] = current

    # Total generated energy in kWh
    if data.get("TotalGenerateEnergy") is not None:
        dbus_service["/Ac/Energy/Forward"] = round(float(data["TotalGenerateEnergy"]), 2)


def check_timeout():
    """Avoid stale power and current readings if no new MQTT messages arrive."""
    if last_message_time > 0 and (time.monotonic() - last_message_time) > CONFIG["message_timeout"]:
        set_offline_values()
    return True


def main():
    global dbus_service
    dbus_service = init_dbus()

    # Support both paho-mqtt v1 and v2 across Venus OS versions
    if hasattr(mqtt, "CallbackAPIVersion"):
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    else:
        client = mqtt.Client()

    if CONFIG["mqtt_user"]:
        client.username_pw_set(CONFIG["mqtt_user"], CONFIG["mqtt_pass"])

    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(CONFIG["mqtt_host"], CONFIG["mqtt_port"], keepalive=60)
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
