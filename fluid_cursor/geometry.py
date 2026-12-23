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


_INV_6 = 1.0 / 6.0
_TWO_PI = 2.0 * math.pi
_PI = math.pi
_CAP_STEPS = 5
_TAIL_STEPS = 6
_CAP_COS_POS = tuple(math.cos((0.5 * _PI * s) / _CAP_STEPS) for s in range(_CAP_STEPS + 1))
_CAP_SIN_POS = tuple(math.sin((0.5 * _PI * s) / _CAP_STEPS) for s in range(_CAP_STEPS + 1))
_CAP_COS_NEG = tuple(math.cos(-0.5 * _PI + (0.5 * _PI * s) / _CAP_STEPS) for s in range(_CAP_STEPS))
_CAP_SIN_NEG = tuple(math.sin(-0.5 * _PI + (0.5 * _PI * s) / _CAP_STEPS) for s in range(_CAP_STEPS))
_TAIL_COS = tuple(math.cos((_PI * s) / _TAIL_STEPS) for s in range(1, _TAIL_STEPS))
_TAIL_SIN = tuple(math.sin((_PI * s) / _TAIL_STEPS) for s in range(1, _TAIL_STEPS))
_UNIT_CIRCLE_X = tuple(
    math.cos(CANONICAL_START_ANGLE + (_TWO_PI * i) / NUM_SAMPLES)
    for i in range(NUM_SAMPLES)
)
_UNIT_CIRCLE_Y = tuple(
    math.sin(CANONICAL_START_ANGLE + (_TWO_PI * i) / NUM_SAMPLES)
    for i in range(NUM_SAMPLES)
)
_K_SPINE = 9
_TAPER = tuple(1.0 - 0.62 * ((i / (_K_SPINE - 1)) ** 1.15) for i in range(_K_SPINE))


def build_curved_blob_xy(
    node_dx: list[float],
    node_dy: list[float],
    dir_x: float,
    dir_y: float,
    max_stretch_px: float,
    morph_blend: float,
    scale: float,
    out_x: list[float] | None = None,
    out_y: list[float] | None = None,
) -> tuple[list[float], list[float]]:
    """
    Zero-QPointF allocation fast path for the curved liquid droplet contour.
    Uses soft tanh curvature clamping so tight turns bend smoothly without kinks.
    """
    hypot = math.hypot
    atan2 = math.atan2
    cos = math.cos
    sin = math.sin
    tanh = math.tanh
    sqrt = math.sqrt
    pi = _PI
    two_pi = _TWO_PI
    n_nodes = len(node_dx)
    n_samp = NUM_SAMPLES

    if out_x is None:
        out_x = [0.0] * n_samp
    if out_y is None:
        out_y = [0.0] * n_samp

    raw_len = 0.0
    cum = [0.0] * n_nodes
    if n_nodes >= 2 and morph_blend > 1e-4:
        for i in range(n_nodes - 1):
            raw_len += hypot(node_dx[i + 1] - node_dx[i], node_dy[i + 1] - node_dy[i])
            cum[i + 1] = raw_len

    eff_len = (
        max_stretch_px * tanh(raw_len / (max_stretch_px if max_stretch_px > 1.0 else 1.0)) * morph_blend
        if raw_len >= 0.8 and morph_blend > 1e-4
        else 0.0
    )

    denom_s = 22.0 * scale
    if denom_s < 1.0:
        denom_s = 1.0
    head_r = (6.3 * scale) / sqrt(1.0 + 0.16 * (eff_len / denom_s))

    if eff_len < 1.2:
        ux = _UNIT_CIRCLE_X
        uy = _UNIT_CIRCLE_Y
        for i in range(n_samp):
            out_x[i] = ux[i] * head_r
            out_y[i] = uy[i] * head_r
        return out_x, out_y

    # Resample spine evenly along raw arc
    k = _K_SPINE
    ratio = eff_len / raw_len
    sx = [0.0] * k
    sy = [0.0] * k
    seg_idx = 0
    inv_km1 = 1.0 / (k - 1)
    max_seg = n_nodes - 2
    for j in range(1, k):
        target = (j * inv_km1) * raw_len
        while seg_idx < max_seg and cum[seg_idx + 1] < target:
            seg_idx += 1
        seg_l = cum[seg_idx + 1] - cum[seg_idx]
        t = (target - cum[seg_idx]) / (seg_l if seg_l > 1e-6 else 1e-6)
        if t < 0.0:
            t = 0.0
        elif t > 1.0:
            t = 1.0
        ax = node_dx[seg_idx]
        ay = node_dy[seg_idx]
        sx[j] = (ax + (node_dx[seg_idx + 1] - ax) * t) * ratio
        sy[j] = (ay + (node_dy[seg_idx + 1] - ay) * t) * ratio

    # 2 gentle Laplacian smoothing passes (eliminates micro-jitter from raw mouse steps)
    for _ in range(2):
        nx = sx[:]
        ny = sy[:]
        for i in range(1, k - 1):
            mx = 0.5 * (sx[i - 1] + sx[i + 1])
            my = 0.5 * (sy[i - 1] + sy[i + 1])
            nx[i] = sx[i] + (mx - sx[i]) * 0.35
            ny[i] = sy[i] + (my - sy[i]) * 0.35
        sx = nx
        sy = ny

    # Soft tanh turn clamping (silky mercury bend even on sharp U-turns / fast circles)
    max_turn = 0.54
    inv_mt = 1.0 / max_turn
    cx = [0.0] * k
    cy = [0.0] * k
    cx[1] = sx[1]
    cy[1] = sy[1]
    prev_ang = atan2(sy[1], sx[1])
    for i in range(2, k):
        dx = sx[i] - sx[i - 1]
        dy = sy[i] - sy[i - 1]
        seg_d = hypot(dx, dy)
        if seg_d < 1e-5:
            cx[i] = cx[i - 1]
            cy[i] = cy[i - 1]
            continue
        ang = atan2(dy, dx)
        diff = (ang - prev_ang + pi) % two_pi - pi
        # Smooth asymptotic clamp — zero sudden angle snap
        ang = prev_ang + max_turn * tanh(diff * inv_mt)
        cx[i] = cx[i - 1] + cos(ang) * seg_d
        cy[i] = cy[i - 1] + sin(ang) * seg_d
        prev_ang = ang

    # Fallback direction
    d_fb = hypot(dir_x, dir_y)
    if d_fb < 1e-5:
        fbx, fby = -0.65, -0.76
    else:
        fbx, fby = dir_x / d_fb, dir_y / d_fb

    # Tangents & normals
    fx = [0.0] * k
    fy = [0.0] * k
    d0 = hypot(cx[0] - cx[1], cy[0] - cy[1])
    if d0 < 1e-5:
        t0x, t0y = fbx, fby
    else:
        t0x, t0y = (cx[0] - cx[1]) / d0, (cy[0] - cy[1]) / d0
    w_denom = 8.0 * scale
    w = eff_len / (w_denom if w_denom > 1.0 else 1.0)
    if w > 1.0:
        w = 1.0
    bx0 = t0x * w + fbx * (1.0 - w)
    by0 = t0y * w + fby * (1.0 - w)
    bd0 = hypot(bx0, by0)
    if bd0 < 1e-5:
        fx[0], fy[0] = fbx, fby
    else:
        fx[0], fy[0] = bx0 / bd0, by0 / bd0

    for i in range(1, k - 1):
        ux_ = cx[i - 1] - cx[i + 1]
        uy_ = cy[i - 1] - cy[i + 1]
        ud = hypot(ux_, uy_)
        if ud < 1e-5:
            fx[i], fy[i] = fx[i - 1], fy[i - 1]
        else:
            fx[i], fy[i] = ux_ / ud, uy_ / ud

    uxl = cx[k - 2] - cx[k - 1]
    uyl = cy[k - 2] - cy[k - 1]
    udl = hypot(uxl, uyl)
    if udl < 1e-5:
        fx[k - 1], fy[k - 1] = fx[k - 2], fy[k - 2]
    else:
        fx[k - 1], fy[k - 1] = uxl / udl, uyl / udl

    rx = [-y for y in fy]
    ry = fx
    taper = _TAPER
    radii = [head_r * taper[i] for i in range(k)]

    # Build raw closed contour in flat float lists (32 points — zero QPointF!)
    px: list[float] = []
    py: list[float] = []
    px_app = px.append
    py_app = py.append

    fx0, fy0 = fx[0], fy[0]
    rx0, ry0 = rx[0], ry[0]
    r0 = radii[0]
    s0x, s0y = cx[0], cy[0]
    for ca, sa in zip(_CAP_COS_POS, _CAP_SIN_POS):
        px_app(s0x + (ca * fx0 + sa * rx0) * r0)
        py_app(s0y + (ca * fy0 + sa * ry0) * r0)
    for i in range(1, k):
        ri = radii[i]
        px_app(cx[i] + rx[i] * ri)
        py_app(cy[i] + ry[i] * ri)
    bkx, bky = -fx[k - 1], -fy[k - 1]
    rxl, ryl = rx[k - 1], ry[k - 1]
    rl = radii[k - 1]
    slx, sly = cx[k - 1], cy[k - 1]
    for ca, sa in zip(_TAIL_COS, _TAIL_SIN):
        px_app(slx + (ca * rxl + sa * bkx) * rl)
        py_app(sly + (ca * ryl + sa * bky) * rl)
    for i in range(k - 1, 0, -1):
        ri = radii[i]
        px_app(cx[i] - rx[i] * ri)
        py_app(cy[i] - ry[i] * ri)
    for ca, sa in zip(_CAP_COS_NEG, _CAP_SIN_NEG):
        px_app(s0x + (ca * fx0 + sa * rx0) * r0)
        py_app(s0y + (ca * fy0 + sa * ry0) * r0)

    # Arc-length resample directly into out_x / out_y
    m = len(px)
    cum_p = [0.0] * (m + 1)
    total = 0.0
    for i in range(m):
        j = i + 1 if i + 1 < m else 0
        total += hypot(px[j] - px[i], py[j] - py[i])
        cum_p[i + 1] = total

    if total < 1e-6:
        p0x, p0y = px[0], py[0]
        for i in range(n_samp):
            out_x[i] = p0x
            out_y[i] = p0y
        return out_x, out_y

    phi = atan2(fy0, fx0)
    sf = ((CANONICAL_START_ANGLE - phi) / two_pi) % 1.0
    inv_ns = 1.0 / n_samp
    seg = 0
    for i in range(n_samp):
        frac = (sf + i * inv_ns) % 1.0
        target = frac * total
        if seg >= m or cum_p[seg] > target:
            seg = 0
        while seg < m - 1 and cum_p[seg + 1] < target:
            seg += 1
        seg_len = cum_p[seg + 1] - cum_p[seg]
        lt = (target - cum_p[seg]) / (seg_len if seg_len > 1e-6 else 1e-6)
        if lt < 0.0:
            lt = 0.0
        elif lt > 1.0:
            lt = 1.0
        nxt = seg + 1 if seg + 1 < m else 0
        ax = px[seg]
        ay = py[seg]
        out_x[i] = ax + (px[nxt] - ax) * lt
        out_y[i] = ay + (py[nxt] - ay) * lt

    return out_x, out_y


def closed_catmull_rom_path_xy(xs: list[float], ys: list[float]) -> QPainterPath:
    """Zero-QPointF C1 Catmull-Rom QPainterPath directly from flat coordinate arrays."""
    path = QPainterPath()
    n = len(xs)
    if n < 3:
        return path

    inv6 = _INV_6
    path.moveTo(xs[0], ys[0])
    cubic_to = path.cubicTo
    n_m1 = n - 1
    n_m2 = n - 2
    for i in range(n):
        im1 = i - 1
        ip1 = i + 1 if i < n_m1 else 0
        ip2 = i + 2 if i < n_m2 else i - n_m2
        x1 = xs[i]
        y1 = ys[i]
        x2 = xs[ip1]
        y2 = ys[ip1]
        cubic_to(
            x1 + (x2 - xs[im1]) * inv6,
            y1 + (y2 - ys[im1]) * inv6,
            x2 - (xs[ip2] - x1) * inv6,
            y2 - (ys[ip2] - y1) * inv6,
            x2,
            y2,
        )
    path.closeSubpath()
    return path


def closed_catmull_rom_path(points: list[QPointF]) -> QPainterPath:
    """Converts a closed sample ring into a smooth C1 QPainterPath."""
    if len(points) < 3:
        return QPainterPath()
    return closed_catmull_rom_path_xy([p.x() for p in points], [p.y() for p in points])
