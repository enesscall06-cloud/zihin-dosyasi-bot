import argparse
import array
import asyncio
import json
import math
import os
import random
import re
import shutil
import subprocess
import time
import wave
from datetime import datetime, timedelta, timezone
from pathlib import Path

import edge_tts
import requests
from PIL import Image, ImageDraw, ImageEnhance, ImageFont

W, H, FPS = 1080, 1920, 30
TRT = timezone(timedelta(hours=3))
OUTPUT_DIR = Path("output")
SOLUTIONS_DIR = Path("solutions")
ASSETS_DIR = Path("assets")
FONTS_DIR = Path(".fonts")
STATE_PATH = Path("state.json")
MANIFEST_PATH = OUTPUT_DIR / "manifest.json"
RESAMPLE_LANCZOS = getattr(getattr(Image, "Resampling", Image), "LANCZOS")

IG_HANDLE = (os.environ.get("IG_HANDLE") or "zihindosyasi.ai").strip().lstrip("@")
GRAPH_VERSION = (os.environ.get("IG_GRAPH_VERSION") or "v22.0").strip()
IG_USER_ID = os.environ.get("IG_USER_ID", "").strip()
IG_ACCESS_TOKEN = os.environ.get("IG_ACCESS_TOKEN", "").strip()
PIXABAY_API_KEY = os.environ.get("PIXABAY_API_KEY", "").strip()
TG_BOT_TOKEN = os.environ.get("TG_BOT_TOKEN", "").strip()
TG_CHAT_ID = os.environ.get("TG_CHAT_ID", "").strip()
REPO_SLUG = (os.environ.get("REPO_SLUG") or os.environ.get("GITHUB_REPOSITORY") or "").strip()
TTS_VOICE = os.environ.get("TTS_VOICE") or "tr-TR-AhmetNeural"
TTS_RATE = os.environ.get("TTS_RATE") or "+18%"
DRY_RUN = os.environ.get("DRY_RUN", "false").strip().lower() == "true"
IMMEDIATE_STORY = os.environ.get("IMMEDIATE_STORY", "false").strip().lower() == "true"
# boss_only = sadece 21:30 ZOR/BOSS bölümünde cevap videoda gizlenir
# all = tüm oyunlarda cevap videoda gizlenir (Story'de açılır)
# none = tüm oyunlarda video sonunda cevap gösterilir
HIDE_SOLUTION_MODE = (os.environ.get("HIDE_SOLUTION_MODE") or "boss_only").strip().lower()

STORY_SLOTS = [(14, 30), (20, 30), (23, 30)]

PIXABAY_QUERIES = [
    "colorful neon abstract",
    "bright bokeh lights",
    "retro gaming neon",
    "glowing colorful particles",
    "city lights hyperlapse",
    "neon tunnel loop",
    "golden bokeh lights",
    "purple neon grid",
]

THEMES = [
    {
        "name": "cobalt",
        "bg1": (12, 22, 54),
        "bg2": (22, 46, 98),
        "panel": (14, 24, 54),
        "panel_border": (78, 148, 255),
        "accent": (255, 204, 0),
        "accent2": (0, 229, 255),
        "danger": (255, 68, 92),
        "ok": (0, 232, 142),
        "text": (255, 255, 255),
        "muted": (205, 220, 246),
        "grid_dot": (58, 96, 170),
    },
    {
        "name": "emerald",
        "bg1": (8, 34, 38),
        "bg2": (16, 66, 68),
        "panel": (10, 38, 42),
        "panel_border": (0, 236, 178),
        "accent": (255, 214, 10),
        "accent2": (0, 245, 204),
        "danger": (255, 82, 82),
        "ok": (46, 255, 152),
        "text": (255, 255, 255),
        "muted": (198, 234, 228),
        "grid_dot": (38, 118, 114),
    },
    {
        "name": "crimson",
        "bg1": (40, 12, 30),
        "bg2": (78, 22, 48),
        "panel": (44, 14, 34),
        "panel_border": (255, 92, 126),
        "accent": (255, 214, 10),
        "accent2": (255, 110, 140),
        "danger": (255, 59, 92),
        "ok": (0, 240, 154),
        "text": (255, 255, 255),
        "muted": (244, 212, 222),
        "grid_dot": (122, 46, 80),
    },
    {
        "name": "violet",
        "bg1": (24, 14, 54),
        "bg2": (52, 28, 104),
        "panel": (28, 16, 62),
        "panel_border": (182, 132, 255),
        "accent": (0, 245, 212),
        "accent2": (255, 160, 24),
        "danger": (255, 70, 110),
        "ok": (64, 255, 164),
        "text": (255, 255, 255),
        "muted": (222, 212, 246),
        "grid_dot": (90, 58, 158),
    },
]

OBJ_COLORS = {
    "KIRMIZI": (255, 66, 86),
    "SARI": (255, 206, 0),
    "TURKUAZ": (0, 224, 255),
    "YEŞİL": (0, 228, 130),
    "MOR": (196, 112, 255),
    "TURUNCU": (255, 132, 24),
}

FONT_URLS = {
    "display": "https://fonts.googleapis.com/css?family=Oswald:700&subset=latin,latin-ext",
    "bold": "https://fonts.googleapis.com/css?family=Montserrat:800&subset=latin,latin-ext",
    "reg": "https://fonts.googleapis.com/css?family=Montserrat:600&subset=latin,latin-ext",
}
FONT_PATH_CACHE: dict[str, str] = {}
FONT_OBJ_CACHE: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}
SPRITE_CACHE: dict[tuple, Image.Image] = {}


def tr_upper(text: str) -> str:
    return text.replace("i", "İ").replace("ı", "I").upper()


def tr_lower(text: str) -> str:
    return text.replace("İ", "i").replace("I", "ı").lower()


def _rgba(col: tuple, alpha: int = 255) -> tuple[int, int, int, int]:
    return (col[0], col[1], col[2], alpha)


def next_story_label(now_trt: datetime) -> str:
    for h, m in STORY_SLOTS:
        cand = now_trt.replace(hour=h, minute=m, second=0, microsecond=0)
        if cand > now_trt + timedelta(minutes=15):
            return f"{h:02d}:{m:02d}"
    return "14:30"


def load_state() -> dict:
    defaults = {
        "episode": 5,
        "query_idx": 0,
        "used_video_ids": [],
        "used_local_assets": [],
        "recent_games": [],
        "recent_variants": [],
        "pending_solution": None,
        "history": [],
    }
    if not STATE_PATH.exists():
        return defaults
    try:
        with STATE_PATH.open("r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return defaults
        for k, v in defaults.items():
            data.setdefault(k, v)
        return data
    except Exception:
        return defaults


def save_state(state: dict) -> None:
    with STATE_PATH.open("w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def notify_telegram(text: str) -> None:
    if not TG_BOT_TOKEN or not TG_CHAT_ID:
        return
    try:
        requests.post(
            f"https://api.telegram.org/bot{TG_BOT_TOKEN}/sendMessage",
            json={"chat_id": TG_CHAT_ID, "text": text[:3900]},
            timeout=15,
        )
    except Exception as exc:
        print(f"[WARN] Telegram bildirimi gönderilemedi: {exc}")


# ---------------- FONT YÖNETİMİ ----------------

def _font_supports_turkish(font_path: Path) -> bool:
    try:
        font = ImageFont.truetype(str(font_path), 48)
        missing_mask = font.getmask("\u0378")
        missing_bytes, missing_size = bytes(missing_mask), missing_mask.size
        for ch in "ğüşiöçİĞÜŞÖÇAZaz09":
            m = font.getmask(ch)
            if m.size == missing_size and bytes(m) == missing_bytes:
                return False
        return True
    except Exception:
        return False


def _download_google_font(kind: str, css_url: str) -> str | None:
    FONTS_DIR.mkdir(parents=True, exist_ok=True)
    dest = FONTS_DIR / f"{kind}.ttf"
    if dest.exists() and dest.stat().st_size > 25_000 and _font_supports_turkish(dest):
        return str(dest)
    try:
        r = requests.get(css_url, timeout=15)
        if r.status_code != 200:
            return None
        matches = re.findall(r"url\((https://[^)'\"]+\.ttf)\)", r.text)
        if not matches:
            return None
        fr = requests.get(matches[-1], timeout=20)
        data = fr.content
        if fr.status_code != 200 or len(data) < 25_000:
            return None
        if data[:4] not in (b"\x00\x01\x00\x00", b"OTTO", b"true"):
            return None
        dest.write_bytes(data)
        if _font_supports_turkish(dest):
            return str(dest)
        dest.unlink(missing_ok=True)
    except Exception as exc:
        print(f"[WARN] Google Font indirilemedi ({kind}): {exc}")
    return None


def find_font(kind: str = "bold") -> str:
    if kind in FONT_PATH_CACHE:
        return FONT_PATH_CACHE[kind]
    if kind in FONT_URLS:
        dl = _download_google_font(kind, FONT_URLS[kind])
        if dl:
            FONT_PATH_CACHE[kind] = dl
            return dl
    fallbacks = {
        "display": [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "C:/Windows/Fonts/impact.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
        ],
        "bold": [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
        ],
        "reg": [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "C:/Windows/Fonts/arial.ttf",
        ],
    }
    for p in fallbacks.get(kind, fallbacks["bold"]):
        if Path(p).exists():
            FONT_PATH_CACHE[kind] = p
            return p
    raise FileNotFoundError("Türkçe destekli TTF font bulunamadı.")


def load_font(size: int, kind: str = "bold") -> ImageFont.FreeTypeFont:
    key = (kind, size)
    if key not in FONT_OBJ_CACHE:
        FONT_OBJ_CACHE[key] = ImageFont.truetype(find_font(kind), size=size)
    return FONT_OBJ_CACHE[key]


# ---------------- VİDEO KAYNAĞI: PIXABAY API + ASSETS YEDEĞİ ----------------

def probe_video_ok(path: Path) -> bool:
    if not path.exists() or path.stat().st_size < 50_000:
        return False
    try:
        out = subprocess.check_output(
            [
                "ffprobe", "-v", "error",
                "-select_streams", "v:0",
                "-show_entries", "stream=width,height",
                "-of", "csv=p=0:s=x",
                str(path),
            ],
            text=True,
            timeout=15,
        ).strip()
        return "x" in out
    except Exception:
        return False


def _pick_pixabay_stream(videos: dict, prefer_vertical: bool = True) -> dict | None:
    order = ("large", "medium", "small", "tiny")
    candidates = []
    for key in order:
        info = videos.get(key)
        if not isinstance(info, dict) or not info.get("url"):
            continue
        vw = int(info.get("width") or 0)
        vh = int(info.get("height") or 0)
        if max(vw, vh) < 480:
            continue
        is_vert = vh > vw
        if prefer_vertical and not is_vert:
            continue
        candidates.append((vw * vh, info))
    if not candidates:
        return None
    ideal = [c for c in candidates if c[0] <= 2_600_000]
    chosen = max(ideal, key=lambda x: x[0]) if ideal else min(candidates, key=lambda x: x[0])
    return chosen[1]


def fetch_pixabay_video(state: dict, out_path: Path) -> tuple[Path | None, str, int]:
    if not PIXABAY_API_KEY:
        print("[VIDEO] PIXABAY_API_KEY tanımlı değil; assets/ yedeği aranıyor.")
        return None, "", int(state.get("query_idx", 0))

    used_ids = {str(x) for x in state.get("used_video_ids", [])}
    q_idx = int(state.get("query_idx", 0))
    n_q = len(PIXABAY_QUERIES)

    for offset in range(min(5, n_q)):
        cur_idx = (q_idx + offset) % n_q
        query = PIXABAY_QUERIES[cur_idx]
        try:
            resp = requests.get(
                "https://pixabay.com/api/videos/",
                params={
                    "key": PIXABAY_API_KEY,
                    "q": query,
                    "video_type": "all",
                    "per_page": 25,
                    "safesearch": "true",
                },
                timeout=20,
            )
            if resp.status_code != 200:
                print(f"[WARN] Pixabay HTTP {resp.status_code} ({query})")
                continue
            hits = resp.json().get("hits") or []
        except Exception as exc:
            print(f"[WARN] Pixabay sorgu hatası ({query}): {exc}")
            continue

        ordered_candidates = []
        for prefer_vert in (True, False):
            for hit in hits:
                vid = str(hit.get("id", ""))
                dur = int(hit.get("duration") or 0)
                if not vid or vid in used_ids or dur < 5:
                    continue
                stream = _pick_pixabay_stream(hit.get("videos") or {}, prefer_vertical=prefer_vert)
                if stream:
                    ordered_candidates.append((vid, stream["url"], prefer_vert, stream.get("width"), stream.get("height")))
            if ordered_candidates:
                break

        for vid, vurl, is_vert, vw, vh in ordered_candidates[:4]:
            try:
                with requests.get(vurl, stream=True, timeout=45) as dr:
                    if dr.status_code != 200:
                        continue
                    with out_path.open("wb") as fp:
                        for chunk in dr.iter_content(chunk_size=128 * 1024):
                            if chunk:
                                fp.write(chunk)
                if probe_video_ok(out_path):
                    orient = "dikey" if is_vert else "yatay->crop"
                    print(f"[VIDEO OK] Pixabay id={vid} | q='{query}' | {vw}x{vh} ({orient})")
                    return out_path, vid, (cur_idx + 1) % n_q
                out_path.unlink(missing_ok=True)
            except Exception as exc:
                print(f"[WARN] Pixabay indirme hatası (id={vid}): {exc}")
                out_path.unlink(missing_ok=True)

    print("[VIDEO] Pixabay'dan uygun yeni video bulunamadı; assets/ yedeği aranıyor.")
    return None, "", (q_idx + 1) % n_q


def pick_local_asset(state: dict, out_path: Path) -> tuple[Path | None, str]:
    candidates: list[Path] = []
    for preferred in ("fun_bg.mp4", "luxury_desk.mp4"):
        p = ASSETS_DIR / preferred
        if p.exists():
            candidates.append(p)
    if ASSETS_DIR.exists():
        for ext in ("*.mp4", "*.mov", "*.MP4", "*.MOV"):
            for p in sorted(ASSETS_DIR.glob(ext)):
                if p not in candidates:
                    candidates.append(p)
    if not candidates:
        print("[VIDEO] assets/ klasöründe yerel video yok; keskin yedek tema kullanılacak.")
        return None, ""

    recent = set(state.get("used_local_assets", [])[-max(0, len(candidates) - 1):])
    fresh = [p for p in candidates if p.name not in recent] or candidates
    chosen = fresh[0]
    shutil.copy2(chosen, out_path)
    if probe_video_ok(out_path):
        print(f"[VIDEO OK] Yerel asset seçildi: {chosen.name}")
        return out_path, chosen.name
    out_path.unlink(missing_ok=True)
    return None, ""


def extract_bg_frame(video_path: Path, out_jpg: Path) -> Image.Image | None:
    """Video arka plandan keskin (BLURSUZ) bir kare çıkarır — kapak ve çözüm Story için."""
    for ss in ("1.0", "0.2"):
        try:
            subprocess.run(
                [
                    "ffmpeg", "-y",
                    "-ss", ss,
                    "-i", str(video_path),
                    "-frames:v", "1",
                    "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1",
                    "-q:v", "2",
                    str(out_jpg),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            if out_jpg.exists() and out_jpg.stat().st_size > 10_000:
                img = Image.open(out_jpg).convert("RGB")
                img = ImageEnhance.Brightness(img).enhance(0.68)
                img = ImageEnhance.Color(img).enhance(1.16)
                img = ImageEnhance.Contrast(img).enhance(1.06)
                return img
        except Exception:
            continue
    return None


# ---------------- TEMEL ÇİZİM YARDIMCILARI ----------------

def ease_in_out_cubic(p: float) -> float:
    p = max(0.0, min(1.0, p))
    return 4 * p * p * p if p < 0.5 else 1 - pow(-2 * p + 2, 3) / 2


def ease_out_back(p: float) -> float:
    p = max(0.0, min(1.0, p))
    c1 = 1.70158
    c3 = c1 + 1
    return 1 + c3 * pow(p - 1, 3) + c1 * pow(p - 1, 2)


def draw_sharp_bg(theme: dict, episode: int) -> Image.Image:
    c1, c2 = theme["bg1"], theme["bg2"]
    img = Image.new("RGB", (W, H), c1)
    draw = ImageDraw.Draw(img)
    for y in range(0, H, 2):
        t = y / max(1, H - 1)
        r = int(c1[0] + (c2[0] - c1[0]) * t)
        g = int(c1[1] + (c2[1] - c1[1]) * t)
        b = int(c1[2] + (c2[2] - c1[2]) * t)
        draw.rectangle([0, y, W, y + 2], fill=(r, g, b))
    dot_col = theme["grid_dot"]
    for gy in range(40, H, 64):
        for gx in range(36, W, 64):
            draw.ellipse([gx - 2, gy - 2, gx + 2, gy + 2], fill=dot_col)
    ac, ac2 = theme["accent"], theme["accent2"]
    draw.polygon([(0, 0), (320, 0), (0, 260)], fill=(ac[0] // 5 + c1[0], ac[1] // 5 + c1[1], ac[2] // 5 + c1[2]))
    draw.polygon([(W, H), (W - 340, H), (W, H - 280)], fill=(ac2[0] // 5 + c2[0], ac2[1] // 5 + c2[1], ac2[2] // 5 + c2[2]))
    draw.line([(0, 260), (320, 0)], fill=ac, width=5)
    draw.line([(W - 340, H), (W, H - 280)], fill=ac2, width=5)
    return img


def new_frame_canvas(theme: dict, episode: int, use_video_bg: bool) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    if use_video_bg:
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    else:
        img = draw_sharp_bg(theme, episode).convert("RGBA")
    return img, ImageDraw.Draw(img, "RGBA")


def new_static_canvas(theme: dict, episode: int, bg_frame: Image.Image | None) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    if bg_frame is not None:
        img = bg_frame.convert("RGBA")
        veil = Image.new("RGBA", (W, H), (8, 12, 24, 92))
        img = Image.alpha_composite(img, veil)
    else:
        img = draw_sharp_bg(theme, episode).convert("RGBA")
    return img, ImageDraw.Draw(img, "RGBA")


def draw_frame_corners(draw: ImageDraw.ImageDraw, color: tuple) -> None:
    margin, ln = 34, 58
    col = _rgba(color, 235)
    for x0, y0, dx, dy in [
        (margin, margin, 1, 1),
        (W - margin, margin, -1, 1),
        (margin, H - margin, 1, -1),
        (W - margin, H - margin, -1, -1),
    ]:
        draw.line([(x0, y0), (x0 + dx * ln, y0)], fill=col, width=5)
        draw.line([(x0, y0), (x0, y0 + dy * ln)], fill=col, width=5)


def draw_centered_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    y_center: float,
    font_size: int,
    font_kind: str,
    fill: tuple,
    max_width: int = 920,
    x_center: float = W / 2,
    stroke_w: int = 0,
    stroke_fill: tuple = (8, 10, 20),
    shadow: tuple[int, int] | None = None,
) -> tuple[int, int, int, int]:
    cur = font_size
    while True:
        font = load_font(cur, font_kind)
        bbox = draw.textbbox((0, 0), text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        if tw <= max_width or cur <= 18:
            break
        cur -= 2
    tx = x_center - tw / 2 - bbox[0]
    ty = y_center - th / 2 - bbox[1]
    if shadow:
        draw.text(
            (tx + shadow[0], ty + shadow[1]),
            text,
            font=font,
            fill=(0, 0, 0, 210),
            stroke_width=stroke_w,
            stroke_fill=(0, 0, 0, 180),
        )
    draw.text(
        (tx, ty),
        text,
        font=font,
        fill=_rgba(fill, 255) if len(fill) == 3 else fill,
        stroke_width=stroke_w,
        stroke_fill=_rgba(stroke_fill, 245) if len(stroke_fill) == 3 else stroke_fill,
    )
    return (int(x_center - tw / 2), int(y_center - th / 2), int(x_center + tw / 2), int(y_center + th / 2))


def draw_pill(
    draw: ImageDraw.ImageDraw,
    text: str,
    y_center: int,
    font_size: int,
    bg: tuple,
    fg: tuple,
    x_center: int = W // 2,
    pad_x: int = 34,
    pad_y: int = 16,
    radius: int = 18,
    outline: tuple | None = None,
    outline_w: int = 0,
    max_width: int = 860,
    font_kind: str = "display",
) -> tuple[int, int, int, int]:
    cur = font_size
    while True:
        font = load_font(cur, font_kind)
        bbox = draw.textbbox((0, 0), text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        if tw + pad_x * 2 <= max_width or cur <= 16:
            break
        cur -= 2
    pw, ph = tw + pad_x * 2, th + pad_y * 2
    x1, y1 = int(x_center - pw / 2), int(y_center - ph / 2)
    x2, y2 = x1 + pw, y1 + ph
    draw.rounded_rectangle(
        [x1, y1, x2, y2],
        radius=radius,
        fill=_rgba(bg, 255) if len(bg) == 3 else bg,
        outline=(_rgba(outline, 255) if len(outline) == 3 else outline) if outline else None,
        width=outline_w,
    )
    draw.text(
        (x1 + pad_x - bbox[0], y1 + pad_y - bbox[1]),
        text,
        font=font,
        fill=_rgba(fg, 255) if len(fg) == 3 else fg,
    )
    return (x1, y1, x2, y2)


def draw_header(draw: ImageDraw.ImageDraw, theme: dict, badge_text: str, episode: int, title_text: str, sub_text: str = "") -> None:
    draw_frame_corners(draw, theme["accent"])
    draw_pill(draw, f"BÖLÜM #{episode:02d}", y_center=212, x_center=205, font_size=30, bg=_rgba(theme["panel"], 225), fg=theme["muted"], outline=theme["panel_border"], outline_w=3, pad_x=26, pad_y=12, radius=14)
    draw_pill(draw, tr_upper(badge_text), y_center=212, x_center=795, font_size=30, bg=theme["accent"], fg=(12, 14, 24), pad_x=28, pad_y=12, radius=14)
    draw_centered_text(draw, tr_upper(title_text), y_center=326, font_size=76, font_kind="display", fill=theme["text"], max_width=920, stroke_w=5, stroke_fill=(6, 8, 18), shadow=(0, 6))
    if sub_text:
        draw_centered_text(draw, sub_text, y_center=406, font_size=34, font_kind="bold", fill=theme["accent2"], max_width=920, stroke_w=3, stroke_fill=(6, 8, 18))


def draw_footer(draw: ImageDraw.ImageDraw, theme: dict, hint_text: str = "", progress: float | None = None) -> None:
    if progress is not None:
        bx1, bx2, by = 92, W - 92, 1412
        draw.rounded_rectangle([bx1, by, bx2, by + 22], radius=11, fill=(255, 255, 255, 245))
        draw.rounded_rectangle([bx1 + 3, by + 3, bx2 - 3, by + 19], radius=8, fill=_rgba(theme["bg1"], 230))
        fill_w = max(14, int((bx2 - bx1 - 6) * max(0.0, min(1.0, progress))))
        bar_col = theme["danger"] if progress < 0.30 else theme["accent"]
        draw.rounded_rectangle([bx1 + 3, by + 3, bx1 + 3 + fill_w, by + 19], radius=8, fill=_rgba(bar_col, 255))
    if hint_text:
        draw_centered_text(draw, hint_text, y_center=1490, font_size=34, font_kind="bold", fill=theme["text"], max_width=920, stroke_w=3, stroke_fill=(6, 8, 18), shadow=(0, 3))
    draw_centered_text(draw, f"@{IG_HANDLE}", y_center=1568, font_size=32, font_kind="bold", fill=theme["accent"], max_width=500, stroke_w=3, stroke_fill=(6, 8, 18))


# ---------------- 2X SUPERSAMPLED VEKTÖR OYUN NESNELERİ ----------------

def _new_hi(size: int) -> tuple[Image.Image, ImageDraw.ImageDraw, int]:
    s = size * 2
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    return img, ImageDraw.Draw(img), s


def _finish_hi(img: Image.Image, size: int) -> Image.Image:
    return img.resize((size, size), RESAMPLE_LANCZOS)


def get_sprite(kind: str, size: int, color: tuple[int, int, int], variant: str = "normal", accent: tuple[int, int, int] = (255, 255, 255)) -> Image.Image:
    key = (kind, size, color, variant, accent)
    if key in SPRITE_CACHE:
        return SPRITE_CACHE[key]

    img, d, s = _new_hi(size)
    u = s / 100.0
    dark = (14, 18, 28, 255)
    c = (*color, 255)
    a = (*accent, 255)

    if kind == "car":
        if variant != "no_spoiler":
            d.polygon([(12 * u, 50 * u), (7 * u, 37 * u), (22 * u, 42 * u), (22 * u, 52 * u)], fill=a, outline=dark)
        body = [(8 * u, 68 * u), (8 * u, 52 * u), (22 * u, 48 * u), (38 * u, 30 * u), (66 * u, 30 * u), (84 * u, 49 * u), (94 * u, 54 * u), (94 * u, 68 * u)]
        d.polygon(body, fill=c, outline=dark)
        d.line(body + [body[0]], fill=dark, width=max(2, int(2.6 * u)))
        win = [(30 * u, 48 * u), (41 * u, 35 * u), (63 * u, 35 * u), (75 * u, 48 * u)]
        d.polygon(win, fill=(140, 224, 255, 255))
        d.line([(45 * u, 36 * u), (41 * u, 47 * u)], fill=(255, 255, 255, 220), width=max(2, int(2.5 * u)))
        d.line([(56 * u, 35 * u), (56 * u, 48 * u)], fill=dark, width=max(2, int(2.4 * u)))
        d.rounded_rectangle([16 * u, 55 * u, 84 * u, 60 * u], radius=int(2 * u), fill=a)
        d.rounded_rectangle([85 * u, 52 * u, 94 * u, 59 * u], radius=int(2 * u), fill=(255, 240, 120, 255))
        d.rounded_rectangle([8 * u, 52 * u, 15 * u, 59 * u], radius=int(2 * u), fill=(255, 45, 70, 255))
        for wx in (28 * u, 74 * u):
            r = 12.5 * u
            d.ellipse([wx - r, 68 * u - r, wx + r, 68 * u + r], fill=(22, 24, 34, 255), outline=dark, width=max(2, int(2 * u)))
            r2 = 6.5 * u
            d.ellipse([wx - r2, 68 * u - r2, wx + r2, 68 * u + r2], fill=(225, 232, 244, 255))
            d.ellipse([wx - 2.6 * u, 68 * u - 2.6 * u, wx + 2.6 * u, 68 * u + 2.6 * u], fill=c)
        out = _finish_hi(img, size)
        if variant == "flip":
            out = out.transpose(Image.FLIP_LEFT_RIGHT)

    elif kind == "robot":
        d.rounded_rectangle([8 * u, 44 * u, 20 * u, 70 * u], radius=int(5 * u), fill=a, outline=dark, width=int(2 * u))
        d.rounded_rectangle([80 * u, 44 * u, 92 * u, 70 * u], radius=int(5 * u), fill=a, outline=dark, width=int(2 * u))
        if variant != "no_antenna":
            d.line([(50 * u, 28 * u), (50 * u, 14 * u)], fill=dark, width=max(3, int(3.2 * u)))
            d.ellipse([42 * u, 6 * u, 58 * u, 20 * u], fill=a, outline=dark, width=int(2 * u))
        d.rounded_rectangle([18 * u, 26 * u, 82 * u, 86 * u], radius=int(18 * u), fill=c, outline=dark, width=int(3 * u))
        d.rounded_rectangle([26 * u, 38 * u, 74 * u, 68 * u], radius=int(10 * u), fill=(18, 22, 38, 255))
        if variant == "wink":
            d.ellipse([34 * u, 46 * u, 46 * u, 58 * u], fill=(0, 240, 255, 255))
            d.line([(54 * u, 53 * u), (67 * u, 53 * u)], fill=(0, 240, 255, 255), width=max(3, int(4.2 * u)))
        elif variant == "angry":
            d.polygon([(33 * u, 47 * u), (46 * u, 53 * u), (34 * u, 58 * u)], fill=(255, 80, 96, 255))
            d.polygon([(67 * u, 47 * u), (54 * u, 53 * u), (66 * u, 58 * u)], fill=(255, 80, 96, 255))
        else:
            d.ellipse([34 * u, 46 * u, 46 * u, 58 * u], fill=(0, 240, 255, 255))
            d.ellipse([54 * u, 46 * u, 66 * u, 58 * u], fill=(0, 240, 255, 255))
        if variant == "angry":
            d.line([(40 * u, 76 * u), (60 * u, 76 * u)], fill=dark, width=max(3, int(3.5 * u)))
        else:
            d.arc([38 * u, 64 * u, 62 * u, 80 * u], start=15, end=165, fill=dark, width=max(3, int(3.5 * u)))
        out = _finish_hi(img, size)

    elif kind == "diamond":
        light = tuple(min(255, ch + 65) for ch in color) + (255,)
        deep = tuple(max(0, ch - 58) for ch in color) + (255,)
        d.polygon([(26 * u, 18 * u), (74 * u, 18 * u), (90 * u, 42 * u), (10 * u, 42 * u)], fill=light, outline=dark)
        d.polygon([(10 * u, 42 * u), (90 * u, 42 * u), (50 * u, 88 * u)], fill=c, outline=dark)
        d.polygon([(30 * u, 42 * u), (70 * u, 42 * u), (50 * u, 88 * u)], fill=deep)
        d.polygon([(26 * u, 18 * u), (50 * u, 18 * u), (30 * u, 42 * u), (10 * u, 42 * u)], fill=(255, 255, 255, 95))
        pts = [(26 * u, 18 * u), (74 * u, 18 * u), (90 * u, 42 * u), (50 * u, 88 * u), (10 * u, 42 * u), (26 * u, 18 * u)]
        d.line(pts, fill=dark, width=max(2, int(2.6 * u)))
        d.line([(10 * u, 42 * u), (90 * u, 42 * u)], fill=dark, width=max(2, int(2.2 * u)))
        d.line([(72 * u, 12 * u), (72 * u, 30 * u)], fill=(255, 255, 255, 255), width=max(2, int(2.6 * u)))
        d.line([(63 * u, 21 * u), (81 * u, 21 * u)], fill=(255, 255, 255, 255), width=max(2, int(2.6 * u)))
        out = _finish_hi(img, size)
        if variant == "tilt":
            out = out.rotate(18, resample=RESAMPLE_LANCZOS)

    elif kind == "rocket":
        if variant != "no_flame":
            d.polygon([(40 * u, 76 * u), (60 * u, 76 * u), (50 * u, 95 * u)], fill=(255, 195, 0, 255))
            d.polygon([(44 * u, 76 * u), (56 * u, 76 * u), (50 * u, 88 * u)], fill=(255, 70, 50, 255))
        d.polygon([(34 * u, 54 * u), (16 * u, 74 * u), (34 * u, 70 * u)], fill=a, outline=dark)
        d.polygon([(66 * u, 54 * u), (84 * u, 74 * u), (66 * u, 70 * u)], fill=a, outline=dark)
        d.polygon([(50 * u, 8 * u), (68 * u, 32 * u), (66 * u, 74 * u), (34 * u, 74 * u), (32 * u, 32 * u)], fill=c, outline=dark)
        d.polygon([(50 * u, 8 * u), (64 * u, 27 * u), (36 * u, 27 * u)], fill=a)
        d.ellipse([39 * u, 34 * u, 61 * u, 56 * u], fill=(135, 225, 255, 255), outline=dark, width=max(2, int(2.8 * u)))
        d.ellipse([43 * u, 38 * u, 50 * u, 45 * u], fill=(255, 255, 255, 220))
        d.line([(50 * u, 8 * u), (68 * u, 32 * u), (66 * u, 74 * u), (34 * u, 74 * u), (32 * u, 32 * u), (50 * u, 8 * u)], fill=dark, width=max(2, int(2.6 * u)))
        out = _finish_hi(img, size)

    elif kind == "padlock":
        if variant == "open":
            d.arc([34 * u, 8 * u, 80 * u, 54 * u], start=180, end=355, fill=(224, 232, 244, 255), width=max(6, int(10 * u)))
            d.line([(38 * u, 31 * u), (38 * u, 46 * u)], fill=(224, 232, 244, 255), width=max(6, int(10 * u)))
        else:
            d.arc([28 * u, 12 * u, 72 * u, 56 * u], start=180, end=360, fill=(224, 232, 244, 255), width=max(6, int(10 * u)))
            d.line([(32 * u, 34 * u), (32 * u, 50 * u)], fill=(224, 232, 244, 255), width=max(6, int(10 * u)))
            d.line([(68 * u, 34 * u), (68 * u, 50 * u)], fill=(224, 232, 244, 255), width=max(6, int(10 * u)))
        d.rounded_rectangle([18 * u, 42 * u, 82 * u, 90 * u], radius=int(10 * u), fill=c, outline=dark, width=max(2, int(2.8 * u)))
        d.rounded_rectangle([24 * u, 48 * u, 34 * u, 82 * u], radius=int(4 * u), fill=(255, 255, 255, 70))
        d.ellipse([43 * u, 56 * u, 57 * u, 70 * u], fill=dark)
        d.polygon([(46 * u, 65 * u), (54 * u, 65 * u), (56 * u, 80 * u), (44 * u, 80 * u)], fill=dark)
        out = _finish_hi(img, size)

    elif kind == "clock":
        hour, minute = 3, 0
        if variant.startswith("t_"):
            parts = variant.split("_")
            hour, minute = int(parts[1]), int(parts[2])
        d.ellipse([10 * u, 10 * u, 90 * u, 90 * u], fill=c, outline=dark, width=max(2, int(2.6 * u)))
        d.ellipse([19 * u, 19 * u, 81 * u, 81 * u], fill=(248, 250, 255, 255))
        for i in range(12):
            ang = math.radians(i * 30 - 90)
            r1 = 24 * u if i % 3 == 0 else 27 * u
            r2 = 30 * u
            w_t = max(2, int((3.2 if i % 3 == 0 else 1.8) * u))
            d.line([(50 * u + r1 * math.cos(ang), 50 * u + r1 * math.sin(ang)), (50 * u + r2 * math.cos(ang), 50 * u + r2 * math.sin(ang))], fill=dark, width=w_t)
        h_ang = math.radians((hour % 12 + minute / 60.0) * 30 - 90)
        m_ang = math.radians(minute * 6 - 90)
        d.line([(50 * u, 50 * u), (50 * u + 16 * u * math.cos(h_ang), 50 * u + 16 * u * math.sin(h_ang))], fill=dark, width=max(4, int(5 * u)))
        d.line([(50 * u, 50 * u), (50 * u + 23 * u * math.cos(m_ang), 50 * u + 23 * u * math.sin(m_ang))], fill=(230, 46, 70, 255), width=max(3, int(3.4 * u)))
        d.ellipse([45 * u, 45 * u, 55 * u, 55 * u], fill=dark)
        out = _finish_hi(img, size)

    elif kind == "arrow":
        d.polygon([(14 * u, 37 * u), (56 * u, 37 * u), (56 * u, 16 * u), (90 * u, 50 * u), (56 * u, 84 * u), (56 * u, 63 * u), (14 * u, 63 * u)], fill=c, outline=dark)
        d.line([(14 * u, 37 * u), (56 * u, 37 * u), (56 * u, 16 * u), (90 * u, 50 * u), (56 * u, 84 * u), (56 * u, 63 * u), (14 * u, 63 * u), (14 * u, 37 * u)], fill=dark, width=max(2, int(2.6 * u)))
        out = _finish_hi(img, size)
        if variant.startswith("a_"):
            ang = int(variant.split("_")[1])
            out = out.rotate(ang, resample=RESAMPLE_LANCZOS)

    elif kind == "crown":
        pts = [(14 * u, 74 * u), (10 * u, 30 * u), (32 * u, 50 * u), (50 * u, 20 * u), (68 * u, 50 * u), (90 * u, 30 * u), (86 * u, 74 * u)]
        d.polygon(pts, fill=c, outline=dark)
        d.line(pts + [pts[0]], fill=dark, width=max(2, int(2.6 * u)))
        d.rounded_rectangle([14 * u, 68 * u, 86 * u, 82 * u], radius=int(4 * u), fill=c, outline=dark, width=max(2, int(2.4 * u)))
        for ox, oy in ((10 * u, 28 * u), (50 * u, 18 * u), (90 * u, 28 * u)):
            d.ellipse([ox - 5.5 * u, oy - 5.5 * u, ox + 5.5 * u, oy + 5.5 * u], fill=a, outline=dark, width=int(2 * u))
        if variant != "missing_jewel":
            d.ellipse([44 * u, 56 * u, 56 * u, 68 * u], fill=(255, 50, 90, 255), outline=dark, width=int(1.6 * u))
        d.ellipse([24 * u, 71 * u, 34 * u, 79 * u], fill=(0, 224, 255, 255))
        d.ellipse([66 * u, 71 * u, 76 * u, 79 * u], fill=(0, 224, 255, 255))
        out = _finish_hi(img, size)

    elif kind == "key":
        d.rounded_rectangle([38 * u, 44 * u, 90 * u, 56 * u], radius=int(3 * u), fill=c, outline=dark, width=int(2.2 * u))
        teeth_x = [60, 72, 84] if variant == "t3" else [64, 80]
        for tx in teeth_x:
            d.rounded_rectangle([(tx - 4) * u, 54 * u, (tx + 4) * u, 72 * u], radius=int(2 * u), fill=c, outline=dark, width=int(2.0 * u))
        d.ellipse([8 * u, 30 * u, 46 * u, 68 * u], fill=c, outline=dark, width=int(2.6 * u))
        d.ellipse([19 * u, 41 * u, 35 * u, 57 * u], fill=(0, 0, 0, 0), outline=dark, width=int(2.4 * u))
        out = _finish_hi(img, size)
        if variant == "flip":
            out = out.transpose(Image.FLIP_TOP_BOTTOM)

    elif kind == "star":
        n_pts = 6 if variant == "p6" else 5
        pts = []
        for i in range(n_pts * 2):
            ang = math.radians(i * (180 / n_pts) - 90)
            rad = (42 if i % 2 == 0 else 19) * u
            pts.append((50 * u + rad * math.cos(ang), 50 * u + rad * math.sin(ang)))
        d.polygon(pts, fill=c, outline=dark)
        d.line(pts + [pts[0]], fill=dark, width=max(2, int(2.6 * u)))
        d.ellipse([44 * u, 44 * u, 56 * u, 56 * u], fill=(255, 255, 255, 90))
        out = _finish_hi(img, size)

    elif kind == "cup":
        body = [(22 * u, 16 * u), (78 * u, 16 * u), (90 * u, 84 * u), (10 * u, 84 * u)]
        d.polygon(body, fill=c, outline=dark)
        d.polygon([(26 * u, 18 * u), (38 * u, 18 * u), (29 * u, 82 * u), (16 * u, 82 * u)], fill=(255, 255, 255, 78))
        d.polygon([(66 * u, 18 * u), (78 * u, 18 * u), (89 * u, 82 * u), (74 * u, 82 * u)], fill=(0, 0, 0, 72))
        d.line(body + [body[0]], fill=dark, width=max(2, int(2.8 * u)))
        d.rounded_rectangle([18 * u, 10 * u, 82 * u, 22 * u], radius=int(6 * u), fill=a, outline=dark, width=int(2.4 * u))
        d.rounded_rectangle([6 * u, 80 * u, 94 * u, 92 * u], radius=int(6 * u), fill=a, outline=dark, width=int(2.4 * u))
        if variant.startswith("n_"):
            num = variant.split("_")[1]
            d.ellipse([32 * u, 34 * u, 68 * u, 70 * u], fill=(12, 16, 28, 255), outline=(255, 255, 255, 255), width=max(3, int(3.0 * u)))
            nf = load_font(int(26 * u), "display")
            nb = d.textbbox((0, 0), num, font=nf)
            d.text((50 * u - (nb[2] - nb[0]) / 2 - nb[0], 52 * u - (nb[3] - nb[1]) / 2 - nb[1]), num, font=nf, fill=(255, 214, 10, 255))
        out = _finish_hi(img, size)

    else:
        d.ellipse([12 * u, 12 * u, 88 * u, 88 * u], fill=c, outline=dark, width=int(2.6 * u))
        out = _finish_hi(img, size)

    SPRITE_CACHE[key] = out
    return out


def paste_center(canvas: Image.Image, sprite: Image.Image, cx: float, cy: float, alpha: float = 1.0) -> None:
    if alpha <= 0.01:
        return
    sp = sprite
    if alpha < 0.99:
        sp = sprite.copy()
        a_ch = sp.getchannel("A").point(lambda p: int(p * alpha))
        sp.putalpha(a_ch)
    x = int(round(cx - sp.width / 2))
    y = int(round(cy - sp.height / 2))
    sx1 = max(0, -x)
    sy1 = max(0, -y)
    sx2 = min(sp.width, canvas.width - x)
    sy2 = min(sp.height, canvas.height - y)
    if sx1 >= sx2 or sy1 >= sy2:
        return
    if sx1 != 0 or sy1 != 0 or sx2 != sp.width or sy2 != sp.height:
        sp_crop = sp.crop((sx1, sy1, sx2, sy2))
        dx, dy = max(0, x), max(0, y)
    else:
        sp_crop = sp
        dx, dy = x, y
    if canvas.mode == "RGBA":
        canvas.alpha_composite(sp_crop, dest=(dx, dy))
    else:
        canvas.paste(sp_crop, (dx, dy), sp_crop)


def make_silhouette(sprite: Image.Image, color: tuple[int, int, int], alpha: int = 110) -> Image.Image:
    sil = Image.new("RGBA", sprite.size, (*color, 0))
    mask = sprite.getchannel("A").point(lambda p: alpha if p > 80 else 0)
    sil.putalpha(mask)
    return sil


def choose_fresh(options: list, key_fn, game_type: str, recent_variants: list[str], rng: random.Random):
    recent_set = set(recent_variants[-12:])
    fresh = [opt for opt in options if f"{game_type}:{key_fn(opt)}" not in recent_set]
    return rng.choice(fresh or options)


# ---------------- ÖZEL KAPAK (BLURSUZ) + ÇÖZÜM STORY ----------------

def render_cover_frame(
    theme: dict,
    episode: int,
    bg_frame: Image.Image | None,
    badge: str,
    big_lines: list[str],
    cta_pill: str,
    draw_preview_fn,
    out_path: Path,
) -> Image.Image:
    img, d = new_static_canvas(theme, episode, bg_frame)
    draw_frame_corners(d, theme["accent"])

    draw_pill(d, f"BÖLÜM #{episode:02d}", y_center=312, font_size=34, bg=_rgba(theme["panel"], 228), fg=theme["muted"], outline=theme["panel_border"], outline_w=3, pad_x=34, pad_y=12, radius=14)
    draw_pill(d, tr_upper(badge), y_center=478, font_size=34, bg=theme["accent"], fg=(12, 14, 24), pad_x=34, pad_y=13, radius=16)

    if len(big_lines) == 1:
        draw_centered_text(d, tr_upper(big_lines[0]), y_center=620, font_size=104, font_kind="display", fill=theme["text"], max_width=920, stroke_w=6, stroke_fill=(6, 8, 18), shadow=(0, 8))
    else:
        draw_centered_text(d, tr_upper(big_lines[0]), y_center=588, font_size=86, font_kind="display", fill=theme["text"], max_width=920, stroke_w=5, stroke_fill=(6, 8, 18), shadow=(0, 7))
        draw_centered_text(d, tr_upper(big_lines[1]), y_center=684, font_size=90, font_kind="display", fill=theme["accent2"], max_width=920, stroke_w=5, stroke_fill=(6, 8, 18), shadow=(0, 7))

    d.rounded_rectangle([88, 760, W - 88, 1290], radius=38, fill=_rgba(theme["panel"], 208), outline=_rgba(theme["panel_border"], 255), width=6)
    draw_preview_fn(img, d)

    draw_pill(d, tr_upper(cta_pill), y_center=1376, font_size=38, bg=theme["accent2"], fg=(10, 14, 24), pad_x=42, pad_y=16, radius=20)
    draw_centered_text(d, f"@{IG_HANDLE}", y_center=1462, font_size=32, font_kind="bold", fill=theme["text"], max_width=500, stroke_w=3, stroke_fill=(6, 8, 18))

    rgb = img.convert("RGB")
    rgb.save(out_path, "JPEG", quality=94)
    return rgb


def render_solution_story_base(theme: dict, episode: int, bg_frame: Image.Image | None, subtitle: str) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img, d = new_static_canvas(theme, episode, bg_frame)
    draw_frame_corners(d, theme["ok"])
    draw_pill(d, f"BÖLÜM #{episode:02d} ÇÖZÜMÜ", y_center=240, font_size=40, bg=theme["ok"], fg=(10, 18, 16), pad_x=40, pad_y=16, radius=18)
    draw_centered_text(d, tr_upper(subtitle), y_center=346, font_size=56, font_kind="display", fill=theme["text"], max_width=920, stroke_w=4, stroke_fill=(6, 8, 18))
    draw_centered_text(d, "Sonraki bölümü kaçırmamak için takip et!", y_center=1590, font_size=34, font_kind="bold", fill=theme["muted"], max_width=880, stroke_w=3, stroke_fill=(6, 8, 18))
    draw_centered_text(d, f"@{IG_HANDLE}", y_center=1680, font_size=38, font_kind="bold", fill=theme["accent"], max_width=500, stroke_w=3, stroke_fill=(6, 8, 18))
    return img, d


# ---------------- SES: ARCADE SFX + TTS ----------------

def build_arcade_sfx_wav(total_dur: float, cues: list[tuple[str, float]], out_wav: Path) -> None:
    sr = 22050
    n = max(1, int(round(total_dur * sr)))
    buf = array.array("h", [0]) * n
    two_pi = 2.0 * math.pi

    def add_tone(start_s: float, dur_s: float, f0: float, f1: float, amp: float, decay: float = 7.0):
        pos = max(0, int(round(start_s * sr)))
        ln = int(round(dur_s * sr))
        end = min(n, pos + ln)
        phase = 0.0
        for j in range(pos, end):
            dt = (j - pos) / sr
            p = dt / max(0.001, dur_s)
            freq = f0 + (f1 - f0) * p
            phase += two_pi * freq / sr
            env = math.exp(-dt * decay) * min(1.0, dt * 80.0)
            v = buf[j] + int(amp * env * math.sin(phase) * 32767)
            buf[j] = 32767 if v > 32767 else (-32767 if v < -32767 else v)

    t_b = 0.25
    step_i = 0
    while t_b < total_dur - 0.3:
        if step_i % 2 == 0:
            add_tone(t_b, 0.14, 110.0, 52.0, 0.11, decay=18.0)
        else:
            add_tone(t_b, 0.045, 760.0, 520.0, 0.032, decay=45.0)
        t_b += 0.48
        step_i += 1

    for kind, ts in cues:
        if kind == "tick":
            add_tone(ts, 0.07, 920.0, 880.0, 0.12, decay=28.0)
        elif kind == "go":
            add_tone(ts, 0.26, 660.0, 1320.0, 0.16, decay=6.0)
        elif kind == "whoosh":
            add_tone(ts, 0.18, 220.0, 540.0, 0.09, decay=10.0)
        elif kind == "swap":
            add_tone(ts, 0.09, 360.0, 620.0, 0.07, decay=20.0)
        elif kind == "reveal":
            add_tone(ts, 0.38, 523.25, 523.25, 0.13, decay=4.5)
            add_tone(ts + 0.07, 0.38, 659.25, 659.25, 0.13, decay=4.5)
            add_tone(ts + 0.14, 0.44, 783.99, 783.99, 0.14, decay=4.0)
            add_tone(ts + 0.22, 0.56, 1046.5, 1046.5, 0.16, decay=3.2)

    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(buf.tobytes())


async def _make_tts_clip(text: str, out_mp3: Path) -> bool:
    try:
        comm = edge_tts.Communicate(text=text, voice=TTS_VOICE, rate=TTS_RATE)
        await comm.save(str(out_mp3))
        return out_mp3.exists() and out_mp3.stat().st_size > 200
    except Exception as exc:
        print(f"[WARN] TTS atlandı ({text[:30]}...): {exc}")
        return False


def mix_audio(sfx_wav: Path, tts_cues: list, out_m4a: Path, tmp_dir: Path) -> None:
    clips: list[tuple[Path, float]] = []
    for i, cue in enumerate(tts_cues):
        text, start_s = (cue, 0.20) if isinstance(cue, str) else cue
        mp3 = tmp_dir / f"tts_{i:02d}.mp3"
        try:
            if asyncio.run(_make_tts_clip(str(text), mp3)):
                clips.append((mp3, float(start_s)))
        except Exception as exc:
            print(f"[WARN] TTS hatası: {exc}")

    if not clips:
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(sfx_wav), "-c:a", "aac", "-ar", "44100", "-ac", "2", "-b:a", "128k", str(out_m4a)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        return

    cmd = ["ffmpeg", "-y", "-i", str(sfx_wav)]
    filters = ["[0:a]aresample=44100,aformat=channel_layouts=stereo,volume=0.80[sfx]"]
    mix_inputs = ["[sfx]"]
    for idx, (mp3, st) in enumerate(clips, start=1):
        cmd += ["-i", str(mp3)]
        ms = max(0, int(round(st * 1000)))
        filters.append(f"[{idx}:a]aresample=44100,aformat=channel_layouts=stereo,volume=1.55,adelay={ms}|{ms}[t{idx}]")
        mix_inputs.append(f"[t{idx}]")
    filters.append(f"{''.join(mix_inputs)}amix=inputs={len(mix_inputs)}:duration=first:normalize=0,alimiter=limit=0.95[aout]")
    cmd += ["-filter_complex", ";".join(filters), "-map", "[aout]", "-c:a", "aac", "-ar", "44100", "-ac", "2", "-b:a", "160k", str(out_m4a)]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class VideoWriter:
    def __init__(self, out_silent_mp4: Path, err_log: Path, bg_video_path: Path | None = None):
        self.out_silent_mp4 = out_silent_mp4
        self.err_log = err_log
        self.use_video_bg = bg_video_path is not None
        self.err_fp = err_log.open("wb")
        if self.use_video_bg:
            cmd = [
                "ffmpeg", "-y",
                "-stream_loop", "-1", "-i", str(bg_video_path),
                "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", str(FPS),
                "-i", "-",
                "-filter_complex",
                f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,"
                f"eq=brightness=-0.16:contrast=1.08:saturation=1.16,fps={FPS},setpts=PTS-STARTPTS[bg];"
                f"[1:v]setpts=PTS-STARTPTS[ov];"
                f"[bg][ov]overlay=0:0:shortest=1,format=yuv420p[vout]",
                "-map", "[vout]",
                "-c:v", "libx264", "-profile:v", "main", "-level", "4.0",
                "-preset", "veryfast", "-crf", "21",
                "-an",
                str(out_silent_mp4),
            ]
        else:
            cmd = [
                "ffmpeg", "-y",
                "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                "-i", "-",
                "-c:v", "libx264", "-profile:v", "main", "-level", "4.0",
                "-preset", "veryfast", "-crf", "21",
                "-pix_fmt", "yuv420p",
                "-an",
                str(out_silent_mp4),
            ]
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=self.err_fp)
        self.frames = 0

    def write(self, img: Image.Image, repeat: int = 1) -> None:
        raw = (img.convert("RGBA") if self.use_video_bg else img.convert("RGB")).tobytes()
        assert self.proc.stdin is not None
        try:
            for _ in range(repeat):
                self.proc.stdin.write(raw)
        except BrokenPipeError:
            self.err_fp.flush()
            tail = self.err_log.read_text(encoding="utf-8", errors="ignore")[-1200:]
            raise RuntimeError(f"FFmpeg erken kapandı: {tail}")
        self.frames += repeat

    def close(self) -> float:
        assert self.proc.stdin is not None
        try:
            self.proc.stdin.close()
        except Exception:
            pass
        rc = self.proc.wait()
        self.err_fp.close()
        if rc != 0:
            tail = self.err_log.read_text(encoding="utf-8", errors="ignore")[-1200:]
            raise RuntimeError(f"FFmpeg video encode hatası (rc={rc}): {tail}")
        return self.frames / FPS


def finalize_mp4(silent_mp4: Path, audio_m4a: Path, out_mp4: Path) -> None:
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-i", str(silent_mp4),
            "-i", str(audio_m4a),
            "-map", "0:v", "-map", "1:a",
            "-c:v", "copy", "-c:a", "copy",
            "-movflags", "+faststart",
            "-shortest",
            str(out_mp4),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def make_caption(diff_label: str, hook_line: str, question: str, due_label: str, hashtags: list[str]) -> str:
    tag_line = " ".join(f"#{t}" for t in hashtags + ["zihindosyasi"])
    return (
        f"[{diff_label}] {hook_line}\n\n"
        f"{question}\n"
        f"⏱️ Çözüm kartı saat {due_label} gibi Story'de! Kaçırmamak için takip et.\n\n"
        f"{tag_line}"
    )


# ---------------- OYUN 1: NESNEYİ YAKALA ----------------

def build_game_catch(ctx: dict, out_mp4: Path, out_cover: Path, out_sol: Path) -> dict:
    theme, ep, rng, tmp_dir = ctx["theme"], ctx["episode"], ctx["rng"], ctx["tmp_dir"]
    bg_video, bg_frame, use_vbg = ctx["bg_video"], ctx["bg_frame"], ctx["use_vbg"]
    hide_ans, due_label, diff_label = ctx["hide_answer"], ctx["due_label"], ctx["diff_label"]

    targets = [
        ("car", "SPOR ARABAYI", "ARABAYI", (255, 72, 92), (255, 224, 0), "arabayakala"),
        ("robot", "KARAKTERİ", "KARAKTERİ", (0, 214, 255), (255, 204, 0), "karakteriyakala"),
        ("diamond", "ELMASI", "ELMASI", (0, 232, 255), (255, 255, 255), "elmasyakala"),
        ("rocket", "ROKETİ", "ROKETİ", (255, 98, 52), (255, 214, 10), "roketiyakala"),
        ("crown", "TACI", "TACI", (255, 204, 0), (255, 72, 110), "taciyakala"),
    ]
    kind, full_label, short_label, col, acc, tag_slug = choose_fresh(targets, lambda x: x[0], "CATCH", ctx["recent_variants"], rng)
    sprite = get_sprite(kind, 224, col, "normal", acc)
    sil = make_silhouette(sprite, theme["accent"], alpha=125)

    def preview_fn(c_img: Image.Image, c_draw: ImageDraw.ImageDraw):
        cx, cy = 540, 1025
        c_draw.line([(135, cy), (W - 135, cy)], fill=_rgba(theme["grid_dot"], 230), width=10)
        c_draw.rounded_rectangle([cx - 138, cy - 138, cx + 138, cy + 138], radius=28, outline=theme["accent"], width=8)
        paste_center(c_img, sil, cx, cy, 0.95)
        paste_center(c_img, sprite, cx + 220, cy, 0.35)
        paste_center(c_img, sprite, cx + 150, cy, 1.0)
        draw_centered_text(c_draw, "<<<", y_center=cy, x_center=cx - 230, font_size=60, font_kind="display", fill=theme["accent2"])

    cover_img = render_cover_frame(theme, ep, bg_frame, diff_label, [short_label, "YAKALA!"], "TAM ORTADA DURDUR", preview_fn, out_cover)

    def draw_track_frame(
        title: str,
        sub: str,
        badge_txt: str,
        obj_x: float | None,
        trail: list,
        locked: bool = False,
        mystery_center: bool = False,
        footer_hint: str = "",
        prog: float | None = None,
    ) -> Image.Image:
        fr, d = new_frame_canvas(theme, ep, use_vbg)
        draw_header(d, theme, badge_txt, ep, title, sub)
        d.rounded_rectangle([72, 570, W - 72, 1270], radius=38, fill=_rgba(theme["panel"], 192), outline=theme["panel_border"], width=5)
        cy = 920
        d.rounded_rectangle([118, cy - 12, W - 118, cy + 12], radius=12, fill=_rgba(theme["bg1"], 215))
        for lx in range(150, W - 150, 72):
            d.rectangle([lx, cy - 3, lx + 34, cy + 3], fill=_rgba(theme["grid_dot"], 230))
        frame_col = theme["ok"] if locked else theme["accent"]
        d.rounded_rectangle([540 - 142, cy - 142, 540 + 142, cy + 142], radius=32, fill=_rgba(theme["bg1"], 220), outline=frame_col, width=8)
        if mystery_center:
            draw_centered_text(d, "?", y_center=cy, x_center=540, font_size=148, font_kind="display", fill=theme["accent"])
        elif not locked:
            paste_center(fr, sil, 540, cy, 0.9)
        for tx, al in trail:
            paste_center(fr, sprite, tx, cy, al)
        if obj_x is not None:
            paste_center(fr, sprite, obj_x, cy, 1.0)
        if locked:
            draw_pill(d, "TAM İSABET!", y_center=1150, font_size=40, bg=theme["ok"], fg=(10, 18, 16), pad_x=38, pad_y=12, radius=16)
        elif mystery_center:
            draw_pill(d, f"ÇÖZÜM {due_label} STORY'DE", y_center=1150, font_size=36, bg=theme["accent"], fg=(10, 14, 24), pad_x=34, pad_y=12, radius=16)
        draw_footer(d, theme, footer_hint, progress=prog)
        return fr

    silent_mp4 = tmp_dir / "silent.mp4"
    vw = VideoWriter(silent_mp4, tmp_dir / "ff.log", bg_video)
    vw.write(cover_img, repeat=6)
    vw.write(draw_track_frame(f"{full_label} YAKALA!", "Çerçeveye tam oturduğunda ekrana dokun!", diff_label, 210, [], footer_hint="1. TUR BAŞLIYOR..."), repeat=54)

    r1_t = vw.frames / FPS
    r1_frames = 120
    for i in range(r1_frames):
        t = i / FPS
        ox = 540 + 320 * math.sin(2 * math.pi * 0.68 * t - math.pi / 2)
        ox_prev = 540 + 320 * math.sin(2 * math.pi * 0.68 * (t - 0.032) - math.pi / 2)
        vw.write(draw_track_frame(f"{short_label} YAKALA!", "1. TUR · ISINMA HIZI", "1. TUR", ox, [(ox_prev, 0.25)], footer_hint="Ekrana dokun ve durdur!", prog=1.0 - i / r1_frames))

    mid_t = vw.frames / FPS
    vw.write(draw_track_frame("HIZLANIYOR!", "2. TURDA HIZ İKİ KATINA ÇIKIYOR", "2. TUR · ZOR", 540, [], footer_hint="Hazır ol, başla!"), repeat=42)

    r2_frames = 162
    for i in range(r2_frames):
        t = i / FPS
        ox = 540 + 330 * math.sin(2 * math.pi * 1.16 * t + 0.35)
        trail = [
            (540 + 330 * math.sin(2 * math.pi * 1.16 * (t - 0.025) + 0.35), 0.35),
            (540 + 330 * math.sin(2 * math.pi * 1.16 * (t - 0.050) + 0.35), 0.18),
        ]
        vw.write(draw_track_frame(f"{short_label} YAKALA!", "2. TUR · HIZLI MOD", "HIZLI MOD", ox, trail, footer_hint="TAM ORTADA DURDUR!", prog=1.0 - i / r2_frames))

    rev_t = vw.frames / FPS
    if hide_ans:
        vw.write(draw_track_frame("YAKALADIN MI?", "Kaçıncı denemede tam ortada durdu?", "YORUMA YAZ", None, [], mystery_center=True, footer_hint="1. denemede yapanlar '1' yazsın!"), repeat=96)
    else:
        vw.write(draw_track_frame("İŞTE TAM O AN!", "Bu karede durdurabildin mi?", "ÇÖZÜM", 540, [], locked=True, footer_hint="İlk seferde olduysa yoruma '1' yaz!"), repeat=108)
    total_dur = vw.close()

    sol_img, sd = render_solution_story_base(theme, ep, bg_frame, "TAM O AN BU KAREYDİ!")
    sd.rounded_rectangle([90, 560, W - 90, 1340], radius=40, fill=_rgba(theme["panel"], 212), outline=theme["ok"], width=8)
    sd.rounded_rectangle([540 - 170, 920 - 170, 540 + 170, 920 + 170], radius=34, fill=_rgba(theme["bg1"], 230), outline=theme["ok"], width=9)
    paste_center(sol_img, sprite, 540, 920, 1.0)
    draw_pill(sd, "HEDEF KİLİTLENDİ", y_center=1210, font_size=42, bg=theme["ok"], fg=(10, 18, 16), pad_x=40, pad_y=14, radius=18)
    draw_centered_text(sd, "İlk seferde yakalayabildin mi?", y_center=1460, font_size=44, font_kind="bold", fill=theme["text"], stroke_w=3, stroke_fill=(6, 8, 18))
    sol_img.convert("RGB").save(out_sol, "JPEG", quality=94)

    sfx_wav, audio_m4a = tmp_dir / "sfx.wav", tmp_dir / "audio.m4a"
    build_arcade_sfx_wav(total_dur, [("go", r1_t), ("whoosh", mid_t), ("tick", mid_t + 0.4), ("tick", mid_t + 0.9), ("go", mid_t + 1.4), ("reveal", rev_t)], sfx_wav)
    end_tts = "Kaçıncı denemede yakaladın? Yorumda yaz! Çözüm birazdan hikayede!" if hide_ans else "İşte tam o an! Yakalayabildin mi?"
    mix_audio(sfx_wav, [
        (f"Refleks testi! {tr_lower(full_label)} tam çerçeveye oturduğunda ekranı durdur!", 0.25),
        ("İkinci tur hızlanıyor! Hazır ol!", mid_t),
        (end_tts, rev_t + 0.05),
    ], audio_m4a, tmp_dir)
    finalize_mp4(silent_mp4, audio_m4a, out_mp4)

    return {
        "game_type": "CATCH",
        "variant": kind,
        "first_comment": "Kaçıncı denemede tam ortada durdurdun? İlk seferde yapanlar '1' yazsın! ⚡",
        "caption": make_caption(
            diff_label,
            f"⚡ {full_label} tam çerçeveye oturduğunda ekranı durdurabiliyor musun?",
            "Kaçıncı denemede oldu? Yorumda skorunu yaz, arkadaşına gönderip yarışın.",
            due_label,
            ["reflekstesti", "nesneyiyakala", tag_slug, "dikkatoyunu", "gorseloyun"],
        ),
    }


# ---------------- OYUN 2: FARKLIYI BUL (KOORDİNATLI 5x5) ----------------

def build_game_find_odd(ctx: dict, out_mp4: Path, out_cover: Path, out_sol: Path) -> dict:
    theme, ep, rng, tmp_dir = ctx["theme"], ctx["episode"], ctx["rng"], ctx["tmp_dir"]
    bg_video, bg_frame, use_vbg = ctx["bg_video"], ctx["bg_frame"], ctx["use_vbg"]
    hide_ans, due_label, diff_label = ctx["hide_answer"], ctx["due_label"], ctx["diff_label"]

    variants = [
        ("padlock", "KİLİDİ", (255, 200, 0), (255, 255, 255), "normal", "open", "Açık kilit"),
        ("clock", "SAATİ", (0, 214, 255), (255, 255, 255), "t_3_0", "t_9_0", "Farklı saat"),
        ("arrow", "OKU", (255, 86, 102), (255, 255, 255), "a_0", "a_180", "Ters ok"),
        ("robot", "ROBOTU", (0, 232, 162), (255, 214, 10), "normal", "wink", "Göz kırpan robot"),
        ("car", "ARABAYI", (255, 76, 98), (255, 224, 0), "normal", "flip", "Ters araba"),
        ("key", "ANAHTARI", (255, 206, 0), (255, 255, 255), "normal", "t3", "3 dişli anahtar"),
        ("crown", "TACI", (255, 204, 0), (255, 68, 108), "normal", "missing_jewel", "Taşsız taç"),
    ]
    kind, target_word, col, acc, base_var, odd_var, sol_desc = choose_fresh(variants, lambda x: x[0], "FIND_ODD", ctx["recent_variants"], rng)
    board_base_sp = get_sprite(kind, 116, col, base_var, acc)
    board_odd_sp = get_sprite(kind, 116, col, odd_var, acc)
    odd_idx = rng.randint(0, 24)
    odd_r, odd_c = divmod(odd_idx, 5)
    cols_lbl = "ABCDE"
    coord = f"{cols_lbl[odd_c]}{odd_r + 1}"
    ex_coord = "C4" if coord != "C4" else "B3"

    def preview_fn(c_img: Image.Image, c_draw: ImageDraw.ImageDraw):
        t_sp = get_sprite(kind, 134, col, base_var, acc)
        for rr in range(3):
            for cc in range(3):
                cx = 540 + (cc - 1) * 185
                cy = 1025 + (rr - 1) * 155
                c_draw.rounded_rectangle([cx - 76, cy - 68, cx + 76, cy + 68], radius=22, fill=_rgba(theme["bg1"], 232), outline=theme["grid_dot"], width=3)
                if rr == 1 and cc == 1:
                    draw_centered_text(c_draw, "?", y_center=cy, x_center=cx, font_size=92, font_kind="display", fill=theme["accent"])
                else:
                    paste_center(c_img, t_sp, cx, cy)

    cover_img = render_cover_frame(theme, ep, bg_frame, diff_label, ["FARKLIYI", "BUL!"], "8 SANİYEN VAR", preview_fn, out_cover)

    def draw_coord_grid(img_c: Image.Image, d_c: ImageDraw.ImageDraw, reveal: bool, border_col: tuple, panel_alpha: int = 194):
        d_c.rounded_rectangle([64, 456, W - 64, 1378], radius=34, fill=_rgba(theme["panel"], panel_alpha), outline=border_col, width=6 if reveal else 5)
        cell, gap = 152, 12
        x0, y0 = 158, 516
        for c in range(5):
            cx = x0 + c * (cell + gap) + cell / 2
            draw_pill(d_c, cols_lbl[c], y_center=486, x_center=int(cx), font_size=26, bg=_rgba(theme["bg1"], 232), fg=theme["accent"], pad_x=16, pad_y=4, radius=10)
        for r in range(5):
            cy = y0 + r * (cell + gap) + cell / 2
            draw_pill(d_c, str(r + 1), y_center=int(cy), x_center=112, font_size=26, bg=_rgba(theme["bg1"], 232), fg=theme["accent"], pad_x=14, pad_y=6, radius=10)
        for idx in range(25):
            r, c = divmod(idx, 5)
            bx, by = x0 + c * (cell + gap), y0 + r * (cell + gap)
            is_odd = idx == odd_idx
            fill_tile = (18, 66, 56, 240) if (reveal and is_odd) else _rgba(theme["bg1"], 224)
            border_tile = theme["ok"] if (reveal and is_odd) else _rgba(theme["grid_dot"], 235)
            bw = 8 if (reveal and is_odd) else 3
            d_c.rounded_rectangle([bx, by, bx + cell, by + cell], radius=20, fill=fill_tile, outline=border_tile, width=bw)
            paste_center(img_c, board_odd_sp if is_odd else board_base_sp, bx + cell / 2, by + cell / 2, 1.0 if (not reveal or is_odd) else 0.42)

    def draw_board_frame(title: str, sub: str, badge_txt: str, reveal: bool = False, footer_hint: str = "", prog: float | None = None) -> Image.Image:
        fr, d = new_frame_canvas(theme, ep, use_vbg)
        draw_header(d, theme, badge_txt, ep, title, sub)
        draw_coord_grid(fr, d, reveal, theme["ok"] if reveal else theme["panel_border"])
        draw_centered_text(d, f"BULUNCA YORUMA KOORDİNAT YAZ (ÖR: {ex_coord})", y_center=1351, font_size=22, font_kind="bold", fill=theme["muted"])
        draw_footer(d, theme, footer_hint, progress=prog)
        return fr

    silent_mp4 = tmp_dir / "silent.mp4"
    vw = VideoWriter(silent_mp4, tmp_dir / "ff.log", bg_video)
    vw.write(cover_img, repeat=6)
    vw.write(draw_board_frame("FARKLIYI BUL!", f"25 görselden sadece 1 farklı {tr_lower(target_word)} bul", diff_label, footer_hint="Hazır mısın? Süre başlıyor...", prog=1.0), repeat=54)

    count_t = vw.frames / FPS
    for step in range(8):
        p = 1.0 - (step + 0.5) / 8.0
        vw.write(draw_board_frame(f"FARKLI {target_word} BUL!", f"KALAN SÜRE: {8 - step} SN", "FARKLIYI BUL", footer_hint=f"Koordinatı yoruma yaz (Ör: {ex_coord})", prog=p), repeat=30)

    susp_t = vw.frames / FPS
    if hide_ans:
        vw.write(draw_board_frame("BULDUN MU?", f"Çözüm saat {due_label} Story'de!", "YORUMA YAZ", reveal=False, footer_hint=f"Koordinatı yaz (Ör: {ex_coord})", prog=0.0), repeat=105)
        rev_t = susp_t
    else:
        vw.write(draw_board_frame("BULDUN MU?", "Gözün hangi koordinata takıldı?", "ÇÖZÜM GELİYOR", footer_hint="Cevap açılıyor...", prog=0.0), repeat=45)
        rev_t = vw.frames / FPS
        vw.write(draw_board_frame("İŞTE BURADA!", f"KOORDİNAT: {coord} ({sol_desc})", "ÇÖZÜM", reveal=True, footer_hint="İlk 5 saniyede buldun mu?"), repeat=120)
    total_dur = vw.close()

    sol_img, sd = render_solution_story_base(theme, ep, bg_frame, f"DOĞRU KOORDİNAT: {coord}")
    draw_coord_grid(sol_img, sd, True, theme["ok"], panel_alpha=212)
    draw_centered_text(sd, f"{odd_r + 1}. Satır, {cols_lbl[odd_c]} Sütunu ({sol_desc})", y_center=1465, font_size=40, font_kind="bold", fill=theme["ok"], stroke_w=3, stroke_fill=(6, 8, 18))
    sol_img.convert("RGB").save(out_sol, "JPEG", quality=94)

    sfx_wav, audio_m4a = tmp_dir / "sfx.wav", tmp_dir / "audio.m4a"
    ticks = [("tick", count_t + s) for s in range(8)]
    end_cue = [("whoosh", susp_t)] if hide_ans else [("reveal", rev_t)]
    build_arcade_sfx_wav(total_dur, [("go", count_t)] + ticks + end_cue, sfx_wav)
    end_tts = ("Buldun mu? Koordinatı hemen yoruma yaz! Doğru cevap birazdan hikayede!", susp_t + 0.05) if hide_ans else ("İşte burada! Sen kaç saniyede buldun?", rev_t + 0.05)
    mix_audio(sfx_wav, [
        (f"Farklıyı bul! 25 görselden farklı {tr_lower(target_word)} sekiz saniyede bulabilir misin?", 0.20),
        end_tts,
    ], audio_m4a, tmp_dir)
    finalize_mp4(silent_mp4, audio_m4a, out_mp4)

    return {
        "game_type": "FIND_ODD",
        "variant": kind,
        "first_comment": f"İlk doğru koordinatı (örn: {ex_coord}) yazanı sabitliyorum! ⏱️ Kaç saniyede gördün?",
        "caption": make_caption(
            diff_label,
            f"🔎 Bölüm #{ep:02d} — Farklıyı Bul! 25 görselden farklı {tr_lower(target_word)} 8 saniyede yakalayabilir misin?",
            f"Bulunca sadece koordinatı yaz (örn: {ex_coord}). Arkadaşına gönder, yarışın!",
            due_label,
            ["farkliyibul", "objeyibul", "dikkattesti", "gorselzeka", "bulmaca"],
        ),
    }


# ---------------- OYUN 3: İKİ GÖRSEL ARASINDAKİ 3 FARKI BUL (NUMARALI 1-12) ----------------

def build_game_diff(ctx: dict, out_mp4: Path, out_cover: Path, out_sol: Path) -> dict:
    theme, ep, rng, tmp_dir = ctx["theme"], ctx["episode"], ctx["rng"], ctx["tmp_dir"]
    bg_video, bg_frame, use_vbg = ctx["bg_video"], ctx["bg_frame"], ctx["use_vbg"]
    hide_ans, due_label, diff_label = ctx["hide_answer"], ctx["due_label"], ctx["diff_label"]

    pool = [
        ("car", (255, 76, 98), (255, 224, 0), "normal", "flip"),
        ("robot", (0, 220, 255), (255, 214, 10), "normal", "wink"),
        ("padlock", (255, 200, 0), (255, 255, 255), "normal", "open"),
        ("rocket", (255, 118, 40), (255, 230, 60), "normal", "no_flame"),
        ("crown", (255, 204, 0), (255, 68, 108), "normal", "missing_jewel"),
        ("arrow", (0, 230, 150), (255, 255, 255), "a_0", "a_180"),
        ("key", (255, 186, 0), (255, 255, 255), "normal", "t3"),
        ("clock", (186, 118, 255), (255, 255, 255), "t_3_0", "t_9_0"),
        ("diamond", (0, 214, 255), (255, 255, 255), "normal", "tilt"),
        ("star", (255, 214, 10), (255, 255, 255), "normal", "p6"),
    ]
    rng.shuffle(pool)
    selected = (pool + pool[:2])[:12]
    diff_indices = sorted(rng.sample(range(12), 3))
    diff_nums_str = " - ".join(str(i + 1) for i in diff_indices)
    ex_nums = "1-5-9" if diff_indices != [0, 4, 8] else "2-6-10"
    alt_colors = [(255, 70, 96), (0, 235, 165), (255, 198, 0), (190, 115, 255), (0, 212, 255)]

    items_a, items_b = [], []
    for i, (kind, col, acc, v_a, v_b) in enumerate(selected):
        items_a.append((kind, col, acc, v_a))
        if i in diff_indices:
            if diff_indices.index(i) == 1:
                new_col = next(c for c in alt_colors if sum(abs(c[k] - col[k]) for k in range(3)) > 160)
                items_b.append((kind, new_col, acc, v_a))
            else:
                items_b.append((kind, col, acc, v_b))
        else:
            items_b.append((kind, col, acc, v_a))

    def preview_fn(c_img: Image.Image, c_draw: ImageDraw.ImageDraw):
        c_draw.rounded_rectangle([140, 815, 505, 1235], radius=26, fill=_rgba(theme["bg1"], 232), outline=theme["accent2"], width=6)
        c_draw.rounded_rectangle([575, 815, 940, 1235], radius=26, fill=_rgba(theme["bg1"], 232), outline=theme["accent"], width=6)
        draw_pill(c_draw, "A", y_center=855, x_center=210, font_size=34, bg=theme["accent2"], fg=(10, 14, 24), pad_x=22, pad_y=6, radius=12)
        draw_pill(c_draw, "B", y_center=855, x_center=645, font_size=34, bg=theme["accent"], fg=(10, 14, 24), pad_x=22, pad_y=6, radius=12)
        paste_center(c_img, get_sprite(selected[0][0], 138, selected[0][1], selected[0][3], selected[0][2]), 322, 1038)
        paste_center(c_img, get_sprite(selected[0][0], 138, selected[0][1], selected[0][4], selected[0][2]), 758, 1038)
        draw_pill(c_draw, "VS", y_center=1025, x_center=540, font_size=34, bg=theme["danger"], fg=(255, 255, 255), pad_x=18, pad_y=12, radius=24)

    cover_img = render_cover_frame(theme, ep, bg_frame, diff_label, ["3 GİZLİ FARKI", "BUL!"], "A vs B · 10 SN", preview_fn, out_cover)

    def draw_ab_card(img_c: Image.Image, d_c: ImageDraw.ImageDraw, items: list, label: str, y_top: int, badge_col: tuple, revealed_count: int = 0):
        d_c.rounded_rectangle([72, y_top, W - 72, y_top + 415], radius=30, fill=_rgba(theme["panel"], 194), outline=badge_col, width=5)
        draw_pill(d_c, label, y_center=y_top + 4, x_center=156, font_size=32, bg=badge_col, fg=(10, 14, 24), pad_x=26, pad_y=8, radius=12)
        cw, ch = 212, 118
        gx0, gy0 = (W - (4 * cw + 3 * 12)) // 2, y_top + 28
        for i, (kind, col, acc, var) in enumerate(items):
            r, c = divmod(i, 4)
            cx = gx0 + c * (cw + 12) + cw / 2
            cy = gy0 + r * (ch + 10) + ch / 2
            d_c.rounded_rectangle([cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2], radius=16, fill=_rgba(theme["bg1"], 224), outline=_rgba(theme["grid_dot"], 230), width=2)
            draw_pill(d_c, str(i + 1), y_center=int(cy - 37), x_center=int(cx - 80), font_size=19, bg=_rgba(theme["panel"], 235), fg=theme["accent"], pad_x=8, pad_y=2, radius=7)
            paste_center(img_c, get_sprite(kind, 96, col, var, acc), cx + 4, cy + 4)
            if revealed_count > 0 and i in diff_indices[:revealed_count]:
                n_idx = diff_indices.index(i) + 1
                d_c.ellipse([cx - 52, cy - 52, cx + 52, cy + 52], outline=theme["ok"], width=7)
                draw_pill(d_c, f"{n_idx}.", y_center=int(cy - 37), x_center=int(cx + 80), font_size=20, bg=theme["ok"], fg=(10, 18, 16), pad_x=9, pad_y=2, radius=9)

    def draw_diff_frame(title: str, sub: str, badge_txt: str, revealed_count: int = 0, footer_hint: str = "", prog: float | None = None) -> Image.Image:
        fr, d = new_frame_canvas(theme, ep, use_vbg)
        draw_header(d, theme, badge_txt, ep, title, sub)
        draw_ab_card(fr, d, items_a, "KART A", 468, theme["accent2"], revealed_count)
        draw_ab_card(fr, d, items_b, "KART B", 932, theme["accent"], revealed_count)
        draw_footer(d, theme, footer_hint, progress=prog)
        return fr

    silent_mp4 = tmp_dir / "silent.mp4"
    vw = VideoWriter(silent_mp4, tmp_dir / "ff.log", bg_video)
    vw.write(cover_img, repeat=6)
    vw.write(draw_diff_frame("3 FARKI BUL!", "A ve B kartı arasında tam 3 fark gizli", diff_label, footer_hint=f"Kutu no yaz (Ör: {ex_nums})", prog=1.0), repeat=60)

    count_t = vw.frames / FPS
    for step in range(10):
        vw.write(draw_diff_frame("3 FARKI BUL!", f"KALAN SÜRE: {10 - step} SN", "A vs B", footer_hint=f"Kutu no yaz (Ör: {ex_nums})", prog=1.0 - (step + 0.5) / 10.0), repeat=30)

    susp_t = vw.frames / FPS
    cues = [("go", count_t)] + [("tick", count_t + s) for s in range(10)]
    if hide_ans:
        vw.write(draw_diff_frame("3/3 YAPTIN MI?", f"Çözüm saat {due_label} Story'de!", "YORUMA YAZ", 0, f"Kutu no yaz (Ör: {ex_nums})", prog=0.0), repeat=105)
        cues.append(("whoosh", susp_t))
        end_tts = ("Üç farkı da buldun mu? Kutu numaralarını yoruma yaz! Çözüm birazdan hikayede!", susp_t + 0.05)
    else:
        vw.write(draw_diff_frame("SÜRE BİTTİ!", "Kaç tanesini yakalayabildin?", "ÇÖZÜM", 0, "1... 2... 3..."), repeat=36)
        w1_t = vw.frames / FPS
        vw.write(draw_diff_frame("1. FARK!", f"Kutu #{diff_indices[0] + 1} işaretlendi", "1 / 3", 1, "Bunu gördün mü?"), repeat=36)
        w2_t = vw.frames / FPS
        vw.write(draw_diff_frame("2. FARK!", f"Kutu #{diff_indices[1] + 1} renk değiştirdi", "2 / 3", 2, "Son fark geliyor..."), repeat=36)
        rev_t = vw.frames / FPS
        vw.write(draw_diff_frame("TÜM FARKLAR!", f"KUTULAR: {diff_nums_str}", "ÇÖZÜM", 3, "3/3 yaptıysan arkadaşına gönder!"), repeat=90)
        cues += [("whoosh", w1_t), ("whoosh", w2_t), ("reveal", rev_t)]
        end_tts = (f"İşte üç fark: {diff_nums_str}! Kaç tanesini bildin?", rev_t + 0.05)
    total_dur = vw.close()

    sol_img, sd = render_solution_story_base(theme, ep, bg_frame, f"KUTULAR: {diff_nums_str}")
    draw_ab_card(sol_img, sd, items_a, "KART A", 480, theme["accent2"], 3)
    draw_ab_card(sol_img, sd, items_b, "KART B", 960, theme["ok"], 3)
    draw_centered_text(sd, "3/3 yakalayabildin mi?", y_center=1490, font_size=46, font_kind="bold", fill=theme["ok"], stroke_w=3, stroke_fill=(6, 8, 18))
    sol_img.convert("RGB").save(out_sol, "JPEG", quality=94)

    sfx_wav, audio_m4a = tmp_dir / "sfx.wav", tmp_dir / "audio.m4a"
    build_arcade_sfx_wav(total_dur, cues, sfx_wav)
    mix_audio(sfx_wav, [
        ("İki kart arasındaki üç gizli farkı on saniyede bulabilir misin? Başladı!", 0.20),
        end_tts,
    ], audio_m4a, tmp_dir)
    finalize_mp4(silent_mp4, audio_m4a, out_mp4)

    return {
        "game_type": "DIFF",
        "variant": f"{selected[diff_indices[0]][0]}_{selected[diff_indices[1]][0]}",
        "first_comment": f"3/3 yapanlar sadece kutu numaralarını yazsın (örn: {ex_nums})! Kaç tane buldun?",
        "caption": make_caption(
            diff_label,
            "👀 Kart A ve Kart B arasında tam 3 gizli fark var! 10 saniyede 3/3 yapabilir misin?",
            f"Sadece kutu numaralarını yorumda bırak (örn: {ex_nums}).",
            due_label,
            ["farkibul", "dikkatoyunu", "gorselzeka", "bulmaca", "odaktesti"],
        ),
    }


# ---------------- OYUN 4: KUTU TAKİBİ ----------------

def build_game_shell(ctx: dict, out_mp4: Path, out_cover: Path, out_sol: Path) -> dict:
    theme, ep, rng, tmp_dir = ctx["theme"], ctx["episode"], ctx["rng"], ctx["tmp_dir"]
    bg_video, bg_frame, use_vbg = ctx["bg_video"], ctx["bg_frame"], ctx["use_vbg"]
    hide_ans, due_label, diff_label = ctx["hide_answer"], ctx["due_label"], ctx["diff_label"]

    prizes = [("diamond", "ELMAS", (0, 232, 255)), ("crown", "ALTIN TAÇ", (255, 206, 0))]
    prize_kind, prize_name, prize_col = choose_fresh(prizes, lambda x: x[0], "SHELL", ctx["recent_variants"], rng)
    prize_sp = get_sprite(prize_kind, 118, prize_col, "normal", (255, 72, 110))
    cup_col = theme["accent2"]
    cup_sp = get_sprite("cup", 230, cup_col, "normal", theme["accent"])
    cup_num_sps = [get_sprite("cup", 230, cup_col, f"n_{i}", theme["accent"]) for i in (1, 2, 3)]

    slot_x, base_y = [235, 540, 845], 975
    start_slot = rng.randint(0, 2)
    cups_in_slots = [0, 1, 2]
    target_cup_id = cups_in_slots[start_slot]

    swaps, prev_pair = [], None
    for i in range(11):
        choices = [(0, 1), (1, 2), (0, 2)]
        if prev_pair in choices:
            choices.remove(prev_pair)
        pair = rng.choice(choices)
        prev_pair = pair
        swaps.append((pair[0], pair[1], max(0.46, 0.86 - i * 0.036)))

    def preview_fn(c_img: Image.Image, c_draw: ImageDraw.ImageDraw):
        for i, sx in enumerate((300, 540, 780)):
            c_draw.ellipse([sx - 84, 1135, sx + 84, 1170], fill=(8, 12, 24, 210))
            if i == 1:
                paste_center(c_img, prize_sp, sx, 1100)
                paste_center(c_img, get_sprite("cup", 190, cup_col, "normal", theme["accent"]), sx, 930)
            else:
                paste_center(c_img, get_sprite("cup", 190, cup_col, f"n_{i + 1}", theme["accent"]), sx, 1055)

    cover_img = render_cover_frame(theme, ep, bg_frame, diff_label, [prize_name, "NEREDE?"], "GÖZÜNÜ AYIRMA!", preview_fn, out_cover)

    def draw_shell_frame(title: str, sub: str, badge_txt: str, cup_positions: list, prize_pos: tuple | None, numbered: bool = False, winner_slot: int | None = None, footer_hint: str = "", prog: float | None = None) -> Image.Image:
        fr, d = new_frame_canvas(theme, ep, use_vbg)
        draw_header(d, theme, badge_txt, ep, title, sub)
        d.rounded_rectangle([68, 520, W - 68, 1300], radius=38, fill=_rgba(theme["panel"], 192), outline=theme["panel_border"], width=5)
        d.rounded_rectangle([104, 1085, W - 104, 1142], radius=24, fill=_rgba(theme["bg1"], 224))
        for sx in slot_x:
            d.ellipse([sx - 96, 1094, sx + 96, 1132], fill=(6, 10, 20, 210))

        def _render_cup(cx, cy):
            if numbered:
                s_idx = min(2, min(range(3), key=lambda k: abs(slot_x[k] - cx)))
                paste_center(fr, cup_num_sps[s_idx], cx, cy)
            else:
                paste_center(fr, cup_sp, cx, cy)

        for cx, cy, _ in [c for c in cup_positions if c[1] > base_y]:
            _render_cup(cx, cy)
        if prize_pos is not None:
            px, py = prize_pos
            if winner_slot is not None:
                d.ellipse([px - 95, py - 95, px + 95, py + 95], outline=theme["ok"], width=8)
            paste_center(fr, prize_sp, px, py)
        for cx, cy, _ in [c for c in cup_positions if c[1] <= base_y]:
            _render_cup(cx, cy)

        if winner_slot is not None:
            draw_pill(d, f"DOĞRU KUTU: #{winner_slot + 1}", y_center=1225, font_size=40, bg=theme["ok"], fg=(10, 18, 16), pad_x=38, pad_y=12, radius=16)
        elif hide_ans and numbered:
            draw_pill(d, f"ÇÖZÜM {due_label} STORY'DE", y_center=1225, font_size=36, bg=theme["accent"], fg=(10, 14, 24), pad_x=34, pad_y=12, radius=16)
        draw_footer(d, theme, footer_hint, progress=prog)
        return fr

    silent_mp4 = tmp_dir / "silent.mp4"
    vw = VideoWriter(silent_mp4, tmp_dir / "ff.log", bg_video)
    vw.write(cover_img, repeat=6)

    for i in range(72):
        if i < 20:
            lift = -180 * ease_in_out_cubic(i / 20)
        elif i < 50:
            lift = -180
        else:
            lift = -180 * (1 - ease_in_out_cubic((i - 50) / 22))
        pos = [(slot_x[s], base_y + (lift if s == start_slot else 0), cups_in_slots[s]) for s in range(3)]
        vw.write(draw_shell_frame(f"{prize_name} BURADA!", "Gözünü bu kutudan sakın ayırma!", diff_label, pos, (slot_x[start_slot], base_y + 52), footer_hint="Takip başlıyor..."))

    swap_cues, cur_t = [], vw.frames / FPS
    total_swap_s, elapsed_swap = sum(ds for _, _, ds in swaps), 0.0
    for s_idx, (s1, s2, ds) in enumerate(swaps):
        swap_cues.append(("swap", cur_t + elapsed_swap))
        n_fr = max(10, int(round(ds * FPS)))
        c1, c2 = cups_in_slots[s1], cups_in_slots[s2]
        x1, x2 = slot_x[s1], slot_x[s2]
        for fi in range(n_fr):
            p = fi / max(1, n_fr - 1)
            ep_p = ease_in_out_cubic(p)
            arc = math.sin(math.pi * p) * 145
            pos = []
            for s in range(3):
                if s == s1:
                    pos.append((x1 + (x2 - x1) * ep_p, base_y - arc, c1))
                elif s == s2:
                    pos.append((x2 + (x1 - x2) * ep_p, base_y + arc * 0.65, c2))
                else:
                    pos.append((slot_x[s], base_y, cups_in_slots[s]))
            vw.write(draw_shell_frame("GÖZÜNÜ AYIRMA!", f"HIZLI KARIŞTIRMA ({s_idx + 1}/{len(swaps)})", "TAKİP OYUNU", pos, None, footer_hint="Ödülü kaybetme!", prog=1.0 - (elapsed_swap + ds * p) / total_swap_s))
        cups_in_slots[s1], cups_in_slots[s2] = cups_in_slots[s2], cups_in_slots[s1]
        elapsed_swap += ds

    win_slot = cups_in_slots.index(target_cup_id)
    stop_pos = [(slot_x[s], base_y, cups_in_slots[s]) for s in range(3)]
    guess_t = vw.frames / FPS
    if hide_ans:
        vw.write(draw_shell_frame("HANGİ KUTUDA?", "1 mi, 2 mi, 3 mü? Yoruma yaz!", "YORUMA YAZ", stop_pos, None, numbered=True, footer_hint="1, 2 ya da 3 yaz!"), repeat=120)
        rev_t = guess_t
        cues_end = [("tick", guess_t + 0.6), ("tick", guess_t + 1.6), ("whoosh", guess_t + 2.8)]
        tts_tail = [("Hangi kutuda? 1, 2 ya da 3, yorumda yaz! Cevap birazdan hikayede!", guess_t + 0.05)]
    else:
        vw.write(draw_shell_frame("HANGİ KUTUDA?", "1 mi, 2 mi, 3 mü? Tahminini tut!", "SON KARAR", stop_pos, None, numbered=True, footer_hint="1, 2 ya da 3?"), repeat=90)
        rev_t = vw.frames / FPS
        for i in range(108):
            lift = -180 * ease_out_back(min(1.0, i / 20))
            pos = [(slot_x[s], base_y + (lift if s == win_slot else 0), cups_in_slots[s]) for s in range(3)]
            vw.write(draw_shell_frame("DOĞRU CEVAP!", f"{prize_name} {win_slot + 1} numaralı kutudaydı", "ÇÖZÜM", pos, (slot_x[win_slot], base_y + 52), numbered=True, winner_slot=win_slot, footer_hint="Tek seferde bildin mi?"))
        cues_end = [("tick", guess_t + 0.5), ("tick", guess_t + 1.5), ("reveal", rev_t)]
        tts_tail = [
            ("Sence hangi kutuda? Tahminini tut!", guess_t + 0.05),
            (f"Doğru kutu, {win_slot + 1} numara!", rev_t + 0.10),
        ]
    total_dur = vw.close()

    sol_img, sd = render_solution_story_base(theme, ep, bg_frame, f"{prize_name} #{win_slot + 1}. KUTUDA!")
    sd.rounded_rectangle([68, 520, W - 68, 1340], radius=38, fill=_rgba(theme["panel"], 212), outline=theme["ok"], width=7)
    sd.rounded_rectangle([104, 1085, W - 104, 1142], radius=24, fill=_rgba(theme["bg1"], 224))
    for s in range(3):
        sx = slot_x[s]
        sd.ellipse([sx - 96, 1094, sx + 96, 1132], fill=(6, 10, 20, 210))
        if s == win_slot:
            sd.ellipse([sx - 95, base_y + 52 - 95, sx + 95, base_y + 52 + 95], outline=theme["ok"], width=8)
            paste_center(sol_img, prize_sp, sx, base_y + 52)
            paste_center(sol_img, cup_num_sps[s], sx, base_y - 180)
        else:
            paste_center(sol_img, cup_num_sps[s], sx, base_y)
    draw_centered_text(sd, f"Doğru kutu: #{win_slot + 1}", y_center=1460, font_size=48, font_kind="bold", fill=theme["ok"], stroke_w=3, stroke_fill=(6, 8, 18))
    sol_img.convert("RGB").save(out_sol, "JPEG", quality=94)

    sfx_wav, audio_m4a = tmp_dir / "sfx.wav", tmp_dir / "audio.m4a"
    build_arcade_sfx_wav(total_dur, [("go", cur_t)] + swap_cues + cues_end, sfx_wav)
    mix_audio(sfx_wav, [(f"Gözünü {tr_lower(prize_name)} ödülünden ayırma! Kutular hızla karışıyor!", 0.20)] + tts_tail, audio_m4a, tmp_dir)
    finalize_mp4(silent_mp4, audio_m4a, out_mp4)

    return {
        "game_type": "SHELL",
        "variant": prize_kind,
        "first_comment": "1 mi, 2 mi, 3 mü? Sadece rakamı yorumda bırak, sonucu Story'de kontrol et! 👇",
        "caption": make_caption(
            diff_label,
            f"🎁 {prize_name} hızla karışıyor! Gözünü kaybetmeden doğru kutuyu bulabilir misin?",
            "1 mi, 2 mi, 3 mü? Tahminini yoruma yaz, arkadaşına gönder.",
            due_label,
            ["kututakibi", "takipoyunu", "dikkatoyunu", "refleks", "gorseloyun"],
        ),
    }


# ---------------- OYUN 5: HIZLI SAYIM ----------------

def build_game_count(ctx: dict, out_mp4: Path, out_cover: Path, out_sol: Path) -> dict:
    theme, ep, rng, tmp_dir = ctx["theme"], ctx["episode"], ctx["rng"], ctx["tmp_dir"]
    bg_video, bg_frame, use_vbg = ctx["bg_video"], ctx["bg_frame"], ctx["use_vbg"]
    hide_ans, due_label, diff_label = ctx["hide_answer"], ctx["due_label"], ctx["diff_label"]

    shapes = [("diamond", "ELMAS"), ("car", "ARABA"), ("star", "YILDIZ"), ("rocket", "ROKET"), ("crown", "TAÇ")]
    combos = [(s, sn, cn, cc) for s, sn in shapes for cn, cc in OBJ_COLORS.items()]
    t_shape, t_name, t_col_name, t_col = choose_fresh(combos, lambda x: f"{x[0]}_{x[2]}", "COUNT", ctx["recent_variants"], rng)
    target_sp = get_sprite(t_shape, 128, t_col, "normal", (255, 255, 255))

    other_colors = [(n, c) for n, c in OBJ_COLORS.items() if n != t_col_name]
    other_shapes = [(s, n) for s, n in shapes if s != t_shape]
    decoy_sps = [
        get_sprite(t_shape, 128, other_colors[0][1], "normal", (255, 255, 255)),
        get_sprite(other_shapes[0][0], 128, t_col, "normal", (255, 255, 255)),
        get_sprite(other_shapes[1][0], 128, other_colors[1][1], "normal", (255, 255, 255)),
    ]

    target_count, decoy_count = rng.randint(5, 8), rng.randint(8, 10)
    kind_list = ["T"] * target_count + ["D"] * decoy_count
    rng.shuffle(kind_list)

    lanes_y, lane_next_t, travel_dur, items = [640, 905, 1170], [0.0, 0.35, 0.70], 2.05, []
    for k in kind_list:
        ln = min(range(3), key=lambda l_i: lane_next_t[l_i])
        st = lane_next_t[ln]
        lane_next_t[ln] += rng.uniform(0.95, 1.32)
        items.append((ln, st, target_sp if k == "T" else rng.choice(decoy_sps), 1 if ln % 2 == 0 else -1))
    play_dur = max(st for _, st, _, _ in items) + travel_dur + 0.3

    opt_set = sorted({target_count, max(3, target_count - 1), target_count + 1, target_count + 2 if target_count < 8 else target_count - 2})
    if len(opt_set) < 4:
        opt_set = [4, 5, 6, 7]
    if target_count not in opt_set:
        opt_set[1] = target_count
    opt_set = sorted(opt_set)
    labels, correct_idx = ["A", "B", "C", "D"], opt_set.index(target_count)

    def preview_fn(c_img: Image.Image, c_draw: ImageDraw.ImageDraw):
        paste_center(c_img, get_sprite(t_shape, 185, t_col, "normal", (255, 255, 255)), 540, 975)
        paste_center(c_img, get_sprite(other_shapes[0][0], 115, other_colors[0][1], "normal", (255, 255, 255)), 260, 1020, 0.72)
        paste_center(c_img, get_sprite(other_shapes[1][0], 115, other_colors[1][1], "normal", (255, 255, 255)), 820, 1020, 0.72)
        draw_pill(c_draw, f"SADECE {t_col_name} {t_name}", y_center=1185, font_size=34, bg=_rgba(theme["bg1"], 232), fg=theme["accent"], outline=theme["accent"], outline_w=3, pad_x=28, pad_y=10, radius=14)

    cover_img = render_cover_frame(theme, ep, bg_frame, diff_label, ["KAÇ TANE", "GEÇTİ?"], f"{t_col_name} {t_name} SAY", preview_fn, out_cover)

    def draw_arena(sub: str, badge_txt: str, cur_t: float | None = None, prog: float | None = None, footer_hint: str = "") -> tuple[Image.Image, ImageDraw.ImageDraw]:
        fr, d = new_frame_canvas(theme, ep, use_vbg)
        draw_header(d, theme, badge_txt, ep, f"{t_col_name} {t_name} SAY!", sub)
        d.rounded_rectangle([68, 480, W - 68, 1340], radius=36, fill=_rgba(theme["panel"], 188), outline=theme["panel_border"], width=5)
        for ly in lanes_y:
            d.line([(98, ly), (W - 98, ly)], fill=_rgba(theme["grid_dot"], 220), width=4)
        if cur_t is not None:
            for ln, st, sp, direction in items:
                p = (cur_t - st) / travel_dur
                if 0.0 <= p <= 1.0:
                    x = (-80 + (W + 160) * p) if direction == 1 else ((W + 80) - (W + 160) * p)
                    paste_center(fr, sp, x, lanes_y[ln])
        draw_footer(d, theme, footer_hint, progress=prog)
        return fr, d

    silent_mp4 = tmp_dir / "silent.mp4"
    vw = VideoWriter(silent_mp4, tmp_dir / "ff.log", bg_video)
    vw.write(cover_img, repeat=6)

    f_intro, d_in = draw_arena("Diğer şekil ve renkleri sayma!", diff_label, footer_hint="Hazır ol, başlıyor!")
    draw_centered_text(d_in, "HEDEF OBJE:", y_center=730, font_size=40, font_kind="bold", fill=theme["muted"])
    paste_center(f_intro, get_sprite(t_shape, 220, t_col, "normal", (255, 255, 255)), 540, 930)
    draw_pill(d_in, f"{t_col_name} {t_name}", y_center=1130, font_size=42, bg=t_col, fg=(12, 14, 24), pad_x=38, pad_y=12, radius=16)
    vw.write(f_intro, repeat=72)

    play_t = vw.frames / FPS
    n_play = int(round(play_dur * FPS))
    for i in range(n_play):
        fr, _ = draw_arena("SADECE HEDEFİ SAY", "SAYIM BAŞLADI", cur_t=i / FPS, prog=1.0 - i / n_play, footer_hint="Dikkatini dağıtma!")
        vw.write(fr)

    def draw_options_frame(show_answer: bool, mystery_end: bool = False) -> Image.Image:
        fr, d = new_frame_canvas(theme, ep, use_vbg)
        title_txt = f"TAM {target_count} TANE!" if show_answer else "KAÇ TANE GEÇTİ?"
        sub_txt = f"{t_col_name} {t_name} sayısı" if show_answer else (f"Çözüm saat {due_label} Story'de!" if mystery_end else "Doğru şıkkı aklında tut!")
        badge_txt = "ÇÖZÜM" if show_answer else ("YORUMA YAZ" if mystery_end else "TAHMİN ANI")
        draw_header(d, theme, badge_txt, ep, title_txt, sub_txt)
        d.rounded_rectangle([68, 480, W - 68, 1340], radius=36, fill=_rgba(theme["panel"], 198), outline=theme["ok"] if show_answer else theme["panel_border"], width=6)
        for i, (cx, cy) in enumerate(((320, 665), (760, 665), (320, 865), (760, 865))):
            is_ok = show_answer and i == correct_idx
            d.rounded_rectangle([cx - 185, cy - 75, cx + 185, cy + 75], radius=24, fill=theme["ok"] if is_ok else _rgba(theme["bg1"], 226), outline=theme["ok"] if is_ok else theme["grid_dot"], width=6)
            draw_centered_text(d, f"{labels[i]})  {opt_set[i]}", y_center=cy, x_center=cx, font_size=62, font_kind="display", fill=(10, 18, 16) if is_ok else theme["text"])
        if show_answer:
            mini_sp = get_sprite(t_shape, 92, t_col, "normal", (255, 255, 255))
            cols = min(4, target_count)
            rows = math.ceil(target_count / cols)
            for idx in range(target_count):
                rr, cc = divmod(idx, cols)
                cnt_row = cols if rr < rows - 1 else (target_count - rr * cols)
                paste_center(fr, mini_sp, 540 + (cc - (cnt_row - 1) / 2) * 145, 1090 + rr * 135)
        elif mystery_end:
            draw_pill(d, f"A, B, C, D? · ÇÖZÜM {due_label}", y_center=1130, font_size=36, bg=theme["accent"], fg=(10, 14, 24), pad_x=34, pad_y=14, radius=16)
        else:
            draw_centered_text(d, "Doğru cevap birazdan açılıyor...", y_center=1130, font_size=38, font_kind="bold", fill=theme["accent"])
        draw_footer(d, theme, "İlk seferde bildin mi?" if show_answer else "Şıkkını yoruma bırak!")
        return fr

    guess_t = vw.frames / FPS
    if hide_ans:
        vw.write(draw_options_frame(False, mystery_end=True), repeat=120)
        cues_end = [("tick", guess_t + 0.8), ("tick", guess_t + 1.8), ("whoosh", guess_t + 2.8)]
        tts_tail = [("Kaç tane geçti? Şıkkını yoruma yaz! Doğru cevap birazdan hikayede!", guess_t + 0.05)]
    else:
        vw.write(draw_options_frame(False), repeat=90)
        rev_t = vw.frames / FPS
        vw.write(draw_options_frame(True), repeat=105)
        cues_end = [("tick", guess_t + 0.8), ("tick", guess_t + 1.8), ("reveal", rev_t)]
        tts_tail = [
            ("Kaç tane geçti? Şıkkını seç!", guess_t + 0.05),
            (f"Doğru cevap {target_count} tane!", rev_t + 0.10),
        ]
    total_dur = vw.close()

    sol_img, sd = render_solution_story_base(theme, ep, bg_frame, f"DOĞRU CEVAP: {labels[correct_idx]}) {target_count}")
    sd.rounded_rectangle([72, 490, W - 72, 1340], radius=38, fill=_rgba(theme["panel"], 212), outline=theme["ok"], width=7)
    draw_pill(sd, f"{t_col_name} {t_name}: {target_count} TANE", y_center=620, font_size=44, bg=theme["ok"], fg=(10, 18, 16), pad_x=40, pad_y=14, radius=18)
    mini_sp = get_sprite(t_shape, 130, t_col, "normal", (255, 255, 255))
    cols = min(4, target_count)
    rows = math.ceil(target_count / cols)
    for idx in range(target_count):
        rr, cc = divmod(idx, cols)
        cnt_row = cols if rr < rows - 1 else (target_count - rr * cols)
        mx, my = 540 + (cc - (cnt_row - 1) / 2) * 185, 870 + rr * 210
        paste_center(sol_img, mini_sp, mx, my)
        draw_pill(sd, str(idx + 1), y_center=int(my + 86), x_center=int(mx), font_size=26, bg=theme["bg1"], fg=theme["accent"], outline=theme["accent"], outline_w=2, pad_x=16, pad_y=4, radius=12)
    sol_img.convert("RGB").save(out_sol, "JPEG", quality=94)

    sfx_wav, audio_m4a = tmp_dir / "sfx.wav", tmp_dir / "audio.m4a"
    build_arcade_sfx_wav(total_dur, [("go", play_t)] + cues_end, sfx_wav)
    mix_audio(sfx_wav, [(f"Sadece {tr_lower(t_col_name)} {tr_lower(t_name)} say! Başladı!", 0.20)] + tts_tail, audio_m4a, tmp_dir)
    finalize_mp4(silent_mp4, audio_m4a, out_mp4)

    return {
        "game_type": "COUNT",
        "variant": f"{t_shape}_{t_col_name}",
        "first_comment": "A, B, C, D? Doğru cevabı açmadan önce tahminini yorumda bırak! 👇",
        "caption": make_caption(
            diff_label,
            f"🎯 Ekrandan kaç tane {t_col_name} {t_name} geçti? Karıştırmadan sayabilir misin?",
            "Sadece şıkkı yaz (A/B/C/D). Arkadaşına gönder, dikkatini test et!",
            due_label,
            ["sayimtesti", "dikkattesti", "gorselzeka", "oyun", "odak"],
        ),
    }


# ---------------- MOD SEÇİMİ VE HAZIRLIK ----------------

GAME_BUILDERS = {
    "FIND_ODD": build_game_find_odd,
    "CATCH": build_game_catch,
    "DIFF": build_game_diff,
    "SHELL": build_game_shell,
    "COUNT": build_game_count,
}

MODE_ALIASES = {
    "FIND_ODD": "FIND_ODD",
    "FARKLIYI_BUL": "FIND_ODD",
    "OBJEYI_BUL": "FIND_ODD",
    "CATCH": "CATCH",
    "NESNEYI_YAKALA": "CATCH",
    "DIFF": "DIFF",
    "FARKI_BUL": "DIFF",
    "SHELL": "SHELL",
    "KUTU_TAKIBI": "SHELL",
    "COUNT": "COUNT",
    "HIZLI_SAYIM": "COUNT",
}


def pick_game_type(requested: str, episode: int) -> str:
    req = tr_upper((requested or "auto").strip())
    if req in MODE_ALIASES:
        return MODE_ALIASES[req]
    order = ["FIND_ODD", "CATCH", "DIFF", "SHELL", "COUNT"]
    return order[(episode - 6) % len(order)]


def stage_prepare(mode_arg: str) -> None:
    if OUTPUT_DIR.exists():
        shutil.rmtree(OUTPUT_DIR)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    SOLUTIONS_DIR.mkdir(parents=True, exist_ok=True)
    tmp_dir = OUTPUT_DIR / "_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    now_trt = datetime.now(TRT)
    state = load_state()
    episode = int(state.get("episode", 5)) + 1
    game_type = pick_game_type(mode_arg, episode)
    theme = THEMES[episode % len(THEMES)]
    ts = int(time.time())

    is_boss = now_trt.hour >= 20
    diff_label = "ZOR · BOSS" if is_boss else ("ORTA" if now_trt.hour >= 15 else "ISINMA")
    if HIDE_SOLUTION_MODE == "all":
        hide_answer = True
    elif HIDE_SOLUTION_MODE == "none":
        hide_answer = False
    else:
        hide_answer = is_boss
    due_label = next_story_label(now_trt)

    bg_raw_path = tmp_dir / "bg_raw.mp4"
    bg_video, used_vid, next_q_idx = fetch_pixabay_video(state, bg_raw_path)
    used_local_asset = ""
    if bg_video is None:
        bg_video, used_local_asset = pick_local_asset(state, bg_raw_path)

    bg_frame = extract_bg_frame(bg_video, tmp_dir / "bg_frame.jpg") if bg_video else None
    use_vbg = bg_video is not None

    video_name = f"reel_ep{episode:02d}_{ts}.mp4"
    cover_name = f"cover_ep{episode:02d}_{ts}.jpg"
    sol_name = f"solution_ep{episode:02d}_{ts}.jpg"

    rng = random.Random(ts ^ (episode * 7919))
    print(f"[PREPARE] {now_trt.isoformat()} | ep=#{episode:02d} | game={game_type} | level={diff_label} | hide_ans={hide_answer} | story={due_label} | video={'pixabay:' + used_vid if used_vid else (used_local_asset or 'fallback_theme')}")
    ctx = {
        "theme": theme,
        "episode": episode,
        "rng": rng,
        "tmp_dir": tmp_dir,
        "bg_video": bg_video,
        "bg_frame": bg_frame,
        "use_vbg": use_vbg,
        "hide_answer": hide_answer,
        "due_label": due_label,
        "diff_label": diff_label,
        "recent_variants": state.get("recent_variants", []),
    }
    meta = GAME_BUILDERS[game_type](ctx, OUTPUT_DIR / video_name, OUTPUT_DIR / cover_name, OUTPUT_DIR / sol_name)

    # Çözüm Story görselini kalıcı solutions/ klasörüne yedekle (output/ sonraki turda silinse de bozulmaz)
    shutil.copy2(OUTPUT_DIR / sol_name, SOLUTIONS_DIR / sol_name)
    keep_files = {sol_name}
    prev_pend = state.get("pending_solution")
    if isinstance(prev_pend, dict) and prev_pend.get("file"):
        keep_files.add(prev_pend["file"])
    old_files = sorted(SOLUTIONS_DIR.glob("solution_*.jpg"), key=lambda p: p.stat().st_mtime)
    for old_f in old_files[:-4]:
        if old_f.name not in keep_files:
            old_f.unlink(missing_ok=True)

    shutil.rmtree(tmp_dir, ignore_errors=True)

    manifest = {
        "episode": episode,
        "game_type": game_type,
        "difficulty": diff_label,
        "hide_answer": hide_answer,
        "due_label": due_label,
        "variant": meta.get("variant", ""),
        "used_video_id": used_vid,
        "used_local_asset": used_local_asset,
        "next_query_idx": next_q_idx,
        "video_file": video_name,
        "cover_file": cover_name,
        "solution_file": sol_name,
        "first_comment": meta.get("first_comment", ""),
        "caption": meta["caption"],
        "generated_at": now_trt.isoformat(),
    }
    with MANIFEST_PATH.open("w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print(f"[PREPARE OK] video={video_name} | cover={cover_name} | solution={sol_name}")


# ---------------- INSTAGRAM GRAPH API YAYIN ----------------

def wait_for_url(url: str, timeout_s: int = 90) -> None:
    deadline = time.time() + timeout_s
    last_status = None
    while time.time() < deadline:
        try:
            r = requests.head(url, timeout=15, allow_redirects=True)
            last_status = r.status_code
            if r.status_code == 200:
                return
            if r.status_code == 405:
                rg = requests.get(url, timeout=15, stream=True)
                last_status = rg.status_code
                rg.close()
                if last_status == 200:
                    return
        except Exception as exc:
            last_status = str(exc)
        time.sleep(5)
    raise RuntimeError(f"Medya URL erişilebilir değil ({last_status}): {url}")


def ig_post(endpoint: str, payload: dict) -> dict:
    url = f"https://graph.facebook.com/{GRAPH_VERSION}/{endpoint}"
    resp = requests.post(url, data={**payload, "access_token": IG_ACCESS_TOKEN}, timeout=60)
    data = resp.json()
    if resp.status_code >= 400 or "error" in data:
        raise RuntimeError(f"IG API POST hatası ({endpoint}): {data}")
    return data


def ig_wait_container(container_id: str, timeout_s: int = 300) -> None:
    url = f"https://graph.facebook.com/{GRAPH_VERSION}/{container_id}"
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        resp = requests.get(url, params={"fields": "status_code,status", "access_token": IG_ACCESS_TOKEN}, timeout=30)
        data = resp.json()
        code = data.get("status_code")
        print(f"  [CONTAINER {container_id}] status={code}")
        if code in ("FINISHED", "PUBLISHED"):
            return
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Container başarısız ({container_id}): {data}")
        time.sleep(8)
    raise TimeoutError(f"Container zaman aşımına uğradı: {container_id}")


def post_first_comment(media_id: str, message: str) -> str | None:
    if not media_id or not message:
        return None
    try:
        res = ig_post(f"{media_id}/comments", {"message": message})
        cid = res.get("id")
        print(f"[COMMENT OK] media={media_id} | comment={cid}")
        return cid
    except Exception as exc:
        print(f"[WARN] İlk yorum atılamadı (instagram_manage_comments iznini kontrol et): {exc}")
        return None


def _publish_story_file(sol_file: str, ep_num: int | str) -> str:
    sol_url = f"https://raw.githubusercontent.com/{REPO_SLUG}/main/solutions/{sol_file}"
    print(f"[STORY CHECK] {sol_url}")
    wait_for_url(sol_url, timeout_s=90)
    sres = ig_post(f"{IG_USER_ID}/media", {"media_type": "STORIES", "image_url": sol_url})
    scid = sres["id"]
    ig_wait_container(scid, timeout_s=180)
    spub = ig_post(f"{IG_USER_ID}/media_publish", {"creation_id": scid})
    story_id = spub.get("id")
    print(f"[STORY OK] #{ep_num} Çözüm Story | ID={story_id}")
    return story_id


def _attach_story_to_history(state: dict, ep_num: int, story_id: str) -> None:
    for item in reversed(state.get("history", [])):
        if item.get("episode") == ep_num:
            item["solution_story_id"] = story_id
            break


def stage_publish_story() -> None:
    state = load_state()
    pending = state.get("pending_solution")
    if not isinstance(pending, dict) or not pending.get("file"):
        print("[SKIP] Bekleyen çözüm Story yok.")
        return

    ep_num = pending.get("episode")
    sol_file = pending["file"]
    if DRY_RUN:
        exists_local = (SOLUTIONS_DIR / sol_file).exists()
        print(f"[SKIP DRY_RUN] Yayınlanacak Story: #{ep_num} | file={sol_file} | local_ok={exists_local}")
        return
    if not IG_USER_ID or not IG_ACCESS_TOKEN or not REPO_SLUG:
        raise ValueError("IG_USER_ID, IG_ACCESS_TOKEN veya REPO_SLUG eksik.")

    story_id = _publish_story_file(sol_file, ep_num)
    _attach_story_to_history(state, ep_num, story_id)
    state["pending_solution"] = None
    save_state(state)

    msg = f"@{IG_HANDLE} #{ep_num} Çözüm Story yayında! ID={story_id}"
    print(f"[STORY DONE] {msg}")
    notify_telegram(msg)


def stage_publish_reel() -> None:
    if DRY_RUN:
        print("[SKIP] DRY_RUN=true olduğu için yayın atlandı.")
        return
    if not MANIFEST_PATH.exists():
        raise FileNotFoundError("output/manifest.json bulunamadı.")
    if not IG_USER_ID or not IG_ACCESS_TOKEN or not REPO_SLUG:
        raise ValueError("IG_USER_ID, IG_ACCESS_TOKEN veya REPO_SLUG eksik.")

    with MANIFEST_PATH.open("r", encoding="utf-8") as f:
        m = json.load(f)

    state = load_state()

    # Önceki saatten kalan yayınlanmamış bir çözüm Story varsa kaybolmasın diye önce onu at
    prev_pending = state.get("pending_solution")
    if isinstance(prev_pending, dict) and prev_pending.get("file") and prev_pending.get("episode") != m["episode"]:
        try:
            old_sid = _publish_story_file(prev_pending["file"], prev_pending.get("episode"))
            _attach_story_to_history(state, prev_pending.get("episode"), old_sid)
            state["pending_solution"] = None
        except Exception as exc:
            print(f"[WARN] Önceki bekleyen Story atılamadı: {exc}")

    base = f"https://raw.githubusercontent.com/{REPO_SLUG}/main/output"
    video_url, cover_url = f"{base}/{m['video_file']}", f"{base}/{m['cover_file']}"
    for u in (video_url, cover_url):
        print(f"[CHECK] {u}")
        wait_for_url(u)

    reel_payload = {
        "media_type": "REELS",
        "video_url": video_url,
        "cover_url": cover_url,
        "thumb_offset": "0",
        "caption": m["caption"],
        "share_to_feed": "true",
    }
    try:
        res = ig_post(f"{IG_USER_ID}/media", reel_payload)
    except Exception as exc:
        print(f"[WARN] cover_url reddedildi, thumb_offset=0 ile deneniyor: {exc}")
        reel_payload.pop("cover_url", None)
        res = ig_post(f"{IG_USER_ID}/media", reel_payload)

    cid = res["id"]
    ig_wait_container(cid, timeout_s=360)
    pub = ig_post(f"{IG_USER_ID}/media_publish", {"creation_id": cid})
    reel_id = pub.get("id")
    print(f"[REELS OK] #{m['episode']:02d} | {m['game_type']} | ID={reel_id}")

    comment_id = post_first_comment(reel_id, m.get("first_comment", ""))

    story_id = None
    if IMMEDIATE_STORY:
        try:
            time.sleep(8)
            story_id = _publish_story_file(m["solution_file"], m["episode"])
            state["pending_solution"] = None
        except Exception as exc:
            print(f"[WARN] Anında Çözüm Story atılamadı, sıraya alındı: {exc}")
            state["pending_solution"] = {
                "episode": m["episode"],
                "file": m["solution_file"],
                "game_type": m["game_type"],
                "due_label": m.get("due_label", ""),
                "reel_id": reel_id,
                "queued_at": datetime.now(TRT).isoformat(),
            }
    else:
        state["pending_solution"] = {
            "episode": m["episode"],
            "file": m["solution_file"],
            "game_type": m["game_type"],
            "due_label": m.get("due_label", ""),
            "reel_id": reel_id,
            "queued_at": datetime.now(TRT).isoformat(),
        }

    state["episode"] = m["episode"]
    state["query_idx"] = m.get("next_query_idx", state.get("query_idx", 0))
    if m.get("used_video_id"):
        state["used_video_ids"] = (state.get("used_video_ids", []) + [str(m["used_video_id"])])[-50:]
    if m.get("used_local_asset"):
        state["used_local_assets"] = (state.get("used_local_assets", []) + [m["used_local_asset"]])[-10:]
    state["recent_games"] = (state.get("recent_games", []) + [m["game_type"]])[-20:]
    state["recent_variants"] = (state.get("recent_variants", []) + [f"{m['game_type']}:{m.get('variant', '')}"])[-20:]
    state.setdefault("history", []).append({
        "episode": m["episode"],
        "game_type": m["game_type"],
        "difficulty": m.get("difficulty", ""),
        "variant": m.get("variant", ""),
        "video_id": m.get("used_video_id") or m.get("used_local_asset") or "fallback",
        "ig_media_id": reel_id,
        "first_comment_id": comment_id,
        "solution_story_id": story_id,
        "published_at": datetime.now(TRT).isoformat(),
    })
    save_state(state)

    st_note = f"Story={story_id}" if story_id else f"Story {m.get('due_label', '')} saatinde otomatik"
    msg = f"@{IG_HANDLE} #{m['episode']:02d} [{m.get('difficulty', '')}] yayında! Oyun={m['game_type']} | Reels={reel_id} | {st_note}"
    print(f"[PUB OK] {msg}")
    notify_telegram(msg)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=["prepare", "generate", "publish", "story", "all"], required=True)
    parser.add_argument("--mode", default="auto")
    args = parser.parse_args()

    if args.stage in ("prepare", "generate"):
        stage_prepare(args.mode)
    elif args.stage == "publish":
        stage_publish_reel()
    elif args.stage == "story":
        stage_publish_story()
    else:
        stage_prepare(args.mode)
        stage_publish_reel()


if __name__ == "__main__":
    main()
