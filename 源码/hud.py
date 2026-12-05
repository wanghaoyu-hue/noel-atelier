"""Interface composited after bloom, with responsive typography and controls."""

import functools
import os
from pathlib import Path

import pygame
from themes import THEMES


WINDOWS_FONTS = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
FILES = {"serif": "georgia.ttf", "italic": "georgiai.ttf", "ui": "msyh.ttc", "bold": "msyhbd.ttc", "latin": "segoeui.ttf"}


@functools.lru_cache(maxsize=95)
def font(style, px):
    path = WINDOWS_FONTS / FILES[style]
    return pygame.font.Font(str(path) if path.is_file() else None, max(11, px))


@functools.lru_cache(maxsize=330)
def label(words, px, color, style):
    if any(ord(char) > 0x2E80 for char in words):
        style = "bold" if style == "bold" else "ui"
    return font(style, px).render(words, True, color)


def wrapped(text, width, px, style, max_lines):
    f = font("ui" if any(ord(c) > 0x2e80 for c in text) else style, px)
    lines = []
    for paragraph in text.splitlines():
        line = ""
        for char in paragraph:
            if line and f.size(line+char)[0] > width:
                split = line.rfind(" ")
                if split > len(line) * .60 and char.isascii():
                    lines.append(line[:split])
                    line = line[split+1:]
                else:
                    lines.append(line)
                    line = ""
            line += char
        lines.append(line.strip())
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        while last and f.size(last+"…")[0] > width:
            last = last[:-1]
        lines[-1] = last + "…"
    return lines


def star(surface, x, y, radius, color, small=.25):
    pts = [(x, y-radius), (x+radius*small, y-radius*small), (x+radius, y),
           (x+radius*small, y+radius*small), (x, y+radius), (x-radius*small, y+radius*small),
           (x-radius, y), (x-radius*small, y-radius*small)]
    pygame.draw.polygon(surface, color, pts)


class HUD:
    def __init__(self):
        self.surface = None
        self.buttons = {}
        self.mouse = (-1,-1)
        self.colors = THEMES["pearl"].interface

    def begin(self, size, mouse):
        if not self.surface or self.surface.get_size() != size:
            self.surface = pygame.Surface(size, pygame.SRCALPHA)
        self.surface.fill((0,0,0,0))
        self.buttons.clear()
        self.mouse = mouse
        return self.surface

    def text(self, words, x, y, px=17, color=None, style="ui", align="left"):
        if words:
            image = label(words, int(px), color or self.colors.ink, style)
            left = x - (image.get_width()//2 if align == "center" else image.get_width() if align == "right" else 0)
            self.surface.blit(image, (round(left), round(y)))

    def pill(self, name, rect, text, key="", active=False, compact=False):
        colors = self.colors
        hovered = rect.collidepoint(self.mouse)
        fill = (*colors.active, 232) if active else (*colors.hover, 240) if hovered else (*colors.background, 232)
        border = (*colors.accent, 172 if active else 105 if hovered else 63)
        pygame.draw.rect(self.surface, fill, rect, border_radius=rect.h//2)
        pygame.draw.rect(self.surface, border, rect, width=1, border_radius=rect.h//2)
        h_short = 1 if len(key) == 1 else 2
        if key and not compact:
            key_w = 19 if h_short == 1 else 24
            k = pygame.Rect(rect.right-key_w-9, rect.centery-10, key_w, 20)
            pygame.draw.rect(self.surface, (*colors.accent, 35), k, 1, border_radius=5)
            self.text(key, k.centerx, k.y+2, 11, colors.ink if active else colors.soft, "latin", "center")
            self.text(text, rect.x+13, rect.centery-11, 15)
        else:
            self.text(text, rect.centerx, rect.centery-11, 14, align="center")
        self.buttons[name] = rect

    def target(self, pos):
        return next((action for action, rect in self.buttons.items() if rect.collidepoint(pos)), None)

    def headline(self, cfg, state, w, h, compact, hidden):
        colors = self.colors
        x, y = (w*.5, h*.128) if compact else (max(43, w*.055), h*.30)
        alignment = "center" if compact else "left"
        if hidden and not compact:
            x = w * .065
        if state.focus > .46 and compact:
            return
        greeting = cfg["title"]
        width = int(w*.81 if compact else w*.33)
        font_px = int(max(34, min(94, min(w*.074, h*.113)*(0.69 if compact else 1))))
        if not compact and state.focus > .46:
            font_px = int(font_px*.76)
        base_style = "serif"
        lines = wrapped(greeting, width, font_px, base_style, 3)
        if len(lines) > 2 and len(greeting) >= 16:
            font_px = round(font_px*.83)
            lines = wrapped(greeting, width, font_px, base_style, 3)
        if not compact and greeting.strip():
            self.text("圣 诞 祝 福", x+1, y-38, 12, colors.accent, "bold")
            pygame.draw.line(self.surface, (*colors.accent, 114), (x+103,y-29), (x+153,y-29))
        for idx, line in enumerate(lines):
            color = colors.ink if idx == 0 else colors.accent
            style = base_style if idx == 0 else "italic"
            self.text(line, x, y, font_px, color, style, alignment)
            y += font_px*.90
        y += int(font_px*.48)
        for line in wrapped(cfg["message"], width, 15 if compact else 18, "ui", 3):
            self.text(line, x+(0 if compact else 4), y, 15 if compact else 18, colors.soft, "ui", alignment)
            y += 29

    def draw(self, size, mouse, cfg, state, mode, camera, reading, note, hidden, caption, count, audio_active):
        colors = self.colors = THEMES[cfg["theme"]].interface
        layer = self.begin(size, mouse)
        w,h = size
        compact = w/h < 1.20 or w < 800
        faded_text = ("开幕" if mode == "intro" else "圣诞树" if mode == "tree" else "星云照片" if mode == "burst" else "照片特写")
        if state.gift < .50:
            self.headline(cfg, state, w, h, compact, hidden)
        if state.focus > .62 and count:
            cap_x = w*(.58 if not compact else .5)
            cap_y = h*.790 if not compact else h*.831
            for line in wrapped(caption, int(w*(.56 if compact else .41)), 16, "ui", 1):
                self.text(line, cap_x, cap_y, 16, align="center")
            self.text(f"{state.photo+1:02d} / {count:02d}", cap_x, cap_y+26, 12, colors.accent, "latin", "center")
        if hidden:
            return layer

        margin = 22 if compact else 36
        pygame.draw.line(layer, (*colors.accent, 57), (margin,73), (w-margin,73))
        pygame.draw.circle(layer, (*colors.active, 155), (margin+17,38), 18)
        pygame.draw.circle(layer, (*colors.accent, 153), (margin+17,38), 17, width=1)
        star(layer, margin+17, 38, 9, colors.accent)
        self.text("星愿圣诞树", margin+46, 20, 17, style="bold")
        self.text("N O Ë L   A T E L I E R", margin+47, 44, 10, colors.muted, "latin")
        status = {"off": "开启手势", "starting": "正在开启", "ready": "手势已开启", "unavailable": "重试手势"}[camera]
        self.pill("camera", pygame.Rect(w-margin-207,21,112,35), status, "C", active=camera=="ready", compact=compact)
        self.pill("settings", pygame.Rect(w-margin-86,21,86,35), "自定义", "S", compact=compact)
        if not compact:
            y_base = max(95, h-113)
            pygame.draw.circle(layer, (*colors.accent, 224), (margin+4, y_base+10), 3)
            self.text(faded_text, margin+16, y_base, 13, colors.soft)
            self.text("H  隐藏界面     F  全屏", w-margin, y_base, 12, colors.muted, "ui", "right")

        commands = [("tree", "聚树","1",76), ("burst","星云","2",76), ("focus","照片","3",76),
                    ("show","停止演出" if state.is_show else "播放演出","V",110),
                    ("narration","旁白","N",76), ("mute","开声" if cfg["muted"] else "静音","M",76)]
        if compact:
            commands = [(n,s,k,min(b,87)) for n,s,k,b in commands]
        rows = [commands] if w >= 548 else [commands[:3],commands[3:]]
        if len(rows) == 1:
            gap = 8
        else:
            gap = 6
        for row_i, row in enumerate(rows):
            y = h - 67 - (len(rows)-1-row_i)*43
            x = (w - (sum(cmd[3] for cmd in row)+gap*(len(row)-1)))//2
            for action, text, key, width in row:
                rect = pygame.Rect(x, y, width, 38)
                selected = mode == action or (action == "show" and state.is_show) or (action == "narration" and audio_active)
                self.pill(action, rect, text, key, selected, compact=compact)
                x += width + gap
        if mode in ("focus", "burst") and w >= 620:
            if compact:
                left, right = 26, w-68
            else:
                left, right = int(w*.38), int(w*.775)
            y = int(h*(.60 if compact else .57))
            self.pill("prev", pygame.Rect(left,y,39,36), "‹", compact=True)
            self.pill("next", pygame.Rect(right,y,39,36), "›", compact=True)
        tips = "握拳聚树　张掌散开　捏合看照片　拇指向上放烟花"
        if camera == "unavailable":
            tips = "摄像头不可用 · 可在自定义中切换设备，或使用键盘"
        if compact and w < 480:
            tips = "握拳聚树 · 张掌散开 · 捏合看照片"
        self.text(tips, w/2, h-23, 12, colors.muted, "ui", "center")
        if state.is_show:
            left, y, bar = w*.33, h-82 if len(rows)==1 else h-122, w*.34
            pygame.draw.line(layer, (*colors.soft, 93), (left,y), (left+bar,y))
            pygame.draw.line(layer, (*colors.accent, 208), (left,y), (left+bar*state.show_time/26,y), width=2)
        if note:
            info = wrapped(note, min(500,w-64), 14, "ui", 1)[0]
            width = min(w-34, label(info,14,colors.ink,"ui").get_width()+35)
            rect = pygame.Rect((w-width)//2, 85, width, 34)
            pygame.draw.rect(layer, (*colors.panel, 243), rect, border_radius=17)
            self.text(info, w/2, 91, 14, align="center")
        if camera == "ready" and not compact:
            self.mini_hand(w-margin-99, 95, reading)
        return layer

    def mini_hand(self, x, y, reading):
        colors = self.colors
        rect = pygame.Rect(x,y,99,74)
        pygame.draw.rect(self.surface, (*colors.background, 178), rect, border_radius=9)
        pygame.draw.rect(self.surface, (*colors.accent, 88), rect, width=1, border_radius=9)
        if not reading.landmarks:
            self.text("等待手势", rect.centerx, rect.y+25, 12, colors.muted, "ui", "center")
            return
        points = [(x+10+max(0,min(1,i))*79, y+5+max(0,min(1,j))*63) for i,j in reading.landmarks]
        for chain in ((0,1,2,3,4),(0,5,6,7,8),(5,9,10,11,12),(9,13,14,15,16),(13,17,18,19,20),(0,17)):
            pygame.draw.lines(self.surface, (*colors.accent, 190), False, [points[i] for i in chain], 1)
        for px,py in points:
            pygame.draw.circle(self.surface, (*colors.ink, 213), (px,py), 2)
