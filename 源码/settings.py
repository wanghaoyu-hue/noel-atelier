"""Native editor for the greeting, album, audio, and presentation settings."""

import copy
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from sound import speakers
from storage import AUDIO_FORMATS, MAX_PHOTOS, PHOTO_FORMATS, QUALITY
from themes import THEMES


UI = ("Microsoft YaHei UI", 10)


class Editor:
    def __init__(self, app):
        self.app = app
        self.data = copy.deepcopy(app.cfg)
        self.root = tk.Tk()
        win = self.root
        if app.testing:
            win.withdraw()
        win.title("星愿圣诞树 · 自定义")
        win.geometry("680x615")
        win.minsize(610, 580)
        win.protocol("WM_DELETE_WINDOW", self.close)
        win.bind("<Escape>", lambda _event: self.close())
        win.bind("<Control-s>", lambda _event: self.save())
        self.style = ttk.Style(win)
        self.style.theme_use("clam")
        self.themed_widgets = []
        self.comboboxes = []
        self.apply_theme(self.data["theme"])
        self.color_widget(win, bg="background")
        top = self.frame(win)
        top.pack(fill="x", padx=25, pady=(14, 10))
        self.label(top, "自定义这棵圣诞树", size=20, color="ink").pack(anchor="w")
        self.label(top, "调整祝福、照片和声音，保存后即可在演出中使用。").pack(anchor="w", pady=(4, 0))
        notebook = ttk.Notebook(win, style="TNotebook")
        notebook.pack(fill="both", expand=True, padx=25)
        for label, prepare in (
            ("祝福", self.copy_tab), ("照片", self.photo_tab), ("声音", self.audio_tab), ("显示和手势", self.stage_tab),
        ):
            section = self.frame(notebook, padx=13, pady=12)
            notebook.add(section, text=label)
            prepare(section)
        footer = self.frame(win)
        footer.pack(fill="x", padx=25, pady=14)
        self.status = self.label(footer, "", color="accent")
        self.status.pack(side="left")
        self.button(footer, "保存并返回", self.save, primary=True).pack(side="right")
        self.button(footer, "取消", self.close).pack(side="right", padx=8)

    def apply_theme(self, theme):
        self.colors = colors = {key: "#%02x%02x%02x" % rgb for key, rgb in THEMES[theme].interface._asdict().items()}
        for widget, roles in self.themed_widgets:
            widget.configure({option: colors[role] for option, role in roles.items()})
        self.style.configure("TNotebook", background=colors["background"], borderwidth=0)
        self.style.configure("TNotebook.Tab", background=colors["background"], foreground=colors["soft"],
                             padding=(17, 10), font=UI)
        self.style.map("TNotebook.Tab", background=[("selected", colors["panel"]), ("active", colors["hover"])],
                       foreground=[("selected", colors["accent"])])
        self.style.configure("TCombobox", fieldbackground=colors["panel"], background=colors["panel"],
                             foreground=colors["ink"], padding=5, arrowcolor=colors["accent"],
                             bordercolor=colors["active"], lightcolor=colors["panel"], darkcolor=colors["panel"])
        self.style.map("TCombobox", fieldbackground=[("readonly", colors["panel"])],
                       foreground=[("readonly", colors["ink"])],
                       selectbackground=[("readonly", colors["panel"])], selectforeground=[("readonly", colors["ink"])])
        self.style.configure("Vertical.TScrollbar", background=colors["panel"], troughcolor=colors["background"],
                             arrowcolor=colors["ink"], bordercolor=colors["active"],
                             lightcolor=colors["panel"], darkcolor=colors["panel"])
        self.style.map("Vertical.TScrollbar", background=[("active", colors["hover"])])
        dropdown = {"background": "panel", "foreground": "ink", "selectBackground": "active", "selectForeground": "ink"}
        for option, role in dropdown.items():
            self.root.option_add(f"*TCombobox*Listbox.{option}", colors[role])
        for combo in self.comboboxes:
            # Tk keeps each dropdown's listbox alive after its first use.
            popup_list = f"{combo}.popdown.f.l"
            if int(self.root.tk.call("winfo", "exists", popup_list)):
                self.root.tk.call(popup_list, "configure", "-background", colors["panel"],
                                  "-foreground", colors["ink"], "-selectbackground", colors["active"],
                                  "-selectforeground", colors["ink"])

    def color_widget(self, widget, **roles):
        self.themed_widgets.append((widget, roles))
        widget.configure({option: self.colors[role] for option, role in roles.items()})
        return widget

    def frame(self, parent, background="background", **kwargs):
        return self.color_widget(tk.Frame(parent, **kwargs), bg=background)

    def label(self, parent, title, size=10, color="soft"):
        widget = tk.Label(parent, text=title, font=(UI[0], size), anchor="w", justify="left")
        return self.color_widget(widget, bg="background", fg=color)

    def button(self, parent, title, run, primary=False):
        widget = tk.Button(parent, text=title, command=run, font=UI, relief="flat", padx=11, pady=5,
                           cursor="hand2", highlightthickness=0)
        foreground = "background" if primary else "ink"
        return self.color_widget(widget, bg="accent" if primary else "panel", fg=foreground,
                                 activebackground="ink" if primary else "hover", activeforeground=foreground)

    def box(self, parent, value, lines):
        text = tk.Text(parent, height=lines, wrap="word", font=UI, padx=9, pady=7, relief="flat",
                       undo=True, highlightthickness=0)
        self.color_widget(text, bg="panel", fg="ink", insertbackground="accent",
                          selectbackground="active", selectforeground="ink")
        text.insert("1.0", value)
        return text

    def copy_tab(self, parent):
        self.label(parent, "主标题（支持换行，最多 100 字）", color="ink").pack(anchor="w", pady=(0, 6))
        self.title = self.box(parent, self.data["title"], 3)
        self.title.pack(fill="x")
        self.label(parent, "屏幕祝福（最多 240 字）", color="ink").pack(anchor="w", pady=(16, 6))
        self.message = self.box(parent, self.data["message"], 5)
        self.message.pack(fill="x")

    def photo_tab(self, parent):
        self.label(parent, "最多 60 张。首次导入后会切换到你的照片。").pack(anchor="w")
        self.label(parent, "清空列表并保存可恢复示例。此处移除照片只改相册。").pack(anchor="w", pady=(2, 9))
        photo_box = self.frame(parent, background="panel")
        photo_box.pack(fill="both", expand=True)
        scroll = ttk.Scrollbar(photo_box, orient="vertical")
        self.photos = tk.Listbox(photo_box, relief="flat", font=UI, highlightthickness=0, height=7,
                                 exportselection=False, activestyle="none", yscrollcommand=scroll.set)
        self.color_widget(self.photos, bg="panel", fg="ink", selectbackground="active", selectforeground="ink")
        scroll.configure(command=self.photos.yview)
        scroll.pack(side="right", fill="y")
        self.photos.pack(side="left", fill="both", expand=True)
        self.photos.bind("<<ListboxSelect>>", self.choose_caption)
        self.photos.bind("<Double-Button-1>", self.choose_caption)
        controls = self.frame(parent)
        controls.pack(fill="x", pady=(9, 7))
        for action, run in (("添加照片", self.add_photos), ("移除", self.remove_photo),
                            ("上移", lambda: self.move(-1)), ("下移", lambda: self.move(1))):
            self.button(controls, action, run, action == "添加照片").pack(side="left", padx=(0, 7))
        row = self.frame(parent)
        row.pack(fill="x")
        self.caption = tk.StringVar(self.root)
        self.label(row, "照片说明").pack(side="left", padx=(0, 7))
        self.caption_box = tk.Entry(row, textvariable=self.caption, relief="flat", font=UI)
        self.color_widget(self.caption_box, bg="panel", fg="ink", insertbackground="accent",
                          selectbackground="active", selectforeground="ink")
        self.caption_box.pack(side="left", fill="x", expand=True, ipady=7)
        self.button(row, "更新说明", self.update_caption).pack(side="right", padx=(7, 0))
        self.caption_box.bind("<Return>", lambda _event: self.update_caption())
        self.refresh()

    def refresh(self, index=None):
        self.photos.delete(0, tk.END)
        for i, item in enumerate(self.data["photos"], 1):
            self.photos.insert(tk.END, f"{i:02d}   {item['caption'] or '未命名照片'}")
        if index is not None and self.data["photos"]:
            index = min(index, len(self.data["photos"])-1)
            self.photos.selection_set(index)
            self.photos.see(index)
        self.choose_caption()

    def choose_caption(self, _event=None):
        selected = self.photos.curselection()
        self.caption.set(self.data["photos"][selected[0]]["caption"] if selected else "")

    def add_photos(self):
        paths = filedialog.askopenfilenames(parent=self.root, title="选择照片", filetypes=[
            ("图片", " ".join("*"+s for s in sorted(PHOTO_FORMATS))), ("所有文件", "*.*"),
        ])
        if not paths:
            return
        records = self.data["photos"]
        known = {item["file"] for item in records}
        issues, added = [], 0
        for path in paths:
            if len(records) >= MAX_PHOTOS:
                issues.append("相册已到 60 张上限。")
                break
            try:
                record = self.app.store.import_photo(path)
                if record["file"] not in known:
                    records.append(record)
                    known.add(record["file"])
                    added += 1
            except (OSError, ValueError) as exc:
                issues.append(f"{self.app.path_name(path)}   {exc}")
        self.refresh(len(records)-1 if records else None)
        self.status.config(text=f"已添加 {added} 张。")
        if issues:
            messagebox.showwarning("部分照片无法导入", "\n".join(issues[:8]), parent=self.root)

    def remove_photo(self):
        chosen = self.photos.curselection()
        if chosen:
            del self.data["photos"][chosen[0]]
            self.refresh(chosen[0])

    def move(self, direction):
        chosen = self.photos.curselection()
        photos = self.data["photos"]
        if chosen and 0 <= chosen[0]+direction < len(photos):
            i, j = chosen[0], chosen[0]+direction
            photos[i], photos[j] = photos[j], photos[i]
            self.refresh(j)

    def update_caption(self):
        chosen = self.photos.curselection()
        if chosen:
            self.data["photos"][chosen[0]]["caption"] = self.caption.get().strip()[:100]
            self.refresh(chosen[0])

    def audio_tab(self, parent):
        names = {"music": ("背景音乐", "内置配乐"), "voice": ("个人旁白", "使用下方朗读稿")}
        self.audio_labels = {}
        for kind, (title, default) in names.items():
            row = self.frame(parent)
            row.pack(fill="x", pady=(0, 6))
            self.label(row, title, color="ink").pack(side="left", padx=(0, 13))
            self.audio_labels[kind] = self.label(row, "已导入音频" if self.data[kind] else default)
            self.audio_labels[kind].pack(side="left")
            self.button(row, "恢复", lambda k=kind, d=default: self.reset_audio(k,d)).pack(side="right")
            self.button(row, "导入音频", lambda k=kind: self.pick_audio(k)).pack(side="right", padx=5)
        self.label(parent, "朗读稿（未导入个人旁白时使用）", color="ink").pack(anchor="w", pady=(5, 5))
        self.narration = self.box(parent, self.data["narration"], 3)
        self.narration.pack(fill="x")
        voice_line = self.frame(parent)
        voice_line.pack(fill="x", pady=(7, 3))
        self.voice_choices = [("", "Windows 默认语音")] + speakers()
        self.voice_choice = ttk.Combobox(voice_line, state="readonly", values=[label for _,label in self.voice_choices], font=UI)
        self.comboboxes.append(self.voice_choice)
        voice_ids = [code for code,_ in self.voice_choices]
        self.voice_choice.current(voice_ids.index(self.data["speaker"]) if self.data["speaker"] in voice_ids else 0)
        self.voice_choice.pack(side="left", fill="x", expand=True)
        self.button(voice_line, "试听旁白", self.preview_voice).pack(side="right", padx=(7, 0))
        self.volume = {}
        for key, label in (("music_volume", "配乐音量"), ("voice_volume", "旁白音量")):
            line = self.frame(parent)
            line.pack(fill="x")
            self.label(line, label).pack(side="left", padx=(0, 13))
            self.volume[key] = tk.IntVar(self.root, self.data[key])
            scale = tk.Scale(line, from_=0, to=100, orient="horizontal", variable=self.volume[key], font=UI,
                             highlightthickness=0, showvalue=True, sliderlength=17)
            self.color_widget(scale, bg="background", fg="soft", troughcolor="panel",
                              activebackground="accent").pack(fill="x", expand=True)

    def reset_audio(self, kind, text):
        self.data[kind] = ""
        self.audio_labels[kind].config(text=text)

    def pick_audio(self, kind):
        path = filedialog.askopenfilename(parent=self.root, title="选择本地配乐或旁白", filetypes=[
            ("音频文件", " ".join("*"+s for s in sorted(AUDIO_FORMATS))), ("所有文件", "*.*"),
        ])
        if path:
            name = None
            try:
                name = self.app.store.import_audio(path)
                self.app.audio.validate(name, kind)
            except Exception as problem:
                if name:
                    (self.app.store.media / name).unlink(missing_ok=True)
                messagebox.showerror("无法导入音频", str(problem), parent=self.root)
                return
            self.data[kind] = name
            self.audio_labels[kind].config(text=self.app.path_name(path)[:23])

    def preview_voice(self):
        cfg = dict(self.data)
        cfg["narration"] = self.narration.get("1.0", "end-1c")[:500]
        cfg["speaker"] = self.voice_choices[self.voice_choice.current()][0]
        self.status.config(text=self.app.audio.play_narration(cfg))

    def stage_tab(self, parent):
        self.stage_values = {}
        for key, title, choices in (
            ("theme", "配色主题", {key: theme.name for key, theme in THEMES.items()}), ("quality", "渲染画质", QUALITY),
            ("camera", "摄像头编号", {i: str(i) for i in range(10)}),
        ):
            self.label(parent, title, color="ink").pack(anchor="w", pady=(0, 6))
            options = ttk.Combobox(parent, values=list(choices.values()), state="readonly", font=UI)
            self.comboboxes.append(options)
            options.current(list(choices).index(self.data[key]))
            options.pack(fill="x", pady=(0, 12))
            self.stage_values[key] = (options, list(choices))
        self.stage_values["theme"][0].bind("<<ComboboxSelected>>", self.preview_theme)
        self.label(parent, "一般用编号 0。外接摄像头可试编号 1。").pack(anchor="w", pady=(5, 0))
        self.label(parent, "开启手势后，让整只手入镜，动作保持约半秒。").pack(anchor="w", pady=(5, 0))
        self.label(parent, "捏合是让拇指与食指轻触。松开再捏合即可切换下一张。").pack(anchor="w", pady=(5, 0))
        self.label(parent, "摄像头画面仅在本机处理。").pack(anchor="w", pady=(5, 0))

    def preview_theme(self, _event=None):
        combo, options = self.stage_values["theme"]
        self.apply_theme(options[combo.current()])

    def save(self):
        self.update_caption()
        self.data["title"] = self.title.get("1.0", "end-1c").strip()[:100]
        self.data["message"] = self.message.get("1.0", "end-1c").strip()[:240]
        self.data["narration"] = self.narration.get("1.0", "end-1c").strip()[:500]
        self.data["speaker"] = self.voice_choices[self.voice_choice.current()][0]
        for key, variable in self.volume.items():
            self.data[key] = variable.get()
        for key, (combo, keys) in self.stage_values.items():
            self.data[key] = keys[combo.current()]
        try:
            self.app.save_preferences(self.data)
        except OSError as exc:
            messagebox.showerror("保存失败", str(exc), parent=self.root)
            return
        self.close()
        self.app.flash("已保存自定义内容")

    def close(self):
        self.app.audio.stop_narration()
        self.root.destroy()
        self.app.editor_closed()
