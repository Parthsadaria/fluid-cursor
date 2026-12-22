from dataclasses import asdict, dataclass, field
import json
import os
from pathlib import Path
import sys

LEGACY_CONFIG_PATH = Path.home() / ".fluid_cursor_config.json"


def _resolve_config_path() -> Path:
    """Prefers config.json next to run.py / FluidCursor.exe, else %APPDATA%\\FluidCursor."""
    if getattr(sys, "frozen", False):
        project_cfg = Path(sys.executable).resolve().parent / "config.json"
    else:
        project_cfg = Path(__file__).resolve().parent.parent / "config.json"
    try:
        probe = project_cfg.with_name(f".probe_{os.getpid()}.tmp")
        probe.write_text("", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return project_cfg
    except OSError:
        base = Path(os.environ.get("APPDATA") or Path.home()) / "FluidCursor"
        base.mkdir(parents=True, exist_ok=True)
        return base / "config.json"


CONFIG_PATH = _resolve_config_path()

THEMES: dict[str, dict[str, tuple[int, int, int, int]]] = {
    "dark": {
        "fill": (10, 10, 12, 255),
        "outline": (255, 255, 255, 255),
        "shadow": (0, 0, 0, 52),
        "ripple": (255, 255, 255, 130),
    },
    "light": {
        "fill": (248, 248, 252, 255),
        "outline": (16, 16, 20, 255),
        "shadow": (0, 0, 0, 42),
        "ripple": (18, 18, 24, 115),
    },
    "frost": {
        "fill": (24, 28, 36, 205),
        "outline": (255, 255, 255, 245),
        "shadow": (0, 0, 0, 44),
        "ripple": (210, 230, 255, 130),
    },
    "accent": {
        "fill": (26, 92, 246, 255),
        "outline": (255, 255, 255, 255),
        "shadow": (10, 30, 90, 58),
        "ripple": (90, 155, 255, 145),
    },
}


def _clamp_rgba(value: object, default: list[int]) -> list[int]:
    if isinstance(value, (list, tuple)) and len(value) == 4:
        try:
            return [max(0, min(255, int(c))) for c in value]
        except (TypeError, ValueError):
            pass
    return list(default)


def _clean_str_list(value: object, lower: bool = True) -> list[str]:
    if not isinstance(value, list):
        return []
    seen: set[str] = set()
    cleaned: list[str] = []
    for item in value:
        s = str(item).strip()
        if lower:
            s = s.lower()
        if s and s not in seen:
            seen.add(s)
            cleaned.append(s)
    return cleaned


APP_PROFILE_NAMES = ("ignore", "still", "snappy", "liquid", "subtle", "spotlight")


def _clean_app_rules(value: object) -> list[dict[str, str]]:
    if not isinstance(value, list):
        return []
    seen: set[str] = set()
    cleaned: list[dict[str, str]] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        pat = str(item.get("pattern") or "").strip().lower()
        prof = str(item.get("profile") or "ignore").strip().lower()
        if prof not in APP_PROFILE_NAMES:
            prof = "ignore"
        if pat and pat not in seen:
            seen.add(pat)
            cleaned.append({"pattern": pat, "profile": prof})
    return cleaned


@dataclass
class CursorConfig:
    stretchiness: float = 1.0          # 0.2 .. 2.5
    morph_speed: float = 1.0           # 0.3 .. 2.5
    threshold_speed: float = 220.0     # 50 .. 700 px/s
    cursor_scale: float = 1.08         # 0.7 .. 2.0
    cursor_opacity: float = 1.0        # 0.25 .. 1.0
    blur_strength: float = 1.0         # 0.0 .. 2.0
    theme: str = "dark"                # preset name in THEMES or "custom"
    custom_fill_rgba: list[int] = field(default_factory=lambda: [16, 18, 24, 255])
    custom_outline_rgba: list[int] = field(default_factory=lambda: [255, 255, 255, 255])
    custom_shadow_rgba: list[int] = field(default_factory=lambda: [0, 0, 0, 56])
    custom_ripple_rgba: list[int] = field(default_factory=lambda: [56, 148, 255, 180])
    auto_state: bool = True            # Detect OS cursor (pointer, text, resize, grab...)
    auto_hide: bool = False            # Hide when Windows/fullscreen video hides cursor
    smart_custom_cursor: bool = True   # Auto-yield when website/app sets a custom HCURSOR
    click_squish: bool = True          # Elastic squeeze on left-click
    click_ripple: bool = False         # Subtle expanding ring on left-click
    forced_state: str = "auto"         # "auto" or any registered state name
    ignore_apps: list[str] = field(default_factory=list)
    app_rules: list[dict[str, str]] = field(default_factory=list)
    first_run_done: bool = False

    # Feature B: Presentation / Recording Mode
    presentation_mode: bool = False
    halo_radius: float = 24.0          # 10.0 .. 64.0 logical px
    halo_opacity: float = 0.28         # 0.05 .. 0.75
    left_ripple_rgba: list[int] = field(default_factory=lambda: [255, 255, 255, 215])
    right_ripple_rgba: list[int] = field(default_factory=lambda: [56, 148, 255, 230])
    halo_color_rgba: list[int] = field(default_factory=lambda: [255, 224, 102, 255])

    # Feature C: Browser grab / grabbing signature learning
    learn_browser_grab: bool = False
    learned_grab_hashes: list[str] = field(default_factory=list)
    learned_grabbing_hashes: list[str] = field(default_factory=list)

    # Feature D: True Multi-Monitor DPI Scaling
    dpi_scaling: bool = True
    dpi_mode: str = "effective"        # "effective" or "raw"

    # Updates & system QoL
    check_updates: bool = True
    respect_windows_a11y: bool = True
    yield_fullscreen: bool = True

    def clamp(self) -> None:
        self.stretchiness = max(0.2, min(2.5, float(self.stretchiness)))
        self.morph_speed = max(0.3, min(2.5, float(self.morph_speed)))
        self.threshold_speed = max(50.0, min(700.0, float(self.threshold_speed)))
        self.cursor_scale = max(0.7, min(2.0, float(self.cursor_scale)))
        self.cursor_opacity = max(0.25, min(1.0, float(self.cursor_opacity)))
        self.blur_strength = max(0.0, min(2.0, float(self.blur_strength)))
        if self.theme not in THEMES and self.theme != "custom":
            self.theme = "dark"
        self.custom_fill_rgba = _clamp_rgba(self.custom_fill_rgba, [16, 18, 24, 255])
        self.custom_outline_rgba = _clamp_rgba(self.custom_outline_rgba, [255, 255, 255, 255])
        self.custom_shadow_rgba = _clamp_rgba(self.custom_shadow_rgba, [0, 0, 0, 56])
        self.custom_ripple_rgba = _clamp_rgba(self.custom_ripple_rgba, [56, 148, 255, 180])
        self.auto_state = bool(self.auto_state)
        self.auto_hide = bool(self.auto_hide)
        self.smart_custom_cursor = bool(self.smart_custom_cursor)
        self.click_squish = bool(self.click_squish)
        self.click_ripple = bool(self.click_ripple)
        self.ignore_apps = _clean_str_list(self.ignore_apps, lower=True)
        self.app_rules = _clean_app_rules(self.app_rules)
        existing_pats = {r["pattern"] for r in self.app_rules}
        for pat in self.ignore_apps:
            if pat not in existing_pats:
                self.app_rules.append({"pattern": pat, "profile": "ignore"})
                existing_pats.add(pat)
        # Keep legacy ignore_apps synced with 'ignore' rules
        self.ignore_apps = [r["pattern"] for r in self.app_rules if r["profile"] == "ignore"]
        self.first_run_done = bool(self.first_run_done)

        self.presentation_mode = bool(self.presentation_mode)
        self.halo_radius = max(10.0, min(64.0, float(self.halo_radius)))
        self.halo_opacity = max(0.05, min(0.75, float(self.halo_opacity)))
        self.left_ripple_rgba = _clamp_rgba(self.left_ripple_rgba, [255, 255, 255, 215])
        self.right_ripple_rgba = _clamp_rgba(self.right_ripple_rgba, [56, 148, 255, 230])
        self.halo_color_rgba = _clamp_rgba(self.halo_color_rgba, [255, 224, 102, 255])

        self.learn_browser_grab = bool(self.learn_browser_grab)
        self.learned_grab_hashes = _clean_str_list(self.learned_grab_hashes, lower=True)
        self.learned_grabbing_hashes = _clean_str_list(self.learned_grabbing_hashes, lower=True)

        self.dpi_scaling = bool(self.dpi_scaling)
        if self.dpi_mode not in ("effective", "raw"):
            self.dpi_mode = "effective"

        self.check_updates = bool(self.check_updates)
        self.respect_windows_a11y = bool(self.respect_windows_a11y)
        self.yield_fullscreen = bool(self.yield_fullscreen)

    def active_palette(self) -> dict[str, tuple[int, int, int, int]]:
        if self.theme == "custom":
            return {
                "fill": tuple(self.custom_fill_rgba),        # type: ignore[return-value]
                "outline": tuple(self.custom_outline_rgba),  # type: ignore[return-value]
                "shadow": tuple(self.custom_shadow_rgba),    # type: ignore[return-value]
                "ripple": tuple(self.custom_ripple_rgba),    # type: ignore[return-value]
            }
        return THEMES.get(self.theme, THEMES["dark"])

    def save(self, path: Path = CONFIG_PATH) -> bool:
        """Atomically writes config.json so crashes never corrupt saved settings."""
        self.clamp()
        tmp_path = path.with_name(f"{path.name}.{os.getpid()}.tmp")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            data = json.dumps(asdict(self), indent=2)
            tmp_path.write_text(data, encoding="utf-8")
            os.replace(tmp_path, path)
            return True
        except OSError:
            tmp_path.unlink(missing_ok=True)
            return False

    @classmethod
    def load(cls, path: Path = CONFIG_PATH) -> "CursorConfig":
        source = path
        migrated = False
        if not source.exists() and LEGACY_CONFIG_PATH.exists():
            source = LEGACY_CONFIG_PATH
            migrated = True

        if not source.exists():
            cfg = cls()
            cfg.save(path)
            return cfg

        try:
            raw = json.loads(source.read_text(encoding="utf-8"))
            valid = {k: v for k, v in raw.items() if k in cls.__dataclass_fields__}
            cfg = cls(**valid)
            cfg.clamp()
            if migrated:
                cfg.save(path)
            return cfg
        except Exception:
            return cls()
