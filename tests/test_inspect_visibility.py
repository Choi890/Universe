from pathlib import Path
from types import SimpleNamespace
import sys
import unittest

import numpy as np
from panda3d.core import LODNode, NodePath, PerspectiveLens, Vec3


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from universe.camera_motion import ScreenOrbit
from universe.main import AsteroidRuntime, BodyRuntime, MinorOrbitLabel, MoonRuntime, SolarSystemScene
from universe.solar_data import BodySpec, MoonSpec, RingSpec


class InspectVisibilityTests(unittest.TestCase):
    def make_body(self, key: str, with_ring: bool = False) -> BodyRuntime:
        ring = RingSpec(1.2, 2.1, (210, 190, 150, 120)) if with_ring else None
        return BodyRuntime(
            spec=BodySpec(key, key.title(), "planet", 1.0, 1.0, 1.0, (255, 255, 255), ring=ring),
            entity=SimpleNamespace(enabled=True, body_key=key),
            label=SimpleNamespace(enabled=True),
            visual_radius=1.0,
            position_au=np.zeros(3, dtype=float),
            ring_entities=[SimpleNamespace(enabled=True)] if ring else None,
        )

    def make_scene(self) -> SolarSystemScene:
        scene = SolarSystemScene.__new__(SolarSystemScene)
        scene.show_labels = True
        scene.show_moons = True
        scene.show_orbits = True
        scene.pointer_origin = None
        scene.galaxy_departure_pending = False
        scene.left_dragging = False
        scene.window = SimpleNamespace(aspect_ratio=2.0)
        scene.map_drag = ScreenOrbit()
        scene.inspect_drag = ScreenOrbit()
        scene.body_runtime = {
            "earth": self.make_body("earth"),
            "saturn": self.make_body("saturn", with_ring=True),
        }
        moon_spec = MoonSpec("moon", "Moon", "earth", 1.0, 1.0, 1.0, 1.0, (255, 255, 255))
        scene.moon_runtime = [MoonRuntime(moon_spec, SimpleNamespace(enabled=True), 1.0)]
        scene.asteroids = [AsteroidRuntime(SimpleNamespace(enabled=True), 2.4, 0.0, 0.0, 100.0, (0, 0, 0))]
        scene.orbit_entities = [SimpleNamespace(enabled=True)]
        scene.ecliptic_entities = [SimpleNamespace(enabled=True)]
        scene.minor_orbit_labels = [MinorOrbitLabel(SimpleNamespace(enabled=True), 1.0, None)]
        return scene

    def test_inspect_mode_keeps_solar_system_visible(self) -> None:
        scene = self.make_scene()
        scene.camera_mode = "inspect"
        scene.inspect_runtime = scene.body_runtime["saturn"]

        SolarSystemScene.apply_scene_visibility(scene)

        self.assertTrue(scene.body_runtime["earth"].entity.enabled)
        self.assertTrue(scene.body_runtime["saturn"].entity.enabled)
        self.assertTrue(scene.body_runtime["saturn"].ring_entities[0].enabled)
        self.assertTrue(scene.body_runtime["saturn"].label.enabled)
        self.assertTrue(scene.moon_runtime[0].entity.enabled)
        self.assertTrue(scene.asteroids[0].entity.enabled)
        self.assertTrue(scene.orbit_entities[0].enabled)
        self.assertTrue(scene.ecliptic_entities[0].enabled)
        self.assertTrue(scene.minor_orbit_labels[0].entity.enabled)

    def test_cursor_selects_visible_moon_for_inspection(self) -> None:
        scene = self.make_scene()
        scene.body_runtime = {}
        moon = scene.moon_runtime[0]
        moon.position_au = np.array([.2, .3, .4])
        moon.entity = SimpleNamespace(enabled=True, position=Vec3(0, 0, 10), scale_x=.01)
        scene.scene = object()
        scene.mouse_is_locked = lambda: True
        scene.camera = SimpleNamespace(
            position=Vec3(0), lens=SimpleNamespace(project=lambda position, point: True),
            getRelativePoint=lambda root, position: position,
        )
        selected = scene.runtime_from_cursor()
        self.assertEqual(selected.spec.kind, "moon")
        self.assertIs(selected.entity, moon.entity)
        np.testing.assert_array_equal(selected.position_au, moon.position_au)

        moon.entity.enabled = False
        self.assertIsNone(scene.runtime_from_cursor())

    def test_orbit_mode_restores_system_visibility_flags(self) -> None:
        scene = self.make_scene()
        scene.camera_mode = "orbit"
        scene.inspect_runtime = None
        scene.show_labels = False
        scene.show_moons = False
        scene.show_orbits = False

        SolarSystemScene.apply_scene_visibility(scene)

        self.assertTrue(scene.body_runtime["earth"].entity.enabled)
        self.assertTrue(scene.body_runtime["saturn"].entity.enabled)
        self.assertTrue(scene.body_runtime["saturn"].ring_entities[0].enabled)
        self.assertFalse(scene.body_runtime["earth"].label.enabled)
        self.assertFalse(scene.moon_runtime[0].entity.enabled)
        self.assertTrue(scene.asteroids[0].entity.enabled)
        self.assertFalse(scene.orbit_entities[0].enabled)
        self.assertFalse(scene.ecliptic_entities[0].enabled)
        self.assertFalse(scene.minor_orbit_labels[0].entity.enabled)

    def test_left_click_selects_hovered_body_even_in_free_mode(self) -> None:
        scene = self.make_scene()
        scene.camera_mode = "free"
        scene.mouse = SimpleNamespace(hovered_entity=scene.body_runtime["earth"].entity, collisions=[])
        scene.runtime_from_cursor = lambda: None
        selected = []
        scene.enter_inspect_mode = selected.append

        SolarSystemScene.handle_body_click(scene)

        self.assertEqual(selected, [scene.body_runtime["earth"]])

    def test_left_click_prefers_cursor_pick_over_wrong_hovered_body(self) -> None:
        scene = self.make_scene()
        scene.camera_mode = "orbit"
        scene.mouse = SimpleNamespace(hovered_entity=scene.body_runtime["saturn"].entity, collisions=[])
        scene.runtime_from_cursor = lambda: scene.body_runtime["earth"]
        selected = []
        scene.enter_inspect_mode = selected.append

        SolarSystemScene.handle_body_click(scene)

        self.assertEqual(selected, [scene.body_runtime["earth"]])

    def test_left_click_ignores_body_while_already_inspecting(self) -> None:
        scene = self.make_scene()
        scene.camera_mode = "inspect"
        scene.mouse = SimpleNamespace(hovered_entity=scene.body_runtime["earth"].entity, collisions=[])
        scene.runtime_from_cursor = lambda: scene.body_runtime["earth"]
        selected = []
        scene.enter_inspect_mode = selected.append

        SolarSystemScene.handle_body_click(scene)

        self.assertEqual(selected, [])

    def test_inspect_drag_moves_view_with_mouse_direction(self) -> None:
        scene = self.make_scene()
        scene.view_yaw = 20.0
        scene.view_pitch = 10.0
        scene.inspect_yaw = 6.0
        scene.inspect_pitch = 8.0
        scene.held_keys = {}
        scene.mouse = SimpleNamespace(left=True, right=False, velocity=Vec3(0.10, 0.05, 0))

        SolarSystemScene.update_inspect_controls(scene, 0.0)

        self.assertEqual(scene.view_yaw, 20.0)
        self.assertEqual(scene.view_pitch, 10.0)
        forward = scene.inspect_drag.rotation.xform(Vec3(0, 0, 1))
        self.assertGreater(forward.x, 0.0)
        self.assertGreater(forward.y, 0.0)
        self.assertAlmostEqual(forward.x, forward.y, places=6)
        self.assertIsNone(scene.map_drag.rotation)

    def test_inspect_z_x_adjusts_horizon_roll(self) -> None:
        scene = self.make_scene()
        scene.inspect_yaw = 0.0
        scene.inspect_pitch = 8.0
        scene.held_keys = {"x": 1, "z": 0, "r": 0}
        scene.mouse = SimpleNamespace(left=False, right=False, velocity=(0.0, 0.0))

        SolarSystemScene.update_inspect_controls(scene, 0.5)

        self.assertGreater(scene.inspect_drag.rotation.xform(Vec3(1, 0, 0)).y, 0.0)

        scene.held_keys = {"x": 0, "z": 1, "r": 0}
        SolarSystemScene.update_inspect_controls(scene, 0.5)

        np.testing.assert_allclose(tuple(scene.inspect_drag.rotation.xform(Vec3(1, 0, 0))),
                                   (1, 0, 0), atol=1e-6)

    def test_inspect_roll_stops_changing_when_z_x_released(self) -> None:
        scene = self.make_scene()
        scene.inspect_yaw = 0.0
        scene.inspect_pitch = 8.0
        scene.inspect_drag.turn(0, 0, 17.5)
        start = tuple(scene.inspect_drag.rotation)
        scene.held_keys = {"x": 0, "z": 0, "r": 0}
        scene.mouse = SimpleNamespace(left=False, right=False, velocity=(0.0, 0.0))

        SolarSystemScene.update_inspect_controls(scene, 1.0)

        self.assertEqual(tuple(scene.inspect_drag.rotation), start)

    def test_orbit_drag_moves_view_with_mouse_direction(self) -> None:
        scene = self.make_scene()
        scene.view_yaw = 20.0
        scene.view_pitch = 10.0
        scene.view_distance = 10.0
        scene.camera = SimpleNamespace(right=Vec3(1, 0, 0), up=Vec3(0, 1, 0))
        scene.held_keys = {}
        scene.mouse = SimpleNamespace(right=True, velocity=(0.10, 0.05))

        SolarSystemScene.update_view_controls(scene, 0.0)

        forward = scene.map_drag.rotation.xform(Vec3(0, 0, 1))
        self.assertGreater(forward.x, 0.0)
        self.assertGreater(forward.y, 0.0)
        self.assertAlmostEqual(forward.x, forward.y, places=6)

    def test_middle_drag_moves_map_camera_with_mouse_direction(self) -> None:
        scene = self.make_scene()
        scene.map_center = Vec3(0, 0, 0)
        scene.view_distance = 10.0
        scene.held_keys = {}
        scene.camera = SimpleNamespace(right=Vec3(0, 1, 0), up=Vec3(-1, 0, 0))
        scene.mouse = SimpleNamespace(middle=True, velocity=(-0.10, 0.05))

        scene.update_view_controls(0.0)

        np.testing.assert_allclose(tuple(scene.map_center), (-1.35, -1.35, 0), atol=1e-6)
        self.assertIsNone(scene.map_drag.rotation)

    def test_click_selects_only_on_release_and_drag_does_not_select(self) -> None:
        scene = self.make_scene()
        scene.camera_mode = "orbit"
        scene.mouse = SimpleNamespace(x=0, y=0, right=False, middle=False, locked=False)
        clicks = []
        scene.handle_body_click = lambda: clicks.append(True)

        scene.handle_pointer_input("left mouse down")
        self.assertEqual(clicks, [])
        scene.handle_pointer_input("left mouse up")
        self.assertEqual(clicks, [True])

        scene.handle_pointer_input("left mouse down")
        scene.mouse.x = 0.03
        self.assertTrue(scene.check_pointer_drag())
        scene.mouse.x = 0
        scene.handle_pointer_input("left mouse up")
        self.assertEqual(clicks, [True])

    def test_zoom_in_then_out_restores_the_target_distance(self) -> None:
        scene = self.make_scene()
        scene.camera_mode = "orbit"
        scene.view_distance = scene.zoom_distance = 500.0
        scene.adjust_zoom_or_speed(True)
        self.assertEqual(scene.view_distance, 500.0)
        self.assertLess(scene.zoom_distance, 500.0)
        scene.adjust_zoom_or_speed(False)
        self.assertAlmostEqual(scene.map_distance, 500.0)

    def test_inspection_zoom_switches_mesh_and_shadow_with_hysteresis(self) -> None:
        scene = SolarSystemScene.__new__(SolarSystemScene)
        lens = PerspectiveLens()
        lens.setFov(90, 90)
        scene.camera = SimpleNamespace(lens=lens, position=Vec3(0))
        scene.window = SimpleNamespace(size=(1000, 1000))
        model = NodePath(LODNode("test globe"))
        model.setPythonTag("inspection_lod_thresholds", ((125, 160), (36, 48)))
        close = model.attachNewNode("close")
        close.setPythonTag("terrain_radius", 1.0)
        model.attachNewNode("medium")
        model.attachNewNode("far")
        entity = SimpleNamespace(model=model, position=Vec3(0), scale_x=1.0, terrain_shadow_mesh=close)
        for pixels, level in ((200, 0), (140, 0), (100, 1), (140, 1), (30, 2), (55, 1), (180, 0)):
            scene.camera.position = Vec3(0, 0, 500 / pixels)
            with self.subTest(pixels=pixels):
                shadow = scene.update_inspection_lod(entity)
                self.assertEqual(scene.inspect_lod_level, level)
                self.assertEqual(shadow, close if level == 0 else None)

    def test_escape_releases_captured_mouse_before_leaving_flight(self) -> None:
        scene = self.make_scene()
        scene.camera_mode = "free"
        scene.target_panel = SimpleNamespace(enabled=False)
        scene.mouse = SimpleNamespace(locked=True)
        restored = []
        scene.restore_map_view = lambda: restored.append(True)
        scene.input("escape")
        self.assertFalse(scene.mouse.locked)
        self.assertEqual(restored, [])
        scene.input("escape")
        self.assertEqual(restored, [True])

    def test_mouse_capture_never_requests_window_geometry(self) -> None:
        from panda3d.core import WindowProperties

        class MouseState:
            _locked = False

            @property
            def locked(self):
                return self._locked

        scene = self.make_scene()
        scene.mouse = MouseState()
        scene.window = WindowProperties()
        scene.window.set_origin(100, 200)
        scene.window.set_size(1000, 650)
        requests = []
        scene.graphics_window = SimpleNamespace(request_properties=requests.append)

        scene.set_mouse_locked(False)
        scene.set_mouse_locked(True)
        scene.set_mouse_locked(True)
        scene.set_mouse_locked(False)

        self.assertFalse(scene.mouse.locked)
        self.assertEqual(len(requests), 2)
        self.assertEqual([props.get_cursor_hidden() for props in requests], [True, False])
        self.assertEqual([props.get_mouse_mode() for props in requests],
                         [WindowProperties.M_confined, WindowProperties.M_absolute])
        self.assertTrue(all(not props.has_origin() and not props.has_size() for props in requests))

    def test_enter_inspect_mode_starts_from_planet_local_view(self) -> None:
        scene = self.make_scene()
        scene.view_yaw = 123.0
        scene.view_pitch = 41.0
        scene.inspect_yaw = 77.0
        scene.inspect_pitch = -32.0
        scene.inspect_drag.turn(0, 0, 19.0)
        scene.camera_mode = "orbit"
        scene.view_distance = 999.0
        scene.set_mouse_locked = lambda locked: None
        scene.inspect_distance_for = lambda runtime: 12.0
        scene.show_reference_image = lambda runtime: None
        scene.apply_scene_visibility = lambda: None
        scene.update_camera = lambda force=False: None

        SolarSystemScene.enter_inspect_mode(scene, scene.body_runtime["earth"])

        self.assertEqual(scene.camera_mode, "inspect")
        self.assertIs(scene.inspect_runtime, scene.body_runtime["earth"])
        self.assertEqual(scene.view_yaw, 123.0)
        self.assertEqual(scene.view_pitch, 41.0)
        self.assertEqual(scene.inspect_yaw, 0.0)
        self.assertEqual(scene.inspect_pitch, 8.0)
        self.assertIsNone(scene.inspect_drag.rotation)
        self.assertEqual(scene.view_distance, 12.0)


if __name__ == "__main__":
    unittest.main()
