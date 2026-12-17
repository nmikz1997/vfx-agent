"""Opt-in EGL blend pass. Reuse shader and textures per render thread."""

import threading

import numpy as np

_local = threading.local()
VERTEX = """#version 330
void main(){
vec2 p=vec2(float((gl_VertexID<<1)&2),float(gl_VertexID&2));
gl_Position=vec4(2.*p-1.,0.,1.);
}"""
FRAGMENT = """#version 330
uniform sampler2D base;
uniform sampler2D layer;
uniform int mode;
uniform float opacity;
out vec4 pixel;
void main(){
ivec2 p=ivec2(gl_FragCoord.xy);
vec3 b=texelFetch(base,p,0).rgb;
vec4 l=texelFetch(layer,p,0);
vec3 c=l.rgb/255.;
if(mode==0)c-=b;
if(mode==1)c*=1.-b;
pixel=vec4(clamp(b+c*l.a*opacity,0.,1.),1.);
}"""


class Blend:
    def __init__(self):
        import moderngl

        self.ctx = moderngl.create_standalone_context(backend="egl")
        self.shader = self.ctx.program(vertex_shader=VERTEX, fragment_shader=FRAGMENT)
        self.shader["base"] = 0
        self.shader["layer"] = 1
        self.vao = self.ctx.vertex_array(self.shader, [])
        self.size = (0, 0)

    def render(self, dst, rgba, opacity, mode):
        h, w = dst.shape[:2]
        if w > self.size[0] or h > self.size[1]:
            if self.size != (0, 0):
                for obj in (self.a, self.b, self.fbo, self.color):
                    obj.release()
            self.size = (max(w, self.size[0]), max(h, self.size[1]))
            self.a = self.ctx.texture(self.size, 3)
            self.b = self.ctx.texture(self.size, 4, dtype="f4")
            self.color = self.ctx.texture(self.size, 4)
            self.fbo = self.ctx.framebuffer([self.color])
        rect = (0, 0, w, h)
        self.a.write(dst.tobytes(), viewport=rect)
        self.b.write(np.ascontiguousarray(rgba, dtype="f4").tobytes(), viewport=rect)
        self.a.use(0)
        self.b.use(1)
        self.fbo.use()
        self.ctx.viewport = rect
        self.shader["mode"] = {"normal": 0, "screen": 1, "add": 2}[mode]
        self.shader["opacity"] = float(opacity)
        self.vao.render(vertices=3)
        dst[:] = np.frombuffer(
            self.fbo.read(viewport=rect, components=3, alignment=1), np.uint8
        ).reshape(h, w, 3)


def blend(dst, rgba, opacity, mode):
    if not hasattr(_local, "context"):
        _local.context = Blend()
    _local.context.render(dst, rgba, opacity, mode)
