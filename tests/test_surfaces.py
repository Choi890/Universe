from pathlib import Path
import sys
import unittest

import numpy as np
from PIL import Image


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from universe.surfaces import (EARTH_EQUATOR_KM, EARTH_POLE_KM, globe_geometry, load_radial_grid,
                               load_reference_radii, sample_radial_grid)


class SurfaceTests(unittest.TestCase):
    def test_dawn_grid_prime_meridian_agrees_with_shape_kernel(self):
        for key, scale, prime_radius in (("ceres", 487.3, 483.1691), ("vesta", 289., 289.89395)):
            with self.subTest(body=key):
                grid = load_radial_grid(key)
                self.assertEqual(grid.shape, (1024, 2048))
                radius = sample_radial_grid(grid, np.array([.5]), np.array([.5]))[0] * scale
                self.assertAlmostEqual(float(radius), prime_radius, delta=.35)

    def test_earth_terrain_keeps_ocean_at_sea_level_and_retains_himalayan_relief(self):
        grid = load_radial_grid("earth")
        self.assertEqual(grid.shape, (2700, 5400))
        ocean = sample_radial_grid(grid, np.array([(180. - 140.) / 360.]), np.array([.5]))
        self.assertAlmostEqual(float(ocean[0]) * EARTH_EQUATOR_KM, EARTH_EQUATOR_KM, delta=.002)
        latitude = np.deg2rad(27.9881)
        geocentric = np.arctan(np.tan(latitude) * (EARTH_POLE_KM / EARTH_EQUATOR_KM)**2)
        summit = sample_radial_grid(grid, np.array([(180. + 86.925) / 360.]),
                                   np.array([.5 - geocentric / np.pi]))
        ellipsoid = 1. / np.hypot(np.cos(geocentric) / EARTH_EQUATOR_KM, np.sin(geocentric) / EARTH_POLE_KM)
        self.assertGreater(float(summit[0]) * EARTH_EQUATOR_KM - ellipsoid, 6.)
    def test_moon_and_mars_use_the_full_16_pixel_per_degree_sources(self):
        science = Path(__file__).resolve().parents[1] / "assets" / "science"
        moon = load_radial_grid("moon")
        mars = load_radial_grid("mars")
        self.assertEqual(moon.shape, (2880, 5760))
        self.assertEqual(mars.shape, moon.shape)
        with Image.open(science / "ldem_16_uint.tif") as image:
            self.assertAlmostEqual(float(moon[1600, 1100]) * 1737.4,
                                   1727.4 + image.getpixel((1100, 1600)) * .0005, delta=.001)
        source = np.memmap(science / "megr90n000eb.img", dtype=">i2", mode="r", shape=mars.shape)
        self.assertAlmostEqual(float(mars[1600, 2880]) * 3396.19,
                               3396. + source[1600, 0] * .001, delta=.001)

    def test_enceladus_mesh_uses_cassini_radius_grid(self):
        grid = load_radial_grid("enceladus")
        self.assertEqual(grid.shape, (1024, 2048))
        vertices, normals, _ = globe_geometry(64, 32, radial_grid=grid)
        np.testing.assert_allclose(np.linalg.norm(normals, axis=1), 1.)
        self.assertAlmostEqual(np.linalg.norm(vertices[16 * 65 + 32]) * 256.6, 257.24, delta=.15)
        self.assertGreater(np.ptp(grid) * 256.6, 8.)

    def test_kerberos_mesh_has_measured_envelope_and_a_narrower_neck(self):
        vertices, normals, _ = globe_geometry(256, 128, bilobed=True)
        vertices *= 7.5
        np.testing.assert_allclose(np.ptp(vertices, axis=0), (15., 7., 8.), atol=.02)
        x, _, z = vertices.T
        neck = np.max(np.abs(z[np.abs(x - 2.4) < .1]))
        small_lobe = np.max(np.abs(z[np.abs(x - 3.6) < .1]))
        self.assertLess(neck, small_lobe)
        np.testing.assert_allclose(np.linalg.norm(normals, axis=1), 1.)

    def test_reference_ellipsoid_uses_the_polar_radius_on_scene_y(self) -> None:
        radii = load_reference_radii()["saturn"]
        vertices, normals, _ = globe_geometry(16, 8, radii)
        self.assertAlmostEqual(vertices[0, 1], 54364 / 60268)
        np.testing.assert_allclose(normals[0], (0, 1, 0))
        np.testing.assert_allclose(vertices[4 * 17], (1, 0, 0), atol=1e-15)

    def test_laser_grids_produce_closed_meshes_with_outward_normals(self) -> None:
        for key in ("mars", "moon"):
            with self.subTest(body=key):
                grid = load_radial_grid(key)
                self.assertIsNotNone(grid)
                vertices, normals, uvs = globe_geometry(64, 32, radial_grid=grid)
                self.assertGreater(np.ptp(np.linalg.norm(vertices, axis=1)), 0.005)
                self.assertGreater(np.min(np.sum(vertices * normals, axis=1)), 0.9)
                np.testing.assert_array_equal(vertices[::65], vertices[64::65])
                np.testing.assert_array_equal(normals[::65], normals[64::65])
                np.testing.assert_allclose(uvs[[0, 64], 0], (0, 1))

    def test_reprocessed_cloud_maps_have_no_unlit_projection_rows(self) -> None:
        textures = Path(__file__).resolve().parents[1] / "assets" / "textures"
        for key, source in (("saturn", "cassini"), ("uranus", "opal"), ("neptune", "opal")):
            with self.subTest(body=key), Image.open(textures / f"{key}_{source}.png") as image:
                if key == "saturn":
                    self.assertEqual(image.size, (3600, 1800))
                brightness = np.asarray(image.convert("L"), dtype=float).mean(axis=1)
                self.assertGreater(brightness.min(), 100)
                self.assertLess(np.abs(np.diff(brightness)).max(), 12)

    def test_uranus_cloud_map_masks_partial_filter_coverage(self) -> None:
        path = Path(__file__).resolve().parents[1] / "assets" / "textures" / "uranus_opal.png"
        with Image.open(path) as image:
            rgb = np.asarray(image.convert("RGB"), dtype=int)
        self.assertGreater(rgb.min(), 120)
        np.testing.assert_array_equal(rgb[:, :, 2] - rgb[:, :, 1], 10)
        self.assertLess(np.abs(np.diff(rgb[:, :, 1], axis=1)).max(), 12)

    def test_saturn_ring_profile_has_the_cassini_division_and_encke_gap(self) -> None:
        path = Path(__file__).resolve().parents[1] / "assets" / "textures" / "saturn_rings.png"
        with Image.open(path) as image:
            opacity = np.asarray(image.getchannel("A"))[0]
        radius = np.linspace(66970, 140230, len(opacity))
        opacity_at_radius = np.interp([105000, 120000, 130000, 133589, 139000, 140200], radius, opacity)
        b_ring, division, a_ring, encke, outer_gap, f_ring = opacity_at_radius
        self.assertGreater(b_ring, a_ring)
        self.assertGreater(a_ring, division)
        self.assertLess(encke, division)
        self.assertEqual(outer_gap, 0)
        self.assertGreater(f_ring, division)
