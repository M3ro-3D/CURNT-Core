from __future__ import annotations

from typing import Mapping

OUTPUT_OVERVIEW = "overview"
OUTPUT_CURNT = "curnt"
OUTPUT_NOTIFICATION = "notification"
OUTPUT_CHANNELS = (OUTPUT_OVERVIEW, OUTPUT_CURNT, OUTPUT_NOTIFICATION)


def builtin_output_capabilities(definition) -> dict[str, bool]:
    """Capabilities declared by a built-in module definition.

    Existing built-ins keep both visual presentations by default. A future
    built-in can opt out of either visual presentation and can offer the shared
    notification channel with ``supports_notification = True``.
    """
    return {
        OUTPUT_OVERVIEW: bool(getattr(definition, "supports_overview", True)),
        OUTPUT_CURNT: bool(getattr(definition, "supports_curnt", True)),
        OUTPUT_NOTIFICATION: bool(getattr(definition, "supports_notification", False)),
    }


def custom_output_capabilities(manifest) -> dict[str, bool]:
    return {
        OUTPUT_OVERVIEW: bool(getattr(manifest, "overview_layout", ())),
        OUTPUT_CURNT: bool(getattr(manifest, "curnt_layout", ())),
        OUTPUT_NOTIFICATION: getattr(manifest, "notification", None) is not None,
    }


def configured_outputs(config: Mapping[str, object] | None, capabilities: Mapping[str, bool]) -> tuple[str, ...]:
    """Return enabled channels, preserving pre-channel-config behaviour.

    If no explicit ``outputs`` key exists, every offered channel is enabled.
    This keeps installed modules working after upgrade while making future user
    choices explicit once the Display page is saved.
    """
    cfg = config if isinstance(config, Mapping) else {}
    raw = cfg.get("outputs")
    if not isinstance(raw, (list, tuple, set)):
        return tuple(channel for channel in OUTPUT_CHANNELS if bool(capabilities.get(channel)))
    selected = {str(item) for item in raw}
    return tuple(channel for channel in OUTPUT_CHANNELS if bool(capabilities.get(channel)) and channel in selected)


def output_enabled(config: Mapping[str, object] | None, capabilities: Mapping[str, bool], channel: str) -> bool:
    return str(channel) in set(configured_outputs(config, capabilities))
