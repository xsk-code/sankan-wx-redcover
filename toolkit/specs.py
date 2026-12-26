"""
2026 WeChat Red Packet Cover Specifications & Pixel-Exact Geometry.
Based on public WeChat Red Packet Cover Open Platform specifications
and cover.weixin.qq.com upload validation geometry.
"""

from dataclasses import dataclass
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT_DIR / "assets"
GUIDES_DIR = ASSETS_DIR / "guides"


@dataclass(frozen=True)
class Rect:
    x: int
    y: int
    width: int
    height: int

    @property
    def right(self) -> int:
        return self.x + self.width

    @property
    def bottom(self) -> int:
        return self.y + self.height

    @property
    def draw_box(self) -> tuple[int, int, int, int]:
        """ImageDraw includes both endpoints, unlike crop and array slicing."""
        return (self.x, self.y, self.right - 1, self.bottom - 1)

    @property
    def box(self) -> tuple[int, int, int, int]:
        """Pillow (left, upper, right, lower) tuple."""
        return (self.x, self.y, self.right, self.bottom)


# ============================================================================
# 1. 封面图 (Cover Image — Required)
# ============================================================================
COVER_WIDTH = 957
COVER_HEIGHT = 1278
COVER_SIZE = (COVER_WIDTH, COVER_HEIGHT)
COVER_MAX_BYTES = 500 * 1024  # 500 KB (official limit)
COVER_SAFE_BYTES = 495_000    # conservative target below 500,000 bytes

# Safe zones inside 957 x 1278 Cover Image (calibrated pixel-exact against 2026 official PSD UI):
# Top WeChat avatar + nickname + greeting sits at y = 250..465 (19.6%~36.4%)
# Bottom red flap top curve starts around y = 1090..1120 (85.3%~87.6%)
# Golden circular "開" button center is at (478.5, 1257.6) with radius ~149px (top edge y = 1109, 86.8%)
COVER_TOP_OVERLAY = Rect(0, 0, 957, 468)
COVER_SAFE_SUBJECT = Rect(76, 468, 805, 620)
COVER_SAFE_TEXT_BAND = Rect(96, 250, 765, 218)
COVER_OPEN_BUTTON_CENTER = (478, 1258)
COVER_OPEN_BUTTON_RADIUS = 149
COVER_OPEN_BUTTON_ZONE = Rect(329, 1109, 298, 169)
COVER_BOTTOM_FLAP_ZONE = Rect(0, 1088, 957, 190)
COVER_HORIZONTAL_SAFE_INSET = 76  # ~8% of 957px; keeps discrete foreground motifs inside x=76..881


# ============================================================================
# 2. 封面挂件 (Cover Pendant — Optional, for Shaped / Out-of-Frame Red Packet)
# ============================================================================
COVER_PENDANT_WIDTH = 1053
COVER_PENDANT_HEIGHT = 1746
COVER_PENDANT_SIZE = (COVER_PENDANT_WIDTH, COVER_PENDANT_HEIGHT)
COVER_PENDANT_MAX_BYTES = 300 * 1024  # 300 KB static PNG
COVER_PENDANT_SAFE_BYTES = 295_000
COVER_PENDANT_OUTER_MARGIN_X = 12       # usable width 1029px: x=12..1041 (protrudes 36px past card edges 48 & 1005)
COVER_PENDANT_OUTER_MARGIN_TOP = 10
COVER_PENDANT_OUTER_MARGIN_BOTTOM = 12
COVER_PENDANT_MAX_ASPECT_DISTORTION = 1.15  # hard limit on non-uniform scale distortion for monolithic frames

# Exact alignment of Cover (957x1278) inside Cover Pendant (1053x1746) coordinate space:
# Left margin = 48px, Right margin = 48px (48 + 957 + 48 = 1053)
# Top margin above red packet = 114px; red packet card height = 1584px, bottom margin = 48px
COVER_IN_PENDANT_RECT = Rect(48, 114, 957, 1278)
REDPACKET_CARD_IN_PENDANT_RECT = Rect(48, 114, 957, 1584)

# STRICT FORBIDDEN CENTER BOX in Cover Pendant (1053x1746):
# Checked by WeChat frontend getImageData(96, 342, 861, 1308): alpha MUST be <= 1 (0)!
COVER_PENDANT_FORBIDDEN_RECT = Rect(96, 342, 861, 1308)


# ============================================================================
# 3. 气泡挂件 (Bubble Pendant — Optional, for Chat Message Bubble)
# ============================================================================
BUBBLE_PENDANT_WIDTH = 480
BUBBLE_PENDANT_HEIGHT = 384
BUBBLE_PENDANT_SIZE = (BUBBLE_PENDANT_WIDTH, BUBBLE_PENDANT_HEIGHT)
BUBBLE_PENDANT_MAX_BYTES = 300 * 1024  # 300 KB static PNG
BUBBLE_PENDANT_SAFE_BYTES = 295_000
BUBBLE_PENDANT_OUTER_MARGIN_X = 14
BUBBLE_PENDANT_OUTER_MARGIN_TOP = 4
BUBBLE_PENDANT_OUTER_MARGIN_BOTTOM = 4

# Chat bubble in real WeChat iOS template space is 750 x 264 (aspect 2.845:1) inside a 750 x 384 canvas:
BUBBLE_CANVAS_SIZE = (750, 384)
BUBBLE_BODY_IN_CANVAS = Rect(0, 60, 750, 264)
BUBBLE_PENDANT_IN_CANVAS = Rect(258, 0, 480, 384)

# STRICT FORBIDDEN MIDDLE BAND in Bubble Pendant (480x384):
# Top editable: y = 0..96 | Forbidden: y = 96..312 | Bottom editable: y = 312..384
BUBBLE_PENDANT_FORBIDDEN_RECT = Rect(0, 96, 480, 216)


# ============================================================================
# 4. 动态序列帧规范 (PNG Sequence Frames — Cover or Cover Pendant)
# ============================================================================
SEQ_FPS = 24
SEQ_MIN_FRAMES = 24   # 1.0s @ 24fps
SEQ_MAX_FRAMES = 72   # 3.0s @ 24fps
COVER_SEQ_MAX_ZIP_BYTES = 50 * 1024 * 1024          # 50 MB
COVER_PENDANT_SEQ_MAX_ZIP_BYTES = 20 * 1024 * 1024  # 20 MB


# ============================================================================
# 5. 动态视频与品牌规范 (MP4 Video & Brand Assets)
# ============================================================================
COVER_VIDEO_SPEC = {
    "min_duration": 1.0,
    "max_duration": 3.0,
    "max_fps": 30.0,
    "max_bitrate_kbps": 3000,
    "target_bitrate_kbps": 2400,
    "max_bytes": 20 * 1024 * 1024,  # 20 MB
    "codec": "h264",
    "pix_fmt": "yuv420p",
    "recommended_size": (1080, 1440),  # 3:4 even dimensions (< 4K)
    "audio_allowed": False,  # 拆红包页强制静音，保持纯无音轨 MP4 最稳妥
}

# Decimal units, including container overhead. Leave room under the platform caps.
HD_COVER_SIZE = (1440, 1920)
HD_COVER_FPS = 30
HD_COVER_TARGET_KBPS = 2900
HD_COVER_SAFE_BPS = 2_950_000
HD_SAFE_BYTES = {
    "cover_video": 19_000_000, "cover_seq": 49_000_000, "cover": 495_000,
    "cover_pendant_seq": 19_000_000, "cover_pendant": 297_000, "bubble_pendant": 297_000,
    "story_image": 297_000, "story_video": 9_900_000, "logo": 99_000, "proof": 99_000_000,
}

STORY_IMAGE_SIZE = (750, 1250)
STORY_IMAGE_MAX_BYTES = 300 * 1024
STORY_IMAGE_SAFE_BYTES = 295_000
STORY_HORIZONTAL_SAFE_INSET = 60  # 8% of 750px
STORY_VERTICAL_SAFE_INSET = 188   # 15% of 1250px

STORY_VIDEO_SPEC = {
    "max_duration": 15.0,
    "min_width": 720,
    "max_bitrate_kbps": 1600,
    "target_bitrate_kbps": 1350,
    "max_bytes": 10 * 1024 * 1024,  # 10 MB
    "codec": "h264",
    "pix_fmt": "yuv420p",
    "recommended_size": (750, 1250),
    "audio_codec": "aac",
    "audio_sample_rate": 44100,
    "audio_channels": 2,
    "audio_bitrate_kbps": 96,
    "audio_max_bitrate_kbps": 128,
}

LOGO_MAX_SIZE = (200, 200)
LOGO_MAX_BYTES = 100 * 1024
BRAND_NAME_MAX_CHARS = 8
STORY_DESC_MAX_CHARS = 40
STORY_MAX_ITEMS = 5
STORY_JUMP_TYPES = ("miniprogram", "channels", "official_account", "sticker")
