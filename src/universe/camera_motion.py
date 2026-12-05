"""Camera rotation driven by the axes visible on screen."""

import math


DRAG_THRESHOLD = 0.006
ORBIT_HINT = "좌·우 버튼 드래그 / 방향키 회전 · Z/X 기울이기 · 휠 확대/축소"
PAN_HINT = "WASD / 휠 버튼 드래그 이동"


def ease_zoom(distance, target, dt):
    """Keep wheel speed proportional to the current camera distance."""
    return distance * math.exp(math.log(target / distance) * -math.expm1(-17.0 * dt))


def map_pan(camera, keys, mouse, window, distance, dt):
    horizontal = keys.get("d", 0) - keys.get("a", 0)
    vertical = keys.get("w", 0) - keys.get("s", 0)
    keyboard_scale = 0.6 * dt / max(1.0, math.hypot(horizontal, vertical))
    dx = dy = 0.0
    if getattr(mouse, "middle", False):
        dx, dy = screen_mouse_motion(mouse, window)
    x = horizontal * keyboard_scale + 1.35 * dx
    y = vertical * keyboard_scale + 1.35 * dy
    if x or y:
        return (camera.right * x + camera.up * y) * distance
    return None


def wheel_zoom_multiplier(forward):
    return 1.0 / 1.18 if forward else 1.18


def keyboard_turn(keys, dt):
    return (
        (keys.get("left arrow", 0) - keys.get("right arrow", 0)) * 90.0 * dt,
        (keys.get("down arrow", 0) - keys.get("up arrow", 0)) * 80.0 * dt,
        (keys.get("x", 0) - keys.get("z", 0)) * 95.0 * dt,
    )


def flight_progress(elapsed, duration):
    if elapsed >= duration - 1e-9:
        return 1.0
    t = max(0.0, elapsed / duration)
    return min(1.0, t * t * t * (10.0 + t * (-15.0 + 6.0 * t)))


def scaled_flight_duration(start_distance, end_distance):
    """Allow more time when a flight crosses several orders of magnitude."""
    if min(start_distance, end_distance) <= 0.0:
        return 1.45
    decades = abs(math.log10(start_distance) - math.log10(end_distance))
    return min(3.5, max(1.45, .42 * decades))


def pullback_focus_fraction(radius, start_radius, end_radius, progress):
    """Keep the solar neighborhood in frame until it fits in the wider view."""
    span = end_radius - start_radius
    if span <= 0.0:
        return progress
    return min(1.0, max(0.0, (radius - start_radius) / span))


def blend_orientation(start, end, progress):
    from panda3d.core import Quat

    dot = sum(a * b for a, b in zip(start, end))
    sign = -1.0 if dot < 0.0 else 1.0
    cosine = min(1.0, abs(dot))
    if cosine > 0.9995:
        first, last = 1.0 - progress, progress
    else:
        angle = math.acos(cosine)
        inverse_sine = 1.0 / math.sin(angle)
        first = math.sin((1.0 - progress) * angle) * inverse_sine
        last = math.sin(progress * angle) * inverse_sine
    result = Quat(*(a * first + b * last * sign for a, b in zip(start, end)))
    result.normalize()
    return result


def approach_offset(start, end, progress):
    """Travel around the target while changing distance across orders of magnitude."""
    from panda3d.core import Quat, Vec3

    if progress <= 0.0:
        return Vec3(start)
    if progress >= 1.0:
        return Vec3(end)
    first, last = start.length(), end.length()
    if first < 1e-12 or last < 1e-12:
        return start * (1.0 - progress) + end * progress
    a, b = start / first, end / last
    cross = a.cross(b)
    dot = a.dot(b)
    angle = math.degrees(math.atan2(cross.length(), dot))
    if cross.length() < 1e-12:
        axis = Vec3(1, 0, 0) if abs(a.x) < 0.8 else Vec3(0, 1, 0)
        cross = a.cross(axis)
    turn = Quat()
    turn.set_from_axis_angle(angle * progress, cross.normalized())
    radius = math.exp(math.log(first) * (1.0 - progress) + math.log(last) * progress)
    return turn.xform(a) * radius


def track_arrival_target(orientation, direction, progress):
    """Ease the flight's framing onto the destination, retaining camera roll."""
    from panda3d.core import Quat, Vec3

    if progress <= 0.0 or direction.lengthSquared() < 1e-12:
        return orientation
    forward = direction.normalized()
    heading = orientation.xform(Vec3(0, 0, 1))
    axis = heading.cross(forward)
    angle = math.degrees(math.atan2(axis.length(), heading.dot(forward)))
    if axis.lengthSquared() < 1e-12:
        axis = orientation.xform(Vec3(0, 1, 0))
    turn = Quat()
    turn.setFromAxisAngle(angle * flight_progress(progress, .5), axis.normalized())
    return orientation * turn


def screen_mouse_motion(mouse, window, *, locked=False):
    """Return motion in window-height units, with positive Y pointing up."""
    horizontal, vertical = mouse.velocity[0], mouse.velocity[1]
    # Ursina divides the unlocked vertical delta by the aspect ratio.
    return horizontal, vertical if locked else vertical * window.aspect_ratio


def level_orientation(direction):
    """Construct a level reference frame for the given forward direction."""
    from panda3d.core import CS_yup_left, Quat, Vec3, look_at

    rotation = Quat()
    look_at(rotation, Vec3(*direction), Vec3(0, 1, 0), CS_yup_left)
    return rotation


def screen_delta(horizontal, vertical, roll=0.0):
    """Return a camera-local turn in degrees for the orbit and flight controls."""
    angle = math.hypot(horizontal, vertical, roll)
    if not angle:
        return None

    from panda3d.core import Quat, Vec3

    rotation = Quat()
    rotation.set_from_axis_angle(angle, Vec3(vertical / angle, -horizontal / angle, roll / angle))
    return rotation


class ScreenOrbit:
    """Keep screen-relative turns separate from a moving orbit target."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.rotation = None

    def drag(self, mouse, window):
        """Follow the pointer along the two visible screen axes."""
        horizontal, vertical = screen_mouse_motion(mouse, window)
        self.turn(-horizontal * 220.0, -vertical * 220.0)

    def turn(self, horizontal, vertical, roll=0.0):
        delta = screen_delta(horizontal, vertical, roll)
        if delta is None:
            return
        self.rotation = delta if self.rotation is None else delta * self.rotation
        self.rotation.normalize()

    def apply(self, camera, focus, offset):
        from panda3d.core import Vec3

        offset = Vec3(*offset)
        camera.setQuat(level_orientation(-offset))
        if self.rotation is not None:
            rotation = self.rotation * camera.getQuat()
            camera.setQuat(rotation)
            offset = rotation.xform(Vec3(0, 0, -offset.length()))
        camera.position = Vec3(*focus) + offset
