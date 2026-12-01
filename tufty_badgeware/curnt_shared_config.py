# CURNT Tufty: shared configuration for all four applications.
# Ablage: /curnt_shared_config.py (Stammverzeichnis des Badgeware-Laufwerks).
# WLAN-Zugangsdaten bleiben in Badgeware /secrets.py.
# Download credentials from CURNT > Devices > Tufty > Device.
SERVER_URL = ""  # https://MASTER:8443
TLS_CA_DER_B64 = ""  # Download from the trusted master, never disable verification
API_TOKEN = ""
LANGUAGE = "en"  # en or de; generated from the master language

# Lokale Startwerte; CURNT kann Helligkeit/Rueckseitenbeleuchtung zur Laufzeit setzen.
BRIGHTNESS = 0.5
MUSIC_SERVICE = "Spotify"
CASELIGHTS_ENABLED = False
CASELIGHTS_BRIGHTNESS = 0.12

# Gemeinsamer optionaler PN532-Leser fuer MUSIC REMOTE, ROOM CONTROL und TIMER.
# Erst nach Pruefung des I2C-Bus und der Verkabelung aktivieren.
NFC_ENABLED = False
NFC_I2C_BUS = None

def make_nfc_i2c():
    from machine import I2C
    # Badgeware's default I2C bus uses the Tufty 2350 Qw/ST connector.
    # An explicit bus number is optional for custom hardware.
    if NFC_I2C_BUS is None:
        return I2C()
    return I2C(NFC_I2C_BUS, freq=100000)
