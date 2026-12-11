MQTT_HOST = "127.0.0.1"
MQTT_PORT = 1883
MQTT_TOPIC = "growatt/solar"

# Victron D-Bus settings
SERVICE_NAME = "com.victronenergy.pvinverter.growatt_mqtt"
DEVICE_INSTANCE = 41          # Unique device instance ID on the Cerbo GX
CUSTOM_NAME = "Growatt MIC2000TL-X"
MAX_POWER = 2000              # Rated AC power in Watts (used by Victron UI)
PHASE = "L2"                  # Connected phase: "L1", "L2", or "L3"
POSITION = 0                  # 0 = AC In, 1 = AC Out 1, 2 = AC Out 2

# Timeout in seconds before resetting power to 0 W if no MQTT messages arrive
MESSAGE_TIMEOUT = 120
