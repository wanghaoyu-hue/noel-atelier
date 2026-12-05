# 星愿圣诞树 · Noël Atelier

这是一个 Python 制作的 Windows 互动圣诞树。可以导入自己的照片、配乐和旁白，写一段祝福，再用手势把粒子聚成圣诞树、散成星云或放大照片。

![圣诞树舞台，螺旋灯带环绕粒子树身](场景预览.jpg)

## 下载与运行

在 [v1.0.4 发布页](https://github.com/wanghaoyu-hue/noel-atelier/releases/tag/v1.0.4) 下载 Windows EXE。双击即可运行，应用自带 Python 运行环境。电脑需要 Windows 10 或 11 64 位，并支持 OpenGL 3.3。发布页也提供 26 秒的 1080p 有声演示、源码包和校验值。

- 在舞台按 **S** 打开自定义，添加照片、祝福、配乐或旁白。
- 按 **V** 播放演出。按 **1 / 2 / 3** 在圣诞树、星云和照片特写之间切换。
- 按 **C** 开启手势。握拳聚树，张掌散成星云，捏合查看照片，拇指朝上放烟花。摄像头画面在本机处理。

完整步骤见 [Markdown 使用说明](使用说明与Review.md) 或 [TXT 使用说明](使用说明与Review.txt)。

在 **自定义 → 显示和手势 → 配色主题** 中可选玫瑰香槟、冬夜鎏金和极光冰蓝。设置页即时预览，保存后舞台和界面一起换色。

![三套配色对比](三套配色对比.jpg)

## 从源码运行和打包

进入 `源码` 目录，使用 Windows x64 上的 Python 3.13。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe .\main.py
.\build.ps1 -Python .\.venv\Scripts\python.exe
```

第三方组件许可和模型来源见 [`源码/licenses`](源码/licenses)。
