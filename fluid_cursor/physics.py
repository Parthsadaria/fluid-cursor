from collections import deque
from dataclasses import dataclass
import math
import time
from PyQt6.QtCore import QPoint, QPointF

from .config import CursorConfig
from .geometry import (
    NUM_SAMPLES,
    build_curved_blob_samples,
    build_curved_blob_xy,
    lerp_pt,
)
from .states import build_state_cache

NUM_SPINE_NODES = 8


@dataclass
class ClickRipple:
    progress: float = 0.0
    color_rgba: tuple[int, int, int, int] = (255, 255, 255, 215)
    button: str = "left"


class FluidPhysicsEngine:
    def __init__(self, config: CursorConfig, init_pos: QPoint) -> None:
        self.cfg = config
        self.dpi_factor = 1.0
        self.target_dpi_factor = 1.0
        self._cache_dpi_factor = 1.0
        self._dpi_settled_pending = False

        self._state_cache = build_state_cache(config.cursor_scale)
        self._cache_xy: dict[str, tuple[list[float], list[float]]] = {
            name: ([p.x() for p in pts], [p.y() for p in pts])
            for name, pts in self._state_cache.items()
        }
        self.active_state = "arrow"
        self._blended_base: list[QPointF] = [
            QPointF(p) for p in self._state_cache["arrow"]
        ]
        ax, ay = self._cache_xy["arrow"]
        self._base_x: list[float] = ax[:]
        self._base_y: list[float] = ay[:]
        self._state_settled = True

        now = time.perf_counter()
        self.last_pos = init_pos
        self._last_time = now
        self._last_move_time = now
        ix, iy = float(init_pos.x()), float(init_pos.y())
        self._pos_history: deque[tuple[float, float, float]] = deque([(now, ix, iy)])
        self._node_x: list[float] = [ix] * NUM_SPINE_NODES
        self._node_y: list[float] = [iy] * NUM_SPINE_NODES
        self.nodes: list[QPointF] = [QPointF(ix, iy) for _ in range(NUM_SPINE_NODES)]

        # Pre-allocated scratch buffers (zero heap churn per flick frame)
        self._buf_local_dx: list[float] = [0.0] * NUM_SPINE_NODES
        self._buf_local_dy: list[float] = [0.0] * NUM_SPINE_NODES
        self._buf_base_x: list[float] = [0.0] * NUM_SAMPLES
        self._buf_base_y: list[float] = [0.0] * NUM_SAMPLES
        self._buf_blob_x: list[float] = [0.0] * NUM_SAMPLES
        self._buf_blob_y: list[float] = [0.0] * NUM_SAMPLES
        self._buf_out_x: list[float] = [0.0] * NUM_SAMPLES
        self._buf_out_y: list[float] = [0.0] * NUM_SAMPLES

        self.vel_x = 0.0
        self.vel_y = 0.0
        self.dir_x = -0.65
        self.dir_y = -0.76
        self.blob_morph = 0.0
        self.blur_amt = 0.0
        self._land_pop_armed = False

        self._was_pressed = False
        self._was_right_pressed = False
        self.squish_scale = 1.0
        self._squish_vel = 0.0
        self.ripples: list[ClickRipple] = []
        self.halo_fade = 1.0 if config.presentation_mode else 0.0
        self._runtime_override: dict[str, float | bool] = {}

    def set_runtime_override(self, override: dict[str, float | bool] | None) -> None:
        self._runtime_override = dict(override) if override else {}

    def _p_float(self, name: str) -> float:
        if name in self._runtime_override:
            return float(self._runtime_override[name])
        return float(getattr(self.cfg, name))

    def _p_bool(self, name: str) -> bool:
        if name in self._runtime_override:
            return bool(self._runtime_override[name])
        return bool(getattr(self.cfg, name))

    def reset_trail(self, pos: QPoint) -> None:
        """Snaps spine & motion state cleanly to pos when resuming from hide/yield."""
        now = time.perf_counter()
        self.last_pos = pos
        self._last_time = now
        self._last_move_time = now
        ix, iy = float(pos.x()), float(pos.y())
        self._pos_history.clear()
        self._pos_history.append((now, ix, iy))
        self._node_x = [ix] * NUM_SPINE_NODES
        self._node_y = [iy] * NUM_SPINE_NODES
        self.nodes = [QPointF(ix, iy) for _ in range(NUM_SPINE_NODES)]
        self.vel_x = 0.0
        self.vel_y = 0.0
        self.blob_morph = 0.0
        self.blur_amt = 0.0
        self._land_pop_armed = False

    def set_target_dpi_factor(self, factor: float, immediate: bool = False) -> None:
        clamped = max(0.55, min(2.0, float(factor))) if self.cfg.dpi_scaling else 1.0
        self.target_dpi_factor = clamped
        if immediate:
            self.dpi_factor = clamped
            self._cache_dpi_factor = clamped
            self.rebuild_scale()

    def consume_dpi_settled(self) -> bool:
        if self._dpi_settled_pending:
            self._dpi_settled_pending = False
            return True
        return False

    def rebuild_scale(self) -> None:
        self._cache_dpi_factor = self.dpi_factor
        self._state_cache = build_state_cache(self.cfg.cursor_scale * self._cache_dpi_factor)
        self._cache_xy = {
            name: ([p.x() for p in pts], [p.y() for p in pts])
            for name, pts in self._state_cache.items()
        }
        self._state_settled = False

    def resolve_target_state(self, os_state: str, left_down: bool) -> str:
        if self.cfg.forced_state != "auto" and self.cfg.forced_state in self._state_cache:
            target = self.cfg.forced_state
        elif self.cfg.auto_state and os_state in self._state_cache:
            target = os_state
        else:
            target = "arrow"

        if target == "grab" and left_down:
            return "grabbing"
        return target

    def _spawn_ripple(self, rgba: list[int], button: str) -> None:
        while len(self.ripples) >= 4:
            self.ripples.pop(0)
        self.ripples.append(
            ClickRipple(
                0.0,
                (int(rgba[0]), int(rgba[1]), int(rgba[2]), int(rgba[3])),
                button,
            )
        )

    def step(
        self, pos: QPoint, os_state: str, left_down: bool, right_down: bool = False
    ) -> tuple[bool, bool]:
        now = time.perf_counter()
        dt = now - self._last_time
        if dt < 1e-4:
            dt = 1e-4
        elif dt > 0.05:
            dt = 0.05
        self._last_time = now

        px = float(pos.x())
        py = float(pos.y())
        moved = pos != self.last_pos
        if moved:
            self.last_pos = pos
            self._last_move_time = now
            self._pos_history.append((now, px, py))

        target_state = self.resolve_target_state(os_state, left_down)
        if target_state != self.active_state:
            self.active_state = target_state
            self._state_settled = False

        present_on = self._p_bool("presentation_mode")
        if present_on or self.cfg.click_ripple:
            if left_down and not self._was_pressed:
                if present_on:
                    left_col = self.cfg.left_ripple_rgba
                elif self.cfg.theme == "custom":
                    left_col = self.cfg.custom_ripple_rgba
                else:
                    left_col = list(self.cfg.active_palette()["ripple"])
                self._spawn_ripple(left_col, "left")
            if right_down and not self._was_right_pressed:
                self._spawn_ripple(self.cfg.right_ripple_rgba, "right")
        self._was_pressed = left_down
        self._was_right_pressed = right_down

        squish_target = 0.855 if (left_down and self.cfg.click_squish) else 1.0
        squish_active = (
            abs(self.squish_scale - squish_target) > 0.002
            or abs(self._squish_vel) > 0.01
        )
        animating_spinner = self.active_state in ("wait", "progress")
        target_halo = 1.0 if present_on else 0.0
        halo_active = abs(target_halo - self.halo_fade) > 0.004
        dpi_active = abs(self.target_dpi_factor - self.dpi_factor) > 0.002

        if (
            not moved
            and self._state_settled
            and self.blob_morph == 0.0
            and self.blur_amt == 0.0
            and not squish_active
            and not self.ripples
            and not animating_spinner
            and not halo_active
            and not dpi_active
        ):
            return False, False

        prev_morph = self.blob_morph
        prev_blur = self.blur_amt
        prev_squish = self.squish_scale
        prev_halo = self.halo_fade
        prev_dpi = self.dpi_factor
        prev_settled = self._state_settled
        had_ripples = bool(self.ripples)

        exp = math.exp
        if halo_active:
            halo_alpha = 1.0 - exp(-dt / 0.038)
            self.halo_fade += (target_halo - self.halo_fade) * halo_alpha
            if abs(target_halo - self.halo_fade) <= 0.004:
                self.halo_fade = target_halo
        else:
            self.halo_fade = target_halo

        if dpi_active:
            dpi_alpha = 1.0 - exp(-dt / 0.036)
            self.dpi_factor += (self.target_dpi_factor - self.dpi_factor) * dpi_alpha
            if abs(self.target_dpi_factor - self.dpi_factor) <= 0.002:
                self.dpi_factor = self.target_dpi_factor
                self.rebuild_scale()
                self._dpi_settled_pending = True

        hist = self._pos_history
        while len(hist) > 2 and (now - hist[0][0]) > 0.028:
            hist.popleft()

        if (now - self._last_move_time) > 0.018 or len(hist) < 2:
            target_vx, target_vy = 0.0, 0.0
        else:
            t0, x0, y0 = hist[0]
            t1, x1, y1 = hist[-1]
            span = t1 - t0
            if span < 0.005:
                span = 0.005
            target_vx = (x1 - x0) / span
            target_vy = (y1 - y0) / span

        vel_tau = 0.013 if (target_vx != 0.0 or target_vy != 0.0) else 0.009
        vel_alpha = 1.0 - exp(-dt / vel_tau)
        self.vel_x += (target_vx - self.vel_x) * vel_alpha
        self.vel_y += (target_vy - self.vel_y) * vel_alpha

        speed = math.hypot(self.vel_x, self.vel_y)
        if speed > 30.0:
            self.dir_x = self.vel_x / speed
            self.dir_y = self.vel_y / speed

        stretch = self._p_float("stretchiness")
        morph_spd = self._p_float("morph_speed")
        thresh = self._p_float("threshold_speed")

        nx_arr = self._node_x
        ny_arr = self._node_y
        nx_arr[0] = px
        ny_arr[0] = py
        base_link_tau = 0.0046 * (0.45 + 0.55 * stretch)
        if speed < thresh:
            base_link_tau /= (1.20 * morph_spd)
        link_alpha = 1.0 - exp(-dt / (base_link_tau if base_link_tau > 0.0015 else 0.0015))

        for i in range(1, NUM_SPINE_NODES):
            nx_arr[i] += (nx_arr[i - 1] - nx_arr[i]) * link_alpha
            ny_arr[i] += (ny_arr[i - 1] - ny_arr[i]) * link_alpha

        if not self._state_settled:
            tx_arr, ty_arr = self._cache_xy[self.active_state]
            bx_arr = self._base_x
            by_arr = self._base_y
            s_alpha = 1.0 - exp(-dt / (0.031 / morph_spd))
            max_err = 0.0
            for i in range(NUM_SAMPLES):
                ex = tx_arr[i] - bx_arr[i]
                ey = ty_arr[i] - by_arr[i]
                bx_arr[i] += ex * s_alpha
                by_arr[i] += ey * s_alpha
                err = abs(ex) + abs(ey)
                if err > max_err:
                    max_err = err
            if max_err < 0.05:
                self._base_x = tx_arr[:]
                self._base_y = ty_arr[:]
                self._blended_base = [QPointF(p) for p in self._state_cache[self.active_state]]
                self._state_settled = True

        full_blob_speed = thresh + 800.0
        if speed <= thresh:
            target_morph = 0.0
        else:
            raw_t = (speed - thresh) / max(full_blob_speed - thresh, 1.0)
            if raw_t > 1.0:
                raw_t = 1.0
            target_morph = raw_t * raw_t * (3.0 - 2.0 * raw_t)

        # Asymmetric mercury timing: fast liquid melt-in, crisp snappy return
        tau_morph = (0.032 if target_morph >= self.blob_morph else 0.042) / morph_spd
        self.blob_morph += (target_morph - self.blob_morph) * (1.0 - exp(-dt / tau_morph))
        if self.blob_morph < 1e-3 and target_morph == 0.0:
            self.blob_morph = 0.0

        # Subtle one-shot arrival settle pop when snapping out of a brisk flick
        if self.blob_morph > 0.45:
            self._land_pop_armed = True
        elif (
            self._land_pop_armed
            and self.cfg.click_squish
            and not left_down
            and target_morph == 0.0
            and self.blob_morph < 0.14
        ):
            self._land_pop_armed = False
            self._squish_vel += 0.95
            squish_active = True

        blur_str = self._p_float("blur_strength")
        if blur_str <= 0.01 or speed <= thresh * 0.65:
            target_blur = 0.0
        else:
            b_t = (speed - thresh * 0.65) / 1450.0
            if b_t > 1.0:
                b_t = 1.0
            target_blur = b_t * (blur_str if blur_str < 2.0 else 2.0)

        blur_tau = 0.020 if target_blur >= self.blur_amt else 0.028
        self.blur_amt += (target_blur - self.blur_amt) * (1.0 - exp(-dt / blur_tau))
        if self.blur_amt < 0.01 and target_blur == 0.0:
            self.blur_amt = 0.0

        if squish_active:
            # Slightly under-damped spring for a crisp tactile click & release rebound
            stiffness = 540.0
            damping = 22.0
            acc = (squish_target - self.squish_scale) * stiffness - self._squish_vel * damping
            self._squish_vel += acc * dt
            self.squish_scale += self._squish_vel * dt
            if abs(squish_target - self.squish_scale) < 0.0015 and abs(self._squish_vel) < 0.01:
                self.squish_scale = squish_target
                self._squish_vel = 0.0

        if self.ripples:
            step_r = dt / 0.26
            for r in self.ripples:
                r.progress += step_r
            self.ripples = [r for r in self.ripples if r.progress < 1.0]

        visual_changed = (
            not prev_settled
            or not self._state_settled
            or animating_spinner
            or had_ripples
            or bool(self.ripples)
            or self.blob_morph > 0.0005
            or self.blur_amt > 0.01
            or abs(self.blob_morph - prev_morph) > 1e-4
            or abs(self.blur_amt - prev_blur) > 1e-3
            or abs(self.squish_scale - prev_squish) > 1e-4
            or abs(self.halo_fade - prev_halo) > 1e-3
            or abs(self.dpi_factor - prev_dpi) > 1e-4
        )
        return moved, visual_changed

    def compute_render_xy(
        self,
    ) -> tuple[list[float], list[float], list[float], list[float]]:
        """Zero-QPointF allocation render coordinate pipeline reusing scratch buffers."""
        nx_arr = self._node_x
        ny_arr = self._node_y
        hx = nx_arr[0]
        hy = ny_arr[0]
        ldx = self._buf_local_dx
        ldy = self._buf_local_dy
        for i in range(NUM_SPINE_NODES):
            ldx[i] = nx_arr[i] - hx
            ldy[i] = ny_arr[i] - hy

        dyn_scale = self.squish_scale
        cache_f = self._cache_dpi_factor if self._cache_dpi_factor > 1e-4 else 1e-4
        base_mul = dyn_scale * (self.dpi_factor / cache_f)
        bx_src = self._base_x
        by_src = self._base_y
        if abs(base_mul - 1.0) > 1e-4:
            bx = self._buf_base_x
            by = self._buf_base_y
            for i in range(NUM_SAMPLES):
                bx[i] = bx_src[i] * base_mul
                by[i] = by_src[i] * base_mul
        else:
            bx = bx_src
            by = by_src

        bm = self.blob_morph
        m = bm * bm * (3.0 - 2.0 * bm)
        if m <= 0.0005:
            return bx, by, ldx, ldy

        eff_scale = self.cfg.cursor_scale * self.dpi_factor
        max_stretch_px = 74.0 * self._p_float("stretchiness") * eff_scale
        if max_stretch_px > 116.0:
            max_stretch_px = 116.0

        blob_x, blob_y = build_curved_blob_xy(
            ldx,
            ldy,
            self.dir_x,
            self.dir_y,
            max_stretch_px,
            m,
            eff_scale * dyn_scale,
            self._buf_blob_x,
            self._buf_blob_y,
        )
        ox = self._buf_out_x
        oy = self._buf_out_y
        for i in range(NUM_SAMPLES):
            ox[i] = bx[i] + (blob_x[i] - bx[i]) * m
            oy[i] = by[i] + (blob_y[i] - by[i]) * m
        return ox, oy, ldx, ldy

    def compute_render_points(self) -> tuple[list[QPointF], list[QPointF]]:
        """Backward-compatible QPointF wrapper (external tests / previews)."""
        ox, oy, ldx, ldy = self.compute_render_xy()
        pts = [QPointF(ox[i], oy[i]) for i in range(NUM_SAMPLES)]
        ln = [QPointF(ldx[i], ldy[i]) for i in range(NUM_SPINE_NODES)]
        return pts, ln
