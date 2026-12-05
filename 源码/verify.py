"""Release checks and a deterministic render of the same real-time show."""

import json
import shutil
import statistics
import subprocess
import time
import wave
from ctypes import wintypes
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pygame
from PIL import Image

from gestures import Camera, GestureGate, Reading, recognized, recognizer
from renderer import FULL_HD
from sound import speakers, speech_to_file
from storage import ASSETS, Store
from themes import THEMES


def grab(app):
    app.ctx.finish()
    return app.stage.view.read(viewport=(0,0,*app.stage.view_size), components=3, alignment=1)


def picture(app, path):
    width, height = app.stage.view_size
    image = Image.frombytes("RGB", (width,height), grab(app)).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    assert np.asarray(image).std() > 12., "Offscreen image is empty"
    image.save(path)


def hand_checks(fixtures):
    gate = GestureGate()
    now = 10.
    sequence = []
    for gesture in ("Closed_Fist", "Open_Palm", "Pinch", "Pinch", "", "Pinch", "Thumb_Up"):
        result = []
        for _ in range(12):
            now += .05
            command = gate.update(Reading(gesture, (), now), now)
            if command:
                result.append(command)
        sequence.append(result)
    assert sequence == [["tree"], ["burst"], ["focus"], [], [], ["focus"], ["spark"]], sequence
    assert gate.update(Reading("Pinch", (), 0.), now) is None
    points = [SimpleNamespace(x=.50, y=.58) for _ in range(21)]
    points[0] = SimpleNamespace(x=.49, y=.72)
    points[5] = SimpleNamespace(x=.43, y=.58)
    points[17] = SimpleNamespace(x=.59, y=.58)
    points[4] = SimpleNamespace(x=.46, y=.450)
    points[8] = SimpleNamespace(x=.47, y=.455)
    result = SimpleNamespace(hand_landmarks=[points], gestures=[])
    assert recognized(result).gesture == "Pinch"
    points[8] = SimpleNamespace(x=.46, y=.56)
    assert recognized(result).gesture == ""
    import mediapipe as mp
    expected = {"thumbs_up.jpg": "Thumb_Up", "thumbs_down.jpg": "Thumb_Down",
                "victory.jpg": "Victory", "pointing_up.jpg": "Pointing_Up",
                "open_palm.jpg": "Open_Palm", "closed_fist.jpg": "Closed_Fist"}
    outputs = {}
    samples = {}
    with recognizer(False) as detector:
        blank = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.zeros((480,640,3),dtype=np.uint8))
        assert not detector.recognize(blank).hand_landmarks
        if fixtures:
            for name, want in (expected | {"pinch.jpg": "Pinch", "pinch_side.jpg": "Pinch"}).items():
                path = fixtures / name
                if not path.is_file():
                    continue
                # NumPy buffers avoid Windows path encoding in MediaPipe native image loaders.
                with Image.open(path) as opened:
                    array = np.ascontiguousarray(np.asarray(opened.convert("RGB")))
                sample = mp.Image(image_format=mp.ImageFormat.SRGB,data=array)
                result = detector.recognize(sample)
                top = result.gestures[0][0]
                observed = recognized(result, aspect=array.shape[1]/array.shape[0]).gesture
                assert observed == want, (name, observed, top)
                outputs[name] = {"command_gesture": observed, "model_class": top.category_name, "model_score": round(top.score,4)}
                samples[name] = (sample, array.shape[1]/array.shape[0])
    replay = []
    if all(name in samples for name in ("closed_fist.jpg","open_palm.jpg","pinch.jpg","thumbs_up.jpg")):
        with recognizer() as detector:
            gate, ms = GestureGate(), 5000
            for name in ("closed_fist.jpg","open_palm.jpg","pinch.jpg","thumbs_up.jpg"):
                for _ in range(8):
                    detector.recognize_for_video(blank,ms)
                    gate.update(Reading(stamp=ms/1000),ms/1000)
                    ms += 55
                image, aspect = samples[name]
                for _ in range(10):
                    reading = recognized(detector.recognize_for_video(image,ms), aspect=aspect)
                    action = gate.update(Reading(reading.gesture,reading.landmarks,ms/1000),ms/1000)
                    if action:
                        replay.append(action)
                    ms += 55
        assert replay == ["tree","burst","focus","spark"], replay
    camera = Camera()
    assert camera.start(0)
    end = time.monotonic()+9.
    while time.monotonic() < end and camera.status == "starting":
        time.sleep(.10)
    status = camera.status
    capturing = status == "ready" and camera.reading.stamp > 0.
    camera.stop()
    camera.thread.join(4)
    return dict(debounce=sequence, pinch_geometry="pass", media=outputs, video_gesture_replay=replay, camera_status=status,
                camera_frames=capturing, camera_released=not camera.thread.is_alive())


def ime_check(app):
    from main import IMM32

    IMM32.ImmGetContext.argtypes = (wintypes.HWND,)
    IMM32.ImmGetContext.restype = wintypes.HANDLE
    IMM32.ImmReleaseContext.argtypes = (wintypes.HWND, wintypes.HANDLE)
    IMM32.ImmReleaseContext.restype = wintypes.BOOL
    IMM32.ImmCreateContext.argtypes = ()
    IMM32.ImmCreateContext.restype = wintypes.HANDLE
    IMM32.ImmDestroyContext.argtypes = (wintypes.HANDLE,)
    IMM32.ImmDestroyContext.restype = wintypes.BOOL

    def associated(hwnd):
        context = IMM32.ImmGetContext(hwnd)
        if context:
            IMM32.ImmReleaseContext(hwnd, context)
        return context

    stage = pygame.display.get_wm_info()["window"]
    text_field = app.editor.title.winfo_id()
    assert stage != text_field
    assert not associated(stage), "Stage still has an input method context"
    original = associated(text_field)
    stage_context, editor_context = IMM32.ImmCreateContext(), IMM32.ImmCreateContext()
    try:
        assert stage_context and editor_context
        assert IMM32.ImmAssociateContextEx(stage, stage_context, 0)
        assert IMM32.ImmAssociateContextEx(text_field, editor_context, 0)
        assert associated(stage) == stage_context and associated(text_field) == editor_context
        app.lock_stage_input()
        assert not associated(stage), "Stage relock failed"
        assert associated(text_field) == editor_context, "Stage lock affected the editor"
        assert IMM32.ImmAssociateContextEx(stage, stage_context, 0)
        IMM32.ImmAssociateContextEx(text_field, original, 0)
        app.editor.save()
        assert app.editor is None and not associated(stage), "Returning to stage left IME enabled"
        return {"stage_disassociated": True, "editor_context_preserved": True,
                "editor_default_context_available": bool(original), "relocked_on_editor_close": True}
    finally:
        app.lock_stage_input()
        if app.editor:
            IMM32.ImmAssociateContextEx(text_field, original, 0)
        if stage_context:
            IMM32.ImmDestroyContext(stage_context)
        if editor_context:
            IMM32.ImmDestroyContext(editor_context)


def verify(folder, fixtures):
    from main import App, shortcut_action
    folder.mkdir(parents=True, exist_ok=True)
    store = Store(folder / "profile")
    config = store.load()
    config["photos"] = []
    config.update(music="", voice="", muted=False, quality="high", theme="pearl", title="Merry\nChristmas",
                  message="愿你收藏的每一个冬日，都有光。")
    store.save(config)
    app = App(store, hidden=True, size=(1280,800), vsync=False)
    report = {"gpu": app.ctx.info["GL_RENDERER"], "opengl": app.ctx.info["GL_VERSION"],
              "screen": list(app.window.size), "desktop": list(pygame.display.get_desktop_sizes()[0]),
              "windows_voices": [name for _,name in speakers()]}
    try:
        expected = {
            pygame.K_1: "tree", pygame.K_2: "burst", pygame.K_3: "focus",
            pygame.K_KP1: "tree", pygame.K_KP2: "burst", pygame.K_KP3: "focus",
            pygame.K_LEFT: "prev", pygame.K_RIGHT: "next", pygame.K_c: "camera",
            pygame.K_s: "settings", pygame.K_v: "show", pygame.K_SPACE: "show",
            pygame.K_h: "hide", pygame.K_f: "fullscreen", pygame.K_m: "mute",
            pygame.K_n: "narration", pygame.K_e: "spark", pygame.K_ESCAPE: "escape",
        }
        assert all(shortcut_action(key) == action for key, action in expected.items())
        assert shortcut_action(pygame.K_UNKNOWN, pygame.KSCAN_V) == "show"
        assert shortcut_action(pygame.K_END, pygame.KSCAN_KP1) == "tree"
        app.keyboard(pygame.K_h, repeated=True)
        app.keyboard(pygame.K_h, modifiers=pygame.KMOD_CTRL)
        assert not app.hidden_ui
        app.keyboard(pygame.K_h)
        assert app.hidden_ui
        app.keyboard(pygame.K_ESCAPE)
        assert not app.hidden_ui
        app.keyboard(pygame.K_m)
        assert app.cfg["muted"]
        app.keyboard(pygame.K_m)
        assert not app.cfg["muted"]
        for _ in range(12):
            app.step(1/60)
            app.draw()
        picture(app, folder / "tree.png")
        for theme in (*THEMES, "pearl"):
            app.save_preferences(dict(config, theme=theme))
            app.draw()
            colors = THEMES[theme].interface
            title_pixels = pygame.surfarray.array3d(app.hud.surface.subsurface((66, 195, 435, 300)))
            assert all(np.any(np.all(title_pixels == color, axis=-1))
                       for color in (colors.ink, colors.accent, colors.soft)), theme
            active_button = app.hud.surface.subsurface(app.hud.buttons["tree"])
            assert np.any(np.all(pygame.surfarray.array3d(active_button) == colors.active, axis=-1)), theme
            assert app.hud.surface.get_at((640, 73))[:3] == colors.accent, theme
            assert store.load()["theme"] == theme
            picture(app, folder / f"theme-{theme}.png")
        report["stage_theme_sync"] = list(THEMES)
        timing = []
        for _ in range(100):
            started = time.perf_counter()
            app.step(1/60)
            app.draw()
            app.ctx.finish()
            pygame.display.flip()
            timing.append(time.perf_counter()-started)
        report["render_ms_p50"] = round(statistics.median(timing)*1000,2)
        report["render_ms_p95"] = round(sorted(timing)[94]*1000,2)
        app.keyboard(pygame.K_KP2)
        assert app.state.mode == "burst"
        for _ in range(34):
            app.step(1/60)
        app.draw()
        picture(app, folder / "nebula.png")
        app.keyboard(pygame.K_3)
        for _ in range(58):
            app.step(1/60)
        app.draw()
        picture(app, folder / "memory.png")
        assert app.stage.photo_hits[-1][0] == 0
        app.keyboard(pygame.K_RIGHT)
        assert app.state.photo == 1
        app.keyboard(pygame.K_LEFT)
        assert app.state.photo == 0
        app.keyboard(pygame.K_LEFT)
        assert app.state.photo == len(app.stage.album)-1
        assert app.hud.target(app.hud.buttons["settings"].center) == "settings"
        custom_original = folder / "我自己的照片.png"
        Image.new("RGBA",(340,690), "#0c5257c2").save(custom_original)
        record = store.import_photo(custom_original)
        assert store.import_photo(custom_original)["file"] == record["file"]
        record["caption"] = "旅行照片 · 第一天"
        bad = folder / "bad.jpg"
        bad.write_bytes(b"invalid")
        try:
            store.import_photo(bad)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid photo was accepted")
        app.save_preferences(dict(config, photos=[record], theme="ice", quality="balanced",
                                  title="亲爱的家人\n圣诞快乐", message="愿你在每一个冬天，都有人为你留一盏灯。"))
        assert store.load()["photos"] == [record]
        assert app.stage.album[0][1] == record["caption"]
        custom_original.unlink()
        app.draw()
        picture(app, folder / "personalized.png")
        app.keyboard(pygame.K_s)
        assert app.editor is not None
        app.keyboard(pygame.K_1)
        assert app.state.mode == "focus"
        app.editor.root.withdraw()
        app.editor.root.update_idletasks()
        editor = app.editor
        combo, themes = editor.stage_values["theme"]
        popup = editor.root.tk.call("ttk::combobox::PopdownWindow", str(combo))
        for theme in ("pearl", "gold", "ice"):
            combo.current(themes.index(theme))
            editor.preview_theme()
            colors = THEMES[theme].interface
            panel = "#%02x%02x%02x" % colors.panel
            accent = "#%02x%02x%02x" % colors.accent
            assert editor.title.cget("background") == panel
            assert str(editor.root.tk.call(f"{popup}.f.l", "cget", "-background")) == panel
            assert editor.style.lookup("TNotebook.Tab", "foreground", ("selected",)) == accent
            assert app.cfg["theme"] == "ice"
        report["settings_theme_preview"] = list(THEMES)
        report["windows_ime"] = ime_check(app)
        assert app.editor is None and store.load()["title"] == "亲爱的家人\n圣诞快乐"
        app.window.size = (600,900)
        pygame.event.pump()
        app.keyboard(pygame.K_1)
        assert app.state.mode == "tree"
        for _ in range(90):
            app.step(1/60)
        app.draw()
        picture(app, folder / "portrait.png")
        app.window.size = (1280,800)
        pygame.event.pump()
        app.save_preferences(dict(config, theme="gold", quality="low"))
        app.draw()
        picture(app, folder / "gold-low.png")
        app.save_preferences(config)
        app.keyboard(pygame.K_UNKNOWN, pygame.KSCAN_V)
        for _ in range(72):
            app.step(1/60)
        assert app.state.mode == "intro"
        app.draw()
        picture(app, folder / "opening.png")
        for _ in range(1500):
            app.step(1/60)
        assert not app.state.is_show and app.state.mode == "tree"
        assert app.state.photo == 1
        report["album_settings_preview"] = "pass"
        report["keyboard_mapping_count"] = len(expected)
        report["keyboard_dispatch"] = "pass"
        if app.audio.ready:
            voice_file = folder / "旁白复验.wav"
            speech_to_file("圣诞快乐。愿你平安喜乐。", "", voice_file)
            with wave.open(str(voice_file), "rb") as track:
                report["sapi_wav_seconds"] = round(track.getnframes()/track.getframerate(),2)
            assert report["sapi_wav_seconds"] > .5
            imported = store.import_audio(voice_file)
            app.audio.validate(imported,"voice")
            tune = store.import_audio(ASSETS/"winter-wish.wav")
            app.save_preferences(dict(app.cfg, voice=imported, music=tune))
            assert app.audio.music_ok and pygame.mixer.music.get_busy()
            assert app.audio.play_narration() == "正在播放导入的旁白"
            app.audio.update(.20)
            assert app.audio.channel.get_busy() and app.audio.duck < .80
            app.audio.stop_narration()
            assert not app.audio.channel.get_busy()
            report["import_and_ducking"] = "pass"
        else:
            report["import_and_ducking"] = "audio device unavailable"
        app.save_preferences(config)
        app.render_size = FULL_HD
        app.output = app.ctx.simple_framebuffer(FULL_HD)
        app.stage.view = app.output
        app.draw()
        assert app.stage.targets[0][0].size == app.stage.view.size == FULL_HD
        picture(app, folder / "tree-1080p.png")
        report["high_quality_render_pixels"] = list(app.stage.view.size)
    finally:
        app.close()
    report.update(hand_checks(fixtures))
    (folder / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


def showcase(output):
    from main import App
    encoder = shutil.which("ffmpeg")
    if not encoder:
        raise RuntimeError("FFmpeg is required for preview video generation")
    folder = output.parent / "preview-work"
    folder.mkdir(parents=True, exist_ok=True)
    visual = folder / "video.mp4"
    fps = 30
    width, height = FULL_HD
    store = Store(folder / "profile")
    app = App(store, hidden=True, size=(720,480), silent=True, vsync=False, render_size=FULL_HD)
    app.cfg["quality"] = "high"
    proc = None
    try:
        proc = subprocess.Popen([encoder, "-v","error","-y","-f","rawvideo","-pix_fmt","rgb24",
                                 "-s",f"{width}x{height}","-framerate",str(fps),"-i","-","-an",
                                 "-vf","vflip","-pix_fmt","yuv420p","-c:v","libx264","-preset","medium","-crf","16",
                                 str(visual)], stdin=subprocess.PIPE)
        app.state.begin()
        for _ in range(26*fps):
            app.step(1/fps)
            app.draw(show_ui=False)
            proc.stdin.write(grab(app))
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("FFmpeg video encode failed")
    finally:
        if proc and proc.poll() is None:
            proc.terminate()
            proc.wait()
        app.close()
    narration = folder / "voice.wav"
    speech_to_file(store.load()["narration"], "", narration)
    subprocess.run([encoder,"-v","error","-y","-i",str(visual),"-stream_loop","-1","-i",
                    str(ASSETS/"winter-wish.wav"),"-i",str(narration),
                    "-filter_complex", "[1:a]volume='if(between(t,12.35,17.65),0.21,0.57)':eval=frame[a];"
                    "[2:a]volume=.8,adelay=12400:all=1[b];[a][b]amix=inputs=2:duration=first:normalize=0,"
                    "afade=t=in:st=0:d=0.4,afade=t=out:st=24.2:d=1.8[out]",
                    "-map","0:v","-map","[out]","-t","26","-c:v","copy","-c:a","aac","-b:a","192k",
                    "-movflags","+faststart",str(output)], check=True)
