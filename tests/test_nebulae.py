from pathlib import Path
import json
import sys
from types import SimpleNamespace
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from universe.galaxy_geometry import MILKY_WAY_RADIUS_PC, MODEL_MIN_DISTANCE_PC, galaxy_cloud
from universe.volumes import DIAMETER_LY, PILLARS_FILE, PROFILES, planetary_nebula_rotation
from universe.galaxy import (
    GalaxyView, MAX_MAP_DISTANCE_PC, NEBULA_FILE, PARSEC_TO_LIGHT_YEARS, equatorial_to_galactic,
)


class NebulaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalogue = json.loads(NEBULA_FILE.read_text(encoding="utf-8"))
        cls.targets = {entry["id"]: entry for entry in cls.catalogue["objects"]}

    def test_map_arrival_opens_published_model_for_model_only_target(self):
        view = GalaxyView.__new__(GalaxyView)
        entry = self.targets["BP-TAU"]
        view.nebulae = [entry]
        view.yaw = 22.
        view.rendered_map_pose = (None, 4., 17.)
        view.map_drag = SimpleNamespace(rotation=object())
        view.map_volume_motion = .65
        view.nebula_drag = SimpleNamespace()
        opened = []
        view.model_stage = SimpleNamespace(enabled=True)
        view.show_nebula_model = opened.append
        view.selected = ("nebula", 0)

        view.open_observation(0, 3.9, from_map=True)
        self.assertEqual(opened, [entry])
        self.assertTrue(view.observing)
        self.assertIsNone(view.model_arrival_time)
        self.assertEqual(view.observation_volume_motion, .65)
        self.assertIs(view.nebula_drag.rotation, view.map_drag.rotation)
        view.observation_input("g")
        self.assertTrue(view.model_stage.enabled)

    def test_cassiopeia_cycle_reuses_prepared_models(self):
        view = GalaxyView.__new__(GalaxyView)
        webb = SimpleNamespace(enabled=False)
        iron = SimpleNamespace(enabled=False)
        view.cassiopeia_models = {None: webb, "iron_model": iron}
        view.solar = SimpleNamespace()
        view.model_object = view.nebula_layer_group = None
        view.unavailable_models = set()
        view.model_stage = SimpleNamespace(enabled=False)
        view.nebulae = [self.targets["CAS-A"]]
        view.selected = ("nebula", 0)

        for expected in (webb, iron, None, webb):
            view.observation_input("g")
            self.assertEqual(view.model_stage.enabled, expected is not None)
            if expected is not None:
                self.assertIs(view.model_object, expected)
                self.assertTrue(expected.enabled)
                other = iron if expected is webb else webb
                self.assertFalse(other.enabled)

    def test_closing_standalone_preview_restores_map_camera(self):
        from panda3d.core import Quat, Vec3

        orientation = Quat()
        orientation.setFromAxisAngle(45., Vec3(0, 1, 0))
        position = Vec3(315, -720, 9120)
        camera = SimpleNamespace(position=position, getQuat=lambda: orientation)
        camera.setQuat = lambda value: setattr(camera, "orientation", value)
        view = GalaxyView.__new__(GalaxyView)
        view.solar = SimpleNamespace(Vec3=Vec3)
        view.camera = camera
        view.nebulae = [{"id": "STANDALONE"}]
        view.selected = ("nebula", 0)
        view.nebula_positions = {}
        view.nebula_ionizing_stars = {}
        view.nebula_drag = SimpleNamespace(reset=lambda: None)
        view.map_arrival = None
        view.model_stage = SimpleNamespace(enabled=False)
        view.volume = SimpleNamespace(entity=SimpleNamespace(enabled=False))
        view.catalogue_root = SimpleNamespace()

        view.open_observation(0, 3.9)
        camera.position = Vec3(0, 0, -4)
        camera.orientation = Quat.identQuat()
        view.close_observation()

        self.assertEqual(camera.position, position)
        self.assertEqual(camera.orientation, orientation)
        self.assertIsNone(view.standalone_return_pose)

    def test_nebula_view_keeps_hipparcos_when_crossmatch_is_unavailable(self):
        from panda3d.core import NodePath

        view = GalaxyView.__new__(GalaxyView)
        view.map_starfield = NodePath("Hipparcos")
        view.nearby_starfield = None
        view.star_node = NodePath("Gaia")
        view.dr4_starfield = NodePath("Gaia DR4")
        view.dr4_velocity = None
        view.stellar_epoch_myr = 0
        view.white_dwarfs_only = False
        view.update_hipparcos_positions = lambda: None
        view.update_nearby_stars = lambda: None
        eye = (61., -124., 31.)
        view.update_observed_starfield(eye, include_gaia=True, include_hipparcos=True)
        for node in (view.map_starfield, view.star_node, view.dr4_starfield):
            self.assertFalse(node.isHidden())
            np.testing.assert_allclose(tuple(node.getShaderInput("observer").getVector())[:3], eye)
        view.white_dwarfs_only = True
        view.update_observed_starfield(eye, include_gaia=True, include_hipparcos=True)
        self.assertTrue(view.dr4_starfield.isHidden())
        self.assertTrue(view.map_starfield.isHidden())
        self.assertFalse(view.star_node.isHidden())

    def test_nebula_navigation_includes_downloaded_models(self):
        view = GalaxyView.__new__(GalaxyView)
        view.selected = "nebula", 0
        view.nebulae = [{"id": "M042"}, {"id": "TYCHO"}, {"id": "SN-1987A", "model": {}}]
        selections = []
        view.select_nebula = lambda index, observe=False: selections.append((index, observe))
        view.catalogue_markers = False
        view.observation_input("page down")
        view.observation_input("l")
        self.assertEqual(selections, [(2, True)])
        self.assertTrue(view.catalogue_markers)

    def test_cygnus_loop_framing_uses_the_observed_angular_extent(self):
        view = GalaxyView.__new__(GalaxyView)
        view.nebulae = [self.targets["B0424"]]
        view.nebula_diameters = {}
        self.assertAlmostEqual(view.nebula_inspection_diameter(0), 36.45, places=2)
        view.nebula_diameters[0] = 12.0
        self.assertEqual(view.nebula_inspection_diameter(0), 12.0)

    def test_nebula_navigation_cycles_linked_regions_and_centre(self):
        view = GalaxyView.__new__(GalaxyView)
        view.nebulae = [{"id": "C033", "parent_nebula": "B0424"}, {"id": "M042"},
                        {"id": "C034", "parent_nebula": "B0424"}, {"id": "B0424"}]
        selections = []
        view.select_nebula = lambda index, observe=False: selections.append((index, observe))
        for index in (3, 0, 2, 1):
            view.selected = ("nebula", index)
            view.observation_input("u")
        self.assertEqual(selections, [(0, True), (2, True), (3, True)])

    def test_nebula_reference_cycles_in_both_directions(self):
        view = GalaxyView.__new__(GalaxyView)
        view.selected = "nebula", 0
        view.nebula_reference_index = -1
        view.nebulae = [{"id": "M001", "images": [
            {"texture": "older.jpg", "mission": "Hubble 1999", "aspect": 1.0},
            {"texture": "newer.jpg", "mission": "Hubble 2024", "aspect": 1.0},
        ]}]
        displayed = []
        view.solar = SimpleNamespace(
            held_keys={}, load_texture=lambda path: path,
            display_reference_image=lambda texture, caption, aspect: displayed.append(texture),
            hide_reference_image=lambda: displayed.append(None),
        )
        for keys in ({}, {}, {"shift": 1}, {"shift": 1}, {"shift": 1}):
            view.solar.held_keys = keys
            view.observation_input("i")
        self.assertEqual(displayed, ["older.jpg", "newer.jpg", "older.jpg", None, "newer.jpg"])

    def test_cats_eye_northern_pole_is_tilted_toward_the_observer(self):
        from panda3d.core import Vec3
        from universe.galaxy import ICRS_TO_GALACTIC

        ra, dec = self.targets["C006"]["radec_deg"]
        frame = ICRS_TO_GALACTIC[[0, 2, 1]]
        axis = np.asarray(planetary_nebula_rotation("C006", ra, dec, frame).xform(Vec3(0, 1, 0)))
        east = equatorial_to_galactic(ra + 90, 0, 1)[[0, 2, 1]]
        north = equatorial_to_galactic(ra + 180, 90 - dec, 1)[[0, 2, 1]]
        sight = equatorial_to_galactic(ra, dec, 1)[[0, 2, 1]]
        self.assertAlmostEqual(np.degrees(np.arctan2(axis @ east, axis @ north)), 25., places=3)
        self.assertAlmostEqual(np.degrees(np.arcsin(axis @ sight)), -35., places=3)

    def test_full_galaxy_has_depth_and_remains_visible_at_max_zoom(self):
        positions, colors = galaxy_cloud(MILKY_WAY_RADIUS_PC, count=9_000)
        self.assertEqual(len(positions), len(colors))
        self.assertGreater(np.ptp(positions[:, 1]), 400)
        self.assertGreater(np.ptp(positions[:, 0]), 25_000)
        view = GalaxyView.__new__(GalaxyView)
        view.observing = False
        view.rendered_map_pose = None
        view.distance = MAX_MAP_DISTANCE_PC
        self.assertTrue(view.overview_visible())
        view.distance = MODEL_MIN_DISTANCE_PC - 1
        self.assertFalse(view.overview_visible())
        view.rendered_map_pose = (np.zeros(3), MAX_MAP_DISTANCE_PC, 75)
        self.assertTrue(view.overview_visible())

    def test_volume_profiles_have_sources_and_pillars_has_voxel_depth(self):
        self.assertTrue(PROFILES.keys() <= self.targets.keys())
        self.assertTrue(DIAMETER_LY.keys() <= PROFILES.keys())
        with np.load(PILLARS_FILE) as data:
            density = data["density"]
            self.assertEqual(density.shape, (224, 224, 224))
            for axis in range(3):
                remaining = tuple(dim for dim in range(3) if dim != axis)
                self.assertGreater(np.count_nonzero(density.max(axis=remaining)), 15)

    def test_nasa_skymap_nebulae_have_local_observation_assets(self):
        self.assertEqual(self.catalogue["hubble_count"], 66)
        self.assertEqual(self.catalogue["gallery_count"], 40)
        self.assertEqual(self.catalogue["failed"], [])
        self.assertGreaterEqual(len(self.targets), 100)
        for target in self.targets.values():
            with self.subTest(target=target["id"]):
                self.assertTrue(target["images"])
                for image in target["images"]:
                    self.assertTrue((ROOT / image["texture"]).is_file())
                    self.assertGreater(image["aspect"], 0)

    def test_reference_distances_are_heliocentric_and_preserve_scale(self):
        for ident, light_years in (("M042", 1500), ("B0511", 2500), ("B1015", 200000)):
            with self.subTest(target=ident):
                target = self.targets[ident]
                ra, dec = target["radec_deg"]
                distance = target["distance_pc"][1]
                self.assertAlmostEqual(distance * PARSEC_TO_LIGHT_YEARS, light_years)
                self.assertAlmostEqual(np.linalg.norm(equatorial_to_galactic(ra, dec, distance)), distance, places=4)

    def test_abell_78_position_is_the_planetary_nebula_in_cygnus(self):
        ra, dec = self.targets["ABELL-78"]["radec_deg"]
        self.assertAlmostEqual(ra, 323.87579, places=4)
        self.assertAlmostEqual(dec, 31.69379, places=4)
