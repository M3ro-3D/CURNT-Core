from __future__ import annotations

from curnt.gen2.capabilities import NodeCapabilities
from curnt.lighting.artwork import spotify_palette
import logging
import threading
import time
from datetime import datetime

from curnt.content_renderer import RenderServices, render_image
from curnt.gen2.transport import Authority, MasterNodeClient, TransportBusy, TransportUnavailable
from curnt.module_sdk.config_store import load_module_configs
from curnt.presentation_runtime import select_runtime_presentation
from curnt.evaluation_context import EvaluationContext
from curnt.services.football_logos import load_football_logo
from curnt.display.refresh import wall_slot_id
from curnt.time_windows import night_window_status
from curnt.refresh_policy import night_presentation_transition
from curnt.lighting.intents import (
    ha_baseline_intent, night_blackout_intent,
    notification_intent, off_intent, overview_event_intent, presentation_effect_intent,
    resolve_lighting_intents, temporary_intent,
)
from curnt.desired_frames import DesiredFrame
from curnt.display.visible_area import apply_visible_area
from curnt.dependency_index import display_state_entity_ids

LOG = logging.getLogger(__name__)
_QUEUE_INIT_LOCK = threading.Lock()



class RemoteOutputMixin:
    """Generation-2 remote output adapter.

    Presentation/rendering is shared with local/preview.  This module only turns
    the newest desired bitmap/LED program into idempotent node conversations.
    No reachability polling, metadata sync or hardware configuration lives here.
    """

    def _cancel_remote_resync_retry(self, device_id: str) -> None:
        timers = getattr(self, "_multi_resync_retry_timers", {})
        timer = timers.pop(str(device_id), None)
        if timer is not None:
            try:
                timer.cancel()
            except Exception:
                pass
        getattr(self, "_multi_resync_retry_attempts", {}).pop(str(device_id), None)

    def _schedule_remote_resync_retry(self, device_id: str) -> None:
        """Retry the latest authoritative state after a transient transport failure.

        This is conversation recovery, not reachability polling: a failed boot/
        reconnect sync or an explicit node-busy response creates the timer, and
        a confirmed frame cancels it.
        """
        device_id = str(device_id)
        if not callable(getattr(self, "_request_remote_render", None)):
            return
        timers = getattr(self, "_multi_resync_retry_timers", None)
        if timers is None:
            timers = self._multi_resync_retry_timers = {}
        existing = timers.get(device_id)
        if existing is not None and existing.is_alive():
            return

        attempts = getattr(self, "_multi_resync_retry_attempts", None)
        if attempts is None:
            attempts = self._multi_resync_retry_attempts = {}
        attempt = int(attempts.get(device_id, 0)) + 1
        attempts[device_id] = attempt
        delay = min(30.0, 2.0 * (2 ** min(attempt - 1, 4)))

        def wake() -> None:
            current = getattr(self, "_multi_resync_retry_timers", {})
            if current.get(device_id) is timer:
                current.pop(device_id, None)
            LOG.info("CURNT %s Boot-/Reconnect-Sollzustand: Retry %s.", device_id, attempt)
            self._request_remote_render(device_id, reason="resync_retry", now=datetime.now(self.tz))

        timer = threading.Timer(delay, wake)
        timer.daemon = True
        timers[device_id] = timer
        timer.start()

    def _remote_runtime_kind(self, target, states: dict, now: datetime) -> str:
        override = None
        entry = getattr(self, "_multi_remote_overrides", {}).get(target.device_id)
        if entry:
            value, expires = entry
            if time.time() < expires:
                override = value
            else:
                self._multi_remote_overrides.pop(target.device_id, None)
        # Lighting follows the presentation that was actually rendered for the
        # device. This is intentionally not a second presentation election: a
        # long-lived PresentationRequest (Spotify has no expiry of its own) must
        # not keep owning the LEDs after the e-paper has already changed away.
        rendered_kinds = getattr(self, "_multi_rendered_runtime_kinds", {})
        rendered_kind = str(rendered_kinds.get(target.device_id, "")).strip()
        if rendered_kind:
            return rendered_kind
        controllers = getattr(self, "_multi_presentations", None)
        if controllers is None:
            controllers = self._multi_presentations = {}
        controller = controllers.get(target.device_id)
        if controller is None:
            from curnt.modules.presentation import PresentationController
            controller = controllers[target.device_id] = PresentationController()
        registry = getattr(self, "_custom_module_registry", None)
        manifests = tuple(registry.list_cached()) if registry is not None else ()
        configs = load_module_configs(target.config)
        ha_client = getattr(self, "ha", None)
        ha_available = bool(ha_client.is_available()) if ha_client is not None and hasattr(ha_client, "is_available") else True
        selection, runtime_view = select_runtime_presentation(
            target.config, states, now=now, controller=controller,
            ha_available=ha_available, notification=getattr(self, "_notification", None),
            override=override, custom_manifests=manifests, custom_configs=configs,
        )
        return selection.request.kind if selection else runtime_view

    def _remote_lighting_command(self, target, states: dict, now: datetime) -> dict:
        # The per-display night switch is authoritative for normal runtime LED
        # ownership. It intentionally precedes temporary/presentation effects.
        # Explicit hardware diagnostics bypass this resolver and remain usable.
        night_intent = night_blackout_intent(target.config, now)
        if night_intent is not None:
            return dict(night_intent.command)
        overrides = getattr(self, "_multi_remote_light_overrides", {})
        entry = overrides.get(target.device_id) if isinstance(overrides, dict) else None
        if isinstance(entry, dict):
            if time.monotonic() < float(entry.get("until", 0.0) or 0.0):
                command = dict(entry.get("command", {}))
                command["_sync_key"] = {"temporary_light": str(entry.get("token", ""))}
                return dict(temporary_intent(command).command)
            overrides.pop(target.device_id, None)
        mesh_command = self._active_meshcore_lighting(target.device_id, target.config) if hasattr(self, "_active_meshcore_lighting") else None
        if mesh_command:
            return mesh_command
        cfg = dict(target.config.get("backlight", {}))
        lighting_caps = NodeCapabilities.from_raw(target.capabilities).lighting
        if not lighting_caps.present:
            return {"command": "off"}
        if not bool(cfg.get("enabled", True)):
            return {"command": "off"}

        kind = lighting_caps.type or "none"
        brightness = float(cfg.get("logical_brightness", cfg.get("report_brightness", 40)) or 40)
        runtime_kind = self._remote_runtime_kind(target, states, now)
        if runtime_kind.startswith("custom_module:"):
            module_id = runtime_kind.split(":", 1)[1]
            registry = getattr(self, "_custom_module_registry", None)
            manifest = registry.get_cached(module_id) if registry is not None else None
            effect_name = str(getattr(manifest, "led_effect", "") or "").strip() if manifest is not None else ""
            if effect_name:
                return dict(presentation_effect_intent(
                    {"command": "effect", "name": effect_name, "brightness": brightness},
                    owner="custom_module",
                ).command)

        from curnt.services.music_display_state import project
        states=project(target.config,states)
        entities = dict(target.config.get("entities", {}))
        entity_id = str(entities.get("spotify_entity", entities.get("spotify", "")))
        spotify_entity = states.get(entity_id)
        if (runtime_kind == "spotify" and spotify_entity is not None and spotify_entity.state=="playing"
                and spotify_entity.attributes.get('audio_source')=='radio' and kind in {'ws2812','sk6812'}):
            try:artwork=spotify_palette(self,spotify_entity)
            except (OSError,ValueError,RuntimeError):artwork=None
            if artwork:
                _,rgb=artwork
                colour=[int(v) for v in rgb]+[0]
                key='radio-ambient|'+str(spotify_entity.attributes.get('entity_picture') or '')+'|'+str(brightness)+'|'+','.join(map(str,colour))
                return {'command':'solid','color':colour,'brightness':brightness,
                        'presentation_key':key,'_sync_key':key}
            # Temporary artwork failure is not a playback stop. Preserve the
            # previously applied lighting until the logo or cover is ready.
            return {'_defer':True,'_sync_key':'radio-artwork-pending'}
        if runtime_kind == "spotify" and spotify_entity is not None and str(spotify_entity.state).lower() == "playing" and spotify_entity.attributes.get("audio_source")!="radio":
            attrs = spotify_entity.attributes
            try:
                duration = float(attrs.get("media_duration", 0) or 0)
                position = float(attrs.get("media_position", 0) or 0)
                updated = str(attrs.get("media_position_updated_at", "")).strip()
                if str(spotify_entity.state).lower() == "playing" and updated:
                    try:
                        when = datetime.fromisoformat(updated.replace("Z", "+00:00"))
                        position += max(0.0, (now - when.astimezone(now.tzinfo)).total_seconds())
                    except Exception:
                        pass
            except Exception:
                duration = 0.0
                position = 0.0
            track_identity = str(
                attrs.get("media_content_id")
                or attrs.get("media_track_id")
                or attrs.get("media_title")
                or ""
            ).strip()
            artist_identity = str(attrs.get("media_artist", "")).strip()
            album_identity = str(attrs.get("media_album_name", "")).strip()
            picture_identity = str(attrs.get("entity_picture", "")).strip()
            artwork_state = getattr(self, "_multi_spotify_artwork_state", None)
            if artwork_state is None:
                artwork_state = self._multi_spotify_artwork_state = {}
            previous_artwork = artwork_state.get(target.device_id, {})
            if (previous_artwork and track_identity and track_identity != previous_artwork.get("track")
                    and album_identity != previous_artwork.get("album")
                    and picture_identity and picture_identity == previous_artwork.get("picture")):
                # HA has announced the new track/album before the artwork proxy
                # changed. Keep the old *complete* LED state until the matching
                # cover arrives instead of flashing an intermediate palette.
                return {"_defer": True, "_sync_key": "spotify-artwork-pending|" + track_identity}

            if duration <= 0:
                return {"_defer": True, "_sync_key": "spotify-timeline-pending|" + track_identity}
            # Retain the previous ambient frame until the matching new artwork
            # is ready; the node will perform a local colour crossfade.
            try:
                artwork = spotify_palette(self, spotify_entity)
                if artwork is None:
                    return {"_defer": True, "_sync_key": "spotify-artwork-pending|" + track_identity}
                colours, rgb = artwork
                palette = [[int(r), int(g), int(b), 0] for r, g, b in colours]
                primary = [int(rgb[0]), int(rgb[1]), int(rgb[2]), 0]
            except Exception:
                LOG.debug("Spotify-LED-Palette noch nicht bereit", exc_info=True)
                return {"_defer": True, "_sync_key": "spotify-palette-pending|" + track_identity}
            if duration <= 0:
                return {"_defer": True, "_sync_key": "spotify-timeline-pending|" + track_identity}
            artwork_state[target.device_id] = {"track": track_identity, "album": album_identity, "picture": picture_identity}
            timeline_key = "|".join((track_identity, artist_identity, f"{duration:.3f}", ",".join(str(v) for colour in palette for v in colour), f"{brightness:.3f}"))
            drift = (str(dict(target.config.get("display_design", {})).get("mode", "overview")).lower() == "curnt"
                     and kind in {"ws2812", "sk6812"}
                     and dict(target.config.get("spotify", {})).get("ambient_drift") is True)
            timeline_key += "|drift" if drift else ""
            return {
                "command": "timed_progress",
                "duration_seconds": duration,
                "position_seconds": max(0.0, min(duration, position)),
                "ambient_color": primary,
                "ambient_palette": palette,
                "ambient_segments": ["right", "top", "left"],
                "progress_segment": "bottom",
                # RGBW strips use the dedicated white die for progress. This
                # keeps the seven progress LEDs visibly distinct from the RGB
                # cover ambience and avoids spending current on four channels
                # to produce the same white indicator.
                "progress_color": [0, 0, 0, 255] if kind == "sk6812" else [255, 255, 255, 0],
                "progress_mode": "center_out",
                "brightness_steps": [25, 50, 75, 100],
                "fade_in_seconds": 0.0,
                "fade_out_seconds": 0.0,
                "crossfade_seconds": 5.0,
                "ambient_drift": drift,
                "brightness": brightness,
                "timeline_key": timeline_key,
                "_sync_key": "timed_progress|" + timeline_key,
            }

        # Notifications may explicitly own a temporary semantic solid state.
        # Morning/evening presentations never switch lighting by wall clock.
        # Lower-priority semantic owners are now arbitrated by one transport-neutral
        # resolver.  The precedence is unchanged: notification > Overview event >
        # HA baseline > off.  Higher presentation/temporary/night owners returned
        # above intentionally keep their existing atomic lifecycle.
        night_active = night_window_status(target.config, now).active
        current_notice = getattr(self, "_notification", None)
        rendered_keys = getattr(self, "_multi_rendered_presentation_keys", {})
        rendered_key = str(rendered_keys.get(target.device_id, "") or "")
        meshcore_notice = bool(
            runtime_kind == "notification"
            and (
                rendered_key.startswith("meshcore-curnt:")
                or (
                    current_notice is not None
                    and str(getattr(current_notice, "module_id", "") or "") == "meshcoretastic"
                    and str(getattr(current_notice, "key", "") or "").startswith("meshcore-curnt:")
                )
            )
        )
        # A focused MeshCore presentation owns the LEDs even when no explicit
        # channel/DM light rule is configured.  In that case its desired state
        # is OFF, not "no opinion": otherwise Overview-event or HA-baseline
        # owners can re-acquire the strip on a later lighting-only sync.
        if meshcore_notice:
            return {"command": "off", "_sync_key": "meshcore-focused-off"}

        decision = resolve_lighting_intents(
            notification_intent(target.config) if runtime_kind == "notification" and not meshcore_notice else None,
            overview_event_intent(
                target.config, states, now,
                night_active=night_active,
                baseline_brightness=self._ha_light_activation_brightness(target, states),
            ),
            ha_baseline_intent(target.config, self._ha_light_brightness(target, states)),
            off_intent(),
        )
        command = dict(decision.command)
        if (command.get("command") == "off" and spotify_entity is not None
                and str(spotify_entity.state).lower() in {"paused", "idle", "off", "stopped", "standby"}
                and (runtime_kind == "spotify" or target.device_id in getattr(self, "_multi_spotify_artwork_state", {}))):
            command["fade_seconds"] = 2.0
        return command

    def _push_multi_nodes(
        self,
        image,
        *,
        states: dict | None = None,
        current_view: str = "day",
        selected_kind: str = "day",
        now: datetime | None = None,
        device_ids: set[str] | None = None,
        triggered: bool = False,
        resync: bool = False,
        trigger_reason: str = "",
        preserve_event: bool = False,
        selected_targets=None,
    ) -> None:
        manager = getattr(self, "_display_manager", None)
        store = getattr(self, "_gen2_store", None)
        if manager is None or store is None:
            return
        if selected_targets is not None:
            targets = list(selected_targets)
        else:
            try:
                targets = manager.remote_targets(include_unreachable=resync)
            except TypeError:
                targets = manager.remote_targets()
        if device_ids is not None:
            wanted = {str(value) for value in device_ids}
            targets = [target for target in targets if target.device_id in wanted]
        if not targets:
            return
        state_map = states or {}
        current_time = now or datetime.now(self.tz)

        def process(target, request: dict) -> None:
            _wake_process_started = time.monotonic()
            if str(request.get("trigger_reason", "")) in {"hello", "hello_resync", "night_start", "night_end"}:
                LOG.info("ESP-WAKE %s worker_start reason=%s", target.device_id, str(request.get("trigger_reason", "")))
                try:
                    from curnt.wake_barrier import phase as _wake_phase
                    _wake_phase(store.private_dir, target.device_id, "presentation_evaluation_start", reason=str(request.get("trigger_reason", "")))
                except Exception:
                    LOG.debug("Wake-Barrier-Diagnose worker fehlgeschlagen", exc_info=True)
            # Remote rendering consumes the newest relevant HA state directly.
            # Do not carry/copy the master's complete HA registry through the
            # pending queue merely because one display needs a handful of
            # entities.  Event routing has already decided *why* this display
            # must be evaluated; rendering intentionally uses latest-wins state.
            registry = getattr(self, "_custom_module_registry", None)
            manifests_for_state = tuple(registry.list_cached()) if registry is not None else ()
            required_ids = display_state_entity_ids(target.config, manifests_for_state)
            ha_client = getattr(self, "ha", None)
            if ha_client is not None and hasattr(ha_client, "snapshot"):
                state_map = ha_client.snapshot(required_ids)
            else:
                source_states = request.get("states", {}) or {}
                state_map = {entity_id: source_states[entity_id] for entity_id in required_ids if entity_id in source_states}
            current_time = request["now"]
            triggered = bool(request["triggered"])
            resync = bool(request["resync"])
            trigger_reason = str(request.get("trigger_reason", "") or "")
            cluster = store.load_cluster()
            identity = store.node_identity()
            if cluster is None or identity is None or cluster.active_master_id != identity.device_id:
                return
            member = cluster.members.get(target.device_id)
            if member is None or not member.secret:
                return
            if member.reachable == "unreachable" and not resync:
                return

            preview_deadline = float(getattr(self, "_multi_remote_preview_until", {}).get(target.device_id, 0.0) or 0.0)
            preview_interrupt = trigger_reason in {"state_event", "warning", "notification"}
            if preview_deadline > time.time() and not resync:
                if preview_interrupt:
                    # A manual preview is temporary presentation, never a second
                    # source of truth. Real presentation events may supersede it
                    # immediately; clear the master-side lifecycle so the new
                    # authoritative frame carries no stale transient generation.
                    getattr(self, "_multi_remote_preview_until", {}).pop(target.device_id, None)
                    getattr(self, "_multi_remote_transient_seconds", {}).pop(target.device_id, None)
                    getattr(self, "_multi_remote_transient_generations", {}).pop(target.device_id, None)
                    LOG.info("Manuelle Vorschau auf %s durch %s beendet.", target.device_id, trigger_reason)
                else:
                    # Ordinary cadence/tick work must not overwrite the preview.
                    # The node-owned lifetime expires from actual Apply onward
                    # and then requests the authoritative normal state.
                    return

            panel = NodeCapabilities.from_raw(target.capabilities).display.panel or "waveshare_7in5_v2"
            design = str(dict(target.config.get("display_design", {})).get("mode", "overview")).strip().lower()
            override = self._multi_remote_overrides.get(target.device_id)
            forced_module = None
            override_kind = None
            active_override = ""
            if override:
                override_view, expires = override
                if time.time() < expires:
                    active_override = str(override_view)
                    if override_view.startswith("module_preview:"):
                        forced_module = override_view.split(":", 1)[1]
                    elif design == "curnt" and str(override_view) in {"public_transport", "spotify", "weather", "printer", "football"}:
                        # A CURNT touch target is an explicit manual module choice,
                        # not merely another candidate for normal relevance logic.
                        forced_module = str(override_view)
                    else:
                        override_kind = override_view
                else:
                    self._multi_remote_overrides.pop(target.device_id, None)

            controllers = getattr(self, "_multi_presentations", None)
            if controllers is None:
                controllers = self._multi_presentations = {}
            controller = controllers.get(target.device_id)
            if controller is None:
                from curnt.modules.presentation import PresentationController
                controller = controllers[target.device_id] = PresentationController()
            custom_registry = getattr(self, "_custom_module_registry", None)
            manifests = tuple(custom_registry.list_cached()) if custom_registry is not None else ()
            manifest_map = {item.id: item for item in manifests}
            custom_configs = load_module_configs(target.config)
            evaluation = EvaluationContext.for_frame(
                target.config, state_map, now=current_time,
                custom_manifests=manifests, custom_configs=custom_configs,
            )
            runtime_catalog = evaluation.modules
            ha_client = getattr(self, "ha", None)
            ha_available = bool(ha_client.is_available()) if ha_client is not None and hasattr(ha_client, "is_available") else True
            selection, runtime_view = select_runtime_presentation(
                target.config, state_map, now=current_time, controller=controller,
                ha_available=ha_available, notification=getattr(self, "_notification", None),
                override=override_kind, custom_manifests=manifests,
                custom_configs=custom_configs, runtime_catalog=runtime_catalog,
            )
            runtime_kind = selection.request.kind if selection else runtime_view
            try:
                from curnt.wake_barrier import phase as _wake_phase
                _wake_phase(store.private_dir, target.device_id, "presentation_evaluation_end", runtime_kind=str(runtime_kind), runtime_view=str(runtime_view))
            except Exception:
                LOG.debug("Wake-Barrier-Diagnose presentation fehlgeschlagen", exc_info=True)

            # Module-owned cadence: the generic remote adapter only asks the
            # active module for its contract. It never contains Spotify/football/
            # printer-specific scheduling knowledge.
            module_cadence_minutes = None
            if design == "curnt":
                from curnt.module_policy import effective_refresh_policy
                if runtime_kind.startswith("custom_module:"):
                    custom_id = runtime_kind.split(":", 1)[1]
                    manifest = manifest_map.get(custom_id)
                    if manifest is not None:
                        policy = effective_refresh_policy(
                            target.config, runtime_kind, fallback=5, manifest=manifest,
                            custom_config=custom_configs.get(custom_id, {}), technical_only=True,
                        )
                        module_cadence_minutes = policy.cadence_minutes
                else:
                    policy = effective_refresh_policy(target.config, runtime_kind, fallback=5, technical_only=True)
                    module_cadence_minutes = policy.cadence_minutes

            cadence_due = False
            cadence_key = None
            cadence_slot = None
            if module_cadence_minutes is not None:
                try:
                    cadence_seconds = max(60, int(module_cadence_minutes) * 60)
                    cadence_slot = wall_slot_id(current_time, cadence_seconds)
                    cadence_slots = getattr(self, "_multi_module_cadence_slots", None)
                    if cadence_slots is None:
                        cadence_slots = self._multi_module_cadence_slots = {}
                    cadence_key = (target.device_id, runtime_kind)
                    previous_cadence_slot = cadence_slots.get(cadence_key)
                    if previous_cadence_slot is None:
                        cadence_slots[cadence_key] = cadence_slot
                    elif cadence_slot != previous_cadence_slot:
                        # Do not consume a module cadence before its desired
                        # state has actually been accepted (or proven pixel-
                        # identical). A busy/offline node must be eligible for
                        # retry on the next runtime pass instead of silently
                        # losing the whole three-minute slot.
                        cadence_due = True
                except (TypeError, ValueError):
                    module_cadence_minutes = None

            rendered_kinds = getattr(self, "_multi_rendered_runtime_kinds", None)
            if rendered_kinds is None:
                rendered_kinds = self._multi_rendered_runtime_kinds = {}
            rendered_keys = getattr(self, "_multi_rendered_presentation_keys", None)
            if rendered_keys is None:
                rendered_keys = self._multi_rendered_presentation_keys = {}
            current_notice = getattr(self, "_notification", None)
            presentation_identity = str(runtime_kind)
            if (runtime_kind == "notification" and current_notice is not None
                    and str(getattr(current_notice, "module_id", "") or "") == "meshcoretastic"
                    and str(getattr(current_notice, "key", "") or "").startswith("meshcore-curnt:")):
                presentation_identity = str(getattr(current_notice, "key", ""))
            effective_view = manager.view_for(target, current_time) if forced_module else runtime_view
            manual_urgent = override_kind is not None or forced_module is not None
            trigger_urgent = bool(triggered and design == "curnt")
            transition_urgent = trigger_reason in {"warning", "warning_return", "notification_cleared", "boot", "override_expired", "frame_expired"}
            # For pull nodes keep desired truth separate from the physically
            # accepted presentation used by lighting. Sleeping nodes retain
            # their own wake/refresh authority.
            power_caps = dict(member.capabilities.get("power", {})) if isinstance(member.capabilities, dict) and isinstance(member.capabilities.get("power", {}), dict) else {}
            battery_pull_mode = bool(power_caps.get("battery_operation", False)) and bool(power_caps.get("deep_sleep_enabled", False))
            pull_kinds = getattr(self, "_multi_pull_desired_kinds", None)
            if pull_kinds is None:
                pull_kinds = self._multi_pull_desired_kinds = {}
            previous_kind = (pull_kinds if battery_pull_mode else rendered_kinds).get(target.device_id)
            night_transition_due = design == "curnt" and night_presentation_transition(previous_kind, runtime_kind)
            urgent = manual_urgent or trigger_urgent or transition_urgent or cadence_due or night_transition_due
            hardware_override_reasons = {"warning", "warning_return", "notification_cleared", "input", "input_noop"}
            hardware_override = trigger_reason in hardware_override_reasons
            # Keep wire concerns independent even where the current product rules
            # intentionally choose both for the same event classes.
            # Event-triggered presentation may also replace an active temporary
            # preview on ESP nodes. Priority controls lease arbitration only; it
            # does not bypass the node-owned physical refresh minimum.
            frame_priority = "urgent" if (trigger_reason in hardware_override_reasons or preview_interrupt) else "normal"

            # One shared scheduler owns all Overview recomputation clocks for
            # local and remote displays. Physical refresh safety remains entirely
            # outside this decision and is enforced by the output/node layer.
            overview_event_due = bool(design != "curnt" and triggered and trigger_reason == "overview_event")
            overview_decision = None
            if design != "curnt":
                overview_decision = self._overview_scheduler.evaluate_tick(
                    str(target.device_id), target.config, panel, current_time, runtime_view, state_map
                )

            if not resync and not urgent and not overview_event_due and not (overview_decision and overview_decision.should_recompute):
                return

            def release_year(entity):
                if entity.entity_id == "curnt.spotify_direct":
                    return str(entity.attributes.get("spotify_release_year") or "na")
                from curnt.services.release_year import get_release_year_nonblocking
                spotify_cfg = dict(target.config.get("spotify", {}))
                return get_release_year_nonblocking(
                    str(entity.attributes.get("media_artist") or ""),
                    str(entity.attributes.get("media_title") or ""),
                    str(spotify_cfg.get("discogs_token", "")),
                    str(entity.attributes.get("media_album_name") or ""),
                )

            transient_seconds = 0
            transient_generation = ""
            if override and active_override and runtime_kind not in {"notification", "system"}:
                transient_seconds = max(
                    0,
                    int(getattr(self, "_multi_remote_transient_seconds", {}).get(target.device_id, 0) or 0),
                )
                transient_generation = str(
                    getattr(self, "_multi_remote_transient_generations", {}).get(target.device_id, "") or ""
                )

            input_cfg = dict(target.config.get("input", {}))
            action_map = input_cfg.get("actions", {})
            configured_action = False
            if isinstance(action_map, dict):
                for per_input in action_map.values():
                    if not isinstance(per_input, dict):
                        continue
                    if any(str(value).strip() not in {"", "none"} for value in per_input.values()):
                        configured_action = True
                        break
            curnt_cfg = dict(target.config.get("curnt_mode", {}))
            curnt_actions = {
                str(curnt_cfg.get("left_action", "")).strip(),
                str(curnt_cfg.get("right_action", "")).strip(),
            } - {""}
            curnt_choice = bool(curnt_actions)
            if runtime_kind == "notification":
                input_enabled = configured_action
            elif active_override:
                input_enabled = False
            elif design == "curnt":
                input_enabled = curnt_choice
            else:
                input_enabled = configured_action

            system_notice = self._home_assistant_offline_notification(current_time) if runtime_kind == "system" else None
            remote_entities = dict(target.config.get("entities", {}))
            weather_forecast_entity = str(remote_entities.get("weather_forecast", "")).strip()
            weather_hourly_forecast = (
                tuple(self.ha.cached_hourly_forecast(weather_forecast_entity) or ())
                if weather_forecast_entity and runtime_catalog.builtin_visual_eligible("weather")
                and (runtime_kind in {"weather", "ventilation", "morning", "day", "evening", "overview"} or forced_module == "weather") else ()
            )
            # Renderer input is read-only; no full recursive config copy is
            # required for every remote frame. Target.config itself is already
            # an isolated effective DisplayContext.
            # The measured voltage and the original Node estimate remain Node-
            # owned. The Master may display a clearly versioned EE04 reference
            # estimate without modifying the member's authenticated telemetry.
            battery_percent = None
            battery_operation = (
                bool(dict(member.capabilities.get("power", {})).get("battery_operation", False))
                if isinstance(member.capabilities, dict) and isinstance(member.capabilities.get("power", {}), dict)
                else False
            )
            if battery_operation:
                battery_stats = dict(getattr(member, "battery_stats", {}) or {})
                from curnt.battery_calibration import display_estimate
                battery_percent, _battery_curve = display_estimate(battery_stats)

            try:
                from curnt.wake_barrier import phase as _wake_phase
                _wake_phase(store.private_dir, target.device_id, "waiting_for_render", runtime_kind=str(runtime_kind), effective_view=str(effective_view))
            except Exception:
                LOG.debug("Wake-Barrier-Diagnose render-start fehlgeschlagen", exc_info=True)

            frame = render_image(
                target.config,
                state_map,
                kind=runtime_kind,
                view=effective_view,
                now=current_time,
                force_module=forced_module,

                current_notification=getattr(self, "_notification", None),
                system_notification=system_notice,
                services=RenderServices(
                    spotify_cover=self._spotify_cover,
                    spotify_release_year=release_year,
                    football_logo_loader=load_football_logo,
                    custom_manifests=manifest_map,
                    custom_configs=custom_configs,
                    active_override=active_override,
                    weather_hourly_forecast=weather_hourly_forecast,
                    evaluation_context=evaluation,
                    battery_percent=battery_percent,
                ),
            )
            frame = apply_visible_area(frame, target.config)
            desired = DesiredFrame.build(
                frame,
                target_config=target.config,
                now=current_time,
                transient_seconds=transient_seconds,
                transient_generation=transient_generation,
                hardware_override=hardware_override,
                frame_priority=frame_priority,
                input_enabled=input_enabled,
                display_mode=design,
            )
            if battery_pull_mode and trigger_reason in {"hello", "hello_resync", "night_start", "night_end"}:
                LOG.info(
                    "ESP-WAKE %s render_finished reason=%s frame=%s render_ms=%.1f",
                    target.device_id, trigger_reason, desired.frame_id, (time.monotonic() - _wake_process_started) * 1000.0,
                )

            # Battery-node lifecycle diagnostics: capture why the master replaced
            # the one desired-frame slot. This is deliberately observational; it
            # does not suppress HELLO, Presentation, refresh-gate or render_pending
            # paths. The previous durable cache is read before latest-wins overwrite.
            previous_frame_id = ""
            desired_path = store.private_dir / "desired_frames" / f"{target.device_id}.json"
            try:
                import json as _json
                previous_payload = _json.loads(desired_path.read_text(encoding="utf-8"))
                if isinstance(previous_payload, dict):
                    previous_frame_id = str(previous_payload.get("frame_id", "") or "")
            except (FileNotFoundError, OSError, ValueError, TypeError):
                previous_frame_id = ""
            if battery_pull_mode and (previous_frame_id != desired.frame_id or trigger_reason in {"hello", "hello_resync", "night_start", "night_end"}):
                try:
                    from curnt.node_diagnostics import load as _load_node_diag, record_event as _record_node_diag
                    _boot = dict(_load_node_diag(store.private_dir, target.device_id).get("boot", {}) or {})
                    _record_node_diag(
                        store.private_dir, target.device_id, "master", "desired_frame",
                        "changed" if previous_frame_id != desired.frame_id else "unchanged",
                        trigger_reason=trigger_reason or "runtime",
                        previous_frame_id=previous_frame_id,
                        desired_frame_id=desired.frame_id,
                        runtime_kind=runtime_kind,
                        effective_view=effective_view,
                        forced_module=forced_module or "",
                        active_override=active_override,
                        display_mode=design,
                        transient_generation=transient_generation,
                        transient_seconds=transient_seconds,
                        night_mode_active=desired.night_mode_active,
                        resync=bool(resync),
                        boot_id=str(_boot.get("boot_id", "") or ""),
                    )
                except Exception:
                    LOG.exception("Battery-Lifecycle-Diagnose für %s konnte nicht gespeichert werden.", target.device_id)

            # The desired-frame cache is the single pull-node truth and is
            # updated for every accepted master evaluation, even when pixels are
            # identical and no push transport is necessary.
            desired.cache(store, target.device_id)
            try:
                from curnt.wake_barrier import phase as _wake_phase
                _wake_phase(store.private_dir, target.device_id, "desired_committed", frame_id=str(desired.frame_id), unchanged=bool(previous_frame_id == desired.frame_id))
            except Exception:
                LOG.debug("Wake-Barrier-Diagnose desired-commit fehlgeschlagen", exc_info=True)
            if battery_pull_mode and trigger_reason in {"hello", "hello_resync", "night_start", "night_end"}:
                LOG.info(
                    "ESP-WAKE %s desired_committed reason=%s frame=%s total_ms=%.1f",
                    target.device_id, trigger_reason, desired.frame_id, (time.monotonic() - _wake_process_started) * 1000.0,
                )
            frame_state = self._remote_desired_frames
            force_transport = trigger_reason == "input_noop"
            if not resync and not force_transport and frame_state.matches(target.device_id, desired):
                # Pixel-identical + lifecycle-identical means there is genuinely
                # nothing to send. If only transient metadata changed, send the
                # same bitmap so the node can update its local lifecycle without
                # a physical E-Paper refresh.
                if overview_decision is not None:
                    self._overview_scheduler.commit(overview_decision, current_time)
                if cadence_due and cadence_key is not None and cadence_slot is not None:
                    cadence_slots[cadence_key] = cadence_slot
                rendered_kinds[target.device_id] = runtime_kind
                rendered_keys[target.device_id] = presentation_identity
                if not battery_pull_mode and previous_kind != runtime_kind:
                    wake_lighting = getattr(self, '_request_lighting_update', None)
                    if callable(wake_lighting): wake_lighting()
                if battery_pull_mode:
                    pull_kinds[target.device_id] = runtime_kind
                return

            if battery_pull_mode:
                # Battery nodes fetch the single latest desired frame when awake.
                # Do not mark a sleeping node unreachable merely because push is impossible.
                frame_state.commit(target.device_id, desired)
                pull_kinds[target.device_id] = runtime_kind
                if overview_decision is not None:
                    self._overview_scheduler.commit(overview_decision, current_time)
                if cadence_due and cadence_key is not None and cadence_slot is not None:
                    cadence_slots[cadence_key] = cadence_slot
                return

            authority = Authority(cluster.cluster_id, cluster.active_master_id, cluster.master_epoch)
            client = MasterNodeClient(authority, timeout=3.0)
            try:
                client.frame(
                    member,
                    desired.image,
                    resync=resync,
                    transient_seconds=transient_seconds,
                    transient_generation=transient_generation,
                    hardware_override=hardware_override,
                    frame_priority=frame_priority,
                    input_enabled=input_enabled,
                    display_mode=design,
                )
                frame_state.commit(target.device_id, desired)
                # Only now is this presentation known to have been accepted by
                # the remote node. Lighting follows this applied truth, not a
                # merely elected/rendered candidate.
                rendered_kinds[target.device_id] = runtime_kind
                rendered_keys[target.device_id] = presentation_identity
                if previous_kind != runtime_kind:
                    wake_lighting = getattr(self, '_request_lighting_update', None)
                    if callable(wake_lighting): wake_lighting()
                mesh_light = self._meshcore_lighting_command_for_presentation(target.config, current_time, runtime_kind) if hasattr(self, "_meshcore_lighting_command_for_presentation") else None
                self._arm_meshcore_lighting(target.device_id, mesh_light)
                if mesh_light:
                    try:
                        self._send_remote_lighting_command(target, mesh_light)
                    except Exception:
                        LOG.debug("MeshCore-Beleuchtung konnte nicht unmittelbar gesendet werden", exc_info=True)
                if overview_decision is not None:
                    self._overview_scheduler.commit(overview_decision, current_time)
                if cadence_due and cadence_key is not None and cadence_slot is not None:
                    cadence_slots[cadence_key] = cadence_slot
                store.mutate_cluster(lambda current: current.record_authenticated_contact(target.device_id))
                if resync:
                    self._cancel_remote_resync_retry(target.device_id)
            except TransportBusy as error:
                # The authenticated node is alive but temporarily lacks enough
                # transport/display headroom. Keep it reachable and retry the
                # newest authoritative state with the existing bounded backoff.
                LOG.info("CURNT %s vorübergehend beschäftigt: %s", target.name or target.device_id, error)
                self._schedule_remote_resync_retry(target.device_id)
            except TransportUnavailable as error:
                LOG.warning("CURNT %s Netzwerkverbindung fehlgeschlagen: %s", target.name or target.device_id, error)
                try:
                    store.mutate_cluster(lambda current: current.mark_unreachable(target.device_id))
                except Exception:
                    pass
                if resync:
                    self._schedule_remote_resync_retry(target.device_id)
            except Exception as error:
                # A protocol/HTTP failure after reaching the authenticated node
                # is not an offline signal. Physical display apply is node-owned;
                # this path only means the desired frame was not accepted.
                LOG.warning("CURNT %s erreichbar, Sollframe aber nicht angenommen: %s", target.name or target.device_id, error)

        request = {
            "states": state_map,
            "now": current_time,
            "triggered": bool(triggered),
            "resync": bool(resync),
            "trigger_reason": str(trigger_reason or ""),
            "preserve_event": bool(preserve_event),
        }
        self._enqueue_remote_render(targets, request, process)

    def _enqueue_remote_render(self, targets, request, process):
        # Pull devices must never wait behind a network push to another device.
        # A target is pinned to its lane until its queued and in-flight work drains.
        with _QUEUE_INIT_LOCK:
            if not hasattr(self, "_multi_pending_lock"):
                self._multi_pending_lock = threading.Lock()
                self._multi_pending_requests = {}
                self._multi_event_requests = []
                self._multi_worker_active = set()
                self._multi_output_lanes = {}
        lock = self._multi_pending_lock
        active = self._multi_worker_active
        pending = self._multi_pending_requests
        events = self._multi_event_requests
        routes = self._multi_output_lanes
        launch = []
        with lock:
            for target in targets:
                power = dict(target.capabilities.get("power", {}) or {})
                lane = routes.setdefault(target.device_id, "pull" if power.get("battery_operation") and power.get("deep_sleep_enabled") else "push")
                if request["preserve_event"]:
                    item = (target, dict(request))
                    if request.get("trigger_reason") in {"hello", "hello_resync", "night_start", "night_end"}:
                        events.insert(0, item)
                    elif request.get("trigger_reason") == "state_event":
                        # Each state event reads the newest snapshot on execution.
                        # Multiple pending ordinary state events need just one evaluation.
                        existing = next((i for i, (t, r) in enumerate(events)
                                         if t.device_id == target.device_id and r.get("trigger_reason") == "state_event"), None)
                        if existing is None:
                            events.append(item)
                        else:
                            events[existing] = item
                    else:
                        events.append(item)
                else:
                    pending[target.device_id] = (target, dict(request))
                if lane not in active:
                    active.add(lane)
                    launch.append(lane)
        def worker(lane):
            while True:
                with lock:
                    i = next((i for i, item in enumerate(events) if routes.get(item[0].device_id) == lane), None)
                    if i is not None:
                        target, target_request = events.pop(i)
                        latest = pending.pop(target.device_id, None)
                        if latest is not None:
                            target_request.update(states=latest[1]["states"], now=latest[1]["now"])
                    else:
                        key = next((key for key in pending if routes.get(key) == lane), None)
                        if key is None:
                            active.discard(lane)
                            return
                        target, target_request = pending.pop(key)
                try:
                    process(target, target_request)
                except Exception as error:
                    LOG.exception("Remote-Ausgabe für %s fehlgeschlagen; andere CURNTs laufen weiter.", target.device_id)
                    from curnt.diagnostic_events import record_event
                    record_event(severity="error", component="remote_output", device_id=target.device_id,
                        message="Ausgabe an ein CURNT-Display ist fehlgeschlagen.", details=str(error), dedupe_key=f"remote-output:{target.device_id}")
                finally:
                    with lock:
                        if target.device_id not in pending and not any(t.device_id == target.device_id for t, _ in events):
                            routes.pop(target.device_id, None)
        for lane in launch:
            threading.Thread(target=worker, args=(lane,), name=f"curnt-gen2-output-{lane}", daemon=True).start()
