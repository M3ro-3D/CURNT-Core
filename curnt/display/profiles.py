from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PanelProfile:
    id: str
    label: str
    controller: str
    native_width: int
    native_height: int
    default_driver: str
    supports_full_refresh: bool = True
    supports_fast_refresh: bool = False
    supports_partial_refresh: bool = False
    supports_grayscale: bool = False
    driver_ready: bool = True
    full_refresh_after_non_full: int = 1
    first_regular_refresh_full: bool = False
    colors: tuple[str, ...] = ("black", "white")
    minimum_refresh_seconds: int = 180
    default_refresh_seconds: int = 300


@dataclass(frozen=True)
class DisplayProfile:
    id: str
    label: str
    adapter: str
    panel: str
    orientation: str
    driver: str
    native_width: int
    native_height: int
    portrait_width: int
    portrait_height: int
    default_rotation: int
    colors: tuple[str, ...] = ("black", "white")


PANEL_PROFILES = {
    "waveshare_7in5_v2": PanelProfile(
        id="waveshare_7in5_v2",
        label='Waveshare 7.5" V2 – 800×480',
        controller="waveshare_epd7in5_v2",
        native_width=800,
        native_height=480,
        default_driver="curnt.drivers.waveshare_7in5_v2",
        supports_full_refresh=True,
        supports_fast_refresh=True,
        supports_partial_refresh=False,
        driver_ready=True,
        full_refresh_after_non_full=5,
        first_regular_refresh_full=True,
        minimum_refresh_seconds=180,
        default_refresh_seconds=300,
    ),
    "waveshare_7in5b_v1": PanelProfile(
        id="waveshare_7in5b_v1",
        label='Waveshare 7.5" B V1 – 640×384 B/W/Red',
        controller="waveshare_epd7in5bc_v1",
        native_width=640,
        native_height=384,
        default_driver="curnt.drivers.waveshare_7in5b_v1",
        supports_full_refresh=True,
        supports_fast_refresh=False,
        supports_partial_refresh=False,
        driver_ready=True,
        colors=("black", "white", "red"),
        minimum_refresh_seconds=1800,
        default_refresh_seconds=3600,
    ),
    "waveshare_7in5b_v2": PanelProfile(
        id="waveshare_7in5b_v2",
        label='Waveshare 7.5" B V2 – 800×480 B/W/Red',
        controller="waveshare_epd7in5b_v2",
        native_width=800,
        native_height=480,
        default_driver="curnt.drivers.waveshare_7in5b_v2",
        supports_full_refresh=True,
        supports_fast_refresh=True,
        supports_partial_refresh=False,
        supports_grayscale=False,
        driver_ready=True,
        full_refresh_after_non_full=5,
        first_regular_refresh_full=True,
        colors=("black", "white", "red"),
        minimum_refresh_seconds=1800,
        default_refresh_seconds=3600,
    ),
    "waveshare_7in5b_v3_bwr": PanelProfile(
        id="waveshare_7in5b_v3_bwr",
        label='Waveshare 7.5" B V3 BWR – 800×480 B/W/Red',
        controller="waveshare_epd7in5b_v3_bwr",
        native_width=800,
        native_height=480,
        default_driver="curnt.drivers.waveshare_7in5b_v2",
        supports_full_refresh=True,
        supports_fast_refresh=False,
        supports_partial_refresh=False,
        supports_grayscale=False,
        driver_ready=False,
        full_refresh_after_non_full=1,
        first_regular_refresh_full=True,
        colors=("black", "white", "red"),
        minimum_refresh_seconds=1800,
        default_refresh_seconds=3600,
    ),
    "gooddisplay_gdey075t7": PanelProfile(
        id="gooddisplay_gdey075t7",
        label='Good Display GDEY075T7 – 800×480',
        controller="UC8179",
        native_width=800,
        native_height=480,
        default_driver="curnt.drivers.gdey075t7",
        supports_fast_refresh=True,
        supports_partial_refresh=True,
        supports_grayscale=True,
        driver_ready=True,
        full_refresh_after_non_full=5,
        minimum_refresh_seconds=30,
        default_refresh_seconds=300,
    ),
}



def resolve_display_profile(config: dict[str, object]) -> DisplayProfile:
    adapter = str(config.get("adapter", "waveshare_universal_raw_panel_hat"))
    panel_id = str(config.get("panel", "waveshare_7in5_v2")).strip() or "waveshare_7in5_v2"
    orientation = str(config.get("orientation", "portrait")).strip() or "portrait"
    panel = PANEL_PROFILES.get(panel_id, PANEL_PROFILES["waveshare_7in5_v2"])
    profile_id = f"{panel.id}_{orientation}"
    rotation = 90 if orientation == "portrait" else 0
    width, height = ((panel.native_height, panel.native_width) if orientation == "portrait" else (panel.native_width, panel.native_height))
    return DisplayProfile(
        id=profile_id,
        label=f"{panel.label} – {'Hochformat' if orientation == 'portrait' else 'Querformat'}",
        adapter=adapter,
        panel=panel.id,
        orientation=orientation,
        driver=panel.default_driver,
        native_width=panel.native_width,
        native_height=panel.native_height,
        portrait_width=width,
        portrait_height=height,
        default_rotation=rotation,
        colors=panel.colors,
    )
