"""Renderizador do diorama (OpenGL 3.3 fora da tela): instâncias, sombra, câmera e textos por cima.

As instâncias são enviadas uma vez só; a cada quadro muda apenas o tempo. O shader cuida de "brotar"
(escala com salto), sumir, andar, ciscar e balançar ao vento.
"""

from __future__ import annotations

import math
import os

import numpy as np
from PIL import Image

from app.studio_art.diorama.acting import fx_array
from app.studio_art.diorama.bodies import BONES
from app.studio_art.diorama.mesh import mesh_array, rgb
from app.studio_art.diorama.worlds import DAY

_VERTEX = """
#version 330
uniform mat4 u_vp;
uniform mat4 u_sun;
uniform float u_time;
uniform float u_cam_yaw;
uniform vec3 u_focus;  // ponto que a câmera olha
uniform vec3 u_hide;   // abre a vista: (distância na frente do alvo, meia largura, força)
uniform float u_shadow_pass;
in vec3 in_pos; in vec3 in_nrm; in vec3 in_col; in float in_limb;
in vec3 i_pos; in float i_yaw; in vec3 i_scale; in vec2 i_life; in vec4 i_motion;
out vec3 v_col; out vec3 v_nrm; out vec4 v_sun; out vec3 v_world;

mat3 rot_y(float a) { float c = cos(a), s = sin(a); return mat3(c, 0, -s, 0, 1, 0, s, 0, c); }

void main() {
    float age = u_time - i_life.x;
    float x = clamp(age / 0.45, 0.0, 1.0) - 1.0;
    float grow = age <= 0.0 ? 0.0 : 1.0 + 2.7 * x * x * x + 1.7 * x * x;
    grow *= clamp((i_life.y - u_time) / 0.25, 0.0, 1.0);

    // o que está entre a câmera e a cena encolhe, para não tapar a vista (o chão, fininho, fica)
    if (i_motion.x != 6.0 && i_scale.y > 0.1) {
        vec2 toward = vec2(sin(u_cam_yaw), cos(u_cam_yaw)), away = i_pos.xz - u_focus.xz;
        float ahead = dot(away, toward), side = abs(dot(away, vec2(toward.y, -toward.x)));
        grow *= 1.0 - u_hide.z * smoothstep(u_hide.x, u_hide.x + 1.5, ahead)
                    * (1.0 - smoothstep(u_hide.y, u_hide.y + 4.0, side));
    }

    vec3 p = in_pos, n = in_nrm;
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
    else if (kind == 7.0) yaw += u_time * i_motion.z + ph;   // gira em pé
    else if (kind == 8.0) {       // roda de frente, no próprio eixo
        float a = u_time * i_motion.z + ph, c = cos(a), s = sin(a);
        p.xy = mat2(c, s, -s, c) * p.xy;
        n.xy = mat2(c, s, -s, c) * n.xy;
    } else if (kind == 9.0) {     // fumaça e faísca: sobe, cresce e some
        float c = fract(u_time * 0.32 + ph);
        move = vec3(0.5 * sin(c * 5.0 + ph * 6.0), c * i_motion.z, 0.0);
        grow *= min(1.0, c * 5.0) * (1.0 - c);
    } else if (kind == 10.0) {    // na água ou no ar
        move.y = i_motion.z * (1.0 + sin(u_time * 1.6 + ph));
        yaw += 0.12 * sin(u_time * 0.8 + ph);
    }
    else if (kind == 6.0) {       // chuva e neve: caem em volta da câmera e dão a volta
        float fall = u_time * i_motion.z;
        float drift = i_motion.z < 20.0 ? 1.5 * sin(u_time * 0.9 + ph) : 0.0;
        vec2 box = mod(i_pos.xz - u_focus.xz, 90.0) - 45.0 + u_focus.xz;
        grow *= 1.0 - u_shadow_pass;  // sem sombra: viraria mancha na parede
        move = vec3(box.x + drift, mod(i_pos.y - fall, 46.0), box.y) - i_pos;
    }
    if (in_limb != 0.0) {
        float a = kind == 5.0 && in_limb > 1.2 ? -swing : swing * sign(in_limb);
        float py = abs(in_limb), c = cos(a), s = sin(a), y = p.y - py;
        p = vec3(p.x, py + c * y - s * p.z, s * y + c * p.z);
    }
    mat3 r = rot_y(yaw);
    if (kind == 6.0)  // pingo colado na câmera viraria uma barra na frente da cena
        grow *= smoothstep(9.0, 17.0, (u_vp * vec4(i_pos + move, 1.0)).w);
    vec3 world = r * (p * i_scale * grow) + i_pos + move;
    v_world = world;
    v_nrm = r * (n / i_scale);
    v_col = in_col;
    v_sun = u_sun * vec4(world, 1.0);
    gl_Position = u_vp * vec4(world, 1.0);
}
"""

# personagens: cada vértice pertence a um osso, e a pose do quadro chega pronta em ``u_bones``
_BODY_VERTEX = """
#version 330
uniform mat4 u_vp;
uniform mat4 u_sun;
uniform mat4 u_bones[21];
in vec3 in_pos; in vec3 in_nrm; in vec3 in_col; in float in_limb;
out vec3 v_col; out vec3 v_nrm; out vec4 v_sun; out vec3 v_world;
void main() {
    mat4 bone = u_bones[int(in_limb + 0.5)];
    vec4 world = bone * vec4(in_pos, 1.0);
    v_world = world.xyz;
    v_nrm = transpose(inverse(mat3(bone))) * in_nrm;
    v_col = in_col;
    v_sun = u_sun * world;
    gl_Position = u_vp * world;
}
"""

_FRAGMENT = """
#version 330
uniform sampler2DShadow u_shadow;
uniform vec3 u_light;
uniform vec3 u_ambient;
uniform vec3 u_sunlight;
uniform float u_glow;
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
    vec3 c = v_col * (sky * u_ambient + vec3(0.56, 0.53, 0.44) * u_sunlight * sun * lit);
    bool lamp = distance(v_col, vec3(0.561, 0.827, 0.941)) < 0.02 || distance(v_col, vec3(1.0, 0.941, 0.659)) < 0.02;
    if (lamp) c = mix(c, vec3(1.0, 0.86, 0.46), 0.92 * u_glow);  // janela e lâmpada acesas
    f_color = vec4(min(c, 1.0), 1.0);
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
NO_HIDE = (1e4, 1.0, 0.0)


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
        self,
        width: int,
        height: int,
        instances: dict[str, np.ndarray],
        background: str = "#84CC4E",
        bodies: dict[str, np.ndarray] | None = None,
        meshes: dict[str, np.ndarray] | None = None,
    ) -> None:
        import moderngl  # noqa: PLC0415 - só carrega o OpenGL quando o estilo 3D é usado

        self.size = (width, height)
        self.background = rgb(background)
        # Notebook com duas placas: sem isto o Python cai na placa integrada (bem mais lenta).
        os.environ.setdefault("SHIM_MCCOMPAT", "0x800000001")
        try:
            self.ctx = moderngl.create_standalone_context(require=330)
        except Exception as exc:
            raise GraphicsError(str(exc)) from exc
        self._mgl = moderngl
        ctx = self.ctx
        self.scene = ctx.program(vertex_shader=_VERTEX, fragment_shader=_FRAGMENT)
        self.shadow = ctx.program(vertex_shader=_VERTEX, fragment_shader=_SHADOW_FRAGMENT)
        self.sprite = ctx.program(vertex_shader=_SPRITE_VERTEX, fragment_shader=_SPRITE_FRAGMENT)
        self.body = ctx.program(vertex_shader=_BODY_VERTEX, fragment_shader=_FRAGMENT)
        self.body_shadow = ctx.program(vertex_shader=_BODY_VERTEX, fragment_shader=_SHADOW_FRAGMENT)
        for prog in (self.scene, self.body):
            prog["u_light"].value = tuple(SUN)
        self._bodies = {f"body:{k}": self._skin(v) for k, v in (bodies or {}).items()}

        self._vaos = []
        for name, rows in instances.items():
            made = (meshes or {}).get(name)
            mesh = mesh_array(name) if made is None else made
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
        self,
        t: float,
        camera: tuple[float, float, float, float, float],
        sprites: list[tuple],
        light: tuple[float, ...] = DAY,
        hide: tuple[float, ...] = NO_HIDE,
        actors: list[tuple[str, np.ndarray]] | None = None,
    ) -> bytes:
        """``camera`` = (alvo x, alvo z, distância, giro, inclinação); devolve RGB de cima para baixo.

        ``sprites``: (imagem RGBA, centro x, centro y, escala, opacidade), em pixels.
        ``light``: ambiente RGB, sol RGB e brilho das janelas (``worlds.light``).
        ``hide``: (distância na frente do alvo, meia largura, força) do ``Film.hide``.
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
        for prog in (self.scene, self.shadow):
            prog["u_focus"].value = (tx, 0.0, tz)
            prog["u_hide"].value = hide
            prog["u_shadow_pass"].value = float(prog is self.shadow)
        for prog in (self.scene, self.body):
            prog["u_ambient"].value = light[:3]
            prog["u_sunlight"].value = light[3:6]
            prog["u_glow"].value = light[6]
        self._shadow_fbo.use()
        self._shadow_fbo.clear(depth=1.0)
        self._uniforms(self.shadow, sun, sun, t, yaw)
        for _, vao, n in self._vaos:
            vao.render(instances=n)
        self._act(1, self.body_shadow, actors or [], sun, sun)

        self._msaa.use()
        sky = [
            c * (0.6 * a + 0.4 * s) for c, a, s in zip(self.background, light[:3], light[3:6], strict=True)
        ]
        self._msaa.clear(*(min(1.0, c) for c in sky), 1.0, depth=1.0)
        self._depth.use(0)
        self._uniforms(self.scene, proj @ view, sun, t, yaw)
        for vao, _, n in self._vaos:
            vao.render(instances=n)
        self._act(0, self.body, actors or [], proj @ view, sun)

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

    def _skin(self, mesh: np.ndarray) -> tuple:
        """(desenho, sombra) de uma malha presa ao esqueleto."""
        vbo = self.ctx.buffer(mesh.astype("f4").tobytes())
        return (
            self.ctx.vertex_array(self.body, [(vbo, "3f 3f 3f 1f", "in_pos", "in_nrm", "in_col", "in_limb")]),
            self.ctx.vertex_array(self.body_shadow, [(vbo, "3f 24x 1f", "in_pos", "in_limb")]),
        )

    def _act(self, which: int, prog, actors: list, vp: np.ndarray, sun: np.ndarray) -> None:  # noqa: ANN001
        """Personagens e efeitos do quadro. Efeito tem uma matriz só: vale para o osso 0."""
        for name, value in (("u_vp", vp), ("u_sun", sun)):
            if name in prog:
                prog[name].write(_bytes(value))
        pad = np.repeat(np.eye(4)[None], len(BONES), axis=0)
        for name, bones in actors:
            if name not in self._bodies:
                self._bodies[name] = self._skin(fx_array(name.removeprefix("fx:")))
            if bones.ndim == 2:
                if which:  # lágrima e confete não fazem sombra
                    continue
                pad[0] = bones
                bones = pad
            prog["u_bones"].write(bones.transpose(0, 2, 1).astype("f4").tobytes())
            self._bodies[name][which].render()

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
