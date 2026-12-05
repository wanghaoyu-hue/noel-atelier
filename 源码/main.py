"""Noël Atelier · Windows desktop application."""

import argparse
import ctypes
import logging
import os
import sys
import time
from ctypes import wintypes
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_WINDOWS_DPI_AWARENESS", "permonitorv2")
import moderngl
import pygame

from gestures import Camera, GestureGate, Reading
from hud import HUD
from renderer import FULL_HD, Stage
from settings import Editor
from sound import Audio
from storage import ASSETS, Store
from timeline import Timeline, approach


KEY_BINDINGS = {
    "1": "tree", "2": "burst", "3": "focus",
    "KP1": "tree", "KP2": "burst", "KP3": "focus",
    "LEFT": "prev", "RIGHT": "next", "C": "camera",
    "S": "settings", "V": "show", "SPACE": "show", "H": "hide",
    "F": "fullscreen", "M": "mute", "N": "narration", "E": "spark", "ESCAPE": "escape",
}
KEYS = {
    getattr(pygame, "K_" + (name.lower() if len(name) == 1 else name)): action
    for name, action in KEY_BINDINGS.items()
}
SCANCODES = {getattr(pygame, "KSCAN_" + name): action for name, action in KEY_BINDINGS.items()}
SYSTEM_MODIFIERS = pygame.KMOD_CTRL | pygame.KMOD_ALT | pygame.KMOD_GUI
IMM32 = ctypes.WinDLL("imm32", use_last_error=True)
IMM32.ImmAssociateContextEx.argtypes = (wintypes.HWND, wintypes.HANDLE, wintypes.DWORD)
IMM32.ImmAssociateContextEx.restype = wintypes.BOOL


def shortcut_action(key, scancode=0, modifiers=0, repeated=False):
    if repeated or modifiers & SYSTEM_MODIFIERS:
        return None
    return KEYS.get(key) or SCANCODES.get(scancode)


class App:
    def __init__(self, store, hidden=False, size=None, silent=False, vsync=True, render_size=None):
        self.store, self.cfg = store, store.load()
        self.testing = hidden
        pygame.display.init()
        pygame.font.init()
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MAJOR_VERSION, 3)
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MINOR_VERSION, 3)
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_PROFILE_MASK, pygame.GL_CONTEXT_PROFILE_CORE)
        pygame.display.gl_set_attribute(pygame.GL_DOUBLEBUFFER, 1)
        pygame.display.set_caption("星愿圣诞树 | Noël Atelier")
        pygame.display.set_icon(pygame.image.load(str(ASSETS / "icon.png")))
        flags = pygame.OPENGL | pygame.DOUBLEBUF | pygame.RESIZABLE
        if hidden:
            flags |= pygame.HIDDEN
        dw, dh = pygame.display.get_desktop_sizes()[0]
        size = size or (min(FULL_HD[0], int(dw*.95)), min(FULL_HD[1], int(dh*.91)))
        self.screen = pygame.display.set_mode(size, flags, vsync=int(vsync))
        self.window = pygame.Window.from_display_module()
        self.window.minimum_size = (480, 530)
        self.lock_stage_input()
        self.ctx = moderngl.create_context(require=330)
        self.render_size = render_size
        self.output = self.ctx.simple_framebuffer(render_size) if render_size else None
        self.stage = Stage(self.ctx, render_size or self.window.size, self.output)
        self.stage.load_album(self.store.album(self.cfg))
        self.hud = HUD()
        self.hud_signature = None
        self.state = Timeline()
        self.audio = Audio(store, self.cfg, silent=silent)
        self.camera, self.gate = Camera(), GestureGate()
        self.editor = None
        self.camera_retry = False
        self.running, self.hidden_ui, self.fullscreen = True, False, False
        self.note = ""
        self.note_until = 0.
        self.mouse_anchor = None
        self.mouse_rotation = 0.
        self.hand_rotation = 0.

    @staticmethod
    def path_name(path):
        return Path(path).name

    def flash(self, message, seconds=3.4):
        self.note, self.note_until = message, self.state.time+seconds

    def save_preferences(self, patched):
        self.store.save(patched)
        old, self.cfg = self.cfg, patched
        if old["photos"] != patched["photos"]:
            self.stage.load_album(self.store.album(patched))
            self.state.photo = 0
        if old["camera"] != patched["camera"] and self.camera.status in ("ready", "starting"):
            self.camera.stop()
            self.camera_retry = True
        self.audio.apply(self.cfg)

    def fullscreen_mode(self):
        if self.fullscreen:
            self.window.set_windowed()
        else:
            self.window.set_fullscreen(desktop=True)
        self.fullscreen = not self.fullscreen
        self.lock_stage_input()

    def lock_stage_input(self):
        pygame.key.stop_text_input()
        hwnd = pygame.display.get_wm_info().get("window")
        # Disassociate composition from the stage HWND only. Tk's editor keeps its own context.
        if hwnd and not IMM32.ImmAssociateContextEx(hwnd, None, 0):
            logging.warning("Cannot disable IME on the stage window (Win32 error %s)", ctypes.get_last_error())

    def editor_closed(self):
        self.editor = None
        if self.running:
            if not self.testing:
                self.window.focus()
            self.lock_stage_input()

    def action(self, name):
        state = self.state
        if name in ("tree", "burst", "focus"):
            self.state.cancel()
            same_photo = state.mode == "focus" and name == "focus"
            if state.select(name):
                self.audio.cue({"tree": 0, "burst": 1, "focus": 2}[name])
            elif same_photo:
                self.select_relative(1)
        elif name in ("next", "prev"):
            self.state.cancel()
            self.select_relative(1 if name == "next" else -1)
        elif name == "show":
            if state.is_show:
                state.cancel()
                self.audio.stop_narration()
            else:
                state.photo = 0
                state.begin()
                self.audio.cue(0)
        elif name == "narration":
            if self.audio.channel and (self.audio.channel.get_busy() or self.audio.speaking):
                self.audio.stop_narration()
                self.flash("旁白已停止")
                return
            message = self.audio.play_narration()
            if self.cfg["muted"]:
                self.flash("当前静音，按 M 开声")
            else:
                self.flash(message)
        elif name == "spark":
            state.flare = 1.
            state.star_pulse = 1.1
            state.firework = 0.
            self.audio.cue(2)
        elif name == "camera":
            if self.camera.status in ("ready", "starting"):
                self.camera.stop()
                self.gate.rearm()
                self.camera_retry = False
            elif not self.camera.start(self.cfg["camera"]):
                self.camera_retry = True
                self.flash("摄像头正在释放，稍后自动重试")
        elif name == "settings" and self.editor is None:
            state.cancel()
            if self.fullscreen:
                self.fullscreen_mode()
            self.editor = Editor(self)
        elif name == "hide":
            self.hidden_ui = not self.hidden_ui
        elif name == "fullscreen":
            self.fullscreen_mode()
        elif name == "mute":
            try:
                self.save_preferences(dict(self.cfg, muted=not self.cfg["muted"]))
            except OSError:
                self.flash("无法保存静音设置")
        elif name == "escape":
            if self.fullscreen:
                self.fullscreen_mode()
            elif self.hidden_ui:
                self.hidden_ui = False
            elif state.is_show:
                state.cancel()
                self.audio.stop_narration()
            else:
                self.action("tree")

    def keyboard(self, key, scancode=0, modifiers=0, repeated=False):
        if self.editor is None:
            action = shortcut_action(key, scancode, modifiers, repeated)
            if action:
                self.action(action)

    def select_relative(self, direction):
        count = len(self.stage.album)
        if count:
            self.set_photo((self.state.photo+direction) % count)

    def set_photo(self, index):
        self.state.photo = index
        if self.state.mode != "focus":
            self.state.select("focus")
        else:
            self.state.focus = min(.80, self.state.focus)
        self.audio.cue(2)

    def step(self, dt):
        if self.camera_retry and (not self.camera.thread or not self.camera.thread.is_alive()):
            self.camera_retry = not self.camera.start(self.cfg["camera"])
        sample = self.active_reading()
        gesture = self.gate.update(sample, time.monotonic())
        if gesture and self.editor is None:
            self.action(gesture)
        target = 0.
        if sample.gesture == "Open_Palm" and sample.landmarks and self.state.mode == "burst" and self.editor is None:
            displacement = (sample.landmarks[9][0] - .50) * 2.3
            if abs(displacement) > .16:
                target = max(-1.4, min(1.4, displacement))
        self.hand_rotation = approach(self.hand_rotation, target, 6., dt)
        for event in self.state.update(dt, self.mouse_rotation+self.hand_rotation*dt):
            if event == "narrate":
                self.audio.play_narration()
            elif event == "next":
                self.select_relative(1)
            elif event == "burst":
                self.audio.cue(1)
            else:
                self.audio.cue(2)
        self.mouse_rotation = 0.
        self.audio.update(dt)
        if self.audio.error:
            self.flash(self.audio.error)
            self.audio.error = ""

    def active_reading(self):
        sample = self.camera.reading
        if self.camera.status != "ready" or time.monotonic()-sample.stamp > .33:
            return Reading()
        return sample

    def draw(self, show_ui=True):
        size = self.render_size or self.window.size
        if min(size) < 16:
            return
        state = self.state
        album = self.stage.album
        caption = album[state.photo][1] if album else ""
        mouse = (-1,-1) if self.testing else pygame.mouse.get_pos()
        reading = self.active_reading()
        note = self.note if state.time < self.note_until else ""
        hidden = self.hidden_ui or not show_ui
        voice = bool(self.audio.channel and (self.audio.channel.get_busy() or self.audio.speaking))
        hover = self.hud.target(mouse)
        progress = round(state.show_time * 16) if state.is_show and not hidden else 0
        signature = (size, self.cfg["theme"], self.cfg["title"], self.cfg["message"], self.cfg["muted"], hover, state.mode,
                     state.focus > .46, state.focus > .62, state.gift < .50, hidden, caption,
                     state.photo, len(album), self.camera.status, reading.stamp if reading.landmarks else 0.,
                     note, voice, state.is_show, progress)
        changed = signature != self.hud_signature
        if changed:
            self.hud.draw(size, mouse, self.cfg, state, state.mode, self.camera.status, reading,
                          note, hidden, caption, len(album), voice)
            self.hud_signature = signature
        self.stage.draw(size, state, self.cfg["theme"], self.cfg["quality"], self.hud.surface,
                        refresh_overlay=changed)

    def handle(self, event):
        if event.type == pygame.QUIT:
            self.running = False
        elif event.type == pygame.WINDOWFOCUSGAINED:
            self.lock_stage_input()
        elif self.editor:
            return
        elif event.type == pygame.KEYDOWN:
            self.keyboard(event.key, event.scancode, event.mod, getattr(event, "repeat", False))
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            target = self.hud.target(event.pos)
            if target:
                self.action(target)
            else:
                self.mouse_anchor = event.pos
        elif event.type == pygame.MOUSEMOTION and self.mouse_anchor and event.buttons[0]:
            if abs(event.pos[0]-self.mouse_anchor[0]) > 6 or abs(event.pos[1]-self.mouse_anchor[1]) > 6:
                self.mouse_rotation += max(-.19, min(.19, event.rel[0]*.009))
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1 and self.mouse_anchor:
            distance = abs(event.pos[0]-self.mouse_anchor[0]) + abs(event.pos[1]-self.mouse_anchor[1])
            self.mouse_anchor = None
            if distance < 9:
                index = self.stage.photo_at(event.pos)
                if index is not None:
                    self.state.cancel()
                    self.set_photo(index)
        elif event.type == pygame.WINDOWFOCUSLOST:
            self.mouse_anchor = None
        elif event.type == pygame.MOUSEWHEEL and self.state.mode in ("burst","focus") and event.y:
            self.action("prev" if event.y > 0 else "next")

    def run(self):
        clock = pygame.time.Clock()
        try:
            while self.running:
                dt = min(.12, clock.tick(60)*.001)
                for event in pygame.event.get():
                    self.handle(event)
                if self.editor:
                    self.editor.root.update()
                self.step(dt)
                self.draw()
                pygame.display.flip()
        finally:
            self.close()

    def close(self):
        self.running = False
        if self.editor:
            self.editor.close()
        self.camera.stop()
        if self.camera.thread and self.camera.thread.is_alive():
            self.camera.thread.join(.85)
        self.audio.stop_narration()
        if self.output is not None:
            color, depth = self.output.color_attachments[0], self.output.depth_attachment
            self.output.release()
            color.release()
            depth.release()
        pygame.quit()


def main():
    parser = argparse.ArgumentParser(description="Noël Atelier")
    parser.add_argument("--review", type=Path, metavar="DIR", help="Run isolated in-process release checks")
    parser.add_argument("--showcase", type=Path, metavar="MP4", help="Render a deterministic preview with FFmpeg")
    parser.add_argument("--media-fixtures", type=Path, metavar="DIR")
    args = parser.parse_args()
    scratch = args.review or (args.showcase.parent / "preview-work" if args.showcase else None)
    store = Store(scratch / "profile" if scratch else None)
    logging.basicConfig(filename=store.root / "runtime.log", encoding="utf-8", level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    try:
        if args.review:
            from verify import verify
            verify(args.review, args.media_fixtures)
        elif args.showcase:
            from verify import showcase
            showcase(args.showcase)
        else:
            App(store).run()
    except Exception as exc:
        logging.exception("Application")
        if scratch:
            print(str(exc), file=sys.stderr)
        else:
            message = "星愿圣诞树无法启动。请检查显卡驱动是否支持 OpenGL 3.3。\n\n"
            ctypes.windll.user32.MessageBoxW(None, message+str(exc)+"\n\n"+str(store.root/"runtime.log"), "星愿圣诞树", 0x10)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
