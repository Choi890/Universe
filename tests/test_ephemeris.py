from datetime import datetime, timezone
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from universe.ephemeris import BARYCENTERS, DART_BINARY_IDS, Ephemeris, solar_flux
from universe.main import geographic_surface_vector
from universe.solar_data import AU_KM, MOONS, SOLAR_BODIES


class EphemerisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ephemeris = Ephemeris()
        cls.epoch = cls.ephemeris.epoch(datetime(2026, 11, 29, tzinfo=timezone.utc))

    def test_current_positions_resolve_to_body_centers(self):
        for body in (*SOLAR_BODIES, *MOONS):
            with self.subTest(body=body.key):
                position, source = self.ephemeris.position(body.key, self.epoch)
                self.assertEqual(source, "ESA Hera SPICE" if body.key in DART_BINARY_IDS else "JPL SPICE")
                self.assertTrue(np.isfinite(position).all())

    def test_display_positions_follow_exact_spice_at_realtime_spacing(self):
        ephemeris = self.ephemeris
        ephemeris.clear_display_positions()
        self.addCleanup(ephemeris.clear_display_positions)
        for offset in (0., .034, .12, .34, .49, .64, -.25):
            for body in (*SOLAR_BODIES, *MOONS):
                with self.subTest(body=body.key, offset=offset):
                    et = self.epoch + offset
                    position, source = ephemeris.display_position(body.key, et)
                    exact, exact_source = ephemeris.position(body.key, et)
                    self.assertEqual(source, exact_source)
                    self.assertLess(np.linalg.norm(position - exact) * AU_KM, .0001)

    def test_display_positions_switch_sources_at_coverage_edges(self):
        ephemeris = Ephemeris.__new__(Ephemeris)
        ephemeris.ids = {"jupiter": 599}
        ephemeris.coverage = {599: [(10., 10.05)], BARYCENTERS["jupiter"]: [(0., 100.)]}
        ephemeris._display_states = {}
        calls = []

        def geometric_state(key, et, _):
            calls.append(et)
            source = "center" if 10. <= et <= 10.05 else "barycenter"
            return np.array([100., 0., 0., 1., 0., 0.]), source

        ephemeris._geometric_ephemeris = geometric_state
        for et, source in ((9.99, "barycenter"), (10., "center"), (10.01, "center"),
                           (10.05, "center"), (10.06, "barycenter")):
            _, actual = ephemeris.display_position("jupiter", et)
            self.assertEqual(actual, source)
        self.assertEqual(calls, [9.99, 10., 10.05, 10.06])

    def test_rosetta_comet_rotation_is_only_used_inside_kernel_coverage(self):
        et = self.ephemeris.epoch(datetime(2015, 8, 13, tzinfo=timezone.utc))
        first = self.ephemeris.orientation("67p", et)
        hour_later = self.ephemeris.orientation("67p", et + 3600)
        np.testing.assert_allclose(first.T @ first, np.eye(3), atol=1e-12)
        self.assertGreater(np.linalg.norm(hour_later[:, 0] - first[:, 0]), .3)
        position, source = self.ephemeris.position("67p", et)
        self.assertEqual(source, "JPL SPICE")
        self.assertAlmostEqual(np.linalg.norm(position), 1.243, places=3)
        self.assertIsNone(self.ephemeris.orientation("67p", self.epoch))

    def test_no_saturn_center_outside_satellite_kernel_uses_barycenter(self):
        epoch = self.ephemeris.epoch(datetime(2050, 1, 1, tzinfo=timezone.utc))
        _, source = self.ephemeris.position("saturn", epoch)
        self.assertEqual(source, "JPL 질량중심")
        self.assertIsNone(self.ephemeris.position("titan", epoch))

    def test_charon_tracks_pluto_with_its_own_ephemeris_and_spin_frame(self):
        charon, source = self.ephemeris.position("charon", self.epoch)
        pluto, _ = self.ephemeris.position("pluto", self.epoch)
        self.assertEqual(source, "JPL SPICE")
        offset = (pluto - charon)[[0, 2, 1]]
        self.assertAlmostEqual(np.linalg.norm(offset) * AU_KM / 19600.0, 1., places=3)
        prime_meridian = -self.ephemeris.orientation("charon", self.epoch)[:, 0]
        self.assertGreater(prime_meridian @ (offset / np.linalg.norm(offset)), .999)

    def test_sat415_reverses_the_coorbital_moons_mean_distance_order(self):
        differences = []
        for year in (2025, 2026):
            epoch = self.ephemeris.epoch(datetime(year, 7, 1, tzinfo=timezone.utc))
            offsets = []
            for et in epoch + np.arange(168) * 14400.0:
                saturn, _ = self.ephemeris.position("saturn", et)
                janus, _ = self.ephemeris.position("janus", et)
                epimetheus, _ = self.ephemeris.position("epimetheus", et)
                offsets.append(np.linalg.norm(epimetheus - saturn) - np.linalg.norm(janus - saturn))
            differences.append(np.mean(offsets) * AU_KM)
        self.assertGreater(differences[0], 20.0)
        self.assertLess(differences[1], -20.0)

    def test_sat441_trojans_lead_or_trail_their_companion(self):
        saturn, _ = self.ephemeris.position("saturn", self.epoch)
        saturn_velocity, _ = self.ephemeris.velocity("saturn", self.epoch)
        for key, companion, direction in (("helene", "dione", 1), ("telesto", "tethys", 1),
                                          ("calypso", "tethys", -1)):
            with self.subTest(moon=key):
                moon, _ = self.ephemeris.position(key, self.epoch)
                reference, _ = self.ephemeris.position(companion, self.epoch)
                velocity, _ = self.ephemeris.velocity(companion, self.epoch)
                offset = reference - saturn
                normal = np.cross(offset, velocity - saturn_velocity)
                signed_sine = np.cross(offset, moon - saturn) @ (normal / np.linalg.norm(normal))
                angle = np.degrees(np.arctan2(signed_sine, offset @ (moon - saturn)))
                self.assertGreater(direction * angle, 40.0)
                self.assertLess(direction * angle, 80.0)

    def test_daphnis_cassini_frame_keeps_the_prime_meridian_toward_saturn(self):
        moon, _ = self.ephemeris.position("daphnis", self.epoch)
        saturn, _ = self.ephemeris.position("saturn", self.epoch)
        toward_saturn = (saturn - moon)[[0, 2, 1]]
        frame = self.ephemeris.orientation("daphnis", self.epoch)
        np.testing.assert_allclose(frame.T @ frame, np.eye(3), atol=1e-12)
        np.testing.assert_allclose(-frame[:, 0], toward_saturn / np.linalg.norm(toward_saturn), atol=1e-10)

    def test_velocity_is_in_kilometres_per_second_and_uses_matching_target(self):
        for key in ("earth", "bennu", "charon"):
            with self.subTest(body=key):
                before, _ = self.ephemeris.position(key, self.epoch - 10.)
                after, _ = self.ephemeris.position(key, self.epoch + 10.)
                velocity, source = self.ephemeris.velocity(key, self.epoch)
                self.assertEqual(source, "JPL SPICE")
                np.testing.assert_allclose(velocity, (after - before) * AU_KM / 20., atol=1e-6)
        epoch = self.ephemeris.epoch(datetime(2050, 1, 1, tzinfo=timezone.utc))
        self.assertEqual(self.ephemeris.velocity("saturn", epoch)[1], self.ephemeris.position("saturn", epoch)[1])
        self.assertIsNone(self.ephemeris.velocity("charon", epoch))

    def test_small_pluto_moons_have_distinct_orbits_and_measured_spin_periods(self):
        pluto, _ = self.ephemeris.position("pluto", self.epoch)
        previous = 0.
        for key, period in (("styx", 3.24), ("nix", 1.829), ("kerberos", 5.31), ("hydra", .4295)):
            with self.subTest(body=key):
                moon, source = self.ephemeris.position(key, self.epoch)
                self.assertEqual(source, "JPL SPICE")
                distance = np.linalg.norm(moon - pluto) * AU_KM
                self.assertGreater(distance, previous)
                previous = distance
                first = self.ephemeris.orientation(key, self.epoch)
                half_turn = self.ephemeris.orientation(key, self.epoch + period * 43200.)
                np.testing.assert_allclose(first[:, 1], half_turn[:, 1], atol=1e-10)
                np.testing.assert_allclose(first[:, 0], -half_turn[:, 0], atol=1e-10)

    def test_minor_body_attitude_resolves_independently_of_horizons_id(self):
        for key in ("ceres", "vesta", "eros"):
            with self.subTest(body=key):
                frame = self.ephemeris.orientation(key, self.epoch)
                later = self.ephemeris.orientation(key, self.epoch + 3600)
                np.testing.assert_allclose(frame.T @ frame, np.eye(3), atol=1e-12)
                np.testing.assert_allclose(frame[:, 1], later[:, 1], atol=1e-9)
                self.assertGreater(np.linalg.norm(frame[:, 0] - later[:, 0]), .1)

    def test_2024_eclipse_path_matches_nasa_at_greatest_eclipse(self):
        # NASA GSFC greatest eclipse, 18:17:15 UT, 25.3°N 104.1°W.
        epoch = self.ephemeris.epoch(datetime(2024, 4, 8, 18, 17, 15, tzinfo=timezone.utc))
        earth, _ = self.ephemeris.position("earth", epoch)
        moon, _ = self.ephemeris.position("moon", epoch)
        local = geographic_surface_vector(25.3, -104.1)
        observer = earth + (self.ephemeris.orientation("earth", epoch) @ local)[[0, 2, 1]] * 6371 / AU_KM
        sunlight, moonlight = -observer, moon - observer
        separation = np.arctan2(np.linalg.norm(np.cross(sunlight, moonlight)), sunlight @ moonlight)
        sun_radius = np.arcsin(695700 / (np.linalg.norm(sunlight) * AU_KM))
        moon_radius = np.arcsin(1737.4 / (np.linalg.norm(moonlight) * AU_KM))
        self.assertLess(separation + sun_radius, moon_radius)

    def test_physical_irradiance_and_gravity(self):
        self.assertEqual(solar_flux(1.0), 1361.0)
        self.assertEqual(solar_flux(0.5), 4 * solar_flux(1.0))
        self.assertAlmostEqual(self.ephemeris.gravity("earth", 6371.0084, 5.972e24), 9.82, places=2)

    def test_minor_body_gm_uses_jpl_constants_with_different_position_ids(self):
        for key, gm in (("ceres", 62.628888644409933), ("vesta", 17.288232879171513), ("eros", .0004463)):
            with self.subTest(body=key):
                self.assertNotEqual(self.ephemeris.ids[key], self.ephemeris.pck_ids[key])
                self.assertAlmostEqual(self.ephemeris.gravitational_parameter(key, 0.), gm, places=12)
        self.assertEqual(self.ephemeris.gravitational_parameter("uncatalogued", 1e15), 6.67430e-5)
