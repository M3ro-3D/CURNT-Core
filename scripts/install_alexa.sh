#!/usr/bin/env bash
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo 'Bitte mit sudo ausführen.'; exit 1; }
python3 -m venv /opt/curnt-alexa/venv
/opt/curnt-alexa/venv/bin/python -m pip install 'AlexaPy==1.40.2'
/opt/curnt-alexa/venv/bin/python -c 'from alexapy import EnrollmentFlow, DeviceCredentials, AlexaAPI, AlexaLogin, TokenManager'
echo 'Alexa-Modul installiert. CURNT-Webinterface neu laden.'
