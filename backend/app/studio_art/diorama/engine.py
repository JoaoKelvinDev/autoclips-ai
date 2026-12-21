"""Renderizador do diorama (OpenGL 3.3 fora da tela): instâncias, sombra, câmera e textos por cima.

As instâncias são enviadas uma vez só; a cada quadro muda apenas o tempo. O shader cuida de "brotar"
(escala com salto), sumir, andar, ciscar e balançar ao vento.
"""

from __future__ import annotations

import math

import numpy as np
from PIL import Image

from app.studio_art.diorama.mesh import mesh_array, rgb

_VERTEX = """
#version 330
uniform mat4 u_vp;
uniform mat4 u_sun;
uniform float u_time;
uniform float u_cam_yaw;
in vec3 in_pos; in vec3 in_nrm; in vec3 in_col; in float in_limb;
in vec3 i_pos; in float i_yaw; in vec3 i_scale; in vec2 i_life; in vec4 i_motion;
out vec3 v_col; out vec3 v_nrm; out vec4 v_sun; out vec3 v_world;

mat3 rot_y(float a) { float c = cos(a), s = sin(a); return mat3(c, 0, -s, 0, 1, 0, s, 0, c); }

void main() {
    float age = u_time - i_life.x;
    float x = clamp(age / 0.45, 0.0, 1.0) - 1.0;
    float grow = age <= 0.0 ? 0.0 : 1.0 + 2.7 * x * x * x + 1.7 * x * x;
    grow *= clamp((i_life.y - u_time) / 0.25, 0.0, 1.0);

    vec3 p = in_pos;
    vec3 move = vec3(0);
    float yaw = i_yaw;
    float kind = i_motion.x, ph = i_motion.y;
    float swing = 0.0;
    if (kind == 1.0) {            // cisca em volta do lugar
        float a = u_time * 0.55 + ph, b = u_time * 0.41 + ph * 1.7;
        move.xz = i_motion.z * vec2(sin(a), cos(b));
        yaw = atan(cos(a) * 0.55, -sin(b) * 0.41);
        move.y = abs(sin(u_time * 5.0 + ph)) * i_motion.w * (i_motion.w > 0.3 ? 0.5 : 1.0);
        swing = 0.45 * sin(u_time * 7.0 + ph);
    } else if (kind == 2.0) {     // segue em linha reta
        move.xz = i_motion.zw * max(age, 0.0);
        grow = age <= 0.0 ? 0.0 : 1.0;
    } else if (kind == 3.0) {     // vento
        p.x += p.y * i_motion.z * sin(u_time * 1.8 + ph);
    } else if (kind == 4.0) {     // parado, respirando e gesticulando
        swing = in_limb * sign(in_limb) > 1.2 ? 0.28 * sin(u_time * 3.2 + ph) * step(0.0, in_limb) : 0.0;
        move.y = 0.03 * sin(u_time * 3.0 + ph);
    } else if (kind == 5.0) {     // anda (vx, vz) por "fase" segundos e para olhando para a câmera
        float walk = clamp(age, 0.0, ph);
        move.xz = i_motion.zw * walk;
        float stop = smoothstep(ph - 0.05, ph + 0.35, age);
        float dir = atan(i_motion.z, i_motion.w);
        float turn = mod(u_cam_yaw - dir + 3.14159265, 6.2831853) - 3.14159265;
        yaw = dir + turn * stop;
        swing = (1.0 - stop) * 0.75 * sin(age * 9.0);
        move.y = (1.0 - stop) * 0.10 * abs(sin(age * 9.0));
        if (in_limb > 1.2) swing += stop * (1.25 + 0.5 * sin(u_time * 4.0));   // gesticula com um braço
    }
    if (in_limb != 0.0) {
        float a = kind == 5.0 && in_limb > 1.2 ? -swing : swing * sign(in_limb);
        float py = abs(in_limb), c = cos(a), s = sin(a), y = p.y - py;
        p = vec3(p.x, py + c * y - s * p.z, s * y + c * p.z);
    }
    mat3 r = rot_y(yaw);
    vec3 world = r * (p * i_scale * grow) + i_pos + move;
    v_world = world;
    v_nrm = r * (in_nrm / i_scale);
    v_col = in_col;
    v_sun = u_sun * vec4(world, 1.0);
    gl_Position = u_vp * vec4(world, 1.0);
}
"""

_FRAGMENT = """
#version 330
uniform sampler2DShadow u_shadow;
uniform vec3 u_light;
in vec3 v_col; in vec3 v_nrm; in vec4 v_sun; in vec3 v_world;
out vec4 f_color;
void main() {
    vec3 n = normalize(v_nrm);
    float sun = max(dot(n, u_light), 0.0);
    vec3 s = v_sun.xyz * 0.5 + 0.5;
    float lit = 0.0;
    vec2 px = 1.0 / vec2(textureSize(u_shadow, 0));
    for (int i = -1; i <= 1; i++) for (int j = -1; j <= 1; j++)
        lit += texture(u_shadow, vec3(s.xy + vec2(i, j) * px * 1.3, s.z - 0.0012));
    bool outside = s.z > 1.0 || any(lessThan(s.xy, vec2(0.0))) || any(greaterThan(s.xy, vec2(1.0)));
    lit = outside ? 1.0 : lit / 9.0;  // longe do alvo não há mapa de sombra: fica no sol
    vec3 sky = mix(vec3(0.62, 0.60, 0.56), vec3(0.60, 0.63, 0.68), n.y * 0.5 + 0.5);
    f_color = vec4(min(v_col * (sky + vec3(0.56, 0.53, 0.44) * sun * lit), 1.0), 1.0);
}
"""

_SHADOW_FRAGMENT = "#version 330\nvoid main() {}\n"

_SPRITE_VERTEX = """
#version 330
uniform vec4 u_rect;  // centro x, y e meia largura, meia altura em NDC (y para baixo)
in vec2 in_uv; out vec2 v_uv;
void main() { v_uv = in_uv; gl_Position = vec4(u_rect.xy + (in_uv * 2.0 - 1.0) * u_rect.zw, 0.0, 1.0); }
"""
_SPRITE_FRAGMENT = """
#version 330
uniform sampler2D u_tex; uniform float u_alpha; in vec2 v_uv; out vec4 f_color;
void main() { vec4 c = texture(u_tex, v_uv); f_color = vec4(c.rgb * c.a, c.a) * u_alpha; }
"""

_INSTANCE = "3f 1f 3f 2f 4f /i"
_INSTANCE_NAMES = ("i_pos", "i_yaw", "i_scale", "i_life", "i_motion")
SHADOW_SIZE = 3072
SUN = np.array((-0.46, 0.74, 0.60)) / np.linalg.norm((-0.46, 0.74, 0.60))
FOV = math.radians(36)


class GraphicsError(RuntimeError):
    """O computador não conseguiu abrir o OpenGL 3.3."""


def _look_at(eye: np.ndarray, target: np.ndarray) -> np.ndarray:
    f = target - eye
    f = f / np.linalg.norm(f)
    s = np.cross(f, (0.0, 1.0, 0.0))
    s = s / np.linalg.norm(s)
    u = np.cross(s, f)
    m = np.eye(4)
    m[0, :3], m[1, :3], m[2, :3] = s, u, -f
    m[:3, 3] = -m[:3, :3] @ eye
    return m


def _bytes(m: np.ndarray) -> bytes:
    return m.T.astype("f4").tobytes()  # OpenGL lê por colunas


class DioramaRenderer:
    """Uso: ``with DioramaRenderer(w, h, arrays) as r: r.frame(t, camera, sprites)``."""

    def __init__(
        self, width: int, height: int, instances: dict[str, np.ndarray], background: str = "#84CC4E"
    ) -> None:
        import moderngl  # noqa: PLC0415 - só carrega o OpenGL quando o estilo 3D é usado

        self.size = (width, height)
        self.background = rgb(background)
        try:
            self.ctx = moderngl.create_standalone_context(require=330)
        except Exception as exc:
            raise GraphicsError(str(exc)) from exc
        self._mgl = moderngl
        ctx = self.ctx
        self.scene = ctx.program(vertex_shader=_VERTEX, fragment_shader=_FRAGMENT)
        self.shadow = ctx.program(vertex_shader=_VERTEX, fragment_shader=_SHADOW_FRAGMENT)
        self.sprite = ctx.program(vertex_shader=_SPRITE_VERTEX, fragment_shader=_SPRITE_FRAGMENT)
        self.scene["u_light"].value = tuple(SUN)

        self._vaos = []
        for name, rows in instances.items():
            mesh = mesh_array(name)
            vbo, ibo = ctx.buffer(mesh.tobytes()), ctx.buffer(rows.astype("f4").tobytes())
            pair = []
            for prog in (self.scene, self.shadow):
                names = [("in_pos", "3f"), ("in_nrm", "3f"), ("in_col", "3f"), ("in_limb", "1f")]
                # atributos que o programa de sombra não usa são eliminados pelo compilador: pular os bytes
                fmt = " ".join(f if n in prog else f"{int(f[0]) * 4}x" for n, f in names)
                used = [n for n, _ in names if n in prog]
                inst = zip(_INSTANCE_NAMES, _INSTANCE.split()[:-1], strict=True)
                pairs = [(n if n in prog else None, f) for n, f in inst]
                ifmt = " ".join(f if n else f"{int(f[0]) * 4}x" for n, f in pairs) + " /i"
                iused = [n for n, _ in pairs if n]
                pair.append(ctx.vertex_array(prog, [(vbo, fmt, *used), (ibo, ifmt, *iused)]))
            self._vaos.append((pair[0], pair[1], len(rows)))

        samples = min(4, ctx.max_samples)
        self._msaa = ctx.framebuffer(
            [ctx.renderbuffer(self.size, 4, samples=samples)],
            ctx.depth_renderbuffer(self.size, samples=samples),
        )
        self._out = ctx.framebuffer([ctx.renderbuffer(self.size, 4)])
        self._depth = ctx.depth_texture((SHADOW_SIZE, SHADOW_SIZE))
        self._depth.compare_func = "<="
        self._depth.repeat_x = self._depth.repeat_y = False
        self._shadow_fbo = ctx.framebuffer(depth_attachment=self._depth)
        uv = ctx.buffer(np.array([0, 0, 1, 0, 0, 1, 1, 1], dtype="f4").tobytes())
        self._quad = ctx.vertex_array(self.sprite, [(uv, "2f", "in_uv")])
        self._textures: dict[int, tuple[Image.Image, object]] = {}

    def __enter__(self) -> DioramaRenderer:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.ctx.gc_mode = "context_gc"
        self.ctx.release()

    # ------------------------------------------------------------------------------- quadro
    def frame(
        self, t: float, camera: tuple[float, float, float, float, float], sprites: list[tuple]
    ) -> bytes:
        """``camera`` = (alvo x, alvo z, distância, giro, inclinação); devolve RGB de cima para baixo.

        ``sprites``: (imagem RGBA, centro x, centro y, escala, opacidade), em pixels.
        """
        ctx, mgl = self.ctx, self._mgl
        tx, tz, dist, yaw, pitch = camera
        target = np.array((tx, 0.0, tz))
        back = np.array((math.sin(yaw) * math.cos(pitch), math.sin(pitch), math.cos(yaw) * math.cos(pitch)))
        view = _look_at(target + back * dist, target)
        near, far = max(1.0, dist * 0.15), dist * 4 + 60
        k = 1 / math.tan(FOV / 2)
        proj = np.zeros((4, 4))
        proj[0, 0] = k * self.size[1] / self.size[0]
        proj[1, 1] = -k  # de cabeça para baixo: a leitura do OpenGL já sai na ordem do vídeo
        proj[2, 2], proj[2, 3], proj[3, 2] = (far + near) / (near - far), 2 * far * near / (near - far), -1

        reach = max(16.0, dist * 0.52)
        sun_view = _look_at(target + SUN * 90, target)
        ortho = np.diag((1 / reach, 1 / reach, -1 / 90, 1.0))
        ortho[2, 3] = -1.0
        sun = ortho @ sun_view

        ctx.enable(mgl.DEPTH_TEST)
        ctx.disable(mgl.BLEND)
        self._shadow_fbo.use()
        self._shadow_fbo.clear(depth=1.0)
        self._uniforms(self.shadow, sun, sun, t, yaw)
        for _, vao, n in self._vaos:
            vao.render(instances=n)

        self._msaa.use()
        self._msaa.clear(*self.background, 1.0, depth=1.0)
        self._depth.use(0)
        self._uniforms(self.scene, proj @ view, sun, t, yaw)
        for vao, _, n in self._vaos:
            vao.render(instances=n)

        ctx.disable(mgl.DEPTH_TEST)
        ctx.enable(mgl.BLEND)
        ctx.blend_func = mgl.ONE, mgl.ONE_MINUS_SRC_ALPHA
        w, h = self.size
        alive = set()
        for img, cx, cy, scale, alpha in sprites:
            if scale <= 0.01 or alpha <= 0.01:
                continue
            alive.add(id(img))
            self._texture(img).use(0)
            self.sprite["u_rect"].value = (
                cx / w * 2 - 1,
                cy / h * 2 - 1,
                img.width * scale / w,
                img.height * scale / h,
            )
            self.sprite["u_alpha"].value = alpha
            self._quad.render(mgl.TRIANGLE_STRIP)
        for key in [k for k in self._textures if k not in alive]:
            self._textures.pop(key)[1].release()
        ctx.copy_framebuffer(self._out, self._msaa)
        return self._out.read(components=3, alignment=1)

    @staticmethod
    def _uniforms(prog, vp: np.ndarray, sun: np.ndarray, t: float, yaw: float) -> None:  # noqa: ANN001
        for name, value in (("u_vp", _bytes(vp)), ("u_sun", _bytes(sun))):
            if name in prog:
                prog[name].write(value)
        prog["u_time"].value = t
        prog["u_cam_yaw"].value = yaw

    def _texture(self, img: Image.Image):  # noqa: ANN202
        hit = self._textures.get(id(img))
        if hit is None:  # guarda a imagem junto: o id não pode ser reaproveitado enquanto a textura viver
            tex = self.ctx.texture(img.size, 4, img.tobytes())
            tex.build_mipmaps()
            tex.filter = self._mgl.LINEAR_MIPMAP_LINEAR, self._mgl.LINEAR
            hit = self._textures[id(img)] = (img, tex)
        return hit[1]
