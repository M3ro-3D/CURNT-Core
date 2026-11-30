#!/usr/bin/env python3
from pathlib import Path
import tempfile
from curnt.esp_firmware_catalog import firmware_target_key, stage, target_for

waveshare = {
    "system": {"platform": "esp32", "ota_transport": "stream-v1"},
    "display": {"panel": "waveshare_7in5_v2", "adapter": "waveshare_epaper_esp32_driver_board"},
}
ee04 = {
    "system": {"platform": "esp32", "architecture": "esp32s3", "firmware_target": "seeed_ee04_esp32s3", "ota_transport": "stream-v1"},
    "display": {"panel": "waveshare_7in5_v2", "adapter": "seeed_ee04"},
}
# Same display panel, different OTA compatibility targets.
assert firmware_target_key(waveshare, "0.6.13rc3-esp46-esp32") == "waveshare_esp32"
assert firmware_target_key(ee04, "0.6.13rc3-esp49-ee04-esp32s3") == "seeed_ee04_esp32s3"
# Deployed esp49 is safe even before an explicit firmware_target capability exists.
legacy_ee04 = {"system": {"platform": "esp32"}, "display": {"panel": "waveshare_7in5_v2"}}
assert firmware_target_key(legacy_ee04, "0.6.13rc3-esp49-ee04-esp32s3") == "seeed_ee04_esp32s3"
# Unknown S3 must fail closed rather than inherit the classic ESP32 image.
unknown_s3 = {"system": {"platform": "esp32", "architecture": "esp32s3"}, "display": {"panel": "waveshare_7in5_v2"}}
assert firmware_target_key(unknown_s3, "custom") == ""
with tempfile.TemporaryDirectory() as td:
    root=Path(td)
    ws=stage(root, profile="waveshare_esp32", version="0.6.13rc3-esp46-esp32", firmware=b"classic")
    s3=stage(root, profile="seeed_ee04_esp32s3", version="0.6.13rc3-esp50-ee04-esp32s3", firmware=b"s3")
    assert target_for(root, firmware_target_key(waveshare, "0.6.13rc3-esp46-esp32"))["sha256"] == ws["sha256"]
    assert target_for(root, firmware_target_key(ee04, "0.6.13rc3-esp49-ee04-esp32s3"))["sha256"] == s3["sha256"]
    # A legacy panel-keyed artifact is deliberately not selected for either target.
    stage(root, profile="waveshare_7in5_v2", version="wrong", firmware=b"wrong-chip")
    assert target_for(root, firmware_target_key(ee04, "0.6.13rc3-esp49-ee04-esp32s3"))["version"].endswith("ee04-esp32s3")
print("rc25 ESP OTA target contract: OK")
