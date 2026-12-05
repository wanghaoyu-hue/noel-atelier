"""The colors used by the 3D stage and both application interfaces."""

from typing import NamedTuple


RGB = tuple[int, int, int]
LightRGB = tuple[float, float, float]


class InterfaceColors(NamedTuple):
    background: RGB
    panel: RGB
    hover: RGB
    active: RGB
    ink: RGB
    soft: RGB
    muted: RGB
    accent: RGB


class Theme(NamedTuple):
    name: str
    lights: tuple[LightRGB, LightRGB, LightRGB]
    interface: InterfaceColors


THEMES = {
    "pearl": Theme(
        "玫瑰香槟",
        ((.80, .25, .57), (1.28, .67, .42), (1.06, .87, 1.16)),
        InterfaceColors((23, 18, 37), (36, 26, 50), (46, 34, 54), (87, 47, 65),
                        (246, 234, 227), (186, 163, 183), (158, 142, 172), (255, 192, 207)),
    ),
    "gold": Theme(
        "冬夜鎏金",
        ((.57, .36, .13), (1.3, .88, .40), (1.13, 1.04, .72)),
        InterfaceColors((27, 20, 12), (44, 32, 17), (60, 44, 25), (98, 66, 33),
                        (251, 243, 222), (214, 194, 150), (174, 150, 102), (255, 212, 137)),
    ),
    "ice": Theme(
        "极光冰蓝",
        ((.24, .55, 1.14), (.49, 1.04, 1.20), (.84, .93, 1.25)),
        InterfaceColors((12, 23, 38), (21, 37, 57), (31, 51, 73), (41, 70, 104),
                        (234, 248, 255), (185, 213, 238), (139, 171, 198), (167, 219, 255)),
    ),
}
