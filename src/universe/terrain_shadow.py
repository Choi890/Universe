"""Sun-facing depth pass for measured terrain."""

from panda3d.core import (
    Camera, ColorWriteAttrib, CS_yup_left, FrameBufferProperties, GraphicsOutput, GraphicsPipe,
    NodePath, OrthographicLens, Texture, WindowProperties,
)

from .camera_motion import level_orientation


class TerrainShadow:
    def __init__(self, window):
        framebuffer = FrameBufferProperties()
        framebuffer.setRgbColor(False)
        framebuffer.setDepthBits(24)
        self.buffer = window.getEngine().makeOutput(
            window.getPipe(), "Terrain solar depth", window.getSort() - 1,
            framebuffer, WindowProperties.size(1024, 1024),
            GraphicsPipe.BFRefuseWindow | GraphicsPipe.BFCanBindEvery, window.getGsg(), window,
        )
        if self.buffer is None:
            self.buffer = window.makeTextureBuffer("Terrain solar depth", 1024, 1024)
        if self.buffer is None:
            return
        self.buffer.setSort(window.getSort() - 1)
        self.depth = Texture("Terrain solar depth")
        self.depth.setFormat(Texture.FDepthComponent)
        self.depth.setMinfilter(Texture.FTNearest)
        self.depth.setMagfilter(Texture.FTNearest)
        self.buffer.addRenderTexture(self.depth, GraphicsOutput.RTMBindOrCopy, GraphicsOutput.RTPDepth)
        self.buffer.setClearColorActive(False)
        self.buffer.setClearDepthActive(True)
        self.root = NodePath("Terrain shadow scene")
        self.root.setAttrib(ColorWriteAttrib.make(ColorWriteAttrib.COff))
        self.root.setTwoSided(True)
        self.lens = OrthographicLens()
        self.lens.setCoordinateSystem(CS_yup_left)
        self.camera = self.root.attachNewNode(Camera("Terrain solar camera", self.lens))
        self.camera.node().setScene(self.root)
        self.buffer.makeDisplayRegion().setCamera(self.camera)
        self.direction = None
        self.entity = None
        self.mesh = None
        self.buffer.setActive(False)

    def update(self, entity, mesh=None, direction=None):
        if self.buffer is None:
            return
        receiver_changed = self.entity is not entity
        if receiver_changed:
            if self.entity is not None:
                self.entity.set_shader_input("terrain_shadow_enabled", 0)
            self.entity = entity
        if entity is None:
            if self.buffer.isActive():
                self.buffer.setActive(False)
            return
        if self.mesh is None or self.source != mesh:
            if self.mesh is not None:
                self.mesh.removeNode()
            self.source = mesh
            self.mesh = mesh.copyTo(self.root)
            # The sun sees patches the camera's horizon culler has hidden.
            for patch in self.mesh.findAllMatches("**/+GeomNode"):
                patch.show()
            self.radius = mesh.getPythonTag("terrain_radius")
            self.lens.setFilmSize(2.1 * self.radius, 2.1 * self.radius)
            self.lens.setNearFar(1.8 * self.radius, 4.2 * self.radius)
            self.direction = None

        direction = direction.normalized()
        # While paused, preserve the existing depth texture.
        changed = self.direction is None or (self.direction - direction).lengthSquared() > 1e-7
        if self.buffer.isActive() != changed:
            self.buffer.setActive(changed)
        if changed:
            self.direction = direction
            self.camera.setPos(direction * (3.0 * self.radius))
            self.camera.setQuat(level_orientation(-direction))
            projection = self.root.getMat(self.camera) * self.lens.getProjectionMat()
            self.projection = projection
        if changed or receiver_changed:
            entity.set_shader_input("terrain_shadow_projection", self.projection)
        if receiver_changed:
            entity.set_shader_input("terrain_shadow_depth", self.depth)
            entity.set_shader_input("terrain_shadow_enabled", 1)
