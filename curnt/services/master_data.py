"""Single HA/Spotify data-source construction path for both editions."""
from pathlib import Path

from curnt.features import home_assistant_enabled
from curnt.services.ha_websocket import HomeAssistantClient, DisabledHomeAssistantClient
from curnt.services.spotify_runtime import MasterStateClient, SpotifyStateSource


def master_state_client(config):
    ha = config.section('home_assistant')
    client = (HomeAssistantClient(str(ha.get('url', '')), str(ha.get('token', '')),
                                  int(ha.get('reconnect_seconds', 10)))
              if home_assistant_enabled(config.data) else DisabledHomeAssistantClient())
    from curnt.services.prusa_runtime import PrusaSource
    private = Path(config.path).parent
    from curnt.services.raumfeld_radio import RadioStateSource
    master = MasterStateClient(client, SpotifyStateSource(private), PrusaSource(private), RadioStateSource(private,client))
    from curnt.services.hue_ambient import HueAmbient
    master._hue_ambient = HueAmbient(private, master)
    return master
