import math
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
import numpy as np

from panda3d.core import NodePath, Vec3

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from universe.camera_motion import (
    ScreenOrbit, approach_offset, blend_orientation, flight_progress, keyboard_turn, pullback_focus_fraction, screen_delta,
    track_arrival_target, wheel_zoom_multiplier,
)
from universe.main import (
    AU_KM, AU_PER_PC, DISTANCE_UNITS_PER_AU, HYPERION_H1_EPOCH, HYPERION_H1_OBSERVER_KM,
    SOLAR_TO_GALAXY_AXES, SolarSystemScene,
)
from universe.galaxy import GalaxyView
from universe.spatial_scenes import SpatialScenes


class OrbitCamera(NodePath):
    position = property(NodePath.get_pos, NodePath.set_pos)

    @property
    def right(self):
        return self.get_quat().xform(Vec3(1, 0, 0))

    @property
    def up(self):
        return self.get_quat().xform(Vec3(0, 1, 0))

    @property
    def forward(self):
        return self.get_quat().xform(Vec3(0, 0, 1))


class ScreenOrbitTests(unittest.TestCase):
    def test_hyperion_flyby_uses_observer_range_and_rebases_before_flight(self):
        scene = SolarSystemScene.__new__(SolarSystemScene)
        scene.Vec3 = Vec3
        scene.scene = NodePath("scene")
        scene.inspect_drag = ScreenOrbit()
        scene.physical_scale = True
        scene.reference_radii = {}
        target = scene.scene.attachNewNode("Hyperion")
        target.setHpr(19, -70, 48)
        selected = SimpleNamespace(entity=target, spec=SimpleNamespace(key="hyperion", radius_km=135.0))
        events = []
        scene.set_sim_datetime = events.append
        scene.update_body_positions = lambda: events.append("positions")
        scene.begin_camera_flight = lambda: events.append("flight")

        distance = math.hypot(*HYPERION_H1_OBSERVER_KM)
        scene.show_flyby_view(selected, HYPERION_H1_EPOCH, HYPERION_H1_OBSERVER_KM, range_km=distance)

        self.assertEqual(events, [HYPERION_H1_EPOCH, "positions", "flight"])
        self.assertTrue(scene.paused)
        self.assertAlmostEqual(scene.zoom_distance * AU_KM / DISTANCE_UNITS_PER_AU, distance)
        yaw, pitch = map(math.radians, (scene.inspect_yaw, scene.inspect_pitch))
        local = Vec3(math.sin(yaw) * math.cos(pitch), math.sin(pitch), -math.cos(yaw) * math.cos(pitch))
        direction = target.getQuat(scene.scene).xform(local)
        x, y, z = HYPERION_H1_OBSERVER_KM
        self.assertLess((direction - Vec3(x, z, y).normalized()).length(), 1e-6)

    def test_retargeting_during_approach_preserves_world_camera_pose(self):
        scene = SolarSystemScene.__new__(SolarSystemScene)
        scene.Vec3 = Vec3
        scene.scene = NodePath("scene")
        scene.camera = OrbitCamera("camera")
        scene.camera.reparentTo(scene.scene)
        scene.camera_mode = "inspect"
        scene.inspect_drag = ScreenOrbit()
        scene.inspect_yaw, scene.inspect_pitch = 15., 8.
        scene.view_distance = .02
        scene.origin_au = np.array([1., 0., 0.])
        scene.set_near_plane = lambda distance: None
        scene.camera.position = Vec3(.2, .3, -.4)
        body = OrbitCamera("body")
        body.reparentTo(scene.scene)
        scene.inspect_runtime = SimpleNamespace(entity=body)
        scene.begin_camera_flight()
        scene.inspect_flight_time = .55
        scene.update_camera()
        previous = scene.camera.position + scene.au_to_scene_vec(scene.origin_au)
        previous_forward = scene.camera.forward
        scene.begin_camera_flight()
        scene.origin_au = np.array([19., -.2, .3])
        scene.inspect_yaw, scene.inspect_pitch = -120., 24.
        scene.update_camera()
        rebased = scene.camera.position + scene.au_to_scene_vec(scene.origin_au)
        self.assertLess((previous - rebased).length(), .002)
        self.assertGreater(previous_forward.dot(scene.camera.forward), .999999)

    def test_nebula_rebase_preserves_map_clipping_distances(self):
        view = GalaxyView.__new__(GalaxyView)
        view.camera = SimpleNamespace(clip_plane_near=.02, clip_plane_far=50000.)
        for distance in (.25, 4., 45000.):
            view.set_map_clip_planes(distance)
            near, far = view.camera.clip_plane_near, view.camera.clip_plane_far
            for scale in (.02, 3.5):
                view.set_map_clip_planes(distance, scale)
                self.assertAlmostEqual(view.camera.clip_plane_near / scale, near)
                self.assertAlmostEqual(view.camera.clip_plane_far / scale, far)

    def test_arrival_acquires_target_without_snapping_at_departure(self):
        from panda3d.core import Quat

        orientation = Quat.identQuat()
        target = Vec3(1, 1, -1).normalized()
        self.assertEqual(track_arrival_target(orientation, target, 0), orientation)
        alignments = [track_arrival_target(orientation, target, tick / 100).xform(
            Vec3(0, 0, 1)).dot(target) for tick in range(51)]
        self.assertLess(alignments[1] - alignments[0], .001)
        self.assertTrue(all(a <= b + 1e-6 for a, b in zip(alignments, alignments[1:])))
        self.assertAlmostEqual(alignments[-1], 1., places=6)
    def test_keyboard_rotation_ignores_movement_keys_and_scales_with_time(self):
        self.assertEqual(keyboard_turn({"w": 1, "d": 1}, 0.5), (0, 0, 0))
        keys = {"right arrow": 1, "up arrow": 1, "x": 1}
        self.assertEqual(keyboard_turn(keys, 0.5), (-45.0, -40.0, 47.5))

    def test_spatial_zoom_accumulates_wheel_ticks_and_eases_the_rendered_distance(self):
        scene = SpatialScenes.__new__(SpatialScenes)
        scene.mode = "deep"
        scene.deep_index = -1
        scene.distance = 36.0
        scene.zoom_distance = None
        scene.focus = np.zeros(3)
        scene.yaw = scene.pitch = 0.0
        scene.drag = ScreenOrbit()
        scene.arrival = None
        scene.deep_rendered = scene.catalogue_nodes = {}
        scene.deep_labels = scene.positions = ()
        scene.solar = SimpleNamespace(held_keys={}, mouse=SimpleNamespace(left=False, right=False),
                                     window=SimpleNamespace(size=(1280, 720)), Vec3=Vec3)
        scene.camera = OrbitCamera("spatial camera")
        scene.camera.lens = SimpleNamespace(getVfov=lambda: 60.0)
        scene.view = SimpleNamespace(
            search_panel=SimpleNamespace(enabled=False), title=SimpleNamespace(), details=SimpleNamespace(y=.415, height=.05, scale_y=.77), details_live=SimpleNamespace(),
            controls=SimpleNamespace(), scale_text=SimpleNamespace(),
            orbit_offset=lambda yaw, pitch: Vec3(0, 0, -1),
        )
        scene.update(0)
        scene.input("scroll up")
        scene.input("scroll up")
        target = 36.0 / 1.18 ** 2
        self.assertAlmostEqual(scene.zoom_distance, target)
        self.assertAlmostEqual(scene.camera.position.length(), 36.0)
        scene.update(1.0 / 60)
        self.assertGreater(scene.camera.position.length(), target)
        self.assertLess(scene.camera.position.length(), 36.0)
        for _ in range(60):
            scene.update(1.0 / 60)
        self.assertAlmostEqual(scene.camera.position.length(), target, places=4)

        start = Vec3(scene.camera.position)
        scene.begin_arrival(True)
        scene.focus = np.array((650.0, 0.0, 0.0))
        scene.distance = 0.03
        scene.update(0)
        self.assertLess((scene.camera.position - start).length(), 1e-6)
        self.assertIsNone(scene.zoom_distance)
        self.assertGreater(scene.arrival[2], 1.45)
        for _ in range(220):
            scene.update(1.0 / 60)
        self.assertIsNone(scene.arrival)
        self.assertAlmostEqual((scene.camera.position - Vec3(*scene.focus)).length(), 0.03, places=5)

        # A scene-scale change must preserve the visible orientation on frame zero.
        previous = screen_delta(37, -21, 52)
        scene.camera.setQuat(previous)
        scene.begin_arrival(False)
        scene.focus = np.zeros(3)
        scene.distance = 2.0
        scene.update(0)
        self.assertLess((scene.camera.position - previous.xform(Vec3(0, 0, -5))).length(), 1e-5)
        self.assertAlmostEqual(abs(sum(a * b for a, b in zip(previous, scene.camera.getQuat()))), 1.0, places=5)
        for _ in range(220):
            scene.update(1.0 / 60)
        self.assertIsNone(scene.arrival)
        self.assertAlmostEqual(scene.camera.position.length(), 2.0, places=5)

    def test_search_closes_before_nebula_or_galaxy_navigation(self):
        actions = []
        scene = SolarSystemScene.__new__(SolarSystemScene)
        scene.galaxy_departure_pending = False
        scene.galaxy = SimpleNamespace(
            active=True, map_arrival=None, observing=True,
            search_panel=SimpleNamespace(enabled=True), spatial=SimpleNamespace(mode=None),
            close_search=lambda: actions.append("search"),
            close_observation=lambda: actions.append("observation"),
            return_to_solar_system=lambda: actions.append("solar"),
            input=actions.append,
        )
        scene.input("escape")
        scene.input("tab")
        scene.galaxy.search_panel.enabled = False
        scene.input("escape")
        scene.input("b")
        scene.input("1")
        self.assertEqual(actions, ["search", "search", "observation", "b", "solar"])
        self.assertAlmostEqual(wheel_zoom_multiplier(True) * wheel_zoom_multiplier(False), 1.0)

    def test_map_nebula_fades_and_keeps_volume_corners_at_screen_edge(self):
        view = GalaxyView.__new__(GalaxyView)
        view.camera = OrbitCamera("map camera")
        view.camera.lens = SimpleNamespace(getHfov=lambda: 90.0, getVfov=lambda: 90.0)
        view.solar = SimpleNamespace(window=SimpleNamespace(size=(1000, 1000)),
                                     mouse=SimpleNamespace(velocity=(0, 0), left=False, right=False))
        view.map_volume_centers = np.array(((0., 0., 1000 / 2.25),
                                            (102., 0., 100.), (103., 0., 100.)))
        view.map_volume_diameters = np.full(3, 2.0)
        view.map_volume_camera = None
        view.map_volume_motion = 0.0
        view.nebula_orientations = {}
        view.distance = view.zoom = 100.0
        view.flyin = None
        view.flyout_time = None
        view.map_arrival = None
        calls = {}
        view.map_volumes = {
            index: SimpleNamespace(show=lambda eye, enabled, *args, index=index, opacity, moving, **kwargs:
                                   calls.update({index: (enabled, opacity, moving)}))
            for index in (3, 6, 9)
        }
        view.update_map_volumes(eye=np.zeros(3))
        self.assertTrue(calls[3][0])
        self.assertAlmostEqual(calls[3][1], .15625)
        self.assertTrue(calls[6][0])
        self.assertFalse(calls[9][0])
        self.assertFalse(calls[3][2])
        view.update_map_volumes(eye=np.array([1., 0., 0.]))
        self.assertTrue(calls[3][2])
        view.update_map_volumes(eye=np.array([1., 0., 0.]))
        self.assertFalse(calls[3][2])
        view.update_map_volumes(eye=np.zeros(3), dt=.05)
        self.assertEqual(calls[3][2], 1.)
        view.update_map_volumes(eye=np.zeros(3), dt=.09)
        self.assertAlmostEqual(calls[3][2], .5)
        view.update_map_volumes(eye=np.zeros(3), dt=.09)
        self.assertEqual(calls[3][2], 0.)
        view.update_map_volumes(eye=np.zeros(3), exclude=6)
        self.assertFalse(calls[6][0])

    def test_galaxy_scale_transfer_consumes_pointer_events_until_arrival(self):
        view = GalaxyView.__new__(GalaxyView)
        view.spatial = SimpleNamespace(mode=None)
        view.solar = SimpleNamespace(mouse=SimpleNamespace(x=.2, y=.3))
        view.observing = False
        view.flyin, view.flyout_time = None, 1.0
        view.map_arrival = None
        view.zoom = 42000.0
        view.press, view.dragged = None, False
        picks = []
        view.pick = lambda: picks.append(True)
        for key in ("scroll up", "left mouse down", "left mouse up"):
            view.input(key)
        self.assertEqual(view.zoom, 42000.0)
        self.assertIsNone(view.press)
        self.assertEqual(picks, [])
        view.flyout_time = None
        view.map_arrival = object()
        view.input("scroll up")
        view.input("left mouse down")
        self.assertEqual(view.zoom, 42000.0)
        self.assertEqual(view.press, (.2, .3))
        view.input("left mouse up")
        self.assertEqual(picks, [True])
        view.map_arrival = None
        view.input("scroll up")
        view.input("left mouse down")
        view.input("left mouse up")
        self.assertAlmostEqual(view.zoom, 42000.0 / 1.18)
        self.assertEqual(picks, [True, True])

    def test_expanded_reference_consumes_navigation_pointer_and_escape_collapses(self):
        scene = SolarSystemScene.__new__(SolarSystemScene)
        scene.reference_expanded = True
        scene.galaxy_departure_pending = False
        scene.toggle_reference_size = lambda: setattr(scene, "reference_expanded", False)
        view = GalaxyView.__new__(GalaxyView)
        view.solar = scene
        view.active = True
        view.search_panel = SimpleNamespace(enabled=False)
        view.map_arrival = None
        view.observing = False
        view.press = None
        view.zoom = 100.
        scene.galaxy = view
        for event in ("left mouse down", "left mouse up", "scroll up"):
            scene.input(event)
        self.assertIsNone(view.press)
        self.assertEqual(view.zoom, 100.)
        scene.input("escape")
        self.assertFalse(scene.reference_expanded)

    def test_galaxy_departure_cancel_restores_solar_map_framing(self):
        scene = SolarSystemScene.__new__(SolarSystemScene)
        scene.target_panel = SimpleNamespace(enabled=False)
        scene.Vec3 = Vec3
        scene.camera_mode = "orbit"
        scene.map_center = Vec3(3, 4, 5)
        scene.view_distance, scene.map_distance = 250.0, 300.0
        scene.view_yaw, scene.view_pitch = 42.0, 15.0
        scene.map_drag = ScreenOrbit()
        scene.map_drag.turn(20, 15)
        saved_rotation = scene.map_drag.rotation
        calls = []
        scene.restore_map_view = lambda *, animate: calls.append(animate)
        scene.enter_galaxy()
        self.assertTrue(scene.galaxy_departure_pending)
        self.assertEqual(scene.map_center, Vec3(0, 0, 0))
        scene.input("escape")
        self.assertFalse(scene.galaxy_departure_pending)
        self.assertIsNone(scene.galaxy_return_view)
        self.assertEqual(scene.map_center, Vec3(3, 4, 5))
        self.assertEqual((scene.map_distance, scene.view_yaw, scene.view_pitch), (250.0, 42.0, 15.0))
        self.assertEqual(scene.map_drag.rotation, saved_rotation)
        self.assertEqual(calls, [True, True])

    def test_spatial_return_restores_the_rendered_map_pose(self):
        view = GalaxyView.__new__(GalaxyView)
        view.camera = OrbitCamera("map camera")
        view.solar = SimpleNamespace(Vec3=Vec3)
        view.focus = np.array((800.0, 10.0, 700.0))
        view.distance, view.zoom = 1200.0, 1300.0
        view.yaw, view.pitch = 20.0, 40.0
        view.rendered_map_pose = (np.array((120.0, 5.0, 20.0)), 600.0, 55.0)
        view.map_drag = ScreenOrbit()
        view.camera.setHpr(25, 40, 15)
        saved = view.camera.getQuat()
        view.camera.setHpr(-44, 2, 33)
        view.spatial = SimpleNamespace(mode="system", map_return_rotation=saved)
        view.spatial.close = lambda: setattr(view.spatial, "mode", None)
        view.leave_spatial_view()
        self.assertIsNone(view.spatial.mode)
        self.assertIsNotNone(view.map_arrival)
        np.testing.assert_array_equal(view.focus, (120.0, 5.0, 20.0))
        self.assertEqual((view.distance, view.zoom, view.pitch), (600.0, 600.0, 55.0))
        view.map_drag.apply(view.camera, view.focus, view.orbit_offset(view.yaw, view.pitch) * view.distance)
        self.assertAlmostEqual(abs(sum(a * b for a, b in zip(saved, view.camera.getQuat()))), 1.0, places=6)

    def test_cancel_galaxy_arrival_preserves_rendered_position_and_orientation(self):
        from panda3d.core import Quat

        map_view = GalaxyView.__new__(GalaxyView)
        map_view.camera = OrbitCamera("galaxy camera")
        rotation = Quat()
        rotation.set_from_axis_angle(73, Vec3(1, 2, 3).normalized())
        position = Vec3(641, 28, -316)
        map_view.camera.position = position
        map_view.camera.setQuat(rotation)
        map_view.rendered_map_pose = (np.zeros(3), 24.5, 67.)
        map_view.yaw = 45.
        map_view.map_drag = ScreenOrbit()
        map_view.pending_nebula = 2
        map_view.cancel_map_arrival()
        offset = map_view.orbit_offset(map_view.yaw, map_view.pitch) * map_view.distance
        map_view.map_drag.apply(map_view.camera, map_view.focus, offset)
        self.assertLess((map_view.camera.position - position).length(), .0002)
        self.assertAlmostEqual(abs(sum(a * b for a, b in zip(rotation, map_view.camera.getQuat()))), 1., places=5)
        self.assertIsNone(map_view.pending_nebula)

    def test_free_flight_return_interpolates_position_orientation_and_origin(self):
        from panda3d.core import Quat

        scene = SolarSystemScene.__new__(SolarSystemScene)
        scene.camera = OrbitCamera("camera")
        scene.physical_scale = False
        scene.place_body_positions = lambda: None
        target_rotation = Quat()
        target_rotation.set_from_axis_angle(90, Vec3(0, 1, 0))
        scene.free_return_transition = (
            (Vec3(10, 0, 0), Quat(), np.array([3., 0., 0.])),
            (Vec3(2, 0, 0), target_rotation, np.array([1., 0., 0.])),
            0.,
        )
        scene.update_free_return(.725)
        self.assertAlmostEqual(scene.camera.position.x, 6.)
        self.assertAlmostEqual(scene.camera.forward.x, math.sqrt(.5), places=5)
        np.testing.assert_allclose(scene.origin_au, [2., 0., 0.])
        scene.update_free_return(.725)
        self.assertEqual(scene.camera.position, Vec3(2, 0, 0))
        np.testing.assert_array_equal(scene.origin_au, [1., 0., 0.])
        self.assertIsNone(scene.free_return_transition)

    def test_galaxy_pullback_keeps_sun_inside_view_during_scale_change(self):
        start, end = Vec3(0, 0, -.0015), Vec3(0, 42000., 0)
        galactic_center = Vec3(8150., 0, 0)
        for step in range(101):
            progress = flight_progress(step / 100, 1.)
            radius = approach_offset(start, end, progress).length()
            center = galactic_center * pullback_focus_fraction(radius, start.length(), end.length(), progress)
            self.assertLessEqual(center.length(), radius * .2)
        self.assertLess((center - galactic_center).length(), .001)

    def test_galaxy_handoff_preserves_rebased_solar_position_in_both_directions(self):
        camera = OrbitCamera("camera")
        camera.position = Vec3(5, 6, 7)
        origin = np.array([42., -2., 7.])
        arrivals = []
        overlays = {name: SimpleNamespace(enabled=True) for name in (
            "title_text", "info_text", "controls_text", "controls_background", "reticle",
        )}
        scene = SimpleNamespace(
            Vec3=Vec3, camera=camera, origin_au=origin.copy(), scene=NodePath("render"),
            galaxy=SimpleNamespace(root=NodePath("galaxy"), start=lambda *args: arrivals.append(args),
                                   stop=lambda: None),
            galaxy_menu_target=(3, "end"), body_runtime={}, minor_orbit_labels=[],
            restore_galaxy_departure_view=lambda: None, update_camera=lambda: None,
            update_physical_effects=lambda: None, update_labels=lambda: None, update_ui=lambda: None,
            **overlays,
        )
        SolarSystemScene.open_galaxy(scene)
        (position, _), overview = arrivals[0]
        expected_au = origin[[0, 2, 1]] + np.array([5, 6, 7]) / DISTANCE_UNITS_PER_AU
        np.testing.assert_allclose(position, SOLAR_TO_GALAXY_AXES @ expected_au / AU_PER_PC)
        self.assertEqual(overview, "end")
        scene.origin_au[:] = 0.
        SolarSystemScene.leave_galaxy(scene)
        self.assertEqual(scene.inspect_flight[0], Vec3(5, 6, 7))
        np.testing.assert_array_equal(scene.inspect_flight[1], origin)

    def test_flight_turn_uses_short_arc_at_constant_angular_speed(self):
        from panda3d.core import Quat

        end = Quat()
        end.set_from_axis_angle(200, Vec3(0, 1, 0))
        for progress in (.25, .5, .75):
            heading = blend_orientation(Quat(), end, progress).xform(Vec3(0, 0, 1))
            self.assertAlmostEqual(math.degrees(math.atan2(heading.x, heading.z)), -160 * progress, places=4)

    def test_approach_to_opposite_hemisphere_stays_outside_final_radius(self):
        start, end = Vec3(5000, 0, 0), Vec3(-3, 0, 0)
        positions = [approach_offset(start, end, flight_progress(i / 100, 1)) for i in range(101)]
        self.assertLess((positions[0] - start).length(), 0.001)
        self.assertLess((positions[-1] - end).length(), 0.001)
        self.assertGreaterEqual(min(point.length() for point in positions), 2.999)
        self.assertTrue(all(a.length() >= b.length() for a, b in zip(positions, positions[1:])))

    def test_drag_uses_current_screen_axes_near_pole_with_camera_roll(self):
        camera = OrbitCamera("camera")
        orbit = ScreenOrbit()
        center = Vec3(3, 4, 5)
        offset = Vec3(0.03, 35, -0.1)
        orbit.turn(0, 0, 60)
        orbit.apply(camera, center, offset)
        window = SimpleNamespace(aspect_ratio=2.0)

        for horizontal, vertical in ((-12, 0), (12, 0), (0, -12), (0, 12)):
            before = camera.get_quat()
            right = before.xform(Vec3(1, 0, 0))
            up = before.xform(Vec3(0, 1, 0))
            mouse = SimpleNamespace(velocity=Vec3(horizontal / 220, vertical / 440, 0))
            orbit.drag(mouse, window)
            orbit.apply(camera, center, offset)
            forward = camera.get_quat().xform(Vec3(0, 0, 1))

            self.assertAlmostEqual(forward.dot(right), math.sin(math.radians(horizontal)), places=5)
            self.assertAlmostEqual(forward.dot(up), math.sin(math.radians(vertical)), places=5)
            self.assertLess((camera.position + forward * offset.length() - center).length(), 1e-5)

        orientation = camera.get_quat()
        position = camera.position
        orbit.apply(camera, center, offset)
        self.assertEqual(camera.get_quat(), orientation)
        self.assertEqual(camera.position, position)

    def test_drag_reversal_preserves_locked_free_flight_directions(self):
        camera = OrbitCamera("camera")
        camera.set_quat(screen_delta(35, 78, 60))
        scene = SolarSystemScene.__new__(SolarSystemScene)
        scene.camera = camera
        scene.mouse = SimpleNamespace(locked=True)
        scene.window = SimpleNamespace(aspect_ratio=2.0)
        scene.held_keys = {}
        scene.skip_look_frame = False
        scene.probe_velocity = None
        scene.probe_surface = False
        scene.Vec3 = Vec3
        scene.free_speed = 1.0
        scene.flight_velocity = Vec3(0, 0, 0)
        scene.body_runtime = {}
        scene.physical_scale = False

        for horizontal, vertical in ((-.04, 0), (.04, 0), (0, -.04), (0, .04)):
            right, up = camera.right, camera.up
            scene.mouse.velocity = Vec3(horizontal, vertical, 0)
            scene.update_free_camera(0)
            self.assertAlmostEqual(camera.forward.dot(right),
                                   -math.sin(math.radians(horizontal * 185)), places=5)
            self.assertAlmostEqual(camera.forward.dot(up),
                                   -math.sin(math.radians(vertical * 185)), places=5)
