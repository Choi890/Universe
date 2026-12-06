"""Anti-aliased orbit and guide lines.

OpenGL's wide lines are aliased and their width is capped by the driver.
Each segment is instead expanded in a geometry shader into a screen-space
quad a little wider than the line, and the fragment shader fades the edge
over one rendered pixel. Widths are given in window pixels, so a line keeps
its weight at any window size and under the dynamic render scale.
"""

LINE_VERTEX = """
#version 150
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform vec4 p3d_ColorScale;
in vec4 p3d_Vertex;
in vec4 p3d_Color;
out vec4 vertexColor;
void main() {
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
    vertexColor = p3d_Color * p3d_ColorScale;
}
"""

LINE_GEOMETRY = """
#version 150
layout(lines) in;
layout(triangle_strip, max_vertices = 4) out;
uniform vec2 lineViewport;
uniform float lineScale;
uniform float lineWidth;
in vec4 vertexColor[];
out vec4 lineColor;
out float edge;
void main() {
    vec4 a = gl_in[0].gl_Position;
    vec4 b = gl_in[1].gl_Position;
    // Clip against the near plane before dividing by w.
    float da = a.z + a.w;
    float db = b.z + b.w;
    if (da < 0.0 && db < 0.0)
        return;
    vec4 ca = vertexColor[0];
    vec4 cb = vertexColor[1];
    if (da < 0.0) {
        float t = da / (da - db);
        a = mix(a, b, t);
        ca = mix(ca, cb, t);
    } else if (db < 0.0) {
        float t = db / (db - da);
        b = mix(b, a, t);
        cb = mix(cb, ca, t);
    }
    vec2 half_viewport = lineViewport * 0.5;
    vec2 sa = a.xy / a.w * half_viewport;
    vec2 sb = b.xy / b.w * half_viewport;
    vec2 along = sb - sa;
    float length_px = length(along);
    if (length_px < 1e-4)
        return;
    vec2 normal = vec2(-along.y, along.x) / length_px;
    // Half the line plus one rendered pixel of feather on each side.
    float extent = max(lineWidth, 1.0 / lineScale) * 0.5 + 1.0 / lineScale;
    vec2 offset = normal * extent / half_viewport;
    for (int i = 0; i < 4; ++i) {
        vec4 p = i < 2 ? a : b;
        float side = (i % 2 == 0) ? -1.0 : 1.0;
        gl_Position = p + vec4(offset * side * p.w, 0.0, 0.0);
        lineColor = i < 2 ? ca : cb;
        edge = side * extent;
        EmitVertex();
    }
    EndPrimitive();
}
"""

LINE_FRAGMENT = """
#version 150
uniform float lineScale;
uniform float lineWidth;
in vec4 lineColor;
in float edge;
out vec4 fragColor;
void main() {
    // A line thinner than one rendered pixel is drawn one pixel wide and
    // dimmed in proportion, which keeps its brightness without aliasing.
    float width = max(lineWidth, 1.0 / lineScale);
    float coverage = clamp((width * 0.5 - abs(edge)) * lineScale + 0.5, 0.0, 1.0) * (lineWidth / width);
    if (coverage <= 0.0)
        discard;
    fragColor = vec4(lineColor.rgb, lineColor.a * coverage);
}
"""

_SHADER = None


def line_shader():
    global _SHADER
    if _SHADER is None:
        from panda3d.core import Shader

        _SHADER = Shader.make(Shader.SL_GLSL, vertex=LINE_VERTEX, fragment=LINE_FRAGMENT, geometry=LINE_GEOMETRY)
    return _SHADER


def set_line_viewport(node, size, scale=1.0):
    """Window size in pixels and the render scale of the scene buffer, for every line below node."""
    node.setShaderInput("lineViewport", (float(size[0]), float(size[1])))
    node.setShaderInput("lineScale", float(scale))


def smooth_line(entity, width_pixels):
    """Draw a line entity with the anti-aliased line shader at the given window-pixel width."""
    from panda3d.core import TransparencyAttrib

    entity.setShader(line_shader(), 1)
    # The expanded quads are triangles: keep them whichever way they wind.
    entity.setTwoSided(True)
    entity.setShaderInput("lineWidth", float(width_pixels))
    entity.setTransparency(TransparencyAttrib.M_alpha)
    entity.setDepthWrite(False)
    return entity
