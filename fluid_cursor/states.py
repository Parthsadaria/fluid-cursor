from collections.abc import Callable
import math
from PyQt6.QtCore import QPointF

from .geometry import (
    NUM_SAMPLES,
    build_filleted_polygon,
    finalize_state_shape,
    rotate_points,
)

StateBuilder = Callable[[float], list[QPointF]]
STATE_REGISTRY: dict[str, StateBuilder] = {}


def register_state(name: str) -> Callable[[StateBuilder], StateBuilder]:
    """Decorator to register a new fluid cursor state shape."""
    def _wrap(fn: StateBuilder) -> StateBuilder:
        STATE_REGISTRY[name] = fn
        return fn
    return _wrap


def list_states() -> list[str]:
    return list(STATE_REGISTRY.keys())


def build_state_cache(scale: float) -> dict[str, list[QPointF]]:
    """Pre-builds all registered shapes at the given scale for zero-allocation ticks."""
    return {name: builder(scale) for name, builder in STATE_REGISTRY.items()}


# ---------------------------------------------------------------------------
# Built-In Plump Rounded Cursor States
# ---------------------------------------------------------------------------

@register_state("arrow")
def _build_arrow(scale: float) -> list[QPointF]:
    """Chunky, heavily rounded stemless dart with rounded tip apex pinned at (0, 0)."""
    u = scale / 9.35
    verts = rotate_points(
        [
            QPointF(62.0 * u, 8.0 * u),
            QPointF(261.0 * u, 167.0 * u),
            QPointF(144.0 * u, 167.0 * u),
            QPointF(72.0 * u, 258.0 * u),
        ],
        -5.0,
    )
    radii = [21.0 * u, 21.0 * u, 34.0 * u, 21.0 * u]
    poly = build_filleted_polygon(verts, radii, arc_steps=8)

    # Pin the outer apex of vertex 0's rounded cap (index 4 of first arc) to exact (0, 0)
    tip_apex = poly[4]
    reordered = poly[4:] + poly[:4]
    shifted = [QPointF(p.x() - tip_apex.x(), p.y() - tip_apex.y()) for p in reordered]
    samples = finalize_state_shape(shifted, pin_index_zero=True)
    samples[0] = QPointF(0.0, 0.0)
    return samples


@register_state("pointer")
def _build_pointer(scale: float) -> list[QPointF]:
    """Soft rounded pointing hand with index fingertip hotspot at (0, 0)."""
    s = scale
    verts = [
        QPointF(-2.5 * s, 0.0 * s),    # Index cap left
        QPointF(2.5 * s, 0.0 * s),     # Index cap right
        QPointF(2.5 * s, 7.2 * s),     # Index base right
        QPointF(9.6 * s, 8.2 * s),     # Knuckles right shoulder
        QPointF(8.2 * s, 18.6 * s),    # Palm bottom-right
        QPointF(-2.0 * s, 18.6 * s),   # Palm bottom-left
        QPointF(-7.8 * s, 12.0 * s),   # Thumb tip
        QPointF(-4.6 * s, 8.8 * s),    # Thumb top
        QPointF(-2.5 * s, 10.4 * s),   # Thumb-index web
    ]
    radii = [
        2.4 * s,
        2.4 * s,
        1.6 * s,
        3.2 * s,
        4.2 * s,
        4.0 * s,
        2.5 * s,
        1.8 * s,
        1.4 * s,
    ]
    poly = build_filleted_polygon(verts, radii, arc_steps=7)
    return finalize_state_shape(poly)


@register_state("grab")
def _build_grab(scale: float) -> list[QPointF]:
    """Plump rounded open hand with 4 distinct soft fingers + thumb centered at (0, 0)."""
    s = scale
    verts = [
        QPointF(-5.6 * s, -1.0 * s),   # Thumb-index web
        QPointF(-5.6 * s, -8.8 * s),   # Index tip left
        QPointF(-3.2 * s, -8.8 * s),   # Index tip right
        QPointF(-2.7 * s, -4.4 * s),   # Index-middle valley
        QPointF(-2.2 * s, -10.2 * s),  # Middle tip left
        QPointF(0.2 * s, -10.2 * s),   # Middle tip right
        QPointF(0.7 * s, -4.4 * s),    # Middle-ring valley
        QPointF(1.2 * s, -9.6 * s),    # Ring tip left
        QPointF(3.5 * s, -9.6 * s),    # Ring tip right
        QPointF(3.9 * s, -4.0 * s),    # Ring-pinky valley
        QPointF(4.4 * s, -7.8 * s),    # Pinky tip left
        QPointF(6.7 * s, -7.4 * s),    # Pinky tip right
        QPointF(7.4 * s, 1.8 * s),     # Outer right palm
        QPointF(4.8 * s, 8.4 * s),     # Wrist bottom-right
        QPointF(-3.2 * s, 8.4 * s),    # Wrist bottom-left
        QPointF(-6.0 * s, 4.8 * s),    # Thumb heel
        QPointF(-9.8 * s, 0.2 * s),    # Thumb tip bottom
        QPointF(-7.8 * s, -2.0 * s),   # Thumb tip top
    ]
    radii = [
        0.8 * s,
        1.1 * s, 1.1 * s, 0.5 * s,
        1.1 * s, 1.1 * s, 0.5 * s,
        1.05 * s, 1.05 * s, 0.5 * s,
        1.05 * s, 1.05 * s,
        2.4 * s, 3.2 * s, 3.2 * s, 2.0 * s, 1.2 * s, 1.2 * s,
    ]
    poly = build_filleted_polygon(verts, radii, arc_steps=6)
    return finalize_state_shape(poly)


@register_state("grabbing")
def _build_grabbing(scale: float) -> list[QPointF]:
    """Tight clenched rounded fist (matching 4-knuckle topology so grab -> grabbing curls smoothly)."""
    s = scale
    verts = [
        QPointF(-5.6 * s, -1.6 * s),   # Thumb-knuckle tuck
        QPointF(-5.4 * s, -5.6 * s),   # Index knuckle left
        QPointF(-3.1 * s, -5.8 * s),   # Index knuckle right
        QPointF(-2.7 * s, -3.9 * s),   # Valley 1
        QPointF(-2.2 * s, -6.2 * s),   # Middle knuckle left
        QPointF(0.2 * s, -6.2 * s),    # Middle knuckle right
        QPointF(0.6 * s, -3.9 * s),    # Valley 2
        QPointF(1.1 * s, -5.9 * s),    # Ring knuckle left
        QPointF(3.4 * s, -5.8 * s),    # Ring knuckle right
        QPointF(3.8 * s, -3.7 * s),    # Valley 3
        QPointF(4.2 * s, -5.0 * s),    # Pinky knuckle left
        QPointF(6.4 * s, -4.6 * s),    # Pinky knuckle right
        QPointF(6.8 * s, 2.0 * s),     # Outer right fist
        QPointF(4.4 * s, 7.0 * s),     # Wrist bottom-right
        QPointF(-3.0 * s, 7.0 * s),    # Wrist bottom-left
        QPointF(-6.8 * s, 3.6 * s),    # Tucked thumb bottom
        QPointF(-7.6 * s, 0.4 * s),    # Tucked thumb outer
        QPointF(-6.6 * s, -1.4 * s),   # Tucked thumb top
    ]
    radii = [
        0.8 * s,
        1.05 * s, 1.05 * s, 0.45 * s,
        1.05 * s, 1.05 * s, 0.45 * s,
        1.05 * s, 1.05 * s, 0.45 * s,
        1.0 * s, 1.0 * s,
        2.4 * s, 3.0 * s, 3.0 * s, 1.8 * s, 1.5 * s, 1.1 * s,
    ]
    poly = build_filleted_polygon(verts, radii, arc_steps=6)
    return finalize_state_shape(poly)

@register_state("text")
def _build_text(scale: float) -> list[QPointF]:
    """Soft rounded I-beam with plump serif caps centered at (0, 0)."""
    s = scale
    verts = [
        QPointF(-5.2 * s, -9.2 * s),
        QPointF(5.2 * s, -9.2 * s),
        QPointF(5.2 * s, -5.8 * s),
        QPointF(1.9 * s, -5.8 * s),
        QPointF(1.9 * s, 5.8 * s),
        QPointF(5.2 * s, 5.8 * s),
        QPointF(5.2 * s, 9.2 * s),
        QPointF(-5.2 * s, 9.2 * s),
        QPointF(-5.2 * s, 5.8 * s),
        QPointF(-1.9 * s, 5.8 * s),
        QPointF(-1.9 * s, -5.8 * s),
        QPointF(-5.2 * s, -5.8 * s),
    ]
    poly = build_filleted_polygon(verts, 1.5 * s, arc_steps=6)
    return finalize_state_shape(poly)


@register_state("crosshair")
def _build_crosshair(scale: float) -> list[QPointF]:
    """Chunky rounded plus centered at (0, 0)."""
    s = scale
    a, w = 8.6 * s, 2.4 * s
    verts = [
        QPointF(-w, -a), QPointF(w, -a), QPointF(w, -w),
        QPointF(a, -w), QPointF(a, w), QPointF(w, w),
        QPointF(w, a), QPointF(-w, a), QPointF(-w, w),
        QPointF(-a, w), QPointF(-a, -w), QPointF(-w, -w),
    ]
    radii = [
        2.2 * s, 2.2 * s, 1.9 * s,
        2.2 * s, 2.2 * s, 1.9 * s,
        2.2 * s, 2.2 * s, 1.9 * s,
        2.2 * s, 2.2 * s, 1.9 * s,
    ]
    poly = build_filleted_polygon(verts, radii, arc_steps=6)
    return finalize_state_shape(poly)


@register_state("not_allowed")
def _build_not_allowed(scale: float) -> list[QPointF]:
    """Chunky rounded X centered at (0, 0)."""
    s = scale
    a, w = 8.4 * s, 2.4 * s
    verts = rotate_points(
        [
            QPointF(-w, -a), QPointF(w, -a), QPointF(w, -w),
            QPointF(a, -w), QPointF(a, w), QPointF(w, w),
            QPointF(w, a), QPointF(-w, a), QPointF(-w, w),
            QPointF(-a, w), QPointF(-a, -w), QPointF(-w, -w),
        ],
        45.0,
    )
    radii = [
        2.2 * s, 2.2 * s, 1.9 * s,
        2.2 * s, 2.2 * s, 1.9 * s,
        2.2 * s, 2.2 * s, 1.9 * s,
        2.2 * s, 2.2 * s, 1.9 * s,
    ]
    poly = build_filleted_polygon(verts, radii, arc_steps=6)
    return finalize_state_shape(poly)


def _build_resize(scale: float, angle_deg: float) -> list[QPointF]:
    s = scale
    verts = rotate_points(
        [
            QPointF(-9.8 * s, 0.0),
            QPointF(-3.8 * s, -5.8 * s),
            QPointF(-3.8 * s, -2.3 * s),
            QPointF(3.8 * s, -2.3 * s),
            QPointF(3.8 * s, -5.8 * s),
            QPointF(9.8 * s, 0.0),
            QPointF(3.8 * s, 5.8 * s),
            QPointF(3.8 * s, 2.3 * s),
            QPointF(-3.8 * s, 2.3 * s),
            QPointF(-3.8 * s, 5.8 * s),
        ],
        angle_deg,
    )
    radii = [
        1.9 * s, 1.4 * s, 1.3 * s, 1.3 * s, 1.4 * s,
        1.9 * s, 1.4 * s, 1.3 * s, 1.3 * s, 1.4 * s,
    ]
    poly = build_filleted_polygon(verts, radii, arc_steps=6)
    return finalize_state_shape(poly)


@register_state("resize_h")
def _build_resize_h(scale: float) -> list[QPointF]:
    return _build_resize(scale, 0.0)


@register_state("resize_v")
def _build_resize_v(scale: float) -> list[QPointF]:
    return _build_resize(scale, 90.0)


@register_state("resize_nwse")
def _build_resize_nwse(scale: float) -> list[QPointF]:
    return _build_resize(scale, 45.0)


@register_state("resize_nesw")
def _build_resize_nesw(scale: float) -> list[QPointF]:
    return _build_resize(scale, -45.0)


@register_state("wait")
def _build_wait(scale: float) -> list[QPointF]:
    """Plump rounded disc centered at (0, 0) housing the rotating loading arc."""
    r = 8.4 * scale
    poly = [
        QPointF(
            math.cos((2.0 * math.pi * i) / NUM_SAMPLES) * r,
            math.sin((2.0 * math.pi * i) / NUM_SAMPLES) * r,
        )
        for i in range(NUM_SAMPLES)
    ]
    return finalize_state_shape(poly)

@register_state("progress")
def _build_progress(scale: float) -> list[QPointF]:
    """Background-loading cursor: keeps the exact arrow tip while overlay draws a mini spinner."""
    return _build_arrow(scale)