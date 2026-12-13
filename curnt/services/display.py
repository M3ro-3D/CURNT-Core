from __future__ import annotations

import importlib
import logging
import time
from typing import Literal
from PIL import Image, ImageChops

LOG = logging.getLogger(__name__)
RefreshMode = Literal["full", "fast", "partial", "auto"]


class NullEPaperDisplay:
    """No-op local output for a headless CURNT runtime."""

    driver_name = "null"
    refresh_mode = "full"
    native_size = (800, 480)
    rotation = 90

    def initialize(self, mode: RefreshMode = "full") -> None:
        return None

    def frame_changed(self, portrait_image: Image.Image) -> bool:
        return False

    def show(self, portrait_image: Image.Image, mode: RefreshMode | None = None) -> bool:
        return False

    def clear(self) -> None:
        return None

    def sleep(self) -> None:
        return None

    def cleanup(self) -> None:
        return None


class EPaperDisplay:
    def __init__(
        self,
        driver: str,
        rotation: int = 90,
        native_size: tuple[int, int] = (800, 480),
        refresh_mode: RefreshMode = "auto",
        full_refresh_every: int = 5,
        first_refresh_full: bool = False,
        *,
        full_refresh_only: bool = False,
        full_refresh_driver: str = "waveshare",
    ) -> None:
        if not driver:
            raise ValueError("Kein Displaytreiber konfiguriert")
        self.driver_name = driver
        self.rotation = rotation
        self.native_size = native_size
        self.full_refresh_only = bool(full_refresh_only)
        self.full_refresh_driver = full_refresh_driver
        self.refresh_mode = "full" if self.full_refresh_only else refresh_mode
        self.full_refresh_every = max(1, int(full_refresh_every))
        self.first_refresh_full = bool(first_refresh_full)
        self._successful_writes = 0
        self._epd = None
        self._initialized_mode: str | None = None
        self._non_full_updates = 0
        self._last_frame_signature: tuple[tuple[int, int], bytes] | None = None

    def _create(self) -> None:
        if self._epd is not None:
            return
        LOG.info("Importiere Displaytreiber %s", self.driver_name)
        module = importlib.import_module(self.driver_name)
        self._epd = module.EPD()
        if getattr(self._epd, "panel_id", None) == "gooddisplay_gdey075t7":
            self._epd.full_refresh_driver = self.full_refresh_driver

    def initialize(self, mode: RefreshMode = "full") -> None:
        self._create()
        effective = "full" if self.full_refresh_only else str(mode)
        if effective == "partial":
            if hasattr(self._epd, "init_part"):
                if self._initialized_mode == "partial":
                    return
                result = self._epd.init_part()
            elif hasattr(self._epd, "init_fast"):
                effective = "fast"
                if self._initialized_mode == effective:
                    return
                result = self._epd.init_fast()
            else:
                effective = "full"
                if self._initialized_mode == effective:
                    return
                result = self._epd.init()
        elif effective == "fast" and hasattr(self._epd, "init_fast"):
            if self._initialized_mode == effective:
                return
            result = self._epd.init_fast()
        else:
            effective = "full"
            if self._initialized_mode == effective:
                return
            result = self._epd.init()
        if result not in (None, 0):
            raise RuntimeError(f"Displayinitialisierung fehlgeschlagen: {result!r}")
        self._initialized_mode = effective
        LOG.info("E-Paper initialisiert: %s (%s)", self.driver_name, effective)
        if effective == "full" and getattr(self._epd, "panel_id", None) == "gooddisplay_gdey075t7":
            LOG.info("Good Display Full-Refresh-Treiber: %s", self.full_refresh_driver)

    def _prepare(self, portrait_image: Image.Image) -> Image.Image:
        image = portrait_image.convert("1")
        if self.rotation in {90, 180, 270}:
            image = image.rotate(self.rotation, expand=True)
        if image.size != self.native_size:
            image = image.resize(self.native_size)
        return image

    def _effective_mode(self, requested: RefreshMode | None) -> RefreshMode:
        if self.full_refresh_only:
            return "full"
        mode = requested or self.refresh_mode
        if requested is None and self.first_refresh_full and self._successful_writes == 0:
            return "full"
        if mode == "auto":
            self._create()
            mode = "fast" if bool(getattr(self._epd, "supports_fast_refresh", False)) else "full"
        if mode in {"fast", "partial"} and self._non_full_updates >= self.full_refresh_every:
            return "full"
        return mode

    def frame_changed(self, portrait_image: Image.Image) -> bool:
        """Return whether the final panel framebuffer differs from the last successful write."""
        image = self._prepare(portrait_image)
        return (image.size, image.tobytes()) != self._last_frame_signature

    def show(self, portrait_image: Image.Image, mode: RefreshMode | None = None) -> bool:
        """Write only a visibly changed framebuffer. Return True when hardware was updated."""
        effective = self._effective_mode(mode)
        image = self._prepare(portrait_image)
        signature = (image.size, image.tobytes())
        if signature == self._last_frame_signature:
            LOG.info("Display unverändert; Hardware-Refresh übersprungen")
            return False
        previous = self._last_frame_signature
        if previous is not None and previous[0] == image.size:
            old = Image.frombytes("1", previous[0], previous[1])
            delta = ImageChops.logical_xor(old, image)
            pixels = sum(byte.bit_count() for byte in delta.tobytes())
            LOG.info("E-Paper-Bildänderung: pixel=%d bbox=%s", pixels, delta.getbbox())
        else:
            LOG.info("E-Paper-Bildänderung: keine bestätigte Vergleichsfläche (Start/Reset)")
        self._create()
        started = time.monotonic()
        LOG.info(
            "E-Paper-Refresh startet: driver=%s panel=%s mode=%s non_full=%d",
            self.driver_name, str(getattr(self._epd, "panel_id", "unknown")),
            effective, self._non_full_updates,
        )
        if effective == "partial" and hasattr(self._epd, "display_partial"):
            self.initialize("partial")
            buf = self._epd.getbuffer(image)
            self._epd.display_partial(buf, 0, 0, self.native_size[0], self.native_size[1])
            self._non_full_updates += 1
        else:
            self.initialize("fast" if effective == "fast" else "full")
            buf = self._epd.getbuffer(image)
            if effective == "fast":
                if hasattr(self._epd, "display_fast"):
                    self._epd.display_fast(buf)
                else:
                    # Some panel drivers use a fast initialization waveform with
                    # the normal full-frame data transport.
                    self._epd.display(buf)
                self._non_full_updates += 1
            else:
                self._epd.display(buf)
                self._non_full_updates = 0
        self._successful_writes += 1
        self._last_frame_signature = signature
        LOG.info(
            "E-Paper-Refresh beendet: driver=%s mode=%s duration=%.2fs non_full=%d",
            self.driver_name, effective, time.monotonic() - started, self._non_full_updates,
        )
        return True

    def clear(self) -> None:
        self.initialize("full")
        self._epd.Clear()
        self._non_full_updates = 0
        self._successful_writes = 0
        self._last_frame_signature = None

    def sleep(self) -> None:
        if self._epd is None:
            return
        try:
            self._epd.sleep()
        except Exception:
            LOG.exception("E-Paper-Sleep fehlgeschlagen")
        finally:
            self._epd = None
            self._initialized_mode = None
            # A new driver session cannot prove what is physically on the panel.
            self._last_frame_signature = None
