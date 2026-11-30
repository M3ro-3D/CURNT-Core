from __future__ import annotations

from pathlib import Path

from PIL import ImageFont


class Fonts:
    def __init__(
        self,
        regular: str,
        bold: str,
        fallback_regular: str,
        fallback_bold: str,
        medium: str | None = None,
        semibold: str | None = None,
        extrabold: str | None = None,
        small_regular: str | None = None,
        small_bold: str | None = None,
    ) -> None:
        self.regular_path = self._select(regular, fallback_regular)
        self.bold_path = self._select(bold, fallback_bold)
        self.medium_path = self._select_optional(medium, self.regular_path)
        self.semibold_path = self._select_optional(semibold, self.bold_path)
        self.extrabold_path = self._select_optional(extrabold, self.bold_path)
        self.small_regular_path = self._select_optional(small_regular, self.regular_path)
        self.small_bold_path = self._select_optional(small_bold, self.bold_path)

    @staticmethod
    def _select(primary: str, fallback: str) -> str:
        if Path(primary).exists():
            return primary
        if Path(fallback).exists():
            return fallback
        raise FileNotFoundError(f"Kein Font gefunden: {primary} oder {fallback}")

    @staticmethod
    def _select_optional(primary: str | None, fallback: str) -> str:
        if primary and Path(primary).exists():
            return primary
        return fallback

    @staticmethod
    def _load(path: str, size: int) -> ImageFont.FreeTypeFont:
        return ImageFont.truetype(path, size)

    def regular(self, size: int) -> ImageFont.FreeTypeFont:
        return self._load(self.regular_path, size)

    def medium(self, size: int) -> ImageFont.FreeTypeFont:
        return self._load(self.medium_path, size)

    def semibold(self, size: int) -> ImageFont.FreeTypeFont:
        return self._load(self.semibold_path, size)

    def bold(self, size: int) -> ImageFont.FreeTypeFont:
        return self._load(self.bold_path, size)

    def extrabold(self, size: int) -> ImageFont.FreeTypeFont:
        return self._load(self.extrabold_path, size)

    def small_regular(self, size: int) -> ImageFont.FreeTypeFont:
        return self._load(self.small_regular_path, size)

    def small_bold(self, size: int) -> ImageFont.FreeTypeFont:
        return self._load(self.small_bold_path, size)


DEFAULT_TYPOGRAPHY = {
    "regular": "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "bold": "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "medium": "/opt/curnt/assets/fonts/Sora-Medium.ttf",
    "semibold": "/opt/curnt/assets/fonts/Sora-SemiBold.ttf",
    "extrabold": "/opt/curnt/assets/fonts/Sora-ExtraBold.ttf",
    "small_regular": "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
    "small_bold": "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
    "fallback_regular": "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "fallback_bold": "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
}


def fonts_from_config(data: dict) -> Fonts:
    """Resolve the complete typography policy of one effective display context.

    Typography is presentation state, never physical panel state. Generation 2
    therefore reads it from the master-owned ``typography`` root. Local output,
    remote output and browser preview all receive the same effective target
    config and consequently resolve the same font roles.

    The defaults intentionally preserve the hardware-validated CURNT policy:
    DejaVu Sans for normal body text, Sora for stronger display typography and
    Liberation Sans for small text. Small text must never silently fall back to
    Sora; that regression previously made remote Satellite text visibly worse.
    """
    typography = dict(data.get("typography", {})) if isinstance(data.get("typography", {}), dict) else {}

    def pick(role: str, *fallbacks: str) -> str:
        candidates = [str(typography.get(role, "")).strip(), DEFAULT_TYPOGRAPHY[role], *fallbacks]
        for value in candidates:
            if value and Path(value).exists():
                return value
        raise FileNotFoundError(f"Kein geeigneter CURNT-Font für Rolle {role} gefunden.")

    regular = pick("regular")
    bold = pick("bold", regular)
    fallback_regular = pick("fallback_regular", regular)
    fallback_bold = pick("fallback_bold", bold)
    return Fonts(
        regular,
        bold,
        fallback_regular,
        fallback_bold,
        medium=pick("medium", regular),
        semibold=pick("semibold", bold),
        extrabold=pick("extrabold", bold),
        # Deliberately do NOT use regular/bold as first fallback. On a normal
        # installation fonts-liberation2 is mandatory; only a genuinely missing
        # package may fall back to DejaVu, never to Sora.
        small_regular=pick("small_regular", fallback_regular),
        small_bold=pick("small_bold", fallback_bold),
    )
