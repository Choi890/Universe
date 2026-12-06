from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from universe.galaxy import (
    CENTER, DATA_FILE, GLOBULAR, HIPPARCOS_CROSSMATCH_FILE, MASER, OPEN_CLUSTER, PLANET_SYSTEM, GalaxyView,
    equatorial_to_galactic,
)
from universe.galaxy_volume import light_grid, projected_detail
from universe.galaxy_geometry import galaxy_cloud, MILKY_WAY_RADIUS_PC
from universe.light import magnitude_at_distance
from universe.spatial_scenes import Exoplanet, SpatialScenes, significant
from universe.solar_sky import SCENE_TO_GALACTIC, sky_position, stellar_colors
from universe.stellar_motion import (
    KM_S_TO_PC_DAY, STELLAR_MOTION_FILE, galactic_velocity, integrate_nearby_orbits, milky_way_acceleration,
)


class GalaxyCatalogTests(unittest.TestCase):
    def test_confirmed_planet_with_insufficient_orbit_data_is_searchable(self):
        view = GalaxyView.__new__(GalaxyView)
        view.search_field = SimpleNamespace(text="  example B ")
        view.search_status = SimpleNamespace(text="")
        view.spatial = SimpleNamespace(search=lambda query: False,
                                       unavailable_orbits={"exampleb": ("Example b", "Example", (25., -10.))})
        view.system_map_indices = {}
        view.close_search = Mock()
        view.submit_search()
        self.assertIn("Example b", view.search_status.text)
        self.assertIn("3D 궤도", view.search_status.text)
        self.assertIn("25.00000°, -10.00000°", view.search_status.text)
        view.close_search.assert_not_called()
        view.system_map_indices = {"example": 0}
        view.objects = np.array([[20., 30., 40.]])
        view.distances = np.array([[50., 60., 70.]])
        view.set_stellar_epoch = Mock()
        view.focus_selection = Mock()
        view.submit_search()
        label, index, position, distance = view.focus_selection.call_args.args
        self.assertEqual((label, index, distance), ("orbitless", 0, 8.))
        np.testing.assert_array_equal(position, view.objects[0])
        self.assertEqual(view.orbitless_planet_name, "Example b")

    def test_v2376_ori_links_observations_from_selected_host(self):
        view = GalaxyView.__new__(GalaxyView)
        view.spatial = SimpleNamespace(mode=None)
        view.observing = False
        view.selected = ("orbitless", 0)
        view.names = ["V2376 Ori"]
        view.orbitless_planet_name = "V2376 Ori b"
        texture = object()
        view.orbitless_reference_index = -1
        view.solar = SimpleNamespace(load_texture=Mock(return_value=texture),
                                     display_reference_image=Mock(), hide_reference_image=Mock())
        with patch("webbrowser.open") as open_source:
            view.input("o")
            view.input("i")
            view.input("i")
            view.input("i")
            view.input("i")
        open_source.assert_called_once_with("https://exoplanetarchive.ipac.caltech.edu/overview/V2376%20Ori")
        self.assertIs(view.solar.display_reference_image.call_args.args[0], texture)
        self.assertEqual(view.solar.display_reference_image.call_count, 3)
        self.assertIn("VLT / MUSE", view.solar.display_reference_image.call_args_list[1].args[1])
        self.assertIn("Fig. 4", view.solar.display_reference_image.call_args.args[1])
        view.solar.hide_reference_image.assert_called_once()

    def test_exoplanet_pointer_selects_nearest_body_but_drag_does_not_select(self):
        from panda3d.core import PerspectiveLens, Vec3

        scene = SpatialScenes.__new__(SpatialScenes)
        mouse = SimpleNamespace(x=0., y=0.)
        scene.solar = SimpleNamespace(mouse=mouse, window=SimpleNamespace(size=(800, 450)),
                                     Vec3=Vec3, cursor_lens_position=lambda: (0, 0))
        scene.camera = SimpleNamespace(position=Vec3(0, 0, -1), forward=Vec3(0, 0, 1),
                                       right=Vec3(1, 0, 0), up=Vec3(0, 1, 0), lens=PerspectiveLens(),
                                       clip_plane_near=.001, clip_plane_far=4.)
        scene.mode, scene.system_index, scene.system_star_radius = "system", 0, .01
        scene.system_objects = [Exoplanet("foreground", 1., 1., 365., 0., 0.,
                                          SimpleNamespace(position=Vec3(0, 0, -.5)))]
        scene.begin_arrival = Mock()
        scene.select_system_target = Mock()
        scene.input("left mouse down")
        mouse.x = .1
        scene.input("left mouse up")
        scene.select_system_target.assert_not_called()
        scene.input("left mouse down")
        scene.input("left mouse up")
        scene.begin_arrival.assert_called_once_with(True)
        scene.select_system_target.assert_called_once_with(2)
        scene.select_system_target.reset_mock()
        scene.system_objects[0].entity.position = Vec3(.002, 0, -.5)
        scene.input("left mouse down")
        scene.input("left mouse up")
        scene.select_system_target.assert_called_once_with(1)
        scene.select_system_target.reset_mock()
        scene.system_star_radius = None
        scene.system_objects = [Exoplanet("position only", 1., None, 365., 0., 0.,
                                          SimpleNamespace(position=Vec3(0, 0, -.5)))]
        scene.input("left mouse down")
        scene.input("left mouse up")
        scene.select_system_target.assert_called_once_with(2)

    def test_eccentric_orbit_line_samples_periapsis_more_densely(self):
        planet = Exoplanet("test", 2., None, 365., .98, 0., None)
        vertices = np.array(planet.orbit_vertices())
        np.testing.assert_allclose(vertices[0], vertices[-1], atol=1e-12)
        np.testing.assert_allclose(vertices[0], planet.position(0), atol=1e-12)
        self.assertLess(np.linalg.norm(vertices[1] - vertices[0]),
                        np.linalg.norm(np.array(planet.position(np.pi / 64)) - vertices[0]) / 5)

    def test_exoplanet_density_scales_with_mass_and_inverse_radius_cubed(self):
        earth = Exoplanet("Earth analogue", 1., 1., 365., 0., 0., None, earth_masses=1.)
        large = Exoplanet("Large planet", 1., 2., 365., 0., 0., None, earth_masses=4.)
        self.assertAlmostEqual(earth.bulk_density, 5.495, places=2)
        self.assertAlmostEqual(large.bulk_density, earth.bulk_density / 2)
        self.assertIsNone(Exoplanet("Unknown mass", 1., 1., 365., 0., 0., None).bulk_density)

    def test_exoplanet_irradiance_uses_time_weighting_and_requires_eccentricity(self):
        planet = Exoplanet("test", 2., None, 365., .6, 0., None)
        minimum, average, maximum = planet.orbital_irradiance(1000.)
        anomaly = np.linspace(0, 2 * np.pi, 8192, endpoint=False)
        weight = 1 - planet.eccentricity * np.cos(anomaly)
        self.assertAlmostEqual(average, np.mean(1000. / (planet.axis**2 * weight)), places=8)
        self.assertAlmostEqual(minimum, 1000. / 3.2**2)
        self.assertAlmostEqual(maximum, 1000. / .8**2)
        self.assertIsNone(Exoplanet("unknown", 2., None, 365., None, 0., None).orbital_irradiance(1000.))

    def test_hud_flux_keeps_four_significant_figures_so_jitter_does_not_rewrite_it(self):
        # KELT-9 b: ~4.7e7 W/m²; float jitter in the tracked distance must not change the text.
        self.assertEqual(significant(46_672_810.65), significant(46_672_811.2))
        self.assertEqual(significant(46_672_810.65), "46,670,000")
        self.assertEqual(significant(5_722.63), "5,723")
        self.assertEqual(significant(999.96), "1,000")
        self.assertEqual(significant(0.4189), "0.4189")

    def test_hipparcos_proper_motion_updates_selectable_position_and_filtered_mesh(self):
        view = GalaxyView.__new__(GalaxyView)
        view.solar = SimpleNamespace(start_jd=2451545., sim_days=365.25)
        view.hipparcos_day = 2451545.
        view.hipparcos_reference = np.array([[2., 3., 4.], [5., 6., 7.]])
        view.hipparcos_positions = view.hipparcos_reference.copy()
        view.hipparcos_velocity = np.array([[10., 20., 30.], [0., 0., 0.]])
        view.hipparcos_index = {838: 0}
        view.hipparcos_without_gaia = np.array([True, False])
        view.selected = "hip", 838
        view.focus = view.hipparcos_positions[0].copy()
        view.map_starfield, view.nearby_starfield = object(), object()
        with patch("universe.galaxy.update_star_vertices") as update_vertices:
            view.update_hipparcos_positions()
        expected = view.hipparcos_reference + view.hipparcos_velocity * (365.25 * KM_S_TO_PC_DAY)
        np.testing.assert_allclose(view.hipparcos_positions, expected, atol=1e-13, rtol=0)
        np.testing.assert_allclose(view.focus, expected[0], atol=1e-13, rtol=0)
        node, coordinates = update_vertices.call_args.args
        self.assertIs(node, view.nearby_starfield)
        np.testing.assert_array_equal(coordinates, expected[:1])

    def test_pick_ignores_hipparcos_duplicates_hidden_by_gaia_layer(self):
        view = GalaxyView.__new__(GalaxyView)
        lens = SimpleNamespace(getHfov=lambda: 90, getVfov=lambda: 90)
        view.camera = SimpleNamespace(position=(0, 0, 0), right=(1, 0, 0), up=(0, 1, 0),
                                      forward=(0, 0, 1), lens=lens, clip_plane_near=.01, clip_plane_far=100.)
        view.solar = SimpleNamespace(cursor_lens_position=lambda: (0, 0))
        view.stellar_epoch_myr = 0
        view.objects = np.empty((0, 3))
        view.show_planets = True
        view.rendered_map_pose = None
        view.map_starfield = SimpleNamespace(isHidden=lambda: True)
        view.nearby_starfield = SimpleNamespace(isHidden=lambda: False)
        view.dr4_starfield = SimpleNamespace(isHidden=lambda: True)
        view.dr4_positions = np.array([[0., 0., 12.]])
        view.hipparcos_positions = np.array([[0., 0., 10.], [.1, 0., 10.], [0., 0., 110.]])
        view.hipparcos_ids = np.array([42, 838, 1234])
        view.hipparcos_without_gaia = np.array([False, True, True])
        visible_position = view.hipparcos_positions[1]
        view.hipparcos_entries = {838: (visible_position, 10., 6., 100.)}
        view.focus_selection = Mock()
        view.pick()
        self.assertEqual(view.selected, ("hip", 838))
        view.focus_selection.assert_called_once_with("hip", 838, visible_position, 26.)
        view.focus_selection.reset_mock()
        view.dr4_starfield.isHidden = lambda: False
        view.pick()
        self.assertEqual(view.selected, ("dr4", 0))
        label, index, position, distance = view.focus_selection.call_args.args
        self.assertEqual((label, index, distance), ("dr4", 0, 26.))
        np.testing.assert_array_equal(position, view.dr4_positions[0])

    def test_bright_star_crossmatch_uses_unique_exact_ids(self):
        with np.load(HIPPARCOS_CROSSMATCH_FILE, allow_pickle=False) as pairs:
            hip, gaia = pairs["hip_ids"], pairs["gaia_ids"]
        self.assertEqual(len(hip), len(np.unique(hip)))
        self.assertEqual(len(gaia), len(np.unique(gaia)))
        self.assertEqual(gaia.dtype, np.dtype("int64"))
        self.assertGreater(np.count_nonzero(np.isin(gaia, self.catalog["star_ids"])), 5000)

    def test_named_star_uses_catalogue_position_and_flight(self):
        view = GalaxyView.__new__(GalaxyView)
        view.spatial = SimpleNamespace(search=lambda query: False, unavailable_orbits={})
        view.nebulae = []
        view.hipparcos_to_gaia = {}
        position = np.array([1., 2., 3.])
        view.hipparcos_entries = {32349: (position,)}
        view.stellar_epoch_myr = 0
        view.white_dwarfs_only = False
        view.update_hipparcos_positions = Mock()
        view.focus_selection = Mock()
        for name in ("Sirius", "시리우스"):
            view.search_field = SimpleNamespace(text=name)
            view.submit_search()
            view.focus_selection.assert_called_once_with("hip", 32349, position, 26.)
            view.focus_selection.reset_mock()

    def test_gaia_magnitude_tracks_inverse_square_flux(self):
        magnitude = magnitude_at_distance(10.0, 20.0, np.array([10., 20., 40.]))
        np.testing.assert_allclose(10 ** (-.4 * (magnitude - 10.0)), (4, 1, .25))

    def test_milky_way_potential_matches_reference_circular_speed_and_vertical_force(self):
        force = milky_way_acceleration(np.array(((8000., 0., 0.), (8000., 1100., 0.))))
        self.assertAlmostEqual(np.sqrt(-force[0, 0] * 8000), 220.0)
        self.assertAlmostEqual(-force[1, 1] * (365250000 * KM_S_TO_PC_DAY) ** 2, 2.0259, places=4)

    def test_an_object_with_the_suns_state_remains_at_the_sun(self):
        relative = integrate_nearby_orbits(np.zeros((1, 3)), np.zeros((1, 3)), (8277., 0., 0.), 10.0)
        np.testing.assert_array_equal(relative, np.zeros((1, 3)))

    def test_proper_motion_and_radial_velocity_use_distinct_axes(self):
        from universe.galaxy import ICRS_TO_GALACTIC

        result = galactic_velocity(np.array([10.0, 10.0]), np.zeros(2), np.zeros(2),
                                   np.full(2, 100.0), np.zeros(2), np.array([20.0, np.nan]))
        np.testing.assert_allclose(result @ ICRS_TO_GALACTIC,
                                   ((20, 4.740470463, 0), (0, 4.740470463, 0)), atol=1e-8)
        self.assertAlmostEqual(100 * 365.25 * KM_S_TO_PC_DAY, .0001022712165)

    def test_stellar_motion_catalogue_matches_base_ids(self):
        with np.load(STELLAR_MOTION_FILE, allow_pickle=False) as data:
            np.testing.assert_array_equal(data["star_ids"], self.catalog["star_ids"])
            self.assertEqual(data["velocities"].shape, (331312, 3))
            self.assertTrue(np.isfinite(data["velocities"]).all())
            measured = data["radial_measured"]
            if "radial_dr3" not in data.files:
                self.assertEqual(np.count_nonzero(measured), 82360)
                return
            from_dr3 = data["radial_dr3"]
            self.assertGreaterEqual(np.count_nonzero(measured), 82360)
            np.testing.assert_array_equal(measured, np.isfinite(data["radial_velocity"]))
            self.assertTrue(np.all(measured[from_dr3]))
            self.assertTrue(np.all(data["radial_error"][from_dr3] > 0))
            positions = self.catalog["stars"][measured]
            sight = positions / np.linalg.norm(positions, axis=1, keepdims=True)
            reconstructed = np.sum(sight * data["velocities"][measured], axis=1)
            # Position and velocity are stored independently as float32.
            # Allow 0.3 m/s when projecting the catalogue onto the line of sight.
            np.testing.assert_allclose(reconstructed, data["radial_velocity"][measured], atol=3e-4, rtol=0)

    def test_milky_way_bulge_uses_vvv_orientation_and_extent(self):
        positions, colors = galaxy_cloud(MILKY_WAY_RADIUS_PC, count=60_000)
        bulge = positions[(colors[:, 0] > colors[:, 1]) & (colors[:, 1] > colors[:, 2])]
        self.assertGreater(len(bulge), 9_000)
        self.assertTrue(np.all(np.abs(bulge[:, 1]) < 1100))
        _, vectors = np.linalg.eigh(np.cov(bulge[:, [0, 2]].T))
        axis = vectors[:, -1]
        inclination = np.degrees(np.arctan2(-axis[1] * np.sign(axis[0]), abs(axis[0])))
        self.assertAlmostEqual(inclination, 27.0, delta=3.0)

    @classmethod
    def setUpClass(cls):
        cls.catalog = np.load(DATA_FILE, allow_pickle=False)

    @classmethod
    def tearDownClass(cls):
        cls.catalog.close()

    def test_complete_nearby_catalogue_preserves_gaia_ids_and_distances(self):
        ids = self.catalog["star_ids"]
        self.assertEqual(len(ids), 331_312)
        self.assertEqual(len(np.unique(ids)), len(ids))
        self.assertEqual(ids.dtype, np.dtype("int64"))
        distances = self.catalog["star_details"][:, 2:]
        self.assertTrue((np.diff(distances, axis=1) >= 0).all())
        np.testing.assert_allclose(
            np.linalg.norm(self.catalog["stars"], axis=1), distances[:, 1], atol=0.007, rtol=0,
        )

    def test_catalogue_anchors_use_one_parsec_scale(self):
        kinds, objects, distances = (self.catalog[key] for key in ("kinds", "objects", "distances"))
        for kind, minimum in ((OPEN_CLUSTER, 3000), (GLOBULAR, 150), (MASER, 150), (PLANET_SYSTEM, 4000)):
            self.assertGreaterEqual(np.count_nonzero(kinds == kind), minimum)
        np.testing.assert_allclose(np.linalg.norm(objects, axis=1), distances[:, 1], atol=0.006, rtol=1e-6)
        center = objects[kinds == CENTER][0]
        self.assertAlmostEqual(float(np.linalg.norm(center)), 8277, places=2)
        self.assertGreater(center[0], 8276)

    def test_galactic_north_pole_has_positive_galactic_z(self):
        pole = equatorial_to_galactic(192.85948, 27.12825, 1.0)
        np.testing.assert_allclose(pole, (0.0, 0.0, 1.0), atol=1e-9)

    def test_solar_sky_catalogue_and_nasa_map_agree_on_direction(self):
        point = sky_position(83.8201, -5.3876, 459.9021)
        np.testing.assert_allclose(SCENE_TO_GALACTIC @ point,
                                   equatorial_to_galactic(83.8201, -5.3876, 459.9021))
        self.assertAlmostEqual(float(np.linalg.norm(point)), 459.9021)

    def test_stellar_display_preserves_measured_brightness_order(self):
        colors = stellar_colors(np.array([1.0, 7.5, 14.0]), np.full(3, np.nan))
        self.assertTrue(np.all(np.diff(colors[:, 0]) < 0))
        np.testing.assert_equal(colors[:, 0], colors[:, 1])
        np.testing.assert_equal(colors[:, 0], colors[:, 2])

    def test_galaxy_detail_follows_projected_size(self):
        far, middle, near = map(projected_detail, (30, 280, 900))
        self.assertEqual(far, 0.0)
        self.assertGreater(middle, far)
        self.assertLess(middle, near)
        self.assertEqual(near, 1.0)

    def test_galaxy_light_grid_smooths_in_all_three_axes(self):
        positions = np.array([[-1.0, 0.0, 0.0], [1.0, 0.0, 0.0]])
        colors = np.array([[175, 50, 20], [5, 100, 220]])
        texture, low, extent, exposure = light_grid(positions, colors, 1.0)
        self.assertTrue(np.all(low < positions.min(axis=0)))
        self.assertTrue(np.all(low + extent > positions.max(axis=0)))
        self.assertTrue(np.isfinite(exposure) and exposure > 0)
        for axis in range(3):
            self.assertGreater(np.count_nonzero(np.any(texture, axis=tuple(i for i in range(4) if i != axis))), 2)
        self.assertGreater(texture[..., 0].max(), 0)
        self.assertGreater(texture[..., 2].max(), 0)
