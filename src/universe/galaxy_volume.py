"""Continuous 3D luminosity fields for unresolved galactic light."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np


ASSETS = Path(__file__).resolve().parents[2] / "assets"


@dataclass(frozen=True)
class EmissionPlate:
    image: Path
    u: tuple
    v: tuple
    normal: tuple
    center: tuple = (.5, .5)
    inclination_factor: float = 1.0
    background: float = 0.0


# ESO eso1339g, R. Hurt / NASA / JPL-Caltech. The illustration is anchored
# to the model centre and oriented to the standard top-down camera.
MILKY_WAY_PLATE = EmissionPlate(
    ASSETS / "textures" / "milky_way_eso1339g.jpg",
    (1.0 / 2.13, 0.0, 0.0),
    (0.0, 0.0, 1.0 / 2.13),
    (0.0, 1.0, 0.0),
)


VERTEX = """
#version 150
uniform mat4 p3d_ModelViewProjectionMatrix;
in vec4 p3d_Vertex;
out vec3 samplePosition;
void main() {
    samplePosition = p3d_Vertex.xyz + .5;
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
}
"""

FRAGMENT = """
#version 150
#define USE_PLATE 0
#define USE_DUST 0
uniform sampler3D lightDensity;
#if USE_PLATE
uniform sampler2D emissionPlate;
uniform vec3 plateU;
uniform vec3 plateV;
uniform vec3 plateNormal;
uniform vec2 plateCenter;
uniform float plateFactor;
uniform float plateBackground;
uniform float plateMip;
#endif
#if USE_PLATE || USE_DUST
uniform vec3 volumeOrigin;
uniform vec3 volumeExtent;
#endif
#if USE_DUST
uniform vec2 dustScale;
#endif
uniform vec3 eye;
uniform vec3 voxelCount;
uniform vec3 worldAspect;
uniform float detail;
uniform float exposure;
uniform float visibility;
in vec3 samplePosition;
out vec4 fragColor;

#if USE_PLATE
vec3 plateEmission(vec3 q, float lod) {
    vec2 uv = plateCenter + vec2(dot(q, plateU), dot(q, plateV));
    vec2 edge = min(uv, 1.0 - uv);
    float coverage = smoothstep(.005, .10, min(edge.x, edge.y));
    if (coverage <= 0.0) return vec3(0);
    vec3 brightness = textureLod(emissionPlate, uv, lod).rgb;
    brightness = max(vec3(0), brightness - plateBackground) / (1.0 - plateBackground);
    return brightness * (.57 + .43 * brightness) * coverage;
}

vec3 projectPlate(vec3 start, vec3 segment, out float facing) {
    vec3 q = volumeOrigin + start * volumeExtent;
    vec3 travel = segment * volumeExtent;
    float fromHeight = dot(q, plateNormal);
    float heightChange = dot(travel, plateNormal);
    float travelLength = length(travel);
    float inclination = abs(heightChange) / max(travelLength, 1e-6);
    // The reconstruction supplies the extended side profile. The image
    // contributes most when the disk's projected surface is visible.
    facing = smoothstep(.12, .36, inclination);
    if (facing <= 0.0) return vec3(0);
    float plane = -fromHeight / heightChange;
    if (plane < 0.0 || plane > 1.0) return vec3(0);
    return plateEmission(q + plane * travel, plateMip) / max(inclination, .42);
}
#endif

void main() {
    bool inside = all(greaterThanEqual(eye, vec3(0))) && all(lessThanEqual(eye, vec3(1)));
    if (gl_FrontFacing == inside) discard;
    vec3 direction = samplePosition - eye;
    vec3 reciprocal = (step(vec3(0), direction) * 2.0 - 1.0) / max(abs(direction), vec3(1e-8));
    vec3 firstPlane = -eye * reciprocal;
    vec3 lastPlane = (1.0 - eye) * reciprocal;
    vec3 nearPlane = min(firstPlane, lastPlane);
    vec3 farPlane = max(firstPlane, lastPlane);
    float entry = max(0.0, max(nearPlane.x, max(nearPlane.y, nearPlane.z)));
    float exitAt = min(farPlane.x, min(farPlane.y, farPlane.z));
    if (entry >= exitAt) discard;
    vec3 start = eye + direction * entry;
    vec3 segment = direction * (exitAt - entry);
    float crossedCells = length(segment * voxelCount);
    float spacing = mix(4.0, 1.05, detail);
    int samples = int(clamp(ceil(crossedCells / spacing), 3.0, mix(24.0, 66.0, detail)));
#if USE_DUST
    vec3 travel = segment * volumeExtent;
    float inclination = abs(travel.y) / max(length(travel), 1e-6);
    float side = 1.0 - smoothstep(.10, .46, inclination);
    float resolvedSamples = clamp(ceil(crossedCells / mix(2.1, 1.12, detail)),
                                  4.0, mix(92.0, 196.0, detail));
#if USE_PLATE
    samples = int(ceil(mix(4.0, resolvedSamples, side)));
#else
    samples = max(samples, int(ceil(resolvedSamples * side)));
#endif
#elif USE_PLATE
    samples = 4;
#endif
    vec3 stepVector = segment / float(samples);
    float stepLength = length(stepVector * worldAspect);
    vec3 total = vec3(0);
    float mip = mix(1.2, 0.0, detail);
#if USE_DUST
    mip *= mix(1.0, .34, side);
    float transmittance = 1.0;
    float dustStep = length(stepVector * volumeExtent) * 34.0 * side;
#endif
    for (int i = 0; i < samples; ++i) {
        vec3 p = start + (float(i) + .5) * stepVector;
        vec3 ink = textureLod(lightDensity, p, mip).rgb;
        vec3 emission = ink * ink;
#if USE_DUST
        vec3 q = volumeOrigin + p * volumeExtent;
        if (dustStep > 0.0 && abs(q.y) < 7.0 * dustScale.x) {
            float dust = exp(-abs(q.y) / dustScale.x - length(q.xz) / dustScale.y);
            // Modulate the modeled dust disk by the local spiral-arm density.
            dust *= .65 + min(emission.b * 3.0, 1.0);
            float halfStep = exp(-.5 * dust * dustStep);
            total += emission * transmittance * halfStep;
            transmittance *= halfStep * halfStep;
        } else {
            total += emission;
        }
#else
        total += emission;
#endif
    }
    float gain = exposure;
#if USE_DUST
    gain *= mix(1.0, .59, side);
#endif
    vec3 model = 1.0 - exp(-total * stepLength * gain);
#if USE_PLATE
    float facing;
    vec3 plate = 1.0 - exp(-projectPlate(start, segment, facing) * plateFactor);
    model = min(vec3(1), model * mix(1.0, .29, facing) + plate * facing);
#endif
    fragColor = vec4(model * visibility, 0.0);
}
"""


def light_grid(positions, colors, radius, *, resolved_disk=False):
    """Rasterize luminosity into an XYZ volume and smooth the sampling noise."""
    padding = .075 * radius
    low, high = positions.min(axis=0) - padding, positions.max(axis=0) + padding
    extent = high - low
    aspect = extent / extent.max()
    shape = np.maximum(28, np.rint(aspect * (224 if resolved_disk else 160))).astype(int)
    index = np.clip(((positions - low) / extent * shape).astype(int), 0, shape - 1)
    flat_index = np.ravel_multi_index(index.T, shape)
    cells = int(np.prod(shape))
    grid = np.stack([np.bincount(flat_index, weights=colors[:, band], minlength=cells).astype(np.float32)
                     .reshape(shape) for band in range(3)], axis=-1)
    # Two separable passes, with three-dimensional overlap between neighbouring cells.
    for _ in range(2):
        for axis in range(3):
            grid = (.375 * grid + .25 * (np.roll(grid, -1, axis) + np.roll(grid, 1, axis))
                    + .0625 * (np.roll(grid, -2, axis) + np.roll(grid, 2, axis)))
        if _ == 0:
            fine_grid = grid
    fine_weight = .70 if resolved_disk else .27
    grid = (1 - fine_weight) * grid + fine_weight * fine_grid
    shortest = int(np.argmin(extent))
    columns = grid.max(axis=3).sum(axis=shortest) * aspect[shortest] / shape[shortest]
    exposure_reference = max(float(np.quantile(columns, .985)), .01)
    peak = max(float(grid.max()), .01)
    # Panda stores x as the fastest texture axis.
    rgb = np.ascontiguousarray(np.rint(255 * np.sqrt(grid / peak)).astype(np.uint8).transpose(2, 1, 0, 3))
    return rgb, low, extent, peak / exposure_reference * .38


def projected_detail(projected_radius):
    """Map a projected radius in pixels to the volume sampling budget."""
    fraction = float(np.clip((projected_radius - 85.0) / 465.0, 0.0, 1.0))
    return fraction * fraction * (3.0 - 2.0 * fraction)


def galaxy_volume(parent, name, positions, colors, radius, local_center, plate=None, *, dust_scale=None):
    from panda3d.core import ColorBlendAttrib, Filename, Texture, TexturePool
    from ursina import Entity, Shader

    rgb, low, extent, exposure = light_grid(positions, colors, radius, resolved_disk=dust_scale is not None)
    depth, height, width, _ = rgb.shape
    texture = Texture(name + " light density")
    texture.setup_3d_texture(width, height, depth, Texture.T_unsigned_byte, Texture.F_rgb8)
    texture.set_ram_image_as(rgb.tobytes(), "RGB")
    texture.generate_ram_mipmap_images()
    texture.set_minfilter(Texture.FT_linear_mipmap_linear)
    texture.set_magfilter(Texture.FT_linear)
    texture.set_wrap_u(Texture.WM_clamp)
    texture.set_wrap_v(Texture.WM_clamp)
    texture.set_wrap_w(Texture.WM_clamp)
    image = TexturePool.load_texture(Filename.from_os_specific(str(plate.image))) if plate and plate.image.is_file() else None
    has_plate = image is not None
    fragment = FRAGMENT.replace("#define USE_PLATE 0", "#define USE_PLATE 1") if has_plate else FRAGMENT
    if dust_scale is not None:
        fragment = fragment.replace("#define USE_DUST 0", "#define USE_DUST 1")
    volume = Entity(parent=parent, model="cube", position=tuple(local_center + low + extent * .5),
                    scale=tuple(extent), double_sided=True,
                    shader=Shader(name="galaxy_volume", language=Shader.GLSL, vertex=VERTEX, fragment=fragment))
    volume.set_shader_input("lightDensity", texture)
    if has_plate:
        image.set_minfilter(Texture.FT_linear_mipmap_linear)
        image.set_magfilter(Texture.FT_linear)
        volume.set_shader_input("emissionPlate", image)
        volume.set_shader_input("plateU", plate.u)
        volume.set_shader_input("plateV", plate.v)
        volume.set_shader_input("plateNormal", plate.normal)
        volume.set_shader_input("plateCenter", plate.center)
        volume.set_shader_input("plateFactor", 1.45 * plate.inclination_factor)
        volume.set_shader_input("plateBackground", plate.background)
    if has_plate or dust_scale is not None:
        volume.set_shader_input("volumeOrigin", tuple(float(value) for value in low / radius))
        volume.set_shader_input("volumeExtent", tuple(float(value) for value in extent / radius))
    if dust_scale is not None:
        volume.set_shader_input("dustScale", tuple(value / radius for value in dust_scale))
    volume.set_shader_input("voxelCount", (float(width), float(height), float(depth)))
    volume.set_shader_input("worldAspect", tuple(float(value) for value in extent / extent.max()))
    volume.set_shader_input("exposure", exposure)
    volume.setAttrib(ColorBlendAttrib.make(ColorBlendAttrib.M_add, ColorBlendAttrib.O_one,
                                           ColorBlendAttrib.O_one_minus_incoming_color))
    volume.setDepthWrite(False)
    volume.setBin("fixed", 17)
    resolution = max(image.get_x_size(), image.get_y_size()) if has_plate else 0
    return volume, low, extent, resolution
