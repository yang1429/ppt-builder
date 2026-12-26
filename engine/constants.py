from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENGINE_DIR = ROOT / "engine"
TEMPLATES_DIR = ROOT / "templates"
ASSETS_DIR = ROOT / "assets"
FONT_DIR = ASSETS_DIR / "fonts"

PAGE_W = 13.333
PAGE_H = 7.5

# Verified with PowerPoint COM on 2026-11-24: a 20pt font with 140% line
# spacing advances 34pt per line, i.e. PowerPoint's single line height is 1.2em.
PPT_SINGLE_LINE_EM = 1.2

# Absorb font hinting and kerning error. CJK advance widths are exact, Latin
# kerning is not modelled by the additive width calculation.
SAFE_RATIO = 0.97

# Used only when no bold face is available for measurement.
BOLD_SYNTHETIC = 1.06

GEOMETRY_TOL = 0.01

SCHEMA_VERSION = "1.0"
MAX_SLIDES = 40

HEADLINE_MAX = 24
SUB_MAX = 30
POINT_MAX = 28
POINTS_MIN = 2
POINTS_MAX = 5
SOURCE_MAX = 60
NOTES_MAX = 400
# 封面底行的听众/讲解人/日期片段，三段用“ · ”拼接后要能放进 6in 的 meta 槽位
AUDIENCE_MAX = 30
PRESENTER_MAX = 20
DATE_MAX = 20

# 配图：content 页右侧图区，图片按比例缩放后居中放置，下方留一行图注
IMAGE_CAPTION_MAX = 40
IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg")
IMAGE_MIN_WIDTH_PX = 600

# 页眉标签（考点/易错/思考）与提示框正文
TAG_MAX = 6
TIP_MAX = 40
TIP_KINDS = ("exam", "warn", "idea")

SYSTEM_FONT_CANDIDATES = {
    "regular": [
        ("C:/Windows/Fonts/msyh.ttc", 0, "Microsoft YaHei"),
        ("C:/Windows/Fonts/simhei.ttf", 0, "SimHei"),
        ("/System/Library/Fonts/PingFang.ttc", 1, "PingFang SC"),
        ("/System/Library/Fonts/STHeiti Medium.ttc", 0, "Heiti SC"),
        ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 0, "Noto Sans CJK SC"),
        ("/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc", 0, "Noto Sans CJK SC"),
    ],
    "bold": [
        ("C:/Windows/Fonts/msyhbd.ttc", 0, "Microsoft YaHei"),
        ("/System/Library/Fonts/PingFang.ttc", 3, "PingFang SC"),
        ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 0, "Noto Sans CJK SC"),
        ("/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc", 0, "Noto Sans CJK SC"),
    ],
}