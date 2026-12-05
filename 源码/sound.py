"""Independent music, narration, and cue channels."""

import logging
import tempfile
import threading
from pathlib import Path
from queue import Queue, Empty

import numpy as np
import pygame
import soundfile

from storage import ASSETS


def speakers():
    try:
        import win32com.client
        voice = win32com.client.Dispatch("SAPI.SpVoice")
        return [(token.Id, token.GetDescription()) for token in voice.GetVoices()]
    except Exception:
        logging.exception("Enumerate Windows speech voices")
        return []


def speech_to_file(text, speaker, path):
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    try:
        voice = win32com.client.Dispatch("SAPI.SpVoice")
        tokens = list(voice.GetVoices())
        selected = next((token for token in tokens if token.Id == speaker), None)
        if selected is None and not speaker and any("\u3400" <= char <= "\u9fff" for char in text):
            selected = next((token for token in tokens
                             if token.GetAttribute("Language").lower().split(";")[0] in {"804", "404", "c04", "1004"}), None)
        if selected is not None:
            voice.Voice = selected
        stream = win32com.client.Dispatch("SAPI.SpFileStream")
        stream.Format.Type = 22  # 22050 Hz, 16-bit, mono.
        stream.Open(str(path), 3)
        try:
            voice.AudioOutputStream = stream
            voice.Rate = -1
            voice.Speak(text, 16)  # Interpret user input as plain text.
        finally:
            stream.Close()
    finally:
        pythoncom.CoUninitialize()


class Audio:
    def __init__(self, store, cfg, silent=False):
        self.store = store
        self.cfg = cfg
        self.ready = False
        self.music_key = None
        self.pending = Queue()
        self.request = 0
        self.duck = 1.
        self.error = ""
        self.channel = None
        self.music_ok = False
        self.speaking = False
        if not silent:
            try:
                pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=1024)
                self.channel = pygame.mixer.Channel(0)
                pygame.mixer.set_reserved(1)
                self.ready = True
                self.cues = [self.make_cue(freq) for freq in (520, 685, 881)]
                self.apply(cfg)
            except (pygame.error, OSError):
                logging.exception("Audio device")
                self.error = "音频设备不可用，可继续观看画面"

    @staticmethod
    def make_cue(frequency):
        t = np.arange(15876)/44100
        tone = (np.sin(t*frequency*2*np.pi) + .27*np.sin(t*frequency*4.013*np.pi)) * np.exp(-t*11.)
        tone *= np.minimum(1., t/.014)*np.clip((.36-t)/.07, 0, 1)
        stereo = np.column_stack((tone,tone))
        return pygame.sndarray.make_sound(np.asarray(stereo*5500, dtype=np.int16))

    def validate(self, name, role):
        path = self.store.local_file(name)
        if not path:
            raise ValueError("找不到音频文件")
        try:
            info = soundfile.info(path)
        except (OSError, RuntimeError) as error:
            raise ValueError("音频损坏或编码不受支持") from error
        if info.duration <= 0:
            raise ValueError("音频里没有可播放的内容")
        if info.channels not in (1, 2):
            raise ValueError("请选择单声道或双声道音频")
        if role == "voice" and (info.duration > 12*60 or path.stat().st_size > 55_000_000):
            raise ValueError("旁白最多 12 分钟且不超过 55 MB")

    def apply(self, cfg):
        self.cfg = cfg
        self.update(0)
        key = cfg["music"]
        if not self.ready or self.music_key == key:
            return
        self.music_key = key
        path = self.store.local_file(key) or ASSETS / "winter-wish.wav"
        try:
            pygame.mixer.music.load(str(path))
            pygame.mixer.music.play(loops=-1, fade_ms=650)
            self.music_ok = True
        except (pygame.error, OSError):
            logging.exception("Music decoding")
            self.error = "配乐无法读取，已切回内置配乐"
            self.music_ok = False
            try:
                pygame.mixer.music.load(str(ASSETS / "winter-wish.wav"))
                pygame.mixer.music.play(loops=-1, fade_ms=650)
                self.music_ok = True
            except pygame.error:
                logging.exception("Fallback soundtrack")
        self.update(0)

    def update(self, dt):
        if not self.ready:
            return
        while not self.pending.empty():
            try:
                request, value, error = self.pending.get_nowait()
            except Empty:
                break
            if request == self.request:
                self.speaking = False
                if error:
                    self.error = error
                else:
                    try:
                        self.channel.play(pygame.mixer.Sound(file=value))
                    except (pygame.error, OSError):
                        self.error = "这段旁白无法播放"
            if value is not None:
                value.close()
        target = .24 if self.channel.get_busy() else 1.
        self.duck += (target-self.duck) * min(1., dt * (8.2 if target < self.duck else 2.8))
        volume = 0. if self.cfg["muted"] else 1.
        self.channel.set_volume(volume * self.cfg["voice_volume"] * .01)
        pygame.mixer.music.set_volume(volume * self.cfg["music_volume"] * self.duck * .01)

    def cue(self, index):
        if self.ready and not self.cfg["muted"]:
            self.cues[index].play()

    def play_narration(self, cfg=None):
        if cfg is None:
            cfg = self.cfg
        if not self.ready:
            return "音频设备不可用"
        self.stop_narration()
        audio = self.store.local_file(cfg["voice"])
        if audio:
            try:
                self.channel.play(pygame.mixer.Sound(str(audio)))
                return "正在播放导入的旁白"
            except (pygame.error, OSError):
                return "旁白文件无法读取"
        words = cfg["narration"].strip()
        if not words:
            return "请先在设置中输入朗读稿或导入旁白"
        self.speaking = True
        threading.Thread(target=self.synthesize, args=(self.request, words, cfg["speaker"]), daemon=True).start()
        return "正在生成本地朗读"

    def stop_narration(self):
        self.request += 1
        self.speaking = False
        if self.channel:
            self.channel.stop()

    def synthesize(self, request, text, speaker):
        from io import BytesIO
        try:
            with tempfile.TemporaryDirectory(prefix="noel-voice-") as folder:
                path = Path(folder) / "voice.wav"
                speech_to_file(text, speaker, path)
                buffer = BytesIO(path.read_bytes())
            self.pending.put((request, buffer, ""))
        except Exception:
            logging.exception("Windows speech synthesis")
            self.pending.put((request, None, "本机无法合成朗读，可以导入录好的旁白"))
