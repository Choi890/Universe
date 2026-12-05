"""World-space light samples with an angular point-spread function."""

from dataclasses import dataclass, field
import math

import numpy as np

from .galaxy_volume import galaxy_volume, projected_detail


POINT_VERTEX = """
#version 150
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform float focalPixels;
uniform float sampleWidth;
uniform float strength;
uniform float minPixels;
uniform float maxPixels;
in vec4 p3d_Vertex;
in vec4 p3d_Color;
out vec3 sampleColor;
out float samplePixels;
void main() {
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
    float width = sampleWidth > 0.0
        ? focalPixels * sampleWidth / max(gl_Position.w, .00001)
        : mix(minPixels, maxPixels, sqrt(max(p3d_Color.r, max(p3d_Color.g, p3d_Color.b))));
    float pixels = clamp(width, minPixels, maxPixels);
    float coverage = min(1.0, width * width / (pixels * pixels));
    samplePixels = pixels;
    sampleColor = p3d_Color.rgb * (strength * coverage);
}
"""

STELLAR_POINT_VERTEX = """
#version 150
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform vec3 observer;
uniform vec2 lightViewport;
in vec4 p3d_Vertex;
in vec4 p3d_Color;
in vec2 stellarPhotometry;
out vec3 sampleColor;
out float samplePixels;
void main() {
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
    float w = gl_Position.w;
    // Include the largest possible point radius so stars at the edge retain their halo.
    if (w <= 0.0 || abs(gl_Position.z) > w ||
        any(greaterThan(abs(gl_Position.xy), vec2(w) + w * 2.95 / lightViewport))) {
        samplePixels = 0.0;
        sampleColor = vec3(0.0);
        return;
    }
    vec3 offset = p3d_Vertex.xyz - observer;
    float distanceSquared = max(dot(offset, offset), 1e-14);
    float flux = clamp(stellarPhotometry.x / distanceSquared, 1e-20, 1e8);
    // Compress the display range after computing relative flux in the measured passband.
    float display = stellarPhotometry.y > .5 ? pow(1.0 - exp(-flux), .44) : .035;
    samplePixels = 1.85 + 1.1 * display;
    sampleColor = p3d_Color.rgb * (.78 * display);
}
"""


def magnitude_at_distance(magnitude, reference, distance):
    """Transfer observed passband flux geometrically, retaining its attenuation."""
    return magnitude + 5.0 * np.log10(np.maximum(distance, 1e-7) / reference)


def stellar_flux_attributes(absolute_magnitude, measured=True):
    """Pack inverse-square flux coefficients and the photometry validity flag."""
    magnitude, measured = np.broadcast_arrays(np.atleast_1d(absolute_magnitude), measured)
    valid = measured & np.isfinite(magnitude)
    # At 10 pc, the shader divides this coefficient by 100.
    coefficient = 100.0 * np.power(10.0, -.4 * (np.where(valid, magnitude, 13.) - 13.0))
    return np.column_stack((coefficient, valid)).astype("<f4")

POINT_GEOMETRY = """
#version 150
layout(points) in;
layout(triangle_strip, max_vertices = 4) out;
uniform vec2 lightViewport;
in vec3 sampleColor[];
in float samplePixels[];
out vec3 lightColor;
out vec2 lightUv;
void main() {
    vec4 center = gl_in[0].gl_Position;
    if (center.w <= 0.0 || max(sampleColor[0].r, max(sampleColor[0].g, sampleColor[0].b)) < .0005)
        return;
    vec2 offset = center.w * samplePixels[0] / lightViewport;
    // Reject off-screen stars before expanding them into four vertices.
    if (any(greaterThan(abs(center.xy), vec2(center.w) + offset)) || abs(center.z) > center.w)
        return;
    for (int i = 0; i < 4; ++i) {
        vec2 corner = vec2(i % 2 == 0 ? -1.0 : 1.0, i < 2 ? -1.0 : 1.0);
        gl_Position = center + vec4(corner * offset, 0.0, 0.0);
        lightUv = corner;
        lightColor = sampleColor[0];
        EmitVertex();
    }
    EndPrimitive();
}
"""


POINT_FRAGMENT = """
#version 150
in vec3 lightColor;
in vec2 lightUv;
out vec4 fragColor;
void main() {
    float r2 = dot(lightUv, lightUv);
    float core = exp(-4.4 * r2) * (1.0 - smoothstep(.62, 1.0, r2));
    if (r2 >= 1.0) discard;
    fragColor = vec4(lightColor * core, 0.0);
}
"""


def focal_pixels(camera, window):
    return window.size[1] * .5 / math.tan(math.radians(camera.lens.getVfov()) * .5)


def style_light_points(path, shader, width, strength, minimum, maximum):
    from panda3d.core import ColorBlendAttrib

    path.setShader(shader)
    path.setShaderInput("sampleWidth", float(width))
    path.setShaderInput("strength", float(strength))
    path.setShaderInput("focalPixels", 700.0)
    path.setShaderInput("minPixels", float(minimum))
    path.setShaderInput("maxPixels", float(maximum))
    path.setAttrib(ColorBlendAttrib.make(ColorBlendAttrib.M_add, ColorBlendAttrib.O_one,
                                             ColorBlendAttrib.O_one_minus_incoming_color))
    path.setDepthWrite(False)
    path.setBin("fixed", 18)
    return path


@dataclass
class GalaxyLight:
    diffuse: object
    stars: object
    center: np.ndarray
    radius: float
    volume_origin: np.ndarray
    volume_extent: np.ndarray
    plate_resolution: int
    _view: tuple | None = field(default=None, init=False, repr=False, compare=False)

    def update(self, focal, eye, visibility=1.0):
        view = focal, tuple(eye), visibility
        if view == self._view:
            return
        self._view = view
        distance = max(float(np.linalg.norm(self.center - eye)), self.radius * .025)
        projected = focal * self.radius / distance
        diffuse_visible = visibility > .002 and projected > .24
        if self.diffuse.enabled != diffuse_visible:
            self.diffuse.enabled = diffuse_visible
        if diffuse_visible:
            detail = projected_detail(projected)
            unit_eye = (eye - self.volume_origin) / self.volume_extent
            inside = bool(np.all((unit_eye >= 0) & (unit_eye <= 1)))
            if self.diffuse.double_sided != inside:
                self.diffuse.double_sided = inside
            self.diffuse.set_shader_input("eye", tuple(float(value) for value in unit_eye))
            self.diffuse.set_shader_input("detail", detail)
            if self.plate_resolution:
                mip = max(0.0, math.log2(self.plate_resolution / max(1.0, projected * 2.0)))
                self.diffuse.set_shader_input("plateMip", mip)
            self.diffuse.set_shader_input("visibility", visibility * min(1.0, projected * .28))
        star_gain = visibility * .58 * float(np.clip((projected - 7.0) / 25.0, 0.0, 1.0))
        if star_gain > .002:
            self.stars.show()
            self.stars.setShaderInput("focalPixels", float(focal))
            self.stars.setShaderInput("strength", star_gain)
        else:
            self.stars.hide()


def galaxy_light(parent, name, positions, colors, radius, center, shader, points, local_center=None, plate=None,
                 *, dust_scale=None):
    local_center = np.zeros(3) if local_center is None else np.asarray(local_center)
    diffuse, low, extent, resolution = galaxy_volume(parent, name, positions, colors, radius, local_center, plate,
                                                     dust_scale=dust_scale)
    stars = style_light_points(points(parent, name + " stellar light", positions[1::13] + local_center,
                                      colors[1::13], 2),
                               shader, 0, .47, 1.35, 2.35)
    return GalaxyLight(diffuse, stars, np.asarray(center), radius, np.asarray(center) + low, extent, resolution)
