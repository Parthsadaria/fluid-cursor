import math
from PyQt6.QtCore import QPointF
from PyQt6.QtGui import QPainterPath

NUM_SAMPLES = 64
CANONICAL_START_ANGLE = math.radians(-122.0)  # Shared seam angle prevents twist across all morphs


def lerp_pt(a: QPointF, b: QPointF, t: float) -> QPointF:
    return QPointF(a.x() + (b.x() - a.x()) * t, a.y() + (b.y() - a.y()) * t)


def normalize(x: float, y: float, fallback: tuple[float, float]) -> tuple[float, float]:
    d = math.hypot(x, y)
    if d < 1e-5:
        return fallback
    return (x / d, y / d)


def signed_area(poly: list[QPointF]) -> float:
    """In screen coords (+x right, +y down), positive area means clockwise."""
    n = len(poly)
    area = 0.0
    for i in range(n):
        p1 = poly[i]
        p2 = poly[(i + 1) % n]
        area += p1.x() * p2.y() - p2.x() * p1.y()
    return 0.5 * area


def ensure_clockwise(poly: list[QPointF]) -> list[QPointF]:
    return list(reversed(poly)) if signed_area(poly) < 0.0 else poly


def rotate_points(points: list[QPointF], angle_deg: float) -> list[QPointF]:
    rad = math.radians(angle_deg)
    ca, sa = math.cos(rad), math.sin(rad)
    return [QPointF(p.x() * ca - p.y() * sa, p.x() * sa + p.y() * ca) for p in points]


def resample_closed_polygon(
    poly: list[QPointF], num_samples: int = NUM_SAMPLES, start_fraction: float = 0.0
) -> list[QPointF]:
    """Uniformly resamples a closed polygon by arc length starting at start_fraction [0, 1)."""
    m = len(poly)
    if m < 3:
        return [QPointF(0.0, 0.0)] * num_samples

    cum: list[float] = [0.0]
    total = 0.0
    for i in range(m):
        p1 = poly[i]
        p2 = poly[(i + 1) % m]
        total += math.hypot(p2.x() - p1.x(), p2.y() - p1.y())
        cum.append(total)

    if total < 1e-6:
        return [QPointF(poly[0])] * num_samples

    start_frac = start_fraction % 1.0
    result: list[QPointF] = []
    seg_idx = 0

    for k in range(num_samples):
        frac = (start_frac + k / num_samples) % 1.0
        target = frac * total

        if seg_idx >= m or cum[seg_idx] > target:
            seg_idx = 0
        while seg_idx < m - 1 and cum[seg_idx + 1] < target:
            seg_idx += 1

        seg_len = cum[seg_idx + 1] - cum[seg_idx]
        local_t = max(0.0, min(1.0, (target - cum[seg_idx]) / max(seg_len, 1e-6)))
        result.append(lerp_pt(poly[seg_idx], poly[(seg_idx + 1) % m], local_t))

    return result


def align_samples_to_angle(
    samples: list[QPointF], target_angle: float = CANONICAL_START_ANGLE
) -> list[QPointF]:
    """Rotates sample indexing so index 0 aligns with target_angle from centroid."""
    n = len(samples)
    if n == 0:
        return samples
    cx = sum(p.x() for p in samples) / n
    cy = sum(p.y() for p in samples) / n

    best_idx = 0
    best_diff = 1e9
    for i, p in enumerate(samples):
        ang = math.atan2(p.y() - cy, p.x() - cx)
        diff = abs((ang - target_angle + math.pi) % (2.0 * math.pi) - math.pi)
        if diff < best_diff:
            best_diff = diff
            best_idx = i

    return samples[best_idx:] + samples[:best_idx]


def build_filleted_polygon(
    verts: list[QPointF],
    radii: list[float] | float,
    arc_steps: int = 8,
) -> list[QPointF]:
    """
    Applies exact circular-arc fillets to both convex and concave corners
    of a closed polygon so every cursor state shares the same plump softness.
    """
    n_v = len(verts)
    if isinstance(radii, (int, float)):
        rad_list = [float(radii)] * n_v
    else:
        rad_list = [float(r) for r in radii]

    poly: list[QPointF] = []
    for i in range(n_v):
        curr_v = verts[i]
        prev_v = verts[(i - 1) % n_v]
        next_v = verts[(i + 1) % n_v]

        in_dx, in_dy = prev_v.x() - curr_v.x(), prev_v.y() - curr_v.y()
        out_dx, out_dy = next_v.x() - curr_v.x(), next_v.y() - curr_v.y()
        len_in = math.hypot(in_dx, in_dy)
        len_out = math.hypot(out_dx, out_dy)

        if len_in < 1e-5 or len_out < 1e-5 or rad_list[i] <= 1e-4:
            poly.append(curr_v)
            continue

        ux_in, uy_in = in_dx / len_in, in_dy / len_in
        ux_out, uy_out = out_dx / len_out, out_dy / len_out
        dot = max(-0.9999, min(0.9999, ux_in * ux_out + uy_in * uy_out))

        # Nearly straight edge (180 deg) needs no fillet
        if dot < -0.998:
            poly.append(curr_v)
            continue

        half_theta = 0.5 * math.acos(dot)
        tan_ht = max(1e-4, math.tan(half_theta))
        sin_ht = max(1e-4, math.sin(half_theta))

        dist = min(rad_list[i] / tan_ht, 0.46 * min(len_in, len_out))
        r_eff = dist * tan_ht

        t_in = QPointF(curr_v.x() + ux_in * dist, curr_v.y() + uy_in * dist)
        t_out = QPointF(curr_v.x() + ux_out * dist, curr_v.y() + uy_out * dist)

        bx, by = normalize(ux_in + ux_out, uy_in + uy_out, (1.0, 0.0))
        center = QPointF(
            curr_v.x() + bx * (r_eff / sin_ht),
            curr_v.y() + by * (r_eff / sin_ht),
        )

        ang_in = math.atan2(t_in.y() - center.y(), t_in.x() - center.x())
        ang_out = math.atan2(t_out.y() - center.y(), t_out.x() - center.x())
        delta = (ang_out - ang_in + math.pi) % (2.0 * math.pi) - math.pi

        for s in range(arc_steps + 1):
            a = ang_in + delta * (s / arc_steps)
            poly.append(
                QPointF(center.x() + math.cos(a) * r_eff, center.y() + math.sin(a) * r_eff)
            )

    return ensure_clockwise(poly)


def finalize_state_shape(
    raw_poly: list[QPointF],
    pin_index_zero: bool = False,
) -> list[QPointF]:
    """Normalizes any closed contour into NUM_SAMPLES clockwise aligned points."""
    cw = ensure_clockwise(raw_poly)
    samples = resample_closed_polygon(cw, NUM_SAMPLES, start_fraction=0.0)
    if pin_index_zero:
        return samples
    return align_samples_to_angle(samples, CANONICAL_START_ANGLE)


def _build_smooth_spine(
    local_nodes: list[QPointF], max_len: float, blend: float
) -> tuple[list[QPointF], float]:
    if len(local_nodes) < 2 or blend <= 1e-4:
        return [QPointF(0.0, 0.0)], 0.0

    cum = [0.0]
    raw_len = 0.0
    for i in range(len(local_nodes) - 1):
        raw_len += math.hypot(
            local_nodes[i + 1].x() - local_nodes[i].x(),
            local_nodes[i + 1].y() - local_nodes[i].y(),
        )
        cum.append(raw_len)

    if raw_len < 0.8:
        return [QPointF(0.0, 0.0)], 0.0

    eff_len = max_len * math.tanh(raw_len / max(max_len, 1.0)) * blend
    if eff_len < 0.8:
        return [QPointF(0.0, 0.0)], 0.0

    k_pts = 9
    scale_ratio = eff_len / raw_len
    spine: list[QPointF] = [QPointF(0.0, 0.0)]
    seg_idx = 0
    for k in range(1, k_pts):
        target = (k / (k_pts - 1)) * raw_len
        while seg_idx < len(local_nodes) - 2 and cum[seg_idx + 1] < target:
            seg_idx += 1
        seg_l = cum[seg_idx + 1] - cum[seg_idx]
        t = max(0.0, min(1.0, (target - cum[seg_idx]) / max(seg_l, 1e-6)))
        p = lerp_pt(local_nodes[seg_idx], local_nodes[seg_idx + 1], t)
        spine.append(QPointF(p.x() * scale_ratio, p.y() * scale_ratio))

    for _ in range(2):
        smoothed = [spine[0]]
        for i in range(1, k_pts - 1):
            mx = 0.5 * (spine[i - 1].x() + spine[i + 1].x())
            my = 0.5 * (spine[i - 1].y() + spine[i + 1].y())
            smoothed.append(
                QPointF(
                    spine[i].x() + (mx - spine[i].x()) * 0.35,
                    spine[i].y() + (my - spine[i].y()) * 0.35,
                )
            )
        smoothed.append(spine[-1])
        spine = smoothed

    max_turn = 0.52
    clamped = [spine[0], spine[1]]
    prev_ang = math.atan2(spine[1].y() - spine[0].y(), spine[1].x() - spine[0].x())

    for i in range(2, k_pts):
        dx = spine[i].x() - spine[i - 1].x()
        dy = spine[i].y() - spine[i - 1].y()
        seg_d = math.hypot(dx, dy)
        if seg_d < 1e-5:
            clamped.append(QPointF(clamped[-1]))
            continue
        ang = math.atan2(dy, dx)
        diff = (ang - prev_ang + math.pi) % (2.0 * math.pi) - math.pi
        if diff > max_turn:
            ang = prev_ang + max_turn
        elif diff < -max_turn:
            ang = prev_ang - max_turn
        clamped.append(
            QPointF(
                clamped[-1].x() + math.cos(ang) * seg_d,
                clamped[-1].y() + math.sin(ang) * seg_d,
            )
        )
        prev_ang = ang

    return clamped, eff_len


def build_curved_blob_samples(
    local_nodes: list[QPointF],
    dir_x: float,
    dir_y: float,
    max_stretch_px: float,
    morph_blend: float,
    scale: float,
) -> list[QPointF]:
    """
    Builds a curved liquid droplet centered at (0, 0) following the recent arc,
    phase-aligned to CANONICAL_START_ANGLE so any state morphs into it twist-free.
    """
    spine, spine_len = _build_smooth_spine(local_nodes, max_stretch_px, morph_blend)

    stretch_ratio = spine_len / max(22.0 * scale, 1.0)
    head_r = (6.3 * scale) / math.sqrt(1.0 + 0.16 * stretch_ratio)

    if len(spine) < 2 or spine_len < 1.2:
        return [
            QPointF(
                math.cos(CANONICAL_START_ANGLE + (2.0 * math.pi * i) / NUM_SAMPLES)
                * head_r,
                math.sin(CANONICAL_START_ANGLE + (2.0 * math.pi * i) / NUM_SAMPLES)
                * head_r,
            )
            for i in range(NUM_SAMPLES)
        ]

    k = len(spine)
    fallback_dir = normalize(dir_x, dir_y, (-0.65, -0.76))

    fwds: list[tuple[float, float]] = []
    for i in range(k):
        if i == 0:
            fx, fy = normalize(
                spine[0].x() - spine[1].x(),
                spine[0].y() - spine[1].y(),
                fallback_dir,
            )
            w = min(1.0, spine_len / max(8.0 * scale, 1.0))
            fx, fy = normalize(
                fx * w + fallback_dir[0] * (1.0 - w),
                fy * w + fallback_dir[1] * (1.0 - w),
                fallback_dir,
            )
        elif i == k - 1:
            fx, fy = normalize(
                spine[k - 2].x() - spine[k - 1].x(),
                spine[k - 2].y() - spine[k - 1].y(),
                fwds[-1],
            )
        else:
            fx, fy = normalize(
                spine[i - 1].x() - spine[i + 1].x(),
                spine[i - 1].y() - spine[i + 1].y(),
                fwds[-1],
            )
        fwds.append((fx, fy))

    rights = [(-fy, fx) for fx, fy in fwds]
    radii = [head_r * (1.0 - 0.62 * ((i / (k - 1)) ** 1.15)) for i in range(k)]

    raw_poly: list[QPointF] = []

    fx0, fy0 = fwds[0]
    rx0, ry0 = rights[0]
    r0 = radii[0]
    cap_steps = 5
    for s in range(cap_steps + 1):
        a = (0.5 * math.pi * s) / cap_steps
        ca, sa = math.cos(a), math.sin(a)
        raw_poly.append(
            QPointF(
                spine[0].x() + (ca * fx0 + sa * rx0) * r0,
                spine[0].y() + (ca * fy0 + sa * ry0) * r0,
            )
        )

    for i in range(1, k):
        rx, ry = rights[i]
        ri = radii[i]
        raw_poly.append(QPointF(spine[i].x() + rx * ri, spine[i].y() + ry * ri))

    bx, by = -fwds[-1][0], -fwds[-1][1]
    rxl, ryl = rights[-1]
    rl = radii[-1]
    tail_steps = 6
    for s in range(1, tail_steps):
        a = (math.pi * s) / tail_steps
        ca, sa = math.cos(a), math.sin(a)
        raw_poly.append(
            QPointF(
                spine[-1].x() + (ca * rxl + sa * bx) * rl,
                spine[-1].y() + (ca * ryl + sa * by) * rl,
            )
        )

    for i in range(k - 1, 0, -1):
        rx, ry = rights[i]
        ri = radii[i]
        raw_poly.append(QPointF(spine[i].x() - rx * ri, spine[i].y() - ry * ri))

    for s in range(cap_steps):
        a = -0.5 * math.pi + (0.5 * math.pi * s) / cap_steps
        ca, sa = math.cos(a), math.sin(a)
        raw_poly.append(
            QPointF(
                spine[0].x() + (ca * fx0 + sa * rx0) * r0,
                spine[0].y() + (ca * fy0 + sa * ry0) * r0,
            )
        )

    phi = math.atan2(fy0, fx0)
    start_frac = ((CANONICAL_START_ANGLE - phi) / (2.0 * math.pi)) % 1.0
    return resample_closed_polygon(raw_poly, NUM_SAMPLES, start_fraction=start_frac)


def closed_catmull_rom_path(points: list[QPointF]) -> QPainterPath:
    """Converts a closed sample ring into a smooth C1 QPainterPath."""
    path = QPainterPath()
    n = len(points)
    if n < 3:
        return path

    path.moveTo(points[0])
    for i in range(n):
        p0 = points[(i - 1) % n]
        p1 = points[i]
        p2 = points[(i + 1) % n]
        p3 = points[(i + 2) % n]

        c1 = QPointF(
            p1.x() + (p2.x() - p0.x()) / 6.0,
            p1.y() + (p2.y() - p0.y()) / 6.0,
        )
        c2 = QPointF(
            p2.x() - (p3.x() - p1.x()) / 6.0,
            p2.y() - (p3.y() - p1.y()) / 6.0,
        )
        path.cubicTo(c1, c2, p2)

    path.closeSubpath()
    return path
