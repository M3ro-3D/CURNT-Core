from __future__ import annotations

import argparse
import logging
import signal
import time

from curnt.config import load_config
from curnt.gen2.state import Generation2Store
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="CURNT")
    parser.add_argument("--config")
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--once", action="store_true")
    parser.add_argument(
        "--screen",
        choices=("morning", "day", "evening"),
    )
    parser.add_argument("--preview-all", action="store_true")
    parser.add_argument("--notification-title")
    parser.add_argument("--notification-body")
    return parser.parse_args()


def run_one(
    config_path: str | None,
    screen: str | None,
    preview: bool,
    once: bool = False,
    notification_title: str | None = None,
    notification_body: str | None = None,
) -> None:
    # Generation 2 chooses the runtime from node-owned trust before loading
    # master-only credentials. A Satellite/Standby must never be rejected for
    # missing Home-Assistant data because it does not own those credentials.
    bootstrap = load_config(config_path, require_credentials=False)
    private_dir = Path(str(bootstrap.path)).parent
    store = Generation2Store(private_dir)
    role = store.local_role()

    from curnt.edition import is_core
    if is_core():
        if preview or once or screen is not None or notification_title:
            raise ValueError("Core enthält keine E-Paper-Ausgabe.")
        from curnt.core_runtime import run_core
        run_core(load_config(config_path))
        return

    if not preview and not once and screen is None and role in {"active", "standby"}:
        # Active and authorized Standby perform exactly one authenticated boot
        # reconciliation. This is not a background heartbeat/poll loop.
        from curnt.gen2.standby import reconcile_peer_on_boot
        reconcile_peer_on_boot(store)

    if not preview and not once and screen is None and role in {"satellite", "standby"}:
        from curnt.satellite_runtime import run_satellite
        logging.getLogger(__name__).info(
            "Boot-Timing: schlanke %s-Runtime gewählt",
            "Standby" if role == "standby" else "Satellite",
        )
        run_satellite(bootstrap)
        return

    # Only an active/master runtime owns Home Assistant and therefore must
    # satisfy the strict credentials contract.

    import_started = time.monotonic()
    logging.getLogger(__name__).info("Boot-Timing: CURNT-App-Import gestartet")
    from curnt.app import CURNTApp
    logging.getLogger(__name__).info(
        "Boot-Timing: CURNT-App-Import abgeschlossen +%.2fs",
        time.monotonic() - import_started,
    )
    init_started = time.monotonic()
    app = CURNTApp(
        load_config(config_path),
        preview=preview,
        screen_override=screen,
    )
    logging.getLogger(__name__).info(
        "Boot-Timing: CURNTApp initialisiert +%.2fs",
        time.monotonic() - init_started,
    )

    # Im Signal-Handler nur die Hauptschleife zum Beenden auffordern.
    # Hardware-, WebSocket- und GPIO-Cleanup erfolgt anschließend einmalig
    # im finally-Block.
    signal.signal(signal.SIGTERM, lambda *_: app.request_stop())
    signal.signal(signal.SIGINT, lambda *_: app.request_stop())

    try:
        if notification_title:
            app.ha.start()
            app.ha.wait_ready(30)
            app.show_notification(
                notification_title,
                notification_body or "",
                "manual",
            )
        else:
            app.run(once=once or preview or screen is not None)

        if preview and screen:
            source = app.preview_directory / "preview.png"
            target = app.preview_directory / f"preview_{screen}.png"

            if source.exists():
                source.replace(target)
    finally:
        app.stop()


def main() -> int:
    args = parse_args()
    cfg = load_config(args.config, require_credentials=False)

    level = getattr(
        logging,
        str(cfg.get("logging", "level", "INFO")).upper(),
        logging.INFO,
    )

    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    if args.preview_all:
        for screen in ("morning", "day", "evening"):
            run_one(
                args.config,
                screen,
                True,
                once=True,
            )
        return 0

    run_one(
        args.config,
        args.screen,
        args.preview,
        once=args.once,
        notification_title=args.notification_title,
        notification_body=args.notification_body,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
