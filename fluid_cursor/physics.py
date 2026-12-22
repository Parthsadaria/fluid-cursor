from collections import deque
from dataclasses import dataclass
import math
import time
from PyQt6.QtCore import QPoint, QPointF

from .config import CursorConfig
from .geometry import build_curved_blob_samples, lerp_pt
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
        self.active_state = "arrow"
        self._blended_base: list[QPointF] = [
            QPointF(p) for p in self._state_cache["arrow"]
        ]
        self._state_settled = True

        now = time.perf_counter()
        self.last_pos = init_pos
        self._last_time = now
        self._last_move_time = now
        self._pos_history: deque[tuple[float, float, float]] = deque(
            [(now, float(init_pos.x()), float(init_pos.y()))]
        )
        self.nodes: list[QPointF] = [
            QPointF(float(init_pos.x()), float(init_pos.y()))
            for _ in range(NUM_SPINE_NODES)
        ]

        self.vel_x = 0.0
        self.vel_y = 0.0
        self.dir_x = -0.65
        self.dir_y = -0.76
        self.blob_morph = 0.0
        self.blur_amt = 0.0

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
        self._pos_history.clear()
        self._pos_history.append((now, float(pos.x()), float(pos.y())))
        self.nodes = [
            QPointF(float(pos.x()), float(pos.y())) for _ in range(NUM_SPINE_NODES)
        ]
        self.vel_x = 0.0
        self.vel_y = 0.0
        self.blob_morph = 0.0
        self.blur_amt = 0.0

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
        dt = max(1e-4, min(0.05, now - self._last_time))
        self._last_time = now

        moved = pos != self.last_pos
        if moved:
            self.last_pos = pos
            self._last_move_time = now
            self._pos_history.append((now, float(pos.x()), float(pos.y())))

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

        squish_target = 0.86 if (left_down and self.cfg.click_squish) else 1.0
        squish_active = (
            abs(self.squish_scale - squish_target) > 0.002
            or abs(self._squish_vel) > 0.01
        )
        animating_spinner = self.active_state in ("wait", "progress")
        target_halo = 1.0 if self._p_bool("presentation_mode") else 0.0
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

        if halo_active:
            halo_alpha = 1.0 - math.exp(-dt / 0.04)
            self.halo_fade += (target_halo - self.halo_fade) * halo_alpha
            if abs(target_halo - self.halo_fade) <= 0.004:
                self.halo_fade = target_halo
        else:
            self.halo_fade = target_halo

        if dpi_active:
            dpi_alpha = 1.0 - math.exp(-dt / 0.036)
            self.dpi_factor += (self.target_dpi_factor - self.dpi_factor) * dpi_alpha
            if abs(self.target_dpi_factor - self.dpi_factor) <= 0.002:
                self.dpi_factor = self.target_dpi_factor
                self.rebuild_scale()
                self._dpi_settled_pending = True

        while len(self._pos_history) > 2 and (now - self._pos_history[0][0]) > 0.028:
            self._pos_history.popleft()

        if (now - self._last_move_time) > 0.018 or len(self._pos_history) < 2:
            target_vx, target_vy = 0.0, 0.0
        else:
            t0, x0, y0 = self._pos_history[0]
            t1, x1, y1 = self._pos_history[-1]
            span = max(t1 - t0, 0.005)
            target_vx = (x1 - x0) / span
            target_vy = (y1 - y0) / span

        vel_tau = 0.014 if (target_vx != 0.0 or target_vy != 0.0) else 0.010
        vel_alpha = 1.0 - math.exp(-dt / vel_tau)
        self.vel_x += (target_vx - self.vel_x) * vel_alpha
        self.vel_y += (target_vy - self.vel_y) * vel_alpha

        speed = math.hypot(self.vel_x, self.vel_y)
        if speed > 30.0:
            self.dir_x = self.vel_x / speed
            self.dir_y = self.vel_y / speed

        stretch = self._p_float("stretchiness")
        morph_spd = self._p_float("morph_speed")
        thresh = self._p_float("threshold_speed")

        self.nodes[0] = QPointF(float(pos.x()), float(pos.y()))
        base_link_tau = 0.0046 * (0.45 + 0.55 * stretch)
        if speed < thresh:
            base_link_tau /= (1.15 * morph_spd)
        link_alpha = 1.0 - math.exp(-dt / max(0.0015, base_link_tau))

        for i in range(1, NUM_SPINE_NODES):
            prev_n = self.nodes[i - 1]
            curr_n = self.nodes[i]
            self.nodes[i] = QPointF(
                curr_n.x() + (prev_n.x() - curr_n.x()) * link_alpha,
                curr_n.y() + (prev_n.y() - curr_n.y()) * link_alpha,
            )

        if not self._state_settled:
            target_pts = self._state_cache[self.active_state]
            s_tau = 0.034 / morph_spd
            s_alpha = 1.0 - math.exp(-dt / s_tau)
            max_err = 0.0
            for i in range(len(self._blended_base)):
                cur = self._blended_base[i]
                tgt = target_pts[i]
                nx = cur.x() + (tgt.x() - cur.x()) * s_alpha
                ny = cur.y() + (tgt.y() - cur.y()) * s_alpha
                self._blended_base[i] = QPointF(nx, ny)
                err = abs(tgt.x() - nx) + abs(tgt.y() - ny)
                if err > max_err:
                    max_err = err
            if max_err < 0.04:
                self._blended_base = [QPointF(p) for p in target_pts]
                self._state_settled = True

        full_blob_speed = thresh + 820.0
        if speed <= thresh:
            target_morph = 0.0
        else:
            raw_t = max(
                0.0,
                min(
                    1.0,
                    (speed - thresh)
                    / max(full_blob_speed - thresh, 1.0),
                ),
            )
            target_morph = raw_t * raw_t * (3.0 - 2.0 * raw_t)

        tau_morph = (
            0.036 if target_morph >= self.blob_morph else 0.052
        ) / morph_spd
        self.blob_morph += (target_morph - self.blob_morph) * (
            1.0 - math.exp(-dt / tau_morph)
        )
        if self.blob_morph < 1e-3 and target_morph == 0.0:
            self.blob_morph = 0.0

        blur_str = self._p_float("blur_strength")
        if blur_str <= 0.01 or speed <= thresh * 0.65:
            target_blur = 0.0
        else:
            b_t = max(
                0.0, min(1.0, (speed - thresh * 0.65) / 1450.0)
            )
            target_blur = b_t * min(2.0, blur_str)

        blur_tau = 0.022 if target_blur >= self.blur_amt else 0.032
        self.blur_amt += (target_blur - self.blur_amt) * (
            1.0 - math.exp(-dt / blur_tau)
        )
        if self.blur_amt < 0.01 and target_blur == 0.0:
            self.blur_amt = 0.0

        if squish_active:
            stiffness = 460.0
            damping = 28.0
            acc = (squish_target - self.squish_scale) * stiffness - self._squish_vel * damping
            self._squish_vel += acc * dt
            self.squish_scale += self._squish_vel * dt
            if abs(squish_target - self.squish_scale) < 0.0015 and abs(self._squish_vel) < 0.01:
                self.squish_scale = squish_target
                self._squish_vel = 0.0

        if self.ripples:
            for r in self.ripples:
                r.progress += dt / 0.24
            self.ripples = [r for r in self.ripples if r.progress < 1.0]

        return moved, True

    def compute_render_points(self) -> tuple[list[QPointF], list[QPointF]]:
        head = self.nodes[0]
        local_nodes = [QPointF(n.x() - head.x(), n.y() - head.y()) for n in self.nodes]

        dyn_scale = self.squish_scale
        dpi_ratio = self.dpi_factor / max(self._cache_dpi_factor, 1e-4)
        base_mul = dyn_scale * dpi_ratio

        if abs(base_mul - 1.0) > 1e-4:
            base_pts = [
                QPointF(p.x() * base_mul, p.y() * base_mul)
                for p in self._blended_base
            ]
        else:
            base_pts = self._blended_base

        m = self.blob_morph * self.blob_morph * (3.0 - 2.0 * self.blob_morph)
        if m <= 0.0005:
            return base_pts, local_nodes

        eff_scale = self.cfg.cursor_scale * self.dpi_factor
        max_stretch_px = min(
            116.0, 74.0 * self._p_float("stretchiness") * eff_scale
        )
        blob_samples = build_curved_blob_samples(
            local_nodes,
            self.dir_x,
            self.dir_y,
            max_stretch_px,
            m,
            eff_scale * dyn_scale,
        )
        morphed = [lerp_pt(a, b, m) for a, b in zip(base_pts, blob_samples)]
        return morphed, local_nodes
