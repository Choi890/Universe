from pathlib import Path
from functools import partial
from types import SimpleNamespace
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from universe.flight import propagate_probe
from universe.surfaces import (KERBEROS_LOBE_AXES, KERBEROS_LOBE_CENTERS, MOON_MODEL_DIR, dsk_surface_contact,
                               moon_plate_collision_mesh, moon_plate_contact,
                               radial_collision_grid, radial_grid_contact)


class ProbeOrbitTests(unittest.TestCase):
    def test_pan_contact_reaches_the_rotated_cassini_ridge(self):
        rotation = np.array(((0., -1., 0.), (1., 0., 0.), (0., 0., 1.)))
        trace = partial(moon_plate_contact, to_world=rotation, path=MOON_MODEL_DIR / "pan.obj")
        before = moon_plate_collision_mesh.cache_info()
        self.assertIsNone(trace(np.array([0., 1000., 0.]), np.array([0., -60., 0.])))
        self.assertEqual(moon_plate_collision_mesh.cache_info(), before)
        centers = np.zeros((1, 3))
        position, _, contact = propagate_probe(
            np.array([0., 30., 0.]), np.array([0., -60., 0.]), centers, centers,
            np.zeros(1), np.array([17.2]), 1., terrain_contacts={0: trace},
        )
        self.assertEqual(contact, 0)
        np.testing.assert_allclose(position, [0., 20.07315948, 0.], atol=1e-5)

    def test_arrokoth_flight_uses_rotated_surface_instead_of_bounding_sphere(self):
        from panda3d.core import Mat3, NodePath, Quat, Vec3

        from universe.ephemeris import Ephemeris, LOCAL_TO_IAU
        from universe.main import SolarSystemScene
        from universe.solar_data import AU_KM

        ephemeris = Ephemeris()
        orientation = ephemeris.orientation("arrokoth", 0.)
        quaternion = Quat()
        quaternion.setFromMatrix(Mat3(*orientation.T.flatten()))
        mesh = NodePath("Arrokoth")
        mesh.setQuat(quaternion)
        body = SimpleNamespace(
            spec=SimpleNamespace(key="arrokoth"),
            entity=SimpleNamespace(measured_surface=True, getQuat=mesh.getQuat),
        )
        center = np.array([[42. * AU_KM, 0., 0.]])
        iau_to_world = orientation[[0, 2, 1], :] @ LOCAL_TO_IAU.T
        velocity = iau_to_world @ [-60., 0., 0.]

        for height in (0., 12.):
            with self.subTest(height=height):
                start = center[0] + iau_to_world @ [30., 0., height]
                controller = SimpleNamespace(
                    probe_centers_km=lambda: center, start_et=0., sim_days=0.,
                    probe_radii=np.array([20.]), probe_attractors=(body,), probe_mu=np.zeros(1),
                    ephemeris=ephemeris, origin_au=start / AU_KM, probe_velocity=velocity.copy(),
                    probe_surface=None, place_body_positions=lambda: None,
                    au_to_scene_vec=lambda au: Vec3(*au[[0, 2, 1]]),
                )
                SolarSystemScene.advance_probe(controller, center, 1.)
                if height:
                    self.assertIsNone(controller.probe_surface)
                    np.testing.assert_allclose(controller.origin_au * AU_KM - center[0],
                                               start + velocity - center[0], atol=1e-5)
                else:
                    self.assertIs(controller.probe_surface[0], body)
                    self.assertIsNone(controller.probe_velocity)
                    offset = controller.origin_au * AU_KM - center[0]
                    np.testing.assert_allclose(iau_to_world.T @ offset, [14.95398, 0., 0.], atol=1e-5)

    def test_rosetta_probe_collision_distinguishes_nucleus_from_its_bounding_sphere(self):
        centers = np.zeros((1, 3))
        trace = partial(dsk_surface_contact, key="67p", to_world=np.eye(3)[[0, 2, 1]])
        velocity = np.array((0., 6., 0.))
        for x, z, expected in ((0., 0., 0), (-2., -1.4, None)):
            start = np.array((x, -3., z))
            position, _, contact = propagate_probe(
                start, velocity, centers, centers, np.zeros(1), np.array([2.62]), 1.,
                terrain_contacts={0: trace},
            )
            self.assertEqual(contact, expected)
            if expected is None:
                np.testing.assert_allclose(position, start + velocity)
            else:
                self.assertGreater(position[1], -2.0)
                self.assertLess(position[1], -1.0)

    def test_eros_probe_reaches_near_surface_inside_reference_ellipsoid(self):
        centers = np.zeros((1, 3))
        position, _, contact = propagate_probe(
            np.array([-25., 0., 0.]), np.array([20., 0., 0.]), centers, centers,
            np.zeros(1), np.array([17.]), 1.,
            terrain_contacts={0: partial(dsk_surface_contact, key="eros", to_world=np.eye(3))},
        )
        self.assertEqual(contact, 0)
        np.testing.assert_allclose(position, [-14.21670463, 0., 0.], atol=.0001)

    def test_phobos_and_deimos_contact_uses_rotated_terrain(self):
        centers = np.zeros((1, 3))
        to_world = np.array([[0., -1., 0.], [1., 0., 0.], [0., 0., 1.]])
        for key, reference, expected in (("phobos", 13., 12.56206486), ("deimos", 7.8, 7.379)):
            with self.subTest(body=key):
                trace = partial(dsk_surface_contact, key=key, to_world=to_world)
                position, _, contact = propagate_probe(
                    np.array([0., -30., 0.]), np.array([0., 40., 0.]), centers, centers,
                    np.zeros(1), np.array([reference]), 1., terrain_contacts={0: trace},
                )
                self.assertEqual(contact, 0)
                np.testing.assert_allclose(position, [0., -expected, 0.], atol=.0001)

    def test_dawn_plate_models_supply_ceres_and_vesta_contact_radii(self):
        centers = np.zeros((1, 3))
        for key, reference, expected in (("ceres", 487.3, 483.1691), ("vesta", 289., 289.89395)):
            with self.subTest(body=key):
                trace = partial(dsk_surface_contact, key=key, to_world=np.eye(3))
                position, _, contact = propagate_probe(
                    np.array([-520., 0., 0.]), np.array([250., 0., 0.]), centers, centers,
                    np.zeros(1), np.array([reference]), 1., terrain_contacts={0: trace},
                )
                self.assertEqual(contact, 0)
                np.testing.assert_allclose(position, [-expected, 0., 0.], atol=.0001)

    def test_probe_contact_reaches_low_terrain_on_rocky_bodies(self):
        centers = np.zeros((1, 3))
        for key, reference in (("moon", 1737.4), ("mars", 3396.19), ("mercury", 2440.53),
                               ("venus", 6051.8), ("titan", 2575.15)):
            with self.subTest(body=key):
                terrain = radial_collision_grid(key)
                grid, outer, _ = terrain
                row, column = np.unravel_index(grid.argmin(), grid.shape)
                theta = (row + .5) * np.pi / grid.shape[0]
                phi = (column + .5) * 2 * np.pi / grid.shape[1]
                ray = np.array([np.cos(phi) * np.sin(theta), np.cos(theta), np.sin(phi) * np.sin(theta)])
                trace = partial(radial_grid_contact, to_world=np.eye(3), terrain=terrain)
                position, _, contact = propagate_probe(
                    ray * (outer + 20.), ray * -100., centers, centers, np.zeros(1),
                    np.array([reference]), 1., terrain_contacts={0: trace},
                )
                self.assertEqual(contact, 0)
                self.assertAlmostEqual(np.linalg.norm(position), grid[row, column], places=5)
                self.assertLess(np.linalg.norm(position), reference - 1.)

    def test_enceladus_hits_cassini_surface_before_reference_ellipsoid(self):
        centers = np.zeros((1, 3))
        trace = partial(dsk_surface_contact, key="enceladus", to_world=np.eye(3))
        for start in (-280., -252.):
            position, _, contact = propagate_probe(
                np.array([start, 0., 0.]), np.array([50., 0., 0.]),
                centers, centers, np.zeros(1), np.array([256.6]), 1.,
                terrain_contacts={0: trace},
            )
            self.assertEqual(contact, 0)
            np.testing.assert_allclose(position, [-257.238709, 0., 0.], atol=.0001)
        self.assertIsNone(trace(np.array([-280., 0., 0.]), np.array([10., 0., 0.])))

    def test_probe_inside_overlapping_lobes_recovers_to_exposed_surface(self):
        centers = np.zeros((1, 3))
        lobes = KERBEROS_LOBE_CENTERS, np.eye(3)[None, :, :] / KERBEROS_LOBE_AXES[:, :, None]
        for x, expected in ((0., 7.5), (-.1, -7.5), (.1, 7.5)):
            with self.subTest(x=x):
                position, _, contact = propagate_probe(
                    np.array([x, 0., 0.]), np.zeros(3), centers, centers, np.zeros(1),
                    np.array([7.5]), 1., compound_contacts={0: lobes},
                )
                self.assertEqual(contact, 0)
                np.testing.assert_allclose(position, [expected, 0., 0.])

    def test_swept_kerberos_contact_respects_neck_and_returns_original_body(self):
        centers = np.array([[100., 0., 0.], [0., 0., 0.]])
        lobes = KERBEROS_LOBE_CENTERS, np.eye(3)[None, :, :] / KERBEROS_LOBE_AXES[:, :, None]
        velocity = np.array([0., 20., 0.])
        for z, expected in ((3.2, None), (0., 1)):
            with self.subTest(z=z):
                position, _, contact = propagate_probe(
                    np.array([2.4, -10., z]), velocity, centers, centers, np.zeros(2),
                    np.array([1., 7.5]), 1., compound_contacts={1: lobes},
                )
                self.assertEqual(contact, expected)
                if contact is not None:
                    distances = np.linalg.norm((position - KERBEROS_LOBE_CENTERS) / KERBEROS_LOBE_AXES, axis=1)
                    self.assertAlmostEqual(distances.min(), 1.)

    def test_rotated_ellipsoid_contacts_at_polar_radius(self):
        centers = np.zeros((1, 3))
        # The polar axis points along world X.
        world_to_unit = np.array([[[0., 0.5, 0.], [0., 0., 0.5], [1., 0., 0.]]])
        position, _, contact = propagate_probe(
            np.array([3., 0., 0.]), np.array([-6., 0., 0.]), centers, centers,
            np.zeros(1), np.array([1.5]), 1., contact_frames=world_to_unit,
        )
        self.assertEqual(contact, 0)
        np.testing.assert_allclose(position, [1., 0., 0.])

    def test_fast_probe_hits_first_of_two_small_bodies(self):
        centers = np.array([[7., 0., 0.], [3., 0., 0.]])
        position, velocity, contact = propagate_probe(
            np.zeros(3), np.array([10., 0., 0.]), centers, centers,
            np.zeros(2), np.full(2, .1), seconds=1.0,
        )
        self.assertEqual(contact, 1)
        np.testing.assert_allclose(position, [2.9, 0., 0.])
        np.testing.assert_array_equal(velocity, np.zeros(3))

    def test_moving_body_crosses_stationary_probe(self):
        initial = np.array([[-3., .06, 0.]])
        final = np.array([[3., .06, 0.]])
        position, _, contact = propagate_probe(
            np.zeros(3), np.zeros(3), initial, final, np.zeros(1),
            np.array([.1]), seconds=1.0,
        )
        self.assertEqual(contact, 0)
        np.testing.assert_allclose(position, [3.08, 0., 0.], atol=1e-12)

    def test_circular_orbit_returns_to_start(self):
        centers = np.zeros((1, 3))
        mu = np.array([398600.435])
        radii = np.array([6378.0])
        radius = 7000.0
        initial_position = np.array([radius, 0.0, 0.0])
        speed = np.sqrt(mu[0] / radius)
        initial_velocity = np.array([0.0, speed, 0.0])
        position, velocity, contact = propagate_probe(
            initial_position, initial_velocity, centers, centers, mu, radii,
            seconds=2 * np.pi * radius / speed,
        )
        self.assertIsNone(contact)
        self.assertLess(np.linalg.norm(position - initial_position), 5.0)
        self.assertAlmostEqual(np.linalg.norm(velocity), speed, places=3)

    def test_descent_stops_at_surface(self):
        centers = np.zeros((1, 3))
        position, velocity, contact = propagate_probe(
            np.array([6400.0, 0.0, 0.0]), np.array([-2.0, 0.0, 0.0]),
            centers, centers, np.array([398600.435]), np.array([6378.0]), seconds=20.0,
        )
        self.assertIsNotNone(contact)
        self.assertAlmostEqual(np.linalg.norm(position), 6378.0)
        self.assertEqual(np.linalg.norm(velocity), 0.0)
