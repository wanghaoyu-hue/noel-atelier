"""Local, portable media ingestion and atomic preferences."""

import hashlib
import json
import os
import shutil
import tempfile
import uuid
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError


ASSETS = Path(__file__).resolve().parent / "assets"
DEFAULTS = {
    "title": "Merry\nChristmas",
    "message": "愿你收藏的每一个冬日，都有光。",
    "narration": "圣诞快乐。愿你收藏的每一个冬日，都有光。",
    "photos": [],
    "music": "",
    "voice": "",
    "speaker": "",
    "music_volume": 46,
    "voice_volume": 88,
    "theme": "pearl",
    "quality": "high",
    "camera": 0,
    "muted": False,
}
SAMPLES = [
    ("cabin.jpg", "山间的灯"),
    ("cocoa.jpg", "窗边的热可可"),
    ("bauble.jpg", "挂上今年的祝福"),
    ("rink.jpg", "一起滑过的冬夜"),
]
THEMES = {"pearl": "玫瑰香槟", "gold": "冬夜鎏金", "ice": "极光冰蓝"}
QUALITY = {"high": "高", "balanced": "均衡", "low": "流畅"}
PHOTO_FORMATS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".gif", ".tif", ".tiff"}
AUDIO_FORMATS = {".mp3", ".wav", ".ogg", ".flac"}
MAX_PHOTOS = 60


class Store:
    def __init__(self, directory=None):
        base = Path(os.environ.get("LOCALAPPDATA", Path.home()))
        self.root = Path(directory) if directory else base / "NoelAtelier"
        self.media = self.root / "media"
        self.file = self.root / "settings.json"
        self.media.mkdir(parents=True, exist_ok=True)

    def load(self):
        cfg = dict(DEFAULTS, photos=[])
        try:
            data = json.loads(self.file.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError):
            return cfg
        if not isinstance(data, dict):
            return cfg
        for key in ("title", "message", "narration", "music", "voice", "speaker"):
            if isinstance(data.get(key), str):
                cfg[key] = data[key][:500]
        for key, low, high in (("camera", 0, 9), ("music_volume", 0, 100), ("voice_volume", 0, 100)):
            if type(data.get(key)) is int:
                cfg[key] = max(low, min(high, data[key]))
        if isinstance(data.get("muted"), bool):
            cfg["muted"] = data["muted"]
        for key, choices in (("theme", THEMES), ("quality", QUALITY)):
            if isinstance(data.get(key), str) and data[key] in choices:
                cfg[key] = data[key]
        photos = data.get("photos")
        if isinstance(photos, list):
            cfg["photos"] = [
                {"file": item["file"], "caption": str(item.get("caption", ""))[:100]}
                for item in photos[:MAX_PHOTOS]
                if isinstance(item, dict) and self.local_file(item.get("file"))
            ]
        return cfg

    def save(self, cfg):
        with tempfile.NamedTemporaryFile("w", delete=False, encoding="utf-8", dir=self.root) as file:
            temp = Path(file.name)
            try:
                json.dump(cfg, file, ensure_ascii=False, indent=2)
                file.flush()
                os.fsync(file.fileno())
            except BaseException:
                file.close()
                temp.unlink(missing_ok=True)
                raise
        try:
            temp.replace(self.file)
        finally:
            temp.unlink(missing_ok=True)

    def local_file(self, name):
        if isinstance(name, str) and name and Path(name).name == name and ":" not in name:
            candidate = self.media / name
            if candidate.is_file():
                return candidate
        return None

    def album(self, cfg):
        photos = [(self.local_file(item["file"]), item["caption"]) for item in cfg["photos"]]
        return [(path, caption) for path, caption in photos if path] or [
            (ASSETS / name, caption) for name, caption in SAMPLES
        ]

    def import_photo(self, path):
        path = Path(path)
        if path.suffix.lower() not in PHOTO_FORMATS:
            raise ValueError("请选择常见图片格式")
        try:
            with Image.open(path) as opened:
                if opened.width * opened.height > 54_000_000:
                    raise ValueError("图片超过 5400 万像素，请先缩小")
                picture = ImageOps.exif_transpose(opened).convert("RGBA")
                picture.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
                normalized = Image.new("RGB", picture.size, "#f3e9df")
                normalized.paste(picture, mask=picture.getchannel("A"))
        except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as error:
            raise ValueError("图片损坏或无法读取") from error
        digest = hashlib.sha256(str(normalized.size).encode() + normalized.tobytes()).hexdigest()
        destination = self.media / f"{digest[:32]}.jpg"
        if not destination.exists():
            temp = self.media / f"{uuid.uuid4().hex}.tmp"
            try:
                normalized.save(temp, "JPEG", quality=91, optimize=True)
                temp.replace(destination)
            finally:
                temp.unlink(missing_ok=True)
        return {"file": destination.name, "caption": path.stem[:100]}

    def import_audio(self, path):
        path = Path(path)
        if path.suffix.lower() not in AUDIO_FORMATS:
            raise ValueError("支持 MP3、WAV、OGG 和 FLAC")
        if not 0 < path.stat().st_size <= 200_000_000:
            raise ValueError("请使用 200 MB 以内的音频")
        destination = self.media / f"{uuid.uuid4().hex}{path.suffix.lower()}"
        try:
            shutil.copyfile(path, destination)
        except BaseException:
            destination.unlink(missing_ok=True)
            raise
        return destination.name
