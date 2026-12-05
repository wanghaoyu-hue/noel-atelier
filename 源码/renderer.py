"""GPU stage. Photographs and the interface composite over the lit scene."""

import math
from collections import OrderedDict

import moderngl as gl
import numpy as np
import pygame
from PIL import Image

import shaders


FULL_HD = (1920, 1080)
PALETTES = {
    "pearl": ((.80, .25, .57), (1.28, .67, .42), (1.06, .87, 1.16)),
    "gold": ((.57, .36, .13), (1.3, .88, .40), (1.13, 1.04, .72)),
    "ice": ((.24, .55, 1.14), (.49, 1.04, 1.20), (.84, .93, 1.25)),
}
LEVELS = {"high": (1.0, 2), "balanced": (.84, 2), "low": (.66, 1)}
COUNTS = (24800, 6400, 590, 1090, 1400, 3800)


def particles():
    rng = np.random.default_rng(24017)
    groups = []
    for kind, count in enumerate(COUNTS):
        h = rng.uniform(.012, .993, count)
        angle = rng.uniform(0, math.tau, count)
        seed, tint = rng.random((2, count))
        sy = -3.47 + 6.8 * h
        if kind in (0, 2):
            h = h ** 1.22
            sy = -3.47 + 6.8 * h
            skirt = 1.0 - (h * 10.0 % 1.) * .27
            branches = .94 + .08 * np.sin(angle * 9 + h * 49) + .045 * np.sin(angle * 16 - h * 74)
            outer = (2.64 * (1. - h) ** .84 + .052) * skirt * branches
            radius = outer * ((.48 + .57 * seed ** .43) if kind == 0 else (1.02 + .09 * seed))
            size = 1.61 + 2.14 * tint ** 2.2 if kind == 0 else 5.4 + 11.3 * seed ** 2.15
            sy += rng.normal(0, .036, count)
        elif kind == 1:
            h = np.linspace(.007, .99, count)
            strand = np.arange(count) % 4
            angle = h * math.tau * 5.8 + strand * .19 + rng.normal(0, .045, count)
            radius = (2.82 * (1-h) ** .92 + .046) * (1.02 + strand*.014) + rng.normal(0, .035, count)
            sy = -3.45 + 6.80 * h + rng.normal(0, .037, count) + strand*.018
            size = 2.15 + 3.26 * seed ** 2
        elif kind == 3:
            radius = rng.uniform(1, 9.3, count)
            sy = rng.uniform(-4.8, 4.8, count)
            size = 2.5 + 10.4 * seed ** 5
        elif kind == 4:
            radius = rng.uniform(.25, 3.95, count)
            sy = rng.normal(-3.49, .045, count)
            size = 1.2 + 5.6 * seed ** 4
        else:
            radius = rng.uniform(.25, 2.4, count)
            sy = rng.uniform(-2.8, 2.8, count)
            size = 2.6 + 8.1 * seed ** 4

        nebula_r = 1.45 + 4.7 * rng.random(count) ** .9
        arm = rng.integers(0, 5, count)
        swirl = arm * math.tau / 5. + nebula_r * .66 + rng.normal(0, .25, count)
        disp_x = np.cos(swirl) * nebula_r
        disp_z = np.sin(swirl) * nebula_r * .61
        disp_y = (rng.normal(0, .40, count) + np.sin(swirl * 1.67) * nebula_r * .44)
        field = rng.random(count) < .30
        disp_y[field] = rng.uniform(-3.25, 3.25, field.sum())
        if kind == 5:
            disp_y += rng.normal(0, .45, count)
        data = np.column_stack((np.cos(angle) * radius, sy, np.sin(angle) * radius,
                                disp_x, disp_y, disp_z, seed, size, np.full(count, kind), tint))
        groups.append(np.asarray(data, dtype="f4"))
    return groups


class Stage:
    def __init__(self, ctx, size, output=None):
        self.ctx = ctx
        self.view = ctx.screen if output is None else output
        self.view_size = (0, 0)
        self.scale = None
        self.targets = []
        self.textures = OrderedDict()
        self.photo_hits = []
        self.album = []
        self.passes = {}
        for name in ("BACKGROUND", "STAR", "HIGHLIGHTS", "BLUR", "COMPOSITE", "UI"):
            shader = ctx.program(vertex_shader=shaders.SCREEN, fragment_shader=getattr(shaders, name))
            self.passes[name] = shader, ctx.vertex_array(shader, [])
        self.points = ctx.program(vertex_shader=shaders.POINTS_VERTEX, fragment_shader=shaders.POINTS_FRAGMENT)
        self.clouds = []
        for data in particles():
            buf = ctx.buffer(data.tobytes())
            va = ctx.vertex_array(self.points, [(buf, "3f 3f 4f", "original", "dispersed", "meta")])
            self.clouds.append((buf, va, len(data)))
        self.firework = ctx.program(vertex_shader=shaders.FIREWORK_VERTEX, fragment_shader=shaders.FIREWORK_FRAGMENT)
        rng = np.random.default_rng(44)
        size_fx = 2250
        sparks = np.column_stack((rng.uniform(0, math.tau, size_fx), rng.uniform(.46, 2.32, size_fx),
                                   rng.choice([0., .34], size_fx), rng.random(size_fx))).astype("f4")
        self.firework_buf = ctx.buffer(sparks.tobytes())
        self.firework_va = ctx.vertex_array(self.firework, [(self.firework_buf, "4f", "launch")])
        self.photo_p = ctx.program(vertex_shader=shaders.PHOTO_VERTEX, fragment_shader=shaders.PHOTO_FRAGMENT)
        self.quad = ctx.buffer(np.asarray([[-1, -1], [1, -1], [-1, 1], [1, 1]], dtype="f4").tobytes())
        self.photo_va = ctx.vertex_array(self.photo_p, [(self.quad, "2f", "corner")])
        self.resize(size, 1.)

    def resize(self, size, scale):
        if size == self.view_size and scale == self.scale:
            return
        for framebuffer, texture in self.targets:
            framebuffer.release()
            texture.release()
        self.targets = []
        if self.view_size != (0, 0):
            self.overlay.release()
        self.view_size, self.scale = size, scale
        self.ctx.viewport = (0, 0, *size)
        width, height = size
        self.overlay = self.ctx.texture(size, 4)
        self.overlay_ready = False
        self.overlay.filter = (gl.LINEAR, gl.LINEAR)
        self.overlay.repeat_x = self.overlay.repeat_y = False
        for factor in (scale, scale / 2, scale / 2, scale / 2, scale / 4, scale / 4):
            dims = max(2, int(width * factor)), max(2, int(height * factor))
            tex = self.ctx.texture(dims, 4, dtype="f2")
            tex.filter = gl.LINEAR, gl.LINEAR
            tex.repeat_x = tex.repeat_y = False
            self.targets.append((self.ctx.framebuffer(color_attachments=[tex]), tex))

    def load_album(self, album):
        self.album = album
        for texture, _ in self.textures.values():
            texture.release()
        self.textures.clear()

    def texture_at(self, index):
        if index in self.textures:
            self.textures.move_to_end(index)
            return self.textures[index]
        path, _ = self.album[index]
        try:
            with Image.open(path) as image:
                photo = image.convert("RGB")
                photo.thumbnail((1200, 1200), Image.Resampling.LANCZOS)
        except OSError:
            photo = Image.new("RGB", (8, 8), "#805c73")
        ratio = photo.width / photo.height
        if not .55 <= ratio <= 1.95:
            matte_width = max(photo.width, round(photo.height * .55))
            matte_height = max(photo.height, round(photo.width / 1.95))
            matte = Image.new("RGB", (matte_width, matte_height), "#23192b")
            matte.paste(photo, ((matte_width-photo.width)//2, (matte_height-photo.height)//2))
            photo = matte
        texture = self.ctx.texture(photo.size, 3, photo.tobytes(), alignment=1)
        texture.build_mipmaps()
        texture.repeat_x = texture.repeat_y = False
        self.textures[index] = texture, photo.width / photo.height
        if len(self.textures) > 13:
            _, (old, _) = self.textures.popitem(last=False)
            old.release()
        return self.textures[index]

    def full_pass(self, name, **values):
        shader, vao = self.passes[name]
        for key, val in values.items():
            shader[key].value = val
        vao.render(gl.TRIANGLES, vertices=3)

    def lighting(self, level):
        (_, raw), (seed_fbo, seed), near_x, near, far_x, far = self.targets
        seed_fbo.use()
        raw.use(0)
        self.full_pass("HIGHLIGHTS", source=0, half_texel=(.5 / raw.width, .5 / raw.height))
        for source, (horizontal, scratch), (vertical, _), radius in (
            (seed, near_x, near, 1.15),
            (near[1], far_x, far, 1.34),
        ):
            horizontal.use()
            source.use(0)
            self.full_pass("BLUR", source=0, step_size=(radius / scratch.width, 0.))
            vertical.use()
            scratch.use(0)
            self.full_pass("BLUR", source=0, step_size=(0., radius / scratch.height))
        self.view.use()
        self.ctx.viewport = (0, 0, *self.view_size)
        for slot, texture in enumerate((raw, near[1], far[1])):
            texture.use(slot)
        self.full_pass("COMPOSITE", scene=0, near_glow=1, far_glow=2, bloom=level)

    def draw(
        self, size, state, theme, quality, ui_surface=None, refresh_overlay=True,
    ):
        scale, detail = LEVELS[quality]
        self.resize(size, scale)
        w, h = size
        aspect = w/h
        aspect_fit = max(.58, min(1.0, aspect / 1.30))
        scatter, focus = state.scatter, state.focus
        portrait = w / h < 1.20 or w < 800
        stage_scale = (.96 if portrait else .94) * aspect_fit
        cx = 0.02 if portrait else .245 * (1. - .14 * scatter)
        cy = -.144 if portrait else .007
        aura, hot, frost = PALETTES[theme]
        root = (.5+cx*.5, .5+(cy-3.48*2.39*stage_scale/11.6)*.5)
        center = (.5+cx*.5, .5+cy*.5)
        time, flare = state.time, state.flare
        self.targets[0][0].use()
        self.ctx.disable(gl.BLEND | gl.DEPTH_TEST)
        self.full_pass("BACKGROUND", root=root, center=center, aura=aura, hot=hot, t=time, aspect=aspect,
                       beat=state.energy, scatter=scatter, burst=flare, focus=focus, start=state.growth,
                       height=stage_scale, gift=state.gift)
        self.ctx.enable(gl.BLEND | gl.PROGRAM_POINT_SIZE)
        self.ctx.blend_func = gl.ONE, gl.ONE
        uniforms = dict(t=time, phi=state.angle, scatter=scatter, focus=focus, flare=flare,
                        growth=state.growth, pixels=max(.80, h/800.)*scale, energy=state.energy, aura=aura,
                        hot=hot, frost=frost, stage=(cx, cy), aspect=aspect, stage_scale=stage_scale)
        for key, val in uniforms.items():
            self.points[key].value = val
        if detail == 2:
            self.points["reflect_mode"].value = 1.
            for kind in (0, 1, 2):
                _, vao, count = self.clouds[kind]
                vao.render(gl.POINTS, vertices=count//2)
        self.points["reflect_mode"].value = 0.
        for _, vao, count in self.clouds:
            vao.render(gl.POINTS, vertices=count if detail == 2 else count//2)
        if state.firework < 2.8:
            for key, val in dict(age=state.firework, pixels=max(.80,h/800.)*scale, hot=hot, frost=frost,
                                 stage=(cx,cy), aspect=aspect, stage_scale=stage_scale).items():
                self.firework[key].value = val
            self.firework_va.render(gl.POINTS)
        tip = (.5+cx*.5, .5+(cy+3.57*2.39*stage_scale/11.6)*.5)
        light = max(0., 1. - scatter * 1.23) * min(1., max(0., (state.growth-.90)*12.)) * (1.-focus)
        self.full_pass("STAR", location=tip, aspect=aspect, t=time, hot=hot, aura=aura, opacity=light,
                       size=.092*stage_scale, energy=state.energy, pulse=state.star_pulse)
        self.ctx.disable(gl.BLEND)
        self.lighting(.69 if detail == 2 else .56)
        self.ctx.enable(gl.BLEND)
        self.ctx.blend_func = gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA
        self.draw_photos(state, theme, aspect, (cx, cy), stage_scale)
        if ui_surface:
            if refresh_overlay or not self.overlay_ready:
                self.overlay.write(pygame.image.tobytes(ui_surface, "RGBA"))
                self.overlay_ready = True
            self.overlay.use(0)
            self.full_pass("UI", overlay=0)
        self.ctx.disable(gl.BLEND)

    def card(self, index, x, y, height, tilt, yaw, opacity, time, selected, accent, aspect):
        texture, ratio = self.texture_at(index)
        width = height * ratio * .895 / aspect
        if selected and width > .72:
            height *= .72 / width
            width = .72
        texture.use(0)
        for key, val in dict(center=(x, y), extent=(width, height), roll=tilt, yaw=yaw, aspect=aspect,
                             opacity=opacity, t=time, selected=float(selected), picture=0, accent=accent).items():
            if key in self.photo_p:
                self.photo_p[key].value = val
        self.photo_va.render(gl.TRIANGLE_STRIP)
        w, h = self.view_size
        self.photo_hits.append((index, pygame.Rect(
            (x-width+1)*w/2, (1-y-height)*h/2, width*w, height*h,
        )))

    def draw_photos(self, state, theme, aspect, stage, scale):
        self.photo_hits = []
        count = len(self.album)
        if count == 0 or state.scatter < .18:
            return
        accent = PALETTES[theme][1]
        x0, y0 = stage
        orbit = min(.62, .64/aspect)
        if aspect > 1.2:
            x0 += .025
        total = min(count, 8)
        base = (state.photo // total) * total
        indexes = list(range(base, min(count, base + total)))
        cards = []
        for slot, index in enumerate(indexes):
            angle = slot * math.tau / len(indexes) + state.time * .19 + state.angle * .38 + .51
            depth = math.sin(angle)
            x = x0 + math.cos(angle)*orbit*state.scatter
            y = y0 + (.29*depth + .09*math.sin(angle*2. + slot)) * state.scatter
            if index == state.photo and state.focus > .002:
                continue
            cards.append((depth, index, x, y, angle))
        opacity = min(1., (state.scatter-.18)*1.85) * (1.-state.focus*.87)
        for depth, index, x, y, angle in sorted(cards):
            self.card(index, x, y, (.106+depth*.025)*min(1.,scale+.12), .32*math.cos(angle),
                      .55*math.cos(angle), opacity*(.78+.22*max(depth,0)), state.time, False, accent, aspect)
        if state.focus > .002:
            u = state.focus
            angle = indexes.index(state.photo) * math.tau / len(indexes) + state.time*.19 + state.angle*.38 + .51
            x = (x0+math.cos(angle)*orbit*state.scatter)*(1-u) + (0.16 if aspect > 1.2 else 0.0)*u
            y = (y0 + .29*math.sin(angle))*(1-u)+ (.008 if aspect > 1.2 else -.105)*u
            self.card(state.photo, x, y, .122+(min(.545, .495+aspect*.025)-.122)*u,
                      .25*math.cos(angle)*(1-u) + .013*math.sin(state.time*1.7)*u,
                      .65*math.cos(angle)*(1-u), min(1., state.scatter*1.48), state.time, True, accent, aspect)

    def photo_at(self, position):
        return next((index for index, rect in reversed(self.photo_hits) if rect.collidepoint(position)), None)
