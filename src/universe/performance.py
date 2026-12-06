"""Frame-rate safeguards: robust frustum culling, FXAA, dynamic resolution and lean per-frame work."""

import math

import numpy as np
from panda3d.core import (BoundingHexahedron, ClockObject, LPoint2, LPoint3, LVector3, PTA_float, PTA_LVecBase2f,
                          PTA_LVecBase3f, PTA_LVecBase4f, SamplerState, Shader, Texture)
from direct.filter.FilterManager import FilterManager

from .lines import set_line_viewport


QUAD_VERTEX = """
#version 140
uniform mat4 p3d_ModelViewProjectionMatrix;
in vec4 p3d_Vertex;
in vec2 p3d_MultiTexCoord0;
out vec2 uv;
void main() {
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
    uv = p3d_MultiTexCoord0;
}
"""

# FXAA (Lottes) on the scene texture. Sampling with the scene texel size also
# upsamples a reduced dynamic-resolution image to the window bilinearly.
FXAA_FRAGMENT = """
#version 140
uniform sampler2D scene;
in vec2 uv;
out vec4 color;
void main() {
    vec2 px = 1.0 / vec2(textureSize(scene, 0));
    const vec3 weight = vec3(.299, .587, .114);
    vec3 m = texture(scene, uv).rgb;
    float nw = dot(texture(scene, uv + vec2(-.5, -.5) * px).rgb, weight);
    float ne = dot(texture(scene, uv + vec2(.5, -.5) * px).rgb, weight);
    float sw = dot(texture(scene, uv + vec2(-.5, .5) * px).rgb, weight);
    float se = dot(texture(scene, uv + vec2(.5, .5) * px).rgb, weight);
    float lm = dot(m, weight);
    float lo = min(lm, min(min(nw, ne), min(sw, se)));
    float hi = max(lm, max(max(nw, ne), max(sw, se)));
    if (hi - lo < max(.0312, hi * .125)) {
        color = vec4(m, 1.0);
        return;
    }
    vec2 dir = vec2((sw + se) - (nw + ne), (nw + sw) - (ne + se));
    float reduce = max((nw + ne + sw + se) * .03125, 1.0 / 128.0);
    dir = clamp(dir / (min(abs(dir.x), abs(dir.y)) + reduce), -8.0, 8.0) * px;
    vec3 a = .5 * (texture(scene, uv - dir / 6.0).rgb + texture(scene, uv + dir / 6.0).rgb);
    vec3 b = .5 * a + .25 * (texture(scene, uv - dir * .5).rgb + texture(scene, uv + dir * .5).rgb);
    float lb = dot(b, weight);
    color = vec4(lb < lo || lb > hi ? a : b, 1.0);
}
"""


def conservative_frustum(lens, margin=1e-4):
    """A culling volume that contains the lens frustum with float-safe slack.

    Panda's own lens bounds lose precision when near and far are ~10 orders of
    magnitude apart and can reject a body the camera is sitting next to. Here
    the near face sits slightly behind the eye and outside every side plane,
    by a fraction of the far distance, so nothing visible is ever culled.
    """
    near, far = LPoint3(), LPoint3()
    corners = []
    for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        lens.extrude(LPoint2(x, y), near, far)
        corners.append(LPoint3(far))
    forward = LVector3(lens.getViewVector()).normalized()
    delta = margin * max(abs(corner.dot(forward)) for corner in corners)
    behind = []
    for corner in corners:
        lateral = corner - forward * corner.dot(forward)
        lateral.normalize()
        behind.append(LPoint3(forward * -delta + lateral * (2 * delta)))
    return BoundingHexahedron(*corners, *behind)


class _ScaledFilterManager(FilterManager):
    def __init__(self, win, cam, pipeline):
        self.pipeline = pipeline
        super().__init__(win, cam)

    def getScaledSize(self, mul, div, align):
        width, height = super().getScaledSize(mul, div, align)
        scale = self.pipeline.scale
        return max(1, round(width * scale)), max(1, round(height * scale))


class ScenePipeline:
    """Render the 3D scene off-screen without MSAA, then FXAA it onto the window.

    The off-screen resolution drops in steps while frames miss the target and
    rendering (not Python) is the bottleneck, and rises again once there is
    headroom. The UI keeps rendering at the native window resolution.
    """

    LEVELS = (1.0, .9, .8, .7, .6, .5)

    def __init__(self, base, target_fps=120.0):
        self.base = base
        self.cam = base.cam.node()
        self.level = 0
        self.scale = 1.0
        self.budget = 1.0 / target_fps
        self.slow = self.fast = 0
        self.blocked_until = [0.0] * len(self.LEVELS)
        self.lens_key = None
        self.line_key = None
        self.frame_start = self.render_start = 0.0
        self.clock = ClockObject.getGlobalClock()
        self.color = Texture("scene color")
        self.manager = _ScaledFilterManager(base.win, base.cam, self)
        self.quad = self.manager.renderSceneInto(colortex=self.color)
        if self.quad is None:
            raise RuntimeError("off-screen scene buffer is unavailable")
        self.color.setMinfilter(SamplerState.FT_linear)
        self.color.setMagfilter(SamplerState.FT_linear)
        self.color.setWrapU(SamplerState.WM_clamp)
        self.color.setWrapV(SamplerState.WM_clamp)
        self.quad.setShader(Shader.make(Shader.SL_GLSL, QUAD_VERTEX, FXAA_FRAGMENT))
        self.quad.setShaderInput("scene", self.color)
        tasks = base.taskMgr
        tasks.add(self._begin_frame, "scene-pipeline-begin", sort=-1000)
        # igLoop renders at sort 50: cull bounds must be current just before it.
        tasks.add(self._before_render, "scene-pipeline-cull", sort=49)
        tasks.add(self._after_render, "scene-pipeline-pace", sort=51)

    def update_cull_bounds(self):
        lens = self.cam.getLens()
        key = (tuple(lens.getFilmSize()), lens.getFov()[0], lens.getNear(), lens.getFar())
        if key != self.lens_key:
            self.cam.setCullBounds(conservative_frustum(lens))
            self.lens_key = key

    def _begin_frame(self, task):
        self.frame_start = self.clock.getRealTime()
        return task.cont

    def update_line_viewport(self):
        win = self.base.win
        key = (win.getXSize(), win.getYSize(), self.scale)
        if key != self.line_key:
            set_line_viewport(self.base.render, key[:2], self.scale)
            self.line_key = key

    def _before_render(self, task):
        self.update_cull_bounds()
        self.update_line_viewport()
        HORIZON_CULLER.update(self.base.cam)
        self.render_start = self.clock.getRealTime()
        return task.cont

    def _after_render(self, task):
        now = self.clock.getRealTime()
        render = now - self.render_start
        frame = now - self.frame_start
        self.adapt(frame, render, now)
        return task.cont

    def adapt(self, frame, render, now):
        """Step the render scale from one frame's total and render (cull/draw/flip) time."""
        if frame > self.budget and render > frame - render:
            self.slow += 1
            self.fast = 0
        # The 144 FPS frame limiter waits inside rendering, so a capped frame
        # (6.9 ms) must still count as headroom against the 8.3 ms budget.
        elif frame < self.budget * .9:
            self.fast += 1
            self.slow = 0
        else:
            self.slow = self.fast = 0
        if self.slow >= 8 and self.level + 1 < len(self.LEVELS):
            # A level that could not hold the target is not retried for a while.
            self.blocked_until[self.level] = now + 8.0
            self.set_level(self.level + 1)
        elif self.fast >= 90 and self.level > 0 and now >= self.blocked_until[self.level - 1]:
            self.set_level(self.level - 1)

    def set_level(self, level):
        self.level = level
        self.scale = self.LEVELS[level]
        self.slow = self.fast = 0
        self.manager.resizeBuffers()


def needs_frame_update(entity):
    """Whether Ursina's per-frame loop would do anything for this entity."""
    shader = getattr(entity, "shader", None)
    return (callable(getattr(type(entity), "update", None)) or "update" in vars(entity)
            or bool(getattr(entity, "scripts", None)) or bool(getattr(shader, "continuous_input", None)))


def install_frame_optimizations(app):
    """Trim fixed per-frame CPU costs that do not change what is drawn."""
    import __main__
    import gc

    import ursina.main as ursina_main
    from ursina import application, mouse, scene, time

    cache = {"key": None, "entities": ()}

    def lean_update(task=None):
        # Same as Ursina's _update, but visits only entities with per-frame work
        # instead of evaluating several properties on all ~600 entities.
        if application.calculate_dt:
            time.dt_unscaled = ClockObject.getGlobalClock().getDt()
            time.dt = time.dt_unscaled * application.time_scale
        mouse.update()
        if callable(getattr(__main__, "update", None)) and not application.paused:
            __main__.update()
        for sequence in application.sequences:
            sequence.update()
        removed = scene._entities_marked_for_removal
        if removed:
            scene.entities = [entity for entity in scene.entities if entity not in removed]
            removed.clear()
        entities = scene.entities
        # Rebuild after entities are added or removed, and twice a second in
        # case an update method is attached to an existing entity.
        key = id(entities), len(entities), int(ClockObject.getGlobalClock().getFrameCount() / 30)
        if key != cache["key"]:
            cache["key"], cache["entities"] = key, [entity for entity in entities if needs_frame_update(entity)]
        values = {}
        for entity in cache["entities"]:
            if entity in removed or not entity or not entity.enabled or entity.ignore:
                continue
            if application.paused and entity.ignore_paused is False:
                continue
            if entity.has_disabled_ancestor():
                continue
            if callable(getattr(entity, "update", None)):
                entity.update()
            if not entity:
                continue
            for script in getattr(entity, "scripts", ()):
                if script.enabled and callable(getattr(script, "update", None)):
                    script.update()
            if entity and entity.shader and getattr(entity.shader, "continuous_input", None):
                # Ursina's default shader asks every entity for the camera
                # position each frame: compute each getter once per frame and
                # write it in place instead of making ~100 new render states.
                for name, getter in entity.shader.continuous_input.items():
                    value = values.get(getter)
                    if value is None:
                        value = values[getter] = getter()
                    try:
                        set_live_input(entity, name, value)
                    except (KeyError, TypeError):
                        entity.set_shader_input(name, value)
        ursina_main._audio_manager.update()
        return task.cont if task is not None else None

    original = getattr(app, "_update_task", None)
    if original is not None:
        app.taskMgr.remove(original)
        app._update = lean_update
        app._update_task = app.taskMgr.add(lean_update, "update", sort=original.getSort())
    # Startup leaves hundreds of thousands of long-lived Python objects. Freezing
    # them keeps periodic full garbage collections from rescanning everything.
    gc.collect()
    gc.freeze()


_ARRAYS = {1: PTA_float, 2: PTA_LVecBase2f, 3: PTA_LVecBase3f, 4: PTA_LVecBase4f}


def set_live_input(node, name, value):
    """Set a float or vecN shader input that changes every frame.

    The first call binds a pointer-to-array input; later calls write into it.
    A plain set_shader_input makes a new RenderState per change, which Panda
    then caches, re-sorts in cull and garbage-collects every frame.
    """
    values = (value,) if isinstance(value, (int, float)) else tuple(value)
    arrays = node.getPythonTag("live_inputs")
    if arrays is None:
        arrays = {}
        node.setPythonTag("live_inputs", arrays)
    array = arrays.get(name)
    # Ursina re-applies a shader's default inputs when the shader changes.
    inputs = getattr(node, "_shader_inputs", None)
    if array is None or (inputs is not None and inputs.get(name) is not array):
        array = _ARRAYS[len(values)].emptyArray(1)
        arrays[name] = array
        array[0] = values[0] if len(values) == 1 else values
        if inputs is not None:
            node.set_shader_input(name, array)
        else:
            node.setShaderInput(name, array)
    else:
        array[0] = values[0] if len(values) == 1 else values


class HorizonCuller:
    """Hide globe patches that lie wholly beyond the horizon.

    The frustum test cannot reject the far hemisphere of a planet the camera
    is looking down at, since it sits inside the view volume behind the near
    surface. A patch is visible only within the horizon cap of the innermost
    radius, widened by the tallest terrain and the patch's own angular size.
    """

    SLACK = .02

    def __init__(self):
        self.entries = []

    def add(self, model):
        centers, angles, inner, outer = model.getPythonTag("horizon_patches")
        patches = [model.getChild(index) for index in range(model.getNumChildren())]
        terrain = math.acos(min(1.0, inner / outer)) + self.SLACK
        self.entries.append([model, patches, centers, angles + terrain, inner, outer, None, None])

    def update(self, camera):
        alive = []
        for entry in self.entries:
            model, patches, centers, widths, inner, outer, last, shown = entry
            if model.isEmpty():
                continue
            alive.append(entry)
            point = model.getRelativePoint(camera, LPoint3())
            if last is not None and (point - last).length() < .005 * max(point.length() - inner, 1e-6):
                continue
            entry[6] = LPoint3(point)
            distance = point.length()
            if distance <= outer:
                visible = np.ones(len(patches), dtype=bool)
            else:
                horizon = math.acos(inner / distance)
                direction = np.array((point[0], point[1], point[2])) / distance
                visible = centers @ direction >= np.cos(np.minimum(horizon + widths, math.pi))
            if shown is None:
                changed = range(len(patches))
            else:
                changed = np.flatnonzero(visible != shown)
            for index in changed:
                if visible[index]:
                    patches[index].show()
                else:
                    patches[index].hide()
            entry[7] = visible
        self.entries = alive


HORIZON_CULLER = HorizonCuller()
