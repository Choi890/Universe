"""Ray-marched structural models of public nebula observations."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class GasProfile:
    shape: int
    cool: tuple
    warm: tuple
    variant: float = 0.0


CLOUD, RING, SHELL, LOBES, PILLARS, FILAMENTS, DARK, GRID = range(8)
M57_RING = 8
HELIX_RINGS = 9
DUMBBELL_SHELLS = 10
CATS_EYE_CORE = 11
BUBBLE_SHELL = 12
PILLARS_FILE = Path(__file__).resolve().parents[2] / "assets" / "science" / "pillars_of_creation.npz"
CAS_A_FILE = PILLARS_FILE.with_name("cassiopeia_a_volume.npz")
CAS_A_SOURCE = "https://www.chandra.harvard.edu/resources/illustrations/3d_files.html"
HOMUNCULUS_FILE = PILLARS_FILE.with_name("homunculus_volume.npz")
HOMUNCULUS_SOURCE = "https://science.nasa.gov/3d-resources/eta-carinae-homunculus-nebula/"
SN1006_FILE = PILLARS_FILE.with_name("sn1006_volume.npz")
SN1006_SHOCK = "SN-1006-SHOCK"
SN1006_SHOCK_FILE = PILLARS_FILE.with_name("sn1006_shock_volume.npz")
SN1006_SOURCE = "https://www.chandra.si.edu/deadstar/sn1006.html"
PILLARS_SOURCE = "https://science.nasa.gov/3d-resources/pillars-of-creation/"
RING_NEBULA_SOURCE = "https://doi.org/10.1088/0004-6256/145/4/92"
HELIX_SOURCE = "https://arxiv.org/abs/astro-ph/0407556"
DUMBBELL_SOURCE = "https://astronomia.unam.mx/journals/rmxaa/article/view/2005rmxaa..41..109m"
CATS_EYE_SOURCE = "https://doi.org/10.1093/mnras/stac2375"
BUBBLE_SOURCE = "https://science.nasa.gov/asset/hubble/the-bubble-nebula-ngc-7635-wfpc2/"
BLUE = (0.36, 0.57, 1.0)
TEAL = (0.20, 0.75, 0.89)
ROSE = (1.0, 0.26, 0.38)
GOLD = (1.0, 0.48, 0.24)

# Geometry follows the morphology in the NASA releases linked in nebulae.json.
# Thickness, emissivity, and unobserved sides are illustrative.
PROFILES = {
    "M001": GasProfile(FILAMENTS, BLUE, ROSE, 0.4),
    "M008": GasProfile(CLOUD, BLUE, ROSE, 2.2),
    "M016": GasProfile(PILLARS, TEAL, GOLD, 1.7),
    "M017": GasProfile(CLOUD, TEAL, GOLD, 4.1),
    "M020": GasProfile(CLOUD, BLUE, ROSE, 5.8),
    "M027": GasProfile(DUMBBELL_SHELLS, TEAL, ROSE, 4.2),
    "M042": GasProfile(CLOUD, BLUE, GOLD),
    "M057": GasProfile(M57_RING, TEAL, GOLD, 2.1),
    "M076": GasProfile(LOBES, BLUE, GOLD, 2.6),
    "M078": GasProfile(CLOUD, BLUE, (0.48, 0.71, 0.96), 6.5),
    "C006": GasProfile(CATS_EYE_CORE, TEAL, GOLD, 1.1),
    "C011": GasProfile(BUBBLE_SHELL, TEAL, ROSE, 6.2),
    "C020": GasProfile(CLOUD, BLUE, ROSE, 6.8),
    "C033": GasProfile(FILAMENTS, TEAL, ROSE, 5.0),
    "C034": GasProfile(FILAMENTS, TEAL, ROSE, 6.0),
    "C063": GasProfile(HELIX_RINGS, TEAL, ROSE, 5.2),
    "C069": GasProfile(LOBES, BLUE, GOLD, 6.1),
    "C074": GasProfile(SHELL, TEAL, GOLD, 3.4),
    "C092": GasProfile(CLOUD, TEAL, GOLD, 1.8),
    "C103": GasProfile(FILAMENTS, BLUE, ROSE, 3.2),
    "B1022": GasProfile(DARK, BLUE, GOLD, 3.7),
    "B0511": GasProfile(DARK, TEAL, ROSE, 4.5),
    "CAS-A": GasProfile(FILAMENTS, BLUE, GOLD, 2.7),
    "ETA-CAR": GasProfile(LOBES, GOLD, ROSE, 2.4),
    "SN-1006": GasProfile(SHELL, BLUE, GOLD, 2.5),
    "NGC-2237": GasProfile(RING, BLUE, ROSE, 3.2),
    "NGC-3324": GasProfile(PILLARS, BLUE, GOLD, 5.6),
}


# Conservative support bounds include the largest displacement from turbulence.
UNIT_BOUNDS = ((-1.0, -1.0, -1.0), (1.0, 1.0, 1.0))
GAS_BOUNDS = {
    CLOUD: ((-1.0, -1.0, -.83), (1.0, .71, .76)),
    RING: ((-.88, -.72, -.94), (.88, .72, .94)),
    SHELL: ((-.80, -.91, -.83), (.80, .91, .83)),
    LOBES: ((-.71, -.95, -.52), (.71, .95, .52)),
    PILLARS: ((-1.0, -1.0, -.83), (1.0, .76, .91)),
    DARK: ((-1.0, -1.0, -.83), (1.0, .99, .91)),
}


# Projected diameters published by observatories for the modeled structures.
# M42: APOD 2025-11-13. M57: Hubble release 13-149.
# M1: NASA APOD 2024-07-23. Rosette: NASA's Hubble 35th anniversary release.
DIAMETER_LY = {
    "M001": 10.0,
    "M008": 100.0,  # ESO potw1016a
    "M017": 15.0,  # ESO mounted image 136
    "M027": 1200.0 * np.deg2rad(10.0 / 60.0),  # 10 arcmin bounds at the Hubble catalog distance.
    "M042": 40.0,
    "M057": 2000.0 * np.deg2rad(134.0 / 3600.0),  # 134 arcsec render bounds at the Hubble catalog distance.
    "C006": 3000.0 * np.deg2rad(88.0 / 3600.0),  # Core and measured surrounding rings.
    "C011": 9.0,  # Render bounds for the Hubble 7-light-year shell.
    "C063": 650.0 * np.deg2rad(900.0 / 3600.0),  # 900 arcsec bounds at the Hubble catalog distance.
    "CAS-A": 10.0,  # Chandra X-ray Center fact sheet, X-ray shell
    "ETA-CAR": 1.0,  # NASA SVS 11568, the bipolar Homunculus
    "SN-1006": 60.0,  # NASA Hubble, full-remnant reference span
    "NGC-2237": 100.0,
}


def planetary_nebula_rotation(identifier, ra, dec, icrs_to_scene):
    """Align modeled nebular structures with the equatorial sky coordinates."""
    from panda3d.core import Mat3, Quat

    pa, tilt = {"M057": (60., 6.5), "M027": (125., 0.), "C006": (25., 35.)}.get(identifier, (0., 0.))
    ra, dec, pa, tilt = np.radians((ra, dec, pa, tilt))
    sight = icrs_to_scene @ np.array((np.cos(dec) * np.cos(ra), np.cos(dec) * np.sin(ra), np.sin(dec)))
    east = icrs_to_scene @ np.array((-np.sin(ra), np.cos(ra), 0.))
    north = icrs_to_scene @ np.array((-np.sin(dec) * np.cos(ra), -np.sin(dec) * np.sin(ra), np.cos(dec)))
    x, y, z = -east, north, sight
    if identifier in {"M057", "M027"}:
        major = north * np.cos(pa) + east * np.sin(pa)
        x = major * np.cos(tilt) - sight * np.sin(tilt)
        z = sight * np.cos(tilt) + major * np.sin(tilt)
        y = np.cross(z, x)
    elif identifier == "C006":
        # E25 in Miranda & Solf (1992), as used in Balick & Hajian (2004).
        # The northern pole is the one tipped toward the observer.
        major = north * np.cos(pa) + east * np.sin(pa)
        y = major * np.cos(tilt) - sight * np.sin(tilt)
        z = sight * np.cos(tilt) + major * np.sin(tilt)
        x = np.cross(y, z)
    rotation = Quat()
    rotation.setFromMatrix(Mat3(*np.concatenate((x, y, z))))
    rotation.normalize()
    return rotation


VERTEX = """
#version 140
uniform mat4 p3d_ModelViewProjectionMatrix;
in vec4 p3d_Vertex;
out vec3 local;
void main() {
    local = p3d_Vertex.xyz * 2.0;
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
}
"""


FRAGMENT = """
#version 140
in vec3 local;
out vec4 fragColor;
uniform vec3 observer;
uniform vec3 cool;
uniform vec3 warm;
uniform int shape;
uniform float variant;
uniform sampler3D cloudGrid;

uniform sampler3D turbulenceGrid;
uniform float pillarVoxel;
uniform int emittingGrid;
uniform float moving;
uniform float visibility;
uniform vec3 volumeMin;
uniform vec3 volumeMax;

// Smooth the interpolation inside each noise cell, with one hardware
// trilinear sample. Coordinates stay fixed in the gas as the camera orbits.
float noise(vec3 p) {
    vec3 cell = floor(p), f = fract(p);
    f *= f * (3.0 - 2.0 * f);
    return textureLod(turbulenceGrid, (cell + f + .5) / 64.0, 0.0).r;
}

float blob(vec3 p, vec3 center, vec3 size) {
    return max(0.0, 1.0 - length((p - center) / size));
}

vec2 morphology(vec3 p, float distortion) {
    float body = 0.0;
    float accent = 0.0;
    float r = length(p);
    if (shape == 0) {
        vec3 q = p + distortion * vec3(.19, .32, .25);
        float nearWing = blob(q, vec3(-.29, .08, -.06), vec3(.72, .43, .64));
        float farWing = blob(q, vec3(.26, -.02, .08), vec3(.69, .57, .54));
        float tail = blob(q, vec3(.28, -.36, -.05), vec3(.45, .55, .32));
        float cavity = blob(q, vec3(-.04, .09, -.19), vec3(.29, .22, .30));
        float rim = length((q - vec3(-.06, .04, -.09)) * vec3(.88, 1.25, 1.0)) - .32;
        accent = .56 * exp(-abs(rim) * 7.0) + .44 * exp(-abs(rim) * 27.0);
        body = max(0.0, max(nearWing, farWing) + .43 * tail - .61 * cavity);
    } else if (shape == 12) {
        float northernRim = smoothstep(-.25, .68, p.y / max(r, .01));
        float shell = r + distortion * mix(.022, .057, northernRim) - 7.0 / 9.0;
        float crest = 1.0 - smoothstep(.007, .036, abs(shell - .012));
        float innerRim = 1.0 - smoothstep(.012, .063, abs(shell + .023));
        body = (.56 * crest + .56 * innerRim) * mix(.28, 1.0, northernRim);
        accent = mix(.62, .22, smoothstep(-.02, .025, shell));
    } else if (shape == 11) {
        // Clairmont et al. (2022): pinched bipolar shell, inner ellipsoid and paired arcs.
        vec3 core = p * (44.0 / 24.0);
        vec3 q = core.y < 0.0 ? -core : core;
        float outer = length((q - vec3(0.0, .23, 0.0)) / vec3(.30, .32, .30));
        float inner = length(core / vec3(.20, .38, .20));
        float waist = length(vec2(length(core.xz) - .214, core.y));
        float arc = length(vec2(length(q.xz) - .29, q.y - .30));
        float arcGate = smoothstep(-.55, -.30, cos(atan(q.z, q.x) - .7));
        float outerShell = 1.0 - smoothstep(.025, .13, abs(outer - 1.0 + distortion * .08));
        float innerShell = 1.0 - smoothstep(.025, .18, abs(inner - 1.0));
        float arcs = arcGate * (1.0 - smoothstep(.014, .057, arc));
        float ring = 1.0 - smoothstep(.016, .055, waist);
        vec3 jetAxis = vec3(sin(radians(26.0)), cos(radians(26.0)), 0.0);
        float alongJet = dot(q, jetAxis);
        float jetRadius = length(q - alongJet * jetAxis);
        float jet = (1.0 - smoothstep(.014, .044, jetRadius))
                  * smoothstep(.5, .57, alongJet) * (1.0 - smoothstep(.77, .82, alongJet));
        body = .60 * outerShell + .54 * innerShell + .64 * ring + .78 * arcs + .37 * jet;
        accent = clamp(.38 * outerShell + .65 * arcs + .5 * ring + .4 * jet, 0.0, 1.0);
        // Balick et al. (2001), section 2.2: observed ring radii in arcseconds.
        const float radii[9] = float[9](13.1, 15.4, 18.1, 20.2, 22.9, 24.9, 28.1, 31.3, 35.1);
        float radiusArcsec = r * 44.0;
        if (radiusArcsec > 12.3 && radiusArcsec < 35.9) {
            float separation = 3.0;
            for (int ringIndex = 0; ringIndex < 9; ++ringIndex) {
                separation = min(separation, abs(radiusArcsec - radii[ringIndex]));
            }
            float haloRing = 1.0 - smoothstep(.16, .65, separation);
            body += .14 * haloRing * pow(13.1 / radiusArcsec, 1.7);
        }
    } else if (shape == 10) {
        // Meaburn et al. (2005): 8 by 5 arcmin bright body with nested ionic shells.
        vec3 q = p / vec3(.8, .5, .55);
        float radius = length(q);
        float wall = radius + distortion * .12;
        float oxygenInner = 1.0 - smoothstep(.03, .14, abs(wall - .45));
        float oxygenOuter = 1.0 - smoothstep(.035, .14, abs(wall - .82));
        float nitrogenOuter = 1.0 - smoothstep(.03, .13, abs(wall - 1.0));
        float bar = .42 + .58 * abs(q.y) / max(.02, radius);
        body = (.31 * oxygenInner + .63 * oxygenOuter + .84 * nitrogenOuter) * bar;
        body += .16 * (1.0 - smoothstep(.28, .91, radius));
        accent = smoothstep(.67, 1.03, wall);
    } else if (shape == 9) {
        // Helix inner disk and outer ring, O'Dell et al. (2004), section 3.1.
        vec2 tilt = radians(vec2(23.0, 53.0));
        vec2 pa = radians(vec2(288.0, 168.0));
        vec3 innerAxis = vec3(-sin(pa.x) * sin(tilt.x), cos(pa.x) * sin(tilt.x), cos(tilt.x));
        vec3 outerAxis = vec3(-sin(pa.y) * sin(tilt.y), cos(pa.y) * sin(tilt.y), cos(tilt.y));
        float iz = dot(p, innerAxis);
        float oz = dot(p, outerAxis);
        float innerRadius = length(p - iz * innerAxis);
        float outerRadius = length(p - oz * outerAxis);
        float inner = 1.0 - smoothstep(.035, .16, length(vec2(innerRadius - 250.0 / 450.0 + distortion * .055, iz)));
        float outer = 1.0 - smoothstep(.018, .10, length(vec2(outerRadius - 371.0 / 450.0 + distortion * .04, oz)));
        body = inner + .52 * outer + .14 * blob(p, vec3(0.0), vec3(.51, .51, .42));
        accent = smoothstep(.1, .7, outer + inner * .44);
    } else if (shape == 8) {
        // Preserve the observed/modelled angular semiaxes within the 134 arcsec volume.
        vec3 ellipsoid = p * 67.0 / vec3(44.0, 30.0, 59.0);
        float surface = length(ellipsoid);
        float equator = 1.0 - smoothstep(.0, .52, abs(ellipsoid.z));
        float wall = 1.0 - smoothstep(.035, .18, abs(surface - 1.0 + distortion * .08));
        float minorAxisDensity = mix(.68, 1.0, abs(ellipsoid.y) / max(.01, length(ellipsoid.xy)));
        body = wall * mix(.08, minorAxisDensity, equator);
        body += .15 * blob(p, vec3(0), vec3(.30, .26, .88));
        accent = smoothstep(.67, 1.04, length(ellipsoid.xy));
    } else if (shape == 1) {
        float ring = length(vec2(length(p.xy * vec2(.91, 1.12)) - .52, p.z * 1.75));
        body = max(0.0, 1.0 - abs(ring + distortion * .12) * 4.7);
        body += .26 * blob(p, vec3(0), vec3(.35, .34, .92));
        accent = smoothstep(.43, .74, length(p.xy));
    } else if (shape == 2) {
        float shell = length(p * vec3(1.08, .94, 1.04)) + distortion * .17;
        body = max(0.0, 1.0 - abs(shell - .64) * 8.3);
        body += .23 * max(0.0, 1.0 - abs(shell - .36) * 10.0);
        accent = smoothstep(.49, .83, shell);
    } else if (shape == 3) {
        vec3 q = vec3(p.x + .20 * p.y, abs(p.y), p.z);
        float lobe = length((q - vec3(0, .42, 0)) / vec3(.42, .44, .43));
        body = max(0.0, 1.0 - abs(lobe + distortion * .21 - .77) * 3.3);
        accent = q.y;
    } else if (shape == 4 || shape == 6) {
        vec3 q = p + distortion * vec3(.23, .22, .21);
        float cloud = blob(q, vec3(0, -.57, .04), vec3(.97, .43, .76));
        float column = blob(q, vec3(-.37, -.15, -.04), vec3(.24, .79, .31));
        column = max(column, blob(q, vec3(.02, -.34, .25), vec3(.16, .61, .25)));
        column = max(column, blob(q, vec3(.37, -.46, -.11), vec3(.22, .54, .26)));
        if (shape == 6) {
            column = blob(q, vec3(-.13, -.24, -.07), vec3(.32, .71, .39));
            column = max(column, blob(q, vec3(.01, .33, -.06), vec3(.40, .20, .30)));
            cloud += .32 * blob(q, vec3(.17, .05, .42), vec3(.89, .85, .27));
        }
        body = max(cloud, column);
        accent = smoothstep(.18, .63, column);
    } else {
        float shell = length(p * vec3(1.05, .93, 1.01)) + distortion * .38;
        body = max(0.0, 1.0 - abs(shell - .64) * 6.4);
        body *= smoothstep(.23, .82, .55 + distortion);
        accent = .5 + distortion;
    }
    return vec2(body * (1.0 - smoothstep(.83, 1.0, r)), accent);
}

void main() {
    bool inside = all(lessThan(abs(observer), vec3(1.0)));
    vec3 eyeToProxy = local - observer;
    float proxyDistance = length(eyeToProxy);
    vec3 ray = eyeToProxy / max(proxyDistance, 1e-7);
    float angularPixel = length(dFdx(ray)) + length(dFdy(ray));
    if (gl_FrontFacing == inside) discard;
    // March relative to the cube face to retain local precision far away.
    vec3 sampleOrigin = local, sampleRay = ray;
    if (shape == 7 && emittingGrid == 0) {
        mat2 rotateGrid = mat2(.62, .785, -.785, .62);
        sampleOrigin.xy = rotateGrid * local.xy;
        sampleRay.xy = rotateGrid * ray.xy;
    }
    vec3 inv = 1.0 / (mix(vec3(-1.0), vec3(1.0), step(vec3(0.0), sampleRay)) *
                      max(abs(sampleRay), vec3(1e-7)));
    vec3 a = (volumeMin - sampleOrigin) * inv;
    vec3 b = (volumeMax - sampleOrigin) * inv;
    vec3 lower = min(a, b), upper = max(a, b);
    float first = max(-proxyDistance, max(lower.x, max(lower.y, lower.z)));
    float last = min(upper.x, min(upper.y, upper.z));
    if (emittingGrid == 0) {
        float projection = dot(ray, local);
        vec3 closest = local - ray * projection;
        float discriminant = 1.0 - dot(closest, closest);
        if (discriminant <= 0.0) discard;
        float halfChord = sqrt(discriminant);
        first = max(first, -projection - halfChord);
        last = min(last, -projection + halfChord);
    }
    if (first >= last) discard;
    float footprint = angularPixel * max(.7, proxyDistance + (first + last) * .5);

    float stepSize = clamp(.009 + .0038 * length(observer), .015, .055);
    stepSize = max(stepSize, footprint * 1.5);
    if (shape == 7) stepSize = min(stepSize, pillarVoxel * 1.65);
    float maxSteps = 150.0;
    if (shape == 12) {
        stepSize = max(.012, footprint * 1.25);
        maxSteps = 180.0;
    }
    if (shape == 11) {
        stepSize = max(.009, footprint);
        maxSteps = 224.0;
    }
    stepSize *= mix(1.0, 1.4, moving);
    maxSteps = mix(maxSteps, 60.0, moving);
    float gridLod = 0.0;
    if (emittingGrid != 0) {
        // Premultiplied color and opacity can be filtered together. At close
        // range, march at the native grid spacing instead of skipping strands.
        float voxelsPerPixel = footprint * .65 / pillarVoxel;
        gridLod = log2(max(1.0, voxelsPerPixel));
        stepSize = pillarVoxel * max(mix(0.85, 1.35, moving), voxelsPerPixel);
        maxSteps = mix(256.0, 144.0, moving);
    }
    float span = last - first;
    // Use the same integer limit for spacing and iteration. Otherwise a
    // fractional budget during a quality transition can omit the far edge.
    int stepLimit = int(maxSteps);
    float dt = max(stepSize, span / float(stepLimit));
    int steps = min(int(ceil(span / dt)), stepLimit);
    float microWeight = 1.0 - smoothstep(.006, .020, max(footprint, .52 * dt));
    vec4 total = vec4(0.0);
    for (int i = 0; i < steps; ++i) {
        float offset = float(i) * dt;
        float width = min(dt, span - offset);
        vec3 p = sampleOrigin + sampleRay * (first + offset + .5 * width);
        float density = 0.0;
        float dust = 0.0;
        float brightness = 0.0;
        float hue = 0.0;
        vec3 gridColor = vec3(0.0);

        if (shape == 7) {
            vec3 uvw = .5 + .5 * p;
            vec4 gridSample = textureLod(cloudGrid, uvw, gridLod);
            float material = emittingGrid != 0 ? gridSample.a : gridSample.r;
            if (material < (emittingGrid != 0 ? .003 : .012)) continue;
            if (emittingGrid != 0) {
                density = 1.8 * material;
                dust = 0.0;
                hue = 0.0;
                brightness = 1.2;
                gridColor = gridSample.rgb / material;
            } else {
                float behind = textureLod(cloudGrid, uvw + pillarVoxel * vec3(-.28, .56, -.36), 0.0).r;
                float litEdge = clamp((material - behind) * 2.7, 0.0, 1.0);
                density = material * (.24 + .67 * litEdge);
                dust = material * (.12 + .26 * (1.0 - litEdge));
                hue = .42 + .52 * litEdge;
                brightness = .64 + .87 * litEdge;
            }
        } else {
            if (shape == 1 && abs(p.z) > .16 && dot(p.xy, p.xy) > .124) continue;
            vec3 q = p * 5.4 + vec3(variant, variant * .7, 1.68);
            float coarse = noise(q) - .5;
            float folds = noise(q * 2.12 + coarse * .83);
            float distortion = coarse * .61 + (folds - .5) * .24;
            vec2 feature = morphology(p, distortion);
            if (feature.x < .004) continue;
            vec3 flow = q + vec3(coarse, folds - .5, -coarse) * .67;
            float warp = noise(flow * vec3(4.8, 2.8, 4.4));
            float grain = .5;
            if (microWeight > .025) grain = mix(.5, noise(flow * 10.5 + warp * .58), microWeight);
            // Narrow illuminated folds flow through a broader cloud, which
            // can absorb light from material farther along the same ray.
            float sheet = 1.0 - smoothstep(.035, .27, abs(warp - .48 + .12 * (folds - .5)));
            float filaments = sheet * (.22 + .78 * smoothstep(.17, .81, folds + .19 * (grain - .5)));
            float ionFront = smoothstep(.27, .67, feature.y);
            float channel = smoothstep(.35, .77, folds + .25 * coarse);
            density = feature.x * (.16 + .73 * channel + (.54 + .42 * ionFront) * filaments);
            dust = feature.x * smoothstep(.55, .83, warp + .34 * (grain - .5)) * (.32 + .68 * (1.0 - ionFront));
            if (shape == 6) {
                density *= 1.0 - .93 * feature.y;
                dust += feature.x * feature.y * 1.8;
            }
            hue = clamp(ionFront * (.64 + .42 * filaments) + .11 * (folds - .5), 0.0, 1.0);
            brightness = .31 + .56 * channel + .73 * filaments + .38 * ionFront;
        }

        float emission = density * 8.0;
        float extinction = emission + dust * 8.0;
        float alpha = 1.0 - exp(-extinction * width);
        vec3 palette = emittingGrid != 0 ? gridColor : mix(cool, warm, hue);
        vec3 gas = palette * brightness * emission / max(extinction, .001);
        total += (1.0 - total.a) * alpha * vec4(gas, 1.0);
        if (total.a > .988) break;
    }
    if (total.a < .004) discard;
    fragColor = vec4(total.rgb / total.a, total.a * visibility);
}
"""


def ease_volume_motion(current, moving, dt):
    if moving:
        return min(1.0, current + dt / .05)
    return max(0.0, current - dt / .18)


class GasVolume:
    def __init__(self, solar, parent, shared=None):
        from panda3d.core import TransparencyAttrib

        self.shader = shared.shader if shared else solar.Shader(
            name="nebula_gas", language=solar.Shader.GLSL, vertex=VERTEX, fragment=FRAGMENT)
        self.entity = solar.Entity(parent=parent, model="cube", scale=2.0, enabled=False,
                                   shader=self.shader)
        self.entity.setTransparency(TransparencyAttrib.M_alpha)
        self.entity.setDepthWrite(False)
        self.identifier = None
        self.placement = None
        self.render_inputs = None
        if shared:
            self.has_pillars = shared.has_pillars
            self.grid_bounds = shared.grid_bounds
            self.emission_grids = shared.emission_grids
            self.texture_inputs = shared.texture_inputs
        else:
            self.texture_inputs = self.load_textures()
            self.emission_grids = {
                key: self.load_emission_grid(path)
                for key, path in (("CAS-A", CAS_A_FILE), ("ETA-CAR", HOMUNCULUS_FILE),
                                  ("SN-1006", SN1006_FILE), (SN1006_SHOCK, SN1006_SHOCK_FILE)) if path.is_file()
            }
        for name, value in self.texture_inputs.items():
            self.entity.set_shader_input(name, value)

    def load_textures(self):
        from panda3d.core import Texture

        grid = np.zeros((1, 1, 1), dtype=np.uint8)
        self.has_pillars = PILLARS_FILE.is_file()
        if self.has_pillars:
            with np.load(PILLARS_FILE, allow_pickle=False) as data:
                grid = data["density"]
        self.grid_bounds = UNIT_BOUNDS
        if self.has_pillars:
            lower, upper = [], []
            for axis in (2, 1, 0):
                active = np.flatnonzero(np.any(grid, axis=tuple(i for i in range(3) if i != axis)))
                lower.append(float(max(-1, (active[0] - 1) * 2 / grid.shape[axis] - 1)))
                upper.append(float(min(1, (active[-1] + 2) * 2 / grid.shape[axis] - 1)))
            self.grid_bounds = (tuple(lower), tuple(upper))
        depth, height, width = grid.shape
        cloud = Texture("NASA STScI Pillars of Creation")
        cloud.setup3dTexture(width, height, depth, Texture.T_unsigned_byte, Texture.F_red)
        cloud.setRamImage(grid.tobytes())
        cloud.setMinfilter(Texture.FT_linear)
        cloud.setMagfilter(Texture.FT_linear)
        cloud.setWrapU(Texture.WM_clamp)
        cloud.setWrapV(Texture.WM_clamp)
        cloud.setWrapW(Texture.WM_clamp)

        side = 64
        noise_grid = np.random.default_rng(73).integers(0, 256, size=(side, side, side), dtype=np.uint8)
        turbulence = Texture("Nebula turbulence")
        turbulence.setup3dTexture(side, side, side, Texture.T_unsigned_byte, Texture.F_red)
        turbulence.setRamImage(noise_grid.tobytes())
        turbulence.setMinfilter(Texture.FT_linear)
        turbulence.setMagfilter(Texture.FT_linear)
        return {"cloudGrid": cloud, "pillarVoxel": 2.0 / width, "turbulenceGrid": turbulence}

    @staticmethod
    def load_emission_grid(path):
        from panda3d.core import Texture

        with np.load(path, allow_pickle=False) as data:
            grid = data["rgba"]
        depth, height, width, _ = grid.shape
        cloud = Texture(path.stem)
        cloud.setup3dTexture(width, height, depth, Texture.T_unsigned_byte, Texture.F_rgba)
        cloud.setRamImageAs(grid.tobytes(), "RGBA")
        cloud.generateRamMipmapImages()
        cloud.setMinfilter(Texture.FT_linear_mipmap_linear)
        cloud.setMagfilter(Texture.FT_linear)
        cloud.setWrapU(Texture.WM_clamp)
        cloud.setWrapV(Texture.WM_clamp)
        cloud.setWrapW(Texture.WM_clamp)
        alpha = grid[..., 3] > 0
        lower, upper = [], []
        for axis in (2, 1, 0):
            active = np.flatnonzero(np.any(alpha, axis=tuple(i for i in range(3) if i != axis)))
            lower.append(float(max(-1.0, (active[0] - .5) * 2 / grid.shape[axis] - 1)))
            upper.append(float(min(1.0, (active[-1] + 1.5) * 2 / grid.shape[axis] - 1)))
        return cloud, 2.0 / width, (tuple(lower), tuple(upper))

    def configure(self, identifier):
        if self.identifier == identifier:
            return
        profile = PROFILES["SN-1006" if identifier == SN1006_SHOCK else identifier]
        emission = self.emission_grids.get(identifier)
        pillars = identifier == "M016" and self.has_pillars
        shape = GRID if emission or pillars else profile.shape
        self.entity.set_shader_input("shape", shape)
        self.entity.set_shader_input("emittingGrid", int(emission is not None))
        cloud, voxel, (lower, upper) = emission or (
            self.texture_inputs["cloudGrid"], self.texture_inputs["pillarVoxel"],
            self.grid_bounds if pillars else GAS_BOUNDS.get(shape, UNIT_BOUNDS),
        )
        self.entity.set_shader_input("cloudGrid", cloud)
        self.entity.set_shader_input("pillarVoxel", voxel)
        self.entity.set_shader_input("volumeMin", lower)
        self.entity.set_shader_input("volumeMax", upper)
        for name in ("cool", "warm", "variant"):
            self.entity.set_shader_input(name, getattr(profile, name))
        self.identifier = identifier

    def show(self, observer, enabled, center=(0, 0, 0), diameter=2.0, *, moving=False, opacity=1.0,
             orientation=None):
        if self.entity.enabled != enabled:
            self.entity.enabled = enabled
        if enabled:
            from panda3d.core import Quat, Vec3

            center = tuple(float(axis) for axis in center)
            placement = center, float(diameter), orientation
            if placement != self.placement:
                rotation = orientation if orientation is not None else Quat.identQuat()
                self.entity.position = center
                self.entity.scale = diameter
                self.entity.setQuat(rotation)
                self.inverse_rotation = rotation.conjugate()
                self.placement = placement
                self.render_inputs = None
            inputs = tuple(observer), float(moving), float(opacity)
            previous = self.render_inputs
            if previous is None or inputs[0] != previous[0]:
                relative = Vec3(*(float((axis - origin) * 2 / diameter)
                                  for axis, origin in zip(observer, center)))
                local_eye = self.inverse_rotation.xform(relative)
                inside = all(abs(axis) < 1.0 for axis in local_eye)
                if self.entity.double_sided != inside:
                    self.entity.double_sided = inside
                self.entity.set_shader_input("observer", local_eye)
            if previous is None or inputs[1] != previous[1]:
                self.entity.set_shader_input("moving", inputs[1])
            if previous is None or inputs[2] != previous[2]:
                self.entity.set_shader_input("visibility", inputs[2])
            self.render_inputs = inputs
