"""Procedural point densities for resolved, orbitable galaxy geometry."""

import numpy as np

# Reid et al. 2019, Table 2: observed azimuth interval, kink azimuth and
# radius, pitch on either side, and arm width (angles in degrees, radii in kpc).
MILKY_WAY_ARMS = (
    (5, 54, 18, 4.46, -1.0, 19.5, .14),
    (0, 104, 23, 4.91, 14.1, 12.1, .23),
    (2, 97, 24, 6.04, 17.1, 1.0, .27),
    (-8, 34, 9, 8.26, 11.4, 11.4, .31),
    (-23, 115, 40, 8.87, 10.3, 8.7, .35),
    (-16, 71, 18, 12.24, 3.0, 9.4, .65),
)
MILKY_WAY_RADIUS_PC = 18_000.0
MODEL_MIN_DISTANCE_PC = 13_000.0


def arm_radius(angle, kink, radius, pitch_before, pitch_after):
    pitch = np.where(angle < kink, pitch_before, pitch_after)
    return radius * np.exp(-np.tan(np.radians(pitch)) * np.radians(angle - kink))


def galaxy_cloud(radius, family="milkyway", seed=610, count=260_000):
    """Return 3D luminosity samples. Their density is a model of unresolved light."""
    rng = np.random.default_rng(seed)
    points, colors = [], []

    def add(xyz, tint, brightness):
        rgb = np.clip(np.asarray(tint) * brightness[:, None], 0, 255)
        points.append(xyz)
        colors.append(np.column_stack((rgb, np.full(len(rgb), 255))).astype(np.uint8))

    if family == "elliptical":
        distribution = rng.normal(size=(count, 3))
        direction = distribution / np.linalg.norm(distribution, axis=1)[:, None]
        radial = rng.power(1.2, count) ** 1.9
        add(direction * radial[:, None] * (1.0, .64, .81), (235, 208, 164),
            (.19 + .60 * (1 - radial)) * rng.uniform(.36, 1.1, count))
    else:
        stars = count * 3 // 5
        radial = rng.gamma(2, .21, stars)
        theta = rng.uniform(0, 2 * np.pi, stars)
        keep = radial < 1.0
        radial, theta = radial[keep], theta[keep]
        height = rng.normal(0, .018 + .026 * radial, len(radial))
        add(np.column_stack((radial * np.cos(theta), height, radial * np.sin(theta))),
            (136, 160, 222), (.18 + .30 * np.exp(-radial * 3)) * rng.uniform(.32, 1.09, len(radial)))

        if family == "triangulum":
            # M33 has a compact nuclear star cluster and no classical bulge
            # (Kormendy et al. 2010). These samples represent the inner disk.
            inner_count = count // 14
            inner_radius = rng.gamma(2, .047, inner_count)
            angle = rng.uniform(0, 2 * np.pi, inner_count)
            inner = np.column_stack((inner_radius * np.cos(angle),
                                     rng.normal(0, .012, inner_count),
                                     inner_radius * np.sin(angle)))
            add(inner, (172, 190, 235), .45 * np.exp(-inner_radius * 3) * rng.uniform(.32, 1.06, inner_count))
        elif family == "milkyway":
            # Wegg & Gerhard (2013), sections 7–8. The VVV red clump density
            # provides the exponential scales and the thickening along the bar.
            x, y, z = rng.laplace(size=(3, count // 5))
            x *= .70
            z *= .44
            y *= np.interp(abs(x), (0, .525, 1.125, 1.725), (.18, .25, .56, .46))
            supported = (abs(x) < 2.2) & (abs(y) < 1.1) & (abs(z) < 1.4)
            x, y, z = x[supported], y[supported], z[supported]
            theta = np.radians(27)
            xyz = np.column_stack((x * np.cos(theta) + z * np.sin(theta), y,
                                   -x * np.sin(theta) + z * np.cos(theta))) / (MILKY_WAY_RADIUS_PC / 1000)
            add(xyz, (255, 227, 157), rng.uniform(.42, 1.0, len(xyz)))
        else:
            bulge = count // 7
            xyz = rng.normal(size=(bulge, 3))
            xyz = xyz[np.max(np.abs(xyz), axis=1) < 2.65] * (.115, .037, .037)
            theta = np.radians(14)
            x, z = xyz[:, 0].copy(), xyz[:, 2].copy()
            xyz[:, 0], xyz[:, 2] = x * np.cos(theta) + z * np.sin(theta), -x * np.sin(theta) + z * np.cos(theta)
            add(xyz, (255, 227, 157), (.38 + .61 * np.exp(-np.linalg.norm(xyz, axis=1) * 9)) *
                rng.uniform(.42, 1.13, len(xyz)))

        if family == "milkyway":
            # Fits use the observed interval. Fainter extensions show continuity of
            # the model outside the parallax coverage, rather than catalogued stars.
            arms = MILKY_WAY_ARMS
        elif family == "irregular":
            arms = ()
        else:
            arms = ((0, 330, 0, .90, 15, 15, .079), (180, 510, 180, .90, 15, 15, .095))
        for lo, hi, kink, scale, pitch_a, pitch_b, width in arms:
            extended = family == "milkyway" and (hi - lo) > 50
            start, stop = (lo - 185, hi + 115) if extended else (lo, hi)
            amount = max(1, int(count / 13 * min(1.0, (stop - start) / 250)))
            angle = rng.uniform(start, stop, amount)
            offset = rng.normal(0, width, amount)
            radial = (arm_radius(angle, kink, scale, pitch_a, pitch_b) + offset) / (
                MILKY_WAY_RADIUS_PC / 1000 if family == "milkyway" else 1.0)
            keep = (radial > .13) & (radial < 1.0)
            radial, angle, offset = radial[keep], angle[keep], offset[keep]
            theta = np.radians(angle)
            height = rng.normal(0, .012 + radial * .01, len(radial))
            xyz = np.column_stack((-radial * np.cos(theta), height, radial * np.sin(theta)))
            knots = (np.sin(theta * 26 + scale) + np.cos(theta * 41)) > 1.38
            if family == "triangulum":
                knots |= (np.cos(theta * 17 - radial * 9) + np.sin(theta * 35)) > 1.44
            tint = np.where(knots[:, None], (252, 145, 170), (145, 192, 244))
            brightness = rng.uniform(.36, .97, len(radial)) * np.exp(-np.abs(offset / width) * .43)
            end_fade = np.clip(np.minimum(angle - start, stop - angle) / min(38, (stop - start) * .35), 0, 1)
            cloud_variation = .73 + .27 * np.sin(theta * 13 + scale) ** 2
            brightness *= end_fade * cloud_variation * np.where((angle >= lo) & (angle <= hi), 1.0, .77)
            add(xyz, tint, brightness)

    return (np.concatenate(points).astype(np.float32) * radius, np.concatenate(colors))
