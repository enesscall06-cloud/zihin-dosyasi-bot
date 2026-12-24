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
DRY_RUN = os.environ.get("DRY_RUN", "false").strip().lower() == "true"
IMMEDIATE_STORY = os.environ.get("IMMEDIATE_STORY", "false").strip().lower() == "true"
# boss_only = sadece 21:30 ZOR/BOSS bölümünde cevap videoda gizlenir
# all = tüm oyunlarda cevap videoda gizlenir (Story'de açılır)
# none = tüm oyunlarda video sonunda cevap gösterilir
HIDE_SOLUTION_MODE = (os.environ.get("HIDE_SOLUTION_MODE") or "boss_only").strip().lower()

STORY_SLOTS = [(14, 30), (20, 30), (23, 30)]

# Ardışık videoların tekdüze ses/hız kalıbına düşmemesi için dönüşümlü Türkçe sesler
TTS_PROFILES = [
    ("tr-TR-AhmetNeural", "+20%"),
    ("tr-TR-EmelNeural", "+17%"),
    ("tr-TR-AhmetNeural", "+24%"),
    ("tr-TR-EmelNeural", "+22%"),
]

PIXABAY_QUERIES = [
    "colorful neon tunnel",
    "abstract liquid neon",
    "retro synthwave grid",
    "glowing sparks dark",
    "cyberpunk city rain",
    "bright bokeh lights",
    "laser light show",
    "golden particles dark",
    "futuristic tunnel loop",
    "colorful smoke abstract",
    "aurora borealis night",
    "neon waves abstract",
]

THEMES = [
    {
        "name": "cobalt",
        "bg1": (10, 20, 52),
        "bg2": (20, 46, 102),
        "panel": (12, 22, 52),
        "panel_border": (78, 156, 255),
        "accent": (255, 206, 0),
        "accent2": (0, 232, 255),
        "danger": (255, 62, 88),
        "ok": (0, 238, 146),
        "text": (255, 255, 255),
        "muted": (206, 222, 248),
        "grid_dot": (58, 98, 174),
    },
    {
        "name": "emerald",
        "bg1": (6, 32, 36),
        "bg2": (14, 68, 66),
        "panel": (8, 36, 40),
        "panel_border": (0, 240, 180),
        "accent": (255, 218, 10),
        "accent2": (0, 246, 204),
        "danger": (255, 76, 82),
        "ok": (46, 255, 152),
        "text": (255, 255, 255),
        "muted": (200, 236, 230),
        "grid_dot": (38, 122, 116),
    },
    {
        "name": "crimson",
        "bg1": (38, 10, 28),
        "bg2": (82, 20, 50),
        "panel": (42, 12, 32),
        "panel_border": (255, 92, 128),
        "accent": (255, 218, 12),
        "accent2": (255, 116, 146),
        "danger": (255, 56, 90),
        "ok": (0, 242, 154),
        "text": (255, 255, 255),
        "muted": (244, 214, 224),
        "grid_dot": (126, 46, 82),
    },
    {
        "name": "violet",
        "bg1": (22, 12, 52),
        "bg2": (54, 26, 108),
        "panel": (26, 14, 60),
        "panel_border": (186, 134, 255),
        "accent": (0, 245, 212),
        "accent2": (255, 162, 24),
        "danger": (255, 68, 108),
        "ok": (64, 255, 164),
        "text": (255, 255, 255),
        "muted": (224, 214, 248),
        "grid_dot": (92, 58, 162),
    },
    {
        "name": "sunset",
        "bg1": (36, 14, 34),
        "bg2": (96, 34, 28),
        "panel": (38, 16, 32),
        "panel_border": (255, 148, 62),
        "accent": (255, 224, 48),
        "accent2": (255, 102, 156),
        "danger": (255, 52, 82),
        "ok": (40, 246, 160),
        "text": (255, 255, 255),
        "muted": (248, 222, 206),
        "grid_dot": (132, 66, 56),
    },
    {
        "name": "ocean",
        "bg1": (6, 24, 42),
        "bg2": (12, 62, 92),
        "panel": (8, 28, 48),
        "panel_border": (56, 222, 255),
        "accent": (255, 198, 24),
        "accent2": (92, 255, 206),
        "danger": (255, 78, 102),
        "ok": (54, 250, 168),
        "text": (255, 255, 255),
        "muted": (200, 232, 248),
        "grid_dot": (38, 110, 146),
    },
]

OBJ_COLORS = {
    "KIRMIZI": (255, 62, 82),
    "SARI": (255, 218, 0),
    "MAVİ": (0, 198, 255),
    "YEŞİL": (0, 236, 132),
    "MOR": (198, 114, 255),
    "TURUNCU": (255, 134, 22),
}

SEND_HOOKS = [
    "Arkadaş grubunun en dikkatli kişisine at — bakalım kaç saniyede çözecek?",
    "Gözü keskin olduğunu iddia eden arkadaşına gönder, hodri meydan!",
    "Bunu tek seferde yapanla iddia oynama. Arkadaşına yolla, test et!",
    "Senin skorun ne? Ekranı en yakın arkadaşına atıp kapışın!",
    "Çoğu kişi ilk denemede yanılıyor. Bakalım arkadaşın geçebilecek mi?",
]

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


def _blend_rgb(c1: tuple, c2: tuple, t: float) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def _pick_distinct_color(base_col: tuple[int, int, int], pool: list[tuple[int, int, int]]) -> tuple[int, int, int]:
    candidates = sorted(pool, key=lambda c: sum(abs(c[k] - base_col[k]) for k in range(3)), reverse=True)
    for c in candidates:
        if sum(abs(c[k] - base_col[k]) for k in range(3)) >= 210:
            return c
    return candidates[0]


def _make_four_options(target: int, min_val: int = 1, max_val: int = 12) -> list[int]:
    opts = {target}
    for delta in (-1, 1, -2, 2, -3, 3):
        if len(opts) >= 4:
            break
        v = target + delta
        if min_val <= v <= max_val:
            opts.add(v)
    cur = min_val
    while len(opts) < 4:
        opts.add(cur)
        cur += 1
    return sorted(opts)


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

    for offset in range(min(6, n_q)):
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
                img = ImageEnhance.Brightness(img).enhance(0.72)
                img = ImageEnhance.Color(img).enhance(1.18)
                img = ImageEnhance.Contrast(img).enhance(1.08)
                return img
        except Exception:
            continue
    return None


# ---------------- TEMEL ÇİZİM VE HAREKET YARDIMCILARI ----------------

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
        draw.rectangle([0, y, W, y + 2], fill=_blend_rgb(c1, c2, t))
    dot_col = theme["grid_dot"]
    for gy in range(40, H, 64):
        for gx in range(36, W, 64):
            draw.ellipse([gx - 2, gy - 2, gx + 2, gy + 2], fill=dot_col)
    ac, ac2 = theme["accent"], theme["accent2"]
    draw.polygon([(0, 0), (340, 0), (0, 280)], fill=(ac[0] // 5 + c1[0], ac[1] // 5 + c1[1], ac[2] // 5 + c1[2]))
    draw.polygon([(W, H), (W - 360, H), (W, H - 290)], fill=(ac2[0] // 5 + c2[0], ac2[1] // 5 + c2[1], ac2[2] // 5 + c2[2]))
    draw.line([(0, 280), (340, 0)], fill=ac, width=5)
    draw.line([(W - 360, H), (W, H - 290)], fill=ac2, width=5)
    return img


def draw_ambient_particles(draw: ImageDraw.ImageDraw, theme: dict, t_s: float) -> None:
    """Video üstüne hafif hareketli ışık parçacıkları ekler (her kare canlı hissiyat)."""
    ac, ac2 = theme["accent"], theme["accent2"]
    for i in range(10):
        px = (i * 119 + 70 + 36 * math.sin(t_s * 1.1 + i * 1.7)) % W
        py = (H - ((t_s * (46 + (i % 4) * 18) + i * 195) % H))
        r = 3 + (i % 3) * 2
        col = _rgba(ac if i % 2 == 0 else ac2, 72 + (i % 3) * 18)
        draw.ellipse([px - r, py - r, px + r, py + r], fill=col)


def new_frame_canvas(theme: dict, episode: int, use_video_bg: bool, t_s: float = 0.0) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    if use_video_bg:
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    else:
        img = draw_sharp_bg(theme, episode).convert("RGBA")
    d = ImageDraw.Draw(img, "RGBA")
    draw_ambient_particles(d, theme, t_s)
    return img, d


def new_static_canvas(theme: dict, episode: int, bg_frame: Image.Image | None) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    if bg_frame is not None:
        img = bg_frame.convert("RGBA")
        veil = Image.new("RGBA", (W, H), (8, 12, 24, 82))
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
        if tw <= max_width or cur <= 16:
            break
        cur -= 2
    tx = x_center - tw / 2 - bbox[0]
    ty = y_center - th / 2 - bbox[1]
    if shadow:
        draw.text(
            (tx + shadow[0], ty + shadow[1]),
            text,
            font=font,
            fill=(0, 0, 0, 215),
            stroke_width=stroke_w,
            stroke_fill=(0, 0, 0, 185),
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
        if tw + pad_x * 2 <= max_width or cur <= 14:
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


def draw_header(draw: ImageDraw.ImageDraw, theme: dict, badge_text: str, episode: int, title_text: str, sub_text: str = "", urgent: bool = False) -> None:
    corner_col = theme["danger"] if urgent else theme["accent"]
    draw_frame_corners(draw, corner_col)
    draw_pill(draw, f"BÖLÜM #{episode:02d}", y_center=212, x_center=205, font_size=30, bg=_rgba(theme["panel"], 215), fg=theme["muted"], outline=theme["panel_border"], outline_w=3, pad_x=26, pad_y=12, radius=14)
    badge_bg = theme["danger"] if urgent else theme["accent"]
    badge_fg = (255, 255, 255) if urgent else (12, 14, 24)
    draw_pill(draw, tr_upper(badge_text), y_center=212, x_center=795, font_size=30, bg=badge_bg, fg=badge_fg, pad_x=28, pad_y=12, radius=14)
    draw_centered_text(draw, tr_upper(title_text), y_center=326, font_size=78, font_kind="display", fill=theme["text"], max_width=920, stroke_w=5, stroke_fill=(6, 8, 18), shadow=(0, 6))
    if sub_text:
        draw_centered_text(draw, sub_text, y_center=406, font_size=34, font_kind="bold", fill=theme["danger"] if urgent else theme["accent2"], max_width=920, stroke_w=3, stroke_fill=(6, 8, 18))


def draw_footer(draw: ImageDraw.ImageDraw, theme: dict, hint_text: str = "", progress: float | None = None) -> None:
    if progress is not None:
        bx1, bx2, by = 92, W - 92, 1412
        draw.rounded_rectangle([bx1, by, bx2, by + 24], radius=12, fill=(255, 255, 255, 245))
        draw.rounded_rectangle([bx1 + 3, by + 3, bx2 - 3, by + 21], radius=9, fill=_rgba(theme["bg1"], 230))
        fill_w = max(14, int((bx2 - bx1 - 6) * max(0.0, min(1.0, progress))))
        bar_col = theme["danger"] if progress < 0.30 else theme["accent"]
        draw.rounded_rectangle([bx1 + 3, by + 3, bx1 + 3 + fill_w, by + 21], radius=9, fill=_rgba(bar_col, 255))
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


def make_silhouette(sprite: Image.Image, color: tuple[int, int, int], alpha: int = 115) -> Image.Image:
    sil = Image.new("RGBA", sprite.size, (*color, 0))
    mask = sprite.getchannel("A").point(lambda p: alpha if p > 80 else 0)
    sil.putalpha(mask)
    return sil


def choose_fresh(options: list, key_fn, game_type: str, recent_variants: list[str], rng: random.Random):
    recent_set = set(recent_variants[-14:])
    fresh = [opt for opt in options if f"{game_type}:{key_fn(opt)}" not in recent_set]
    return rng.choice(fresh or options)


# ---------------- ÖZEL KAPAK (BLURSUZ, AYRI UPLOAD) + ÇÖZÜM STORY ----------------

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

    draw_pill(d, f"BÖLÜM #{episode:02d}", y_center=312, font_size=34, bg=_rgba(theme["panel"], 224), fg=theme["muted"], outline=theme["panel_border"], outline_w=3, pad_x=34, pad_y=12, radius=14)
    draw_pill(d, tr_upper(badge), y_center=478, font_size=34, bg=theme["accent"], fg=(12, 14, 24), pad_x=34, pad_y=13, radius=16)

    if len(big_lines) == 1:
        draw_centered_text(d, tr_upper(big_lines[0]), y_center=620, font_size=104, font_kind="display", fill=theme["text"], max_width=920, stroke_w=6, stroke_fill=(6, 8, 18), shadow=(0, 8))
    else:
        draw_centered_text(d, tr_upper(big_lines[0]), y_center=588, font_size=86, font_kind="display", fill=theme["text"], max_width=920, stroke_w=5, stroke_fill=(6, 8, 18), shadow=(0, 7))
        draw_centered_text(d, tr_upper(big_lines[1]), y_center=684, font_size=90, font_kind="display", fill=theme["accent2"], max_width=920, stroke_w=5, stroke_fill=(6, 8, 18), shadow=(0, 7))

    d.rounded_rectangle([88, 760, W - 88, 1290], radius=38, fill=_rgba(theme["panel"], 194), outline=_rgba(theme["panel_border"], 255), width=6)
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
    draw_centered_text(d, "Sonraki meydan okumayı kaçırmamak için takip et!", y_center=1590, font_size=32, font_kind="bold", fill=theme["muted"], max_width=900, stroke_w=3, stroke_fill=(6, 8, 18))
    draw_centered_text(d, f"@{IG_HANDLE}", y_center=1680, font_size=38, font_kind="bold", fill=theme["accent"], max_width=500, stroke_w=3, stroke_fill=(6, 8, 18))
    return img, d


# ---------------- SES: 3 DİNAMİK MÜZİK STİLİ + DÖNÜŞÜMLÜ TTS ----------------

def build_arcade_sfx_wav(total_dur: float, cues: list[tuple[str, float]], out_wav: Path, style_idx: int = 0) -> None:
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

    mode = style_idx % 3
    if mode == 0:
        # Hızlı arcade bass + kick + hi-hat
        bass_notes = [110.0, 110.0, 130.8, 146.8, 110.0, 164.8, 146.8, 130.8]
        t_b, step_i = 0.0, 0
        while t_b < total_dur - 0.2:
            if step_i % 2 == 0:
                add_tone(t_b, 0.13, 128.0, 48.0, 0.12, decay=18.0)
            else:
                add_tone(t_b, 0.04, 880.0, 520.0, 0.036, decay=48.0)
            add_tone(t_b, 0.16, bass_notes[step_i % len(bass_notes)], bass_notes[step_i % len(bass_notes)] * 0.98, 0.045, decay=14.0)
            t_b += 0.34
            step_i += 1
    elif mode == 1:
        # Gerilimli yarışma nabzı
        t_b, step_i = 0.0, 0
        while t_b < total_dur - 0.2:
            if step_i % 4 == 0:
                add_tone(t_b, 0.16, 102.0, 42.0, 0.13, decay=15.0)
            add_tone(t_b, 0.055, 640.0 if step_i % 2 == 0 else 540.0, 420.0, 0.045, decay=38.0)
            if step_i % 4 == 2:
                add_tone(t_b, 0.12, 220.0, 196.0, 0.035, decay=18.0)
            t_b += 0.28
            step_i += 1
    else:
        # Neon arpeggio ritim
        arp = [220.0, 261.6, 329.6, 392.0, 329.6, 261.6]
        t_b, step_i = 0.0, 0
        while t_b < total_dur - 0.2:
            if step_i % 2 == 0:
                add_tone(t_b, 0.12, 118.0, 50.0, 0.11, decay=19.0)
            add_tone(t_b, 0.14, arp[step_i % len(arp)], arp[step_i % len(arp)], 0.036, decay=16.0)
            t_b += 0.31
            step_i += 1

    for kind, ts in cues:
        if kind == "tick":
            add_tone(ts, 0.065, 960.0, 880.0, 0.13, decay=28.0)
        elif kind == "pop":
            add_tone(ts, 0.08, 420.0, 780.0, 0.11, decay=22.0)
        elif kind == "go":
            add_tone(ts, 0.22, 660.0, 1320.0, 0.17, decay=6.5)
        elif kind == "whoosh":
            add_tone(ts, 0.20, 220.0, 580.0, 0.10, decay=10.0)
        elif kind == "swap":
            add_tone(ts, 0.085, 360.0, 650.0, 0.08, decay=20.0)
        elif kind == "reveal":
            add_tone(ts, 0.36, 523.25, 523.25, 0.13, decay=4.5)
            add_tone(ts + 0.07, 0.36, 659.25, 659.25, 0.13, decay=4.5)
            add_tone(ts + 0.14, 0.42, 783.99, 783.99, 0.14, decay=4.0)
            add_tone(ts + 0.22, 0.54, 1046.5, 1046.5, 0.16, decay=3.2)

    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(buf.tobytes())


async def _make_tts_clip(text: str, out_mp3: Path, voice: str, rate: str) -> bool:
    try:
        comm = edge_tts.Communicate(text=text, voice=voice, rate=rate)
        await comm.save(str(out_mp3))
        return out_mp3.exists() and out_mp3.stat().st_size > 200
    except Exception as exc:
        print(f"[WARN] TTS atlandı ({text[:30]}...): {exc}")
        return False


def mix_audio(sfx_wav: Path, tts_cues: list, out_m4a: Path, tmp_dir: Path, voice_profile: tuple[str, str]) -> None:
    voice, rate = voice_profile
    clips: list[tuple[Path, float]] = []
    for i, cue in enumerate(tts_cues):
        text, start_s = (cue, 0.10) if isinstance(cue, str) else cue
        mp3 = tmp_dir / f"tts_{i:02d}.mp3"
        try:
            if asyncio.run(_make_tts_clip(str(text), mp3, voice, rate)):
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
        filters.append(f"[{idx}:a]aresample=44100,aformat=channel_layouts=stereo,volume=1.60,adelay={ms}|{ms}[t{idx}]")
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
                f"eq=brightness=-0.14:contrast=1.08:saturation=1.20,fps={FPS},setpts=PTS-STARTPTS[bg];"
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


def make_caption(diff_label: str, hook_line: str, send_hook: str, due_label: str, hashtags: list[str]) -> str:
    # Instagram Aralık 2025 kuralı: en fazla 5 hedefli hashtag (marka etiketi dahil)
    clean_tags: list[str] = []
    for t in ["zihindosyasi"] + hashtags:
        t_clean = re.sub(r"[^a-zA-Z0-9_çğıöşüÇĞİÖŞÜ]", "", t).lower()
        if t_clean and t_clean not in clean_tags:
            clean_tags.append(t_clean)
        if len(clean_tags) == 5:
            break
    tag_line = " ".join(f"#{t}" for t in clean_tags)
    return (
        f"{hook_line}\n\n"
        f"{send_hook}\n"
        f"⏱️ [{diff_label}] Çözüm {due_label} gibi Story'de.\n\n"
        f"{tag_line}"
    )


# ---------------- OYUN 1: RENK TUZAĞI (STROOP — YENİ VİRAL MOD) ----------------

def build_game_stroop(ctx: dict, out_mp4: Path, out_cover: Path, out_sol: Path) -> dict:
    theme, ep, rng, tmp_dir = ctx["theme"], ctx["episode"], ctx["rng"], ctx["tmp_dir"]
    bg_video, bg_frame, use_vbg = ctx["bg_video"], ctx["bg_frame"], ctx["use_vbg"]
    hide_ans, due_label, diff_label = ctx["hide_answer"], ctx["due_label"], ctx["diff_label"]
    voice_profile, sfx_style, send_hook = ctx["voice_profile"], ctx["sfx_style"], ctx["send_hook"]

    color_items = list(OBJ_COLORS.items())
    target_name, target_rgb = choose_fresh(color_items, lambda x: x[0], "STROOP", ctx["recent_variants"], rng)
    other_cols = [(n, c) for n, c in color_items if n != target_name]

    n_items = rng.randint(10, 12)
    target_count = rng.randint(3, 5)
    slots = ["T"] * target_count + ["D"] * (n_items - target_count)
    rng.shuffle(slots)

    sequence: list[tuple[str, str, tuple[int, int, int], bool]] = []
    # (yazı_metni, gerçek_mürekkep_adı, gerçek_mürekkep_rgb, hedef_mi)
    for k in slots:
        if k == "T":
            word_name = rng.choice(other_cols)[0]  # Klasik tuzak: yazı farklı, renk hedef!
            sequence.append((word_name, target_name, target_rgb, True))
        else:
            ink_name, ink_rgb = rng.choice(other_cols)
            # Tuzakların yarısında kelime HEDEF rengin adını taşır!
            if rng.random() < 0.55:
                word_name = target_name
            else:
                word_name = rng.choice([n for n, _ in color_items if n != ink_name])
            sequence.append((word_name, ink_name, ink_rgb, False))

    opt_set = _make_four_options(target_count, min_val=1, max_val=min(8, n_items - 1))
    labels, correct_idx = ["A", "B", "C", "D"], opt_set.index(target_count)
    hit_nums = [i + 1 for i, item in enumerate(sequence) if item[3]]

    def preview_fn(c_img: Image.Image, c_draw: ImageDraw.ImageDraw):
        sample_word = other_cols[0][0]
        c_draw.rounded_rectangle([140, 825, W - 140, 1140], radius=30, fill=(12, 16, 28, 240), outline=target_rgb, width=7)
        draw_centered_text(c_draw, sample_word, y_center=982, font_size=148, font_kind="display", fill=target_rgb, max_width=720, stroke_w=5, stroke_fill=(6, 8, 18))
        draw_pill(c_draw, f"YAZIYI DEĞİL · {target_name} RENGİ SAY", y_center=1215, font_size=30, bg=target_rgb, fg=(10, 14, 24), pad_x=28, pad_y=10, radius=14)

    render_cover_frame(theme, ep, bg_frame, "RENK TUZAĞI", ["BEYNİN", "YANACAK!"], f"{target_name} RENGİ SAY", preview_fn, out_cover)

    def draw_flash_frame(t_s: float, idx: int | None, word_txt: str, ink_rgb: tuple, sub_txt: str, badge_txt: str, prog: float, pop_scale: float = 1.0) -> Image.Image:
        fr, d = new_frame_canvas(theme, ep, use_vbg, t_s)
        draw_header(d, theme, badge_txt, ep, f"{target_name} RENGİ SAY!", sub_txt, urgent=(prog < 0.25))
        d.rounded_rectangle([72, 480, W - 72, 1340], radius=36, fill=_rgba(theme["panel"], 172), outline=theme["panel_border"], width=5)

        draw_pill(d, f"HEDEF RENK: {target_name}", y_center=558, font_size=34, bg=target_rgb, fg=(10, 14, 24), pad_x=32, pad_y=10, radius=14)

        if idx is not None:
            pad_dyn = int(18 * (1.0 - pop_scale))
            d.rounded_rectangle([120 + pad_dyn, 650 + pad_dyn, W - 120 - pad_dyn, 1140 - pad_dyn], radius=32, fill=(10, 14, 26, 242), outline=theme["accent"], width=7)
            draw_centered_text(d, word_txt, y_center=895, font_size=int(156 * max(0.82, pop_scale)), font_kind="display", fill=ink_rgb, max_width=760, stroke_w=5, stroke_fill=(4, 6, 12))
            draw_pill(d, f"#{idx + 1}", y_center=708, x_center=190, font_size=30, bg=_rgba(theme["panel"], 235), fg=theme["muted"], pad_x=16, pad_y=6, radius=10)
        else:
            d.rounded_rectangle([120, 650, W - 120, 1140], radius=32, fill=(10, 14, 26, 220), outline=_rgba(theme["grid_dot"], 230), width=4)
            draw_centered_text(d, "•", y_center=895, font_size=120, font_kind="display", fill=theme["muted"])

        # Alt ilerleme noktaları
        spacing = min(62, 820 // max(1, n_items))
        x_start = W / 2 - ((n_items - 1) * spacing) / 2
        cur_i = idx if idx is not None else -1
        for k in range(n_items):
            cx = x_start + k * spacing
            col_dot = theme["accent"] if k == cur_i else (_rgba(theme["ok"], 210) if k < cur_i else _rgba(theme["grid_dot"], 200))
            r = 14 if k == cur_i else 10
            d.ellipse([cx - r, 1240 - r, cx + r, 1240 + r], fill=col_dot)

        draw_footer(d, theme, "YAZIYI DEĞİL, RENGİ SAY!", progress=prog)
        return fr

    silent_mp4 = tmp_dir / "silent.mp4"
    vw = VideoWriter(silent_mp4, tmp_dir / "ff.log", bg_video)

    # 0.0s anında canlı başlangıç (0.6s hızlı giriş)
    for fi in range(18):
        p = ease_out_back(fi / 17.0)
        vw.write(draw_flash_frame(vw.frames / FPS, None, "", target_rgb, "Yazıyı okuma, sadece rengi say!", diff_label, 1.0, p))

    flash_cues: list[tuple[str, float]] = [("go", vw.frames / FPS)]
    show_frames, gap_frames = 20, 3
    total_seq_frames = n_items * (show_frames + gap_frames)
    elapsed_f = 0
    for idx, (word_name, _, ink_rgb, _) in enumerate(sequence):
        flash_cues.append(("pop", vw.frames / FPS))
        for sf in range(show_frames):
            prog = 1.0 - (elapsed_f + sf) / total_seq_frames
            pop = ease_out_back(min(1.0, (sf + 1) / 4.0))
            vw.write(draw_flash_frame(vw.frames / FPS, idx, word_name, ink_rgb, f"KART {idx + 1} / {n_items}", "RENK TUZAĞI", prog, pop))
        elapsed_f += show_frames
        for gf in range(gap_frames):
            prog = 1.0 - (elapsed_f + gf) / total_seq_frames
            vw.write(draw_flash_frame(vw.frames / FPS, None, "", target_rgb, "DİKKAT...", "RENK TUZAĞI", prog, 1.0))
        elapsed_f += gap_frames

    def draw_stroop_options(t_s: float, show_answer: bool, mystery_end: bool = False) -> Image.Image:
        fr, d = new_frame_canvas(theme, ep, use_vbg, t_s)
        title_txt = f"TAM {target_count} KEZ!" if show_answer else f"KAÇ KEZ {target_name}?"
        sub_txt = f"Kartlar: {', '.join(f'#{n}' for n in hit_nums)}" if show_answer else (f"Çözüm {due_label} Story'de!" if mystery_end else "Yazıya değil renge göre seç!")
        badge_txt = "ÇÖZÜM" if show_answer else ("YORUMA YAZ" if mystery_end else "SON KARAR")
        draw_header(d, theme, badge_txt, ep, title_txt, sub_txt)
        d.rounded_rectangle([68, 480, W - 68, 1340], radius=36, fill=_rgba(theme["panel"], 186), outline=theme["ok"] if show_answer else theme["panel_border"], width=6)
        for i, (cx, cy) in enumerate(((320, 690), (760, 690), (320, 910), (760, 910))):
            is_ok = show_answer and i == correct_idx
            d.rounded_rectangle([cx - 185, cy - 82, cx + 185, cy + 82], radius=24, fill=theme["ok"] if is_ok else _rgba(theme["bg1"], 224), outline=theme["ok"] if is_ok else theme["grid_dot"], width=6)
            draw_centered_text(d, f"{labels[i]})  {opt_set[i]}", y_center=cy, x_center=cx, font_size=66, font_kind="display", fill=(10, 18, 16) if is_ok else theme["text"])
        if show_answer:
            draw_pill(d, f"DOĞRU ŞIK: {labels[correct_idx]}) {target_count}", y_center=1150, font_size=42, bg=theme["ok"], fg=(10, 18, 16), pad_x=40, pad_y=14, radius=18)
        else:
            draw_pill(d, f"ŞIKKINI YAZ · ÇÖZÜM {due_label}" if mystery_end else "A, B, C, D?", y_center=1150, font_size=38, bg=theme["accent"], fg=(10, 14, 24), pad_x=36, pad_y=14, radius=18)
        draw_footer(d, theme, "Bunu arkadaşına at, kaçıracak!" if show_answer else "Hangi şık? Yorumda bırak!")
        return fr

    guess_t = vw.frames / FPS
    if hide_ans:
        for _ in range(90):
            vw.write(draw_stroop_options(vw.frames / FPS, False, mystery_end=True))
        cues_end = [("tick", guess_t + 0.7), ("tick", guess_t + 1.7), ("whoosh", guess_t + 2.5)]
        tts_tail = [(f"Kaç kez {tr_lower(target_name)} renk geçti? Şıkkını yoruma yaz, çözüm hikayede!", guess_t + 0.05)]
    else:
        for _ in range(72):
            vw.write(draw_stroop_options(vw.frames / FPS, False))
        rev_t = vw.frames / FPS
        for _ in range(60):
            vw.write(draw_stroop_options(vw.frames / FPS, True))
        cues_end = [("tick", guess_t + 0.7), ("tick", guess_t + 1.5), ("reveal", rev_t)]
        tts_tail = [
            (f"Kaç kez {tr_lower(target_name)} renk? Tahminini tut!", guess_t + 0.05),
            (f"Doğru cevap {target_count} kez!", rev_t + 0.05),
        ]
    total_dur = vw.close()

    # Çözüm Story: Tüm kartların gerçek yazı rengini numaralı göster
    sol_img, sd = render_solution_story_base(theme, ep, bg_frame, f"{target_name} RENK: {target_count} KEZ ({labels[correct_idx]})")
    sd.rounded_rectangle([64, 468, W - 64, 1340], radius=34, fill=_rgba(theme["panel"], 214), outline=theme["ok"], width=7)
    cw, ch, g = 212, 224, 14
    gx0 = (W - (4 * cw + 3 * g)) // 2
    gy0 = 516
    for i, (w_name, ink_name, ink_rgb, is_hit) in enumerate(sequence):
        r, c = divmod(i, 4)
        bx = gx0 + c * (cw + g)
        by = gy0 + r * (ch + g)
        sd.rounded_rectangle(
            [bx, by, bx + cw, by + ch],
            radius=20,
            fill=(18, 66, 56, 240) if is_hit else (12, 16, 28, 220),
            outline=theme["ok"] if is_hit else _rgba(theme["grid_dot"], 190),
            width=8 if is_hit else 3,
        )
        draw_pill(sd, f"#{i + 1}", y_center=by + 30, x_center=bx + 42, font_size=22, bg=theme["ok"] if is_hit else theme["panel"], fg=(10, 18, 16) if is_hit else theme["muted"], pad_x=10, pad_y=3, radius=8)
        draw_centered_text(sd, w_name, y_center=by + ch / 2 + 6, x_center=bx + cw / 2, font_size=40, font_kind="display", fill=ink_rgb, max_width=cw - 24, stroke_w=2, stroke_fill=(4, 6, 12))
        if is_hit:
            draw_pill(sd, "DOĞRU", y_center=by + ch - 28, x_center=bx + cw // 2, font_size=20, bg=theme["ok"], fg=(10, 18, 16), pad_x=14, pad_y=3, radius=8)
    draw_centered_text(sd, f"Sadece {tr_lower(target_name)} yazı rengi olanlar sayıldı", y_center=1440, font_size=36, font_kind="bold", fill=theme["ok"], stroke_w=3, stroke_fill=(6, 8, 18))
    sol_img.convert("RGB").save(out_sol, "JPEG", quality=94)

    sfx_wav, audio_m4a = tmp_dir / "sfx.wav", tmp_dir / "audio.m4a"
    build_arcade_sfx_wav(total_dur, flash_cues + cues_end, sfx_wav, style_idx=sfx_style)
    mix_audio(sfx_wav, [(f"Yazıyı okuma! Sadece {tr_lower(target_name)} rengi say! Başladı!", 0.08)] + tts_tail, audio_m4a, tmp_dir, voice_profile)
    finalize_mp4(silent_mp4, audio_m4a, out_mp4)

    return {
        "game_type": "STROOP",
        "variant": target_name,
        "first_comment": f"A, B, C, D? Yazıya kanmadan {tr_lower(target_name)} rengi kaç kez gördün? Tahminini yaz! 🎨",
        "caption": make_caption(
            diff_label,
            f"🧠 Yazıyı DEĞİL, sadece {target_name} yazı rengini say! Beynin kaçıncı kartta yandı?",
            send_hook,
            due_label,
            ["renktuzagi", "strooptesti", "beyinoyunu", "dikkattesti"],
        ),
    }


# ---------------- OYUN 2: HAFIZA ŞOKU (MEMORY — YENİ VİRAL MOD) ----------------

def build_game_memory(ctx: dict, out_mp4: Path, out_cover: Path, out_sol: Path) -> dict:
    theme, ep, rng, tmp_dir = ctx["theme"], ctx["episode"], ctx["rng"], ctx["tmp_dir"]
    bg_video, bg_frame, use_vbg = ctx["bg_video"], ctx["bg_frame"], ctx["use_vbg"]
    hide_ans, due_label, diff_label = ctx["hide_answer"], ctx["due_label"], ctx["diff_label"]
    voice_profile, sfx_style, send_hook = ctx["voice_profile"], ctx["sfx_style"], ctx["send_hook"]

    catalog = [
        ("car", (255, 72, 92), (255, 224, 0), "normal", "flip", "Yönü değişti"),
        ("robot", (0, 222, 255), (255, 214, 10), "normal", "wink", "Göz kırptı"),
        ("padlock", (255, 206, 0), (255, 255, 255), "normal", "open", "Kilit açıldı"),
        ("rocket", (255, 118, 40), (255, 232, 62), "normal", "no_flame", "Alev kayboldu"),
        ("crown", (255, 206, 0), (255, 72, 110), "normal", "missing_jewel", "Taşı kayboldu"),
        ("arrow", (0, 236, 152), (255, 255, 255), "a_0", "a_180", "Ters döndü"),
        ("clock", (192, 118, 255), (255, 255, 255), "t_3_0", "t_9_0", "Saat değişti"),
        ("diamond", (0, 216, 255), (255, 255, 255), "normal", None, "Rengi değişti"),
        ("star", (255, 218, 12), (255, 255, 255), "normal", None, "Rengi değişti"),
        ("key", (255, 186, 0), (255, 255, 255), "normal", None, "Rengi değişti"),
    ]
    rng.shuffle(catalog)
    picked = catalog[:9]
    changed_idx = rng.randint(0, 8)
    alt_pool = list(OBJ_COLORS.values())

    before_items = [(k, c, a, va) for k, c, a, va, _, _ in picked]
    after_items = list(before_items)
    ck, cc, ca, cva, cvb, cdesc = picked[changed_idx]
    if cvb and rng.random() < 0.55:
        after_items[changed_idx] = (ck, cc, ca, cvb)
        sol_desc = cdesc
    else:
        new_c = _pick_distinct_color(cc, alt_pool)
        after_items[changed_idx] = (ck, new_c, ca, cva)
        sol_desc = "Rengi değişti"

    win_num = changed_idx + 1
    ex_num = "7" if win_num != 7 else "4"

    def preview_fn(c_img: Image.Image, c_draw: ImageDraw.ImageDraw):
        for idx in range(9):
            rr, cc_i = divmod(idx, 3)
            cx = 540 + (cc_i - 1) * 186
            cy = 1025 + (rr - 1) * 155
            c_draw.rounded_rectangle([cx - 76, cy - 66, cx + 76, cy + 66], radius=22, fill=_rgba(theme["bg1"], 230), outline=theme["accent"] if idx == 4 else theme["grid_dot"], width=5 if idx == 4 else 3)
            if idx == 4:
                draw_centered_text(c_draw, "?", y_center=cy, x_center=cx, font_size=90, font_kind="display", fill=theme["accent"])
            else:
                it = before_items[idx]
                paste_center(c_img, get_sprite(it[0], 112, it[1], it[3], it[2]), cx, cy)

    render_cover_frame(theme, ep, bg_frame, "HAFIZA ŞOKU", ["HANGİSİ", "DEĞİŞTİ?"], "4 SANİYEN VAR", preview_fn, out_cover)

    def draw_mem_grid(img_c: Image.Image, d_c: ImageDraw.ImageDraw, items: list, reveal: bool = False, urgent: bool = False, panel_alpha: int = 178):
        border_col = theme["ok"] if reveal else (theme["danger"] if urgent else theme["panel_border"])
        d_c.rounded_rectangle([96, 480, W - 96, 1344], radius=34, fill=_rgba(theme["panel"], panel_alpha), outline=border_col, width=7 if (reveal or urgent) else 5)
        cell, gap = 246, 24
        x0 = (W - (3 * cell + 2 * gap)) // 2
        y0 = 516
        for idx, (k, c, a, v) in enumerate(items):
            r, col_i = divmod(idx, 3)
            bx, by = x0 + col_i * (cell + gap), y0 + r * (cell + gap)
            is_chg = reveal and idx == changed_idx
            d_c.rounded_rectangle(
                [bx, by, bx + cell, by + cell],
                radius=26,
                fill=(18, 66, 56, 242) if is_chg else _rgba(theme["bg1"], 224),
                outline=theme["ok"] if is_chg else _rgba(theme["grid_dot"], 235),
                width=9 if is_chg else 4,
            )
            draw_pill(d_c, str(idx + 1), y_center=by + 30, x_center=bx + 36, font_size=26, bg=theme["ok"] if is_chg else _rgba(theme["panel"], 238), fg=(10, 18, 16) if is_chg else theme["accent"], pad_x=12, pad_y=4, radius=10)
            paste_center(img_c, get_sprite(k, 164, c, v, a), bx + cell / 2, by + cell / 2 + 8, 1.0 if (not reveal or is_chg) else 0.42)

    silent_mp4 = tmp_dir / "silent.mp4"
    vw = VideoWriter(silent_mp4, tmp_dir / "ff.log", bg_video)

    # 0.0s'de tablo zaten ekranda — 4 saniye hafıza sayacı
    go_t = 0.0
    mem_frames = 120
    for i in range(mem_frames):
        sec_left = 4 - (i // 30)
        prog = 1.0 - i / mem_frames
        urgent = sec_left <= 1
        fr, d = new_frame_canvas(theme, ep, use_vbg, vw.frames / FPS)
        draw_header(d, theme, diff_label if not urgent else "DİKKAT!", ep, "AKLINDA TUT!", f"EZBERLEME SÜRESİ: {sec_left} SN", urgent=urgent)
        draw_mem_grid(fr, d, before_items, reveal=False, urgent=urgent)
        draw_footer(d, theme, "Tüm kutulara ve renklerine dikkat!", progress=prog)
        vw.write(fr)

    # Kısa perde geçişi (0.9 sn)
    wipe_t = vw.frames / FPS
    for i in range(27):
        fr, d = new_frame_canvas(theme, ep, use_vbg, vw.frames / FPS)
        draw_header(d, theme, "HAFIZA ŞOKU", ep, "1 KUTU DEĞİŞTİ!", "Gözünü aç, farkı bul!")
        d.rounded_rectangle([96, 480, W - 96, 1344], radius=34, fill=_rgba(theme["accent"], 240 if (i % 6 < 3) else 205), outline=(255, 255, 255), width=8)
        draw_centered_text(d, "HANGİSİ DEĞİŞTİ?", y_center=900, font_size=82, font_kind="display", fill=(10, 14, 24), max_width=760)
        draw_footer(d, theme, "Dikkat... açılıyor!")
        vw.write(fr)

    # Değişmiş 3x3 (4 sn)
    after_t = vw.frames / FPS
    after_frames = 120
    for i in range(after_frames):
        sec_left = 4 - (i // 30)
        prog = 1.0 - i / after_frames
        fr, d = new_frame_canvas(theme, ep, use_vbg, vw.frames / FPS)
        draw_header(d, theme, "HANGİSİ?", ep, "DEĞİŞEN KUTUYU BUL!", f"KALAN SÜRE: {sec_left} SN", urgent=(sec_left <= 1))
        draw_mem_grid(fr, d, after_items, reveal=False, urgent=(sec_left <= 1))
        draw_footer(d, theme, f"Sadece rakamı yaz (Ör: {ex_num})", progress=prog)
        vw.write(fr)

    end_t = vw.frames / FPS
    if hide_ans:
        for _ in range(78):
            fr, d = new_frame_canvas(theme, ep, use_vbg, vw.frames / FPS)
            draw_header(d, theme, "YORUMA YAZ", ep, "BULDUN MU?", f"Çözüm saat {due_label} Story'de!")
            draw_mem_grid(fr, d, after_items, reveal=False)
            draw_footer(d, theme, f"Kutu no yaz (Ör: {ex_num})", progress=0.0)
            vw.write(fr)
        cues_end = [("whoosh", end_t)]
        tts_tail = [("Hangi kutu değişti? Rakamını yoruma yaz! Çözüm birazdan hikayede!", end_t + 0.05)]
    else:
        for _ in range(72):
            fr, d = new_frame_canvas(theme, ep, use_vbg, vw.frames / FPS)
            draw_header(d, theme, "ÇÖZÜM", ep, f"KUTU #{win_num} DEĞİŞTİ!", sol_desc)
            draw_mem_grid(fr, d, after_items, reveal=True)
            draw_footer(d, theme, "Geri sarmadan bildin mi?")
            vw.write(fr)
        cues_end = [("reveal", end_t)]
        tts_tail = [(f"Değişen kutu {win_num} numara! Geri sarmadan bildin mi?", end_t + 0.05)]

    total_dur = vw.close()

    # Çözüm Story: 3x3 vurgulu + altta ÖNCE -> SONRA karşılaştırma kutusu
    sol_img, sd = render_solution_story_base(theme, ep, bg_frame, f"DEĞİŞEN KUTU: #{win_num} ({sol_desc})")
    draw_mem_grid(sol_img, sd, after_items, reveal=True, panel_alpha=214)
    # Alt mini ÖNCE -> SONRA
    b_it, a_it = before_items[changed_idx], after_items[changed_idx]
    sd.rounded_rectangle([140, 1378, 450, 1528], radius=22, fill=_rgba(theme["bg1"], 236), outline=theme["accent2"], width=4)
    sd.rounded_rectangle([630, 1378, 940, 1528], radius=22, fill=_rgba(theme["bg1"], 236), outline=theme["ok"], width=5)
    draw_pill(sd, "ÖNCE", y_center=1378, x_center=295, font_size=22, bg=theme["accent2"], fg=(10, 14, 24), pad_x=16, pad_y=3, radius=8)
    draw_pill(sd, "SONRA", y_center=1378, x_center=785, font_size=22, bg=theme["ok"], fg=(10, 18, 16), pad_x=16, pad_y=3, radius=8)
    paste_center(sol_img, get_sprite(b_it[0], 112, b_it[1], b_it[3], b_it[2]), 295, 1456)
    paste_center(sol_img, get_sprite(a_it[0], 112, a_it[1], a_it[3], a_it[2]), 785, 1456)
    draw_centered_text(sd, "→", y_center=1456, x_center=540, font_size=64, font_kind="display", fill=theme["accent"])
    sol_img.convert("RGB").save(out_sol, "JPEG", quality=94)

    sfx_wav, audio_m4a = tmp_dir / "sfx.wav", tmp_dir / "audio.m4a"
    cues = [("go", go_t)] + [("tick", go_t + s) for s in range(4)] + [("whoosh", wipe_t)] + [("tick", after_t + s) for s in range(4)] + cues_end
    build_arcade_sfx_wav(total_dur, cues, sfx_wav, style_idx=sfx_style)
    mix_audio(sfx_wav, [("Hafıza şoku! Dört saniye ezberle!", 0.05), ("Bir tanesi değişti! Hangisi?", wipe_t + 0.05)] + tts_tail, audio_m4a, tmp_dir, voice_profile)
    finalize_mp4(silent_mp4, audio_m4a, out_mp4)

    return {
        "game_type": "MEMORY",
        "variant": f"{ck}_{sol_desc[:6]}",
        "first_comment": f"Geri sarmadan bulanlar sadece rakamı yazsın (örn: {ex_num})! 🧠 Kaç saniyede gördün?",
        "caption": make_caption(
            diff_label,
            "🧠 4 saniyede ezberle! Perde kalkınca TEK bir kutu değişti — hangisi? (1–9)",
            send_hook,
            due_label,
            ["hafizatesti", "hafizaoyunu", "dikkattesti", "gorselzeka"],
        ),
    }


# ---------------- OYUN 3: NESNEYİ YAKALA (0.0s ANINDA HAREKET) ----------------

def build_game_catch(ctx: dict, out_mp4: Path, out_cover: Path, out_sol: Path) -> dict:
    theme, ep, rng, tmp_dir = ctx["theme"], ctx["episode"], ctx["rng"], ctx["tmp_dir"]
    bg_video, bg_frame, use_vbg = ctx["bg_video"], ctx["bg_frame"], ctx["use_vbg"]
    hide_ans, due_label, diff_label = ctx["hide_answer"], ctx["due_label"], ctx["diff_label"]
    voice_profile, sfx_style, send_hook = ctx["voice_profile"], ctx["sfx_style"], ctx["send_hook"]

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

    render_cover_frame(theme, ep, bg_frame, diff_label, [short_label, "YAKALA!"], "TAM ORTADA DURDUR", preview_fn, out_cover)

    def draw_track_frame(t_s: float, title: str, sub: str, badge_txt: str, obj_x: float | None, trail: list, locked: bool = False, mystery_center: bool = False, footer_hint: str = "", prog: float | None = None, urgent: bool = False) -> Image.Image:
        fr, d = new_frame_canvas(theme, ep, use_vbg, t_s)
        draw_header(d, theme, badge_txt, ep, title, sub, urgent=urgent)
        d.rounded_rectangle([72, 570, W - 72, 1270], radius=38, fill=_rgba(theme["panel"], 172), outline=theme["danger"] if urgent else theme["panel_border"], width=6 if urgent else 5)
        cy = 920
        d.rounded_rectangle([118, cy - 12, W - 118, cy + 12], radius=12, fill=_rgba(theme["bg1"], 215))
        for lx in range(150, W - 150, 72):
            d.rectangle([lx, cy - 3, lx + 34, cy + 3], fill=_rgba(theme["grid_dot"], 230))
        frame_col = theme["ok"] if locked else (theme["danger"] if urgent else theme["accent"])
        d.rounded_rectangle([540 - 142, cy - 142, 540 + 142, cy + 142], radius=32, fill=_rgba(theme["bg1"], 220), outline=frame_col, width=9)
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

    # 0.0 saniyeden itibaren nesne hareket ediyor!
    r1_frames = 96
    for i in range(r1_frames):
        t = i / FPS
        ox = 540 + 320 * math.sin(2 * math.pi * 0.72 * t - 0.5)
        ox_prev = 540 + 320 * math.sin(2 * math.pi * 0.72 * (t - 0.03) - 0.5)
        vw.write(draw_track_frame(t, f"{short_label} YAKALA!", "1. TUR · EKRANA DOKUN!", "1. TUR", ox, [(ox_prev, 0.25)], footer_hint="Tam ortada durdur!", prog=1.0 - i / r1_frames))

    mid_t = vw.frames / FPS
    for i in range(24):
        vw.write(draw_track_frame(vw.frames / FPS, "HIZ İKİ KATINA!", "2. TUR · TURBO MOD", "TURBO!", 540 + 260 * math.sin(i * 0.45), [], footer_hint="Hazır ol!", urgent=True))

    r2_frames = 126
    for i in range(r2_frames):
        t = i / FPS
        freq = 1.24 + 0.14 * math.sin(t * 2.5)
        ox = 540 + 335 * math.sin(2 * math.pi * freq * t + 0.35)
        trail = [
            (540 + 335 * math.sin(2 * math.pi * freq * (t - 0.024) + 0.35), 0.38),
            (540 + 335 * math.sin(2 * math.pi * freq * (t - 0.048) + 0.35), 0.20),
        ]
        vw.write(draw_track_frame(vw.frames / FPS, f"{short_label} YAKALA!", "2. TUR · TURBO HIZ", "TURBO MOD", ox, trail, footer_hint="TAM ORTADA DURDUR!", prog=1.0 - i / r2_frames, urgent=(i > r2_frames * 0.65)))

    rev_t = vw.frames / FPS
    if hide_ans:
        for _ in range(72):
            vw.write(draw_track_frame(vw.frames / FPS, "YAKALADIN MI?", "Kaçıncı denemede oturdu?", "YORUMA YAZ", None, [], mystery_center=True, footer_hint="1. denemede yapanlar '1' yazsın!"))
    else:
        for _ in range(66):
            vw.write(draw_track_frame(vw.frames / FPS, "TAM O AN!", "Kaçıncı denemede durdurdun?", "ÇÖZÜM", 540, [], locked=True, footer_hint="Tek seferde olduysa '1' yaz!"))
    total_dur = vw.close()

    sol_img, sd = render_solution_story_base(theme, ep, bg_frame, "TAM O AN BU KAREYDİ!")
    sd.rounded_rectangle([90, 560, W - 90, 1340], radius=40, fill=_rgba(theme["panel"], 212), outline=theme["ok"], width=8)
    sd.rounded_rectangle([540 - 170, 920 - 170, 540 + 170, 920 + 170], radius=34, fill=_rgba(theme["bg1"], 230), outline=theme["ok"], width=9)
    paste_center(sol_img, sprite, 540, 920, 1.0)
    draw_pill(sd, "HEDEF KİLİTLENDİ", y_center=1210, font_size=42, bg=theme["ok"], fg=(10, 18, 16), pad_x=40, pad_y=14, radius=18)
    draw_centered_text(sd, "İlk seferde yakalayabildin mi?", y_center=1460, font_size=44, font_kind="bold", fill=theme["text"], stroke_w=3, stroke_fill=(6, 8, 18))
    sol_img.convert("RGB").save(out_sol, "JPEG", quality=94)

    sfx_wav, audio_m4a = tmp_dir / "sfx.wav", tmp_dir / "audio.m4a"
    build_arcade_sfx_wav(total_dur, [("go", 0.05), ("whoosh", mid_t), ("go", mid_t + 0.78), ("reveal", rev_t)], sfx_wav, style_idx=sfx_style)
    end_tts = "Kaçıncı denemede yakaladın? Yorumda yaz!" if hide_ans else "İşte tam o an! Kaçıncı denemede oldu?"
    mix_audio(sfx_wav, [
        (f"{tr_lower(full_label)} tam ortada durdur!", 0.05),
        ("Turbo mod başladı!", mid_t),
        (end_tts, rev_t + 0.05),
    ], audio_m4a, tmp_dir, voice_profile)
    finalize_mp4(silent_mp4, audio_m4a, out_mp4)

    return {
        "game_type": "CATCH",
        "variant": kind,
        "first_comment": "Kaçıncı denemede tam ortada durdurdun? İlk seferde yapanlar '1' yazsın! ⚡",
        "caption": make_caption(
            diff_label,
            f"⚡ {full_label} tam çerçeveye oturduğunda ekranı durdurabilir misin? (Turbo mod var!)",
            send_hook,
            due_label,
            ["reflekstesti", "nesneyiyakala", tag_slug, "dikkatoyunu"],
        ),
    }


# ---------------- OYUN 4: FARKLIYI BUL (KOORDİNATLI 5x5 — ANINDA AKSİYON) ----------------

def build_game_find_odd(ctx: dict, out_mp4: Path, out_cover: Path, out_sol: Path) -> dict:
    theme, ep, rng, tmp_dir = ctx["theme"], ctx["episode"], ctx["rng"], ctx["tmp_dir"]
    bg_video, bg_frame, use_vbg = ctx["bg_video"], ctx["bg_frame"], ctx["use_vbg"]
    hide_ans, due_label, diff_label = ctx["hide_answer"], ctx["due_label"], ctx["diff_label"]
    voice_profile, sfx_style, send_hook = ctx["voice_profile"], ctx["sfx_style"], ctx["send_hook"]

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

    render_cover_frame(theme, ep, bg_frame, diff_label, ["FARKLIYI", "BUL!"], "7 SANİYEN VAR", preview_fn, out_cover)

    def draw_coord_grid(img_c: Image.Image, d_c: ImageDraw.ImageDraw, reveal: bool, border_col: tuple, panel_alpha: int = 176):
        d_c.rounded_rectangle([64, 456, W - 64, 1378], radius=34, fill=_rgba(theme["panel"], panel_alpha), outline=border_col, width=7 if reveal else 5)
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
            bw = 9 if (reveal and is_odd) else 3
            d_c.rounded_rectangle([bx, by, bx + cell, by + cell], radius=20, fill=fill_tile, outline=border_tile, width=bw)
            paste_center(img_c, board_odd_sp if is_odd else board_base_sp, bx + cell / 2, by + cell / 2, 1.0 if (not reveal or is_odd) else 0.42)

    def draw_board_frame(t_s: float, title: str, sub: str, badge_txt: str, reveal: bool = False, footer_hint: str = "", prog: float | None = None, urgent: bool = False) -> Image.Image:
        fr, d = new_frame_canvas(theme, ep, use_vbg, t_s)
        draw_header(d, theme, badge_txt, ep, title, sub, urgent=urgent)
        draw_coord_grid(fr, d, reveal, theme["ok"] if reveal else (theme["danger"] if urgent else theme["panel_border"]))
        draw_centered_text(d, f"BULUNCA YORUMA KOORDİNAT YAZ (ÖR: {ex_coord})", y_center=1351, font_size=22, font_kind="bold", fill=theme["muted"])
        draw_footer(d, theme, footer_hint, progress=prog)
        return fr

    silent_mp4 = tmp_dir / "silent.mp4"
    vw = VideoWriter(silent_mp4, tmp_dir / "ff.log", bg_video)

    # 0.0s'de tahta doğrudan ekranda! 0.5s hızlı hook + 7s sayaç
    for _ in range(15):
        vw.write(draw_board_frame(vw.frames / FPS, f"FARKLI {target_word} BUL!", "25 görselden sadece 1 tanesi farklı", diff_label, footer_hint=f"Koordinatı yaz (Ör: {ex_coord})", prog=1.0))

    count_t = vw.frames / FPS
    for step in range(7):
        sec_left = 7 - step
        urgent = sec_left <= 2
        for fi in range(30):
            p = 1.0 - (step + fi / 30.0) / 7.0
            pulse_urg = urgent and (fi % 15 < 8)
            vw.write(draw_board_frame(vw.frames / FPS, f"FARKLI {target_word} BUL!", f"KALAN SÜRE: {sec_left} SN", "SON SANİYELER" if urgent else "FARKLIYI BUL", footer_hint=f"Koordinatı yoruma yaz (Ör: {ex_coord})", prog=p, urgent=pulse_urg))

    susp_t = vw.frames / FPS
    if hide_ans:
        for _ in range(75):
            vw.write(draw_board_frame(vw.frames / FPS, "BULDUN MU?", f"Çözüm saat {due_label} Story'de!", "YORUMA YAZ", reveal=False, footer_hint=f"Koordinatı yaz (Ör: {ex_coord})", prog=0.0))
        end_cue = [("whoosh", susp_t)]
        end_tts = ("Buldun mu? Koordinatı hemen yoruma yaz! Çözüm hikayede!", susp_t + 0.05)
    else:
        for _ in range(21):
            vw.write(draw_board_frame(vw.frames / FPS, "BULDUN MU?", "Gözün hangi koordinata takıldı?", "ÇÖZÜM", footer_hint="Cevap açılıyor...", prog=0.0))
        rev_t = vw.frames / FPS
        for _ in range(60):
            vw.write(draw_board_frame(vw.frames / FPS, "İŞTE BURADA!", f"KOORDİNAT: {coord} ({sol_desc})", "ÇÖZÜM", reveal=True, footer_hint="İlk 4 saniyede buldun mu?"))
        end_cue = [("reveal", rev_t)]
        end_tts = (f"İşte {coord}! Kaç saniyede gördün?", rev_t + 0.05)
    total_dur = vw.close()

    sol_img, sd = render_solution_story_base(theme, ep, bg_frame, f"DOĞRU KOORDİNAT: {coord}")
    draw_coord_grid(sol_img, sd, True, theme["ok"], panel_alpha=214)
    draw_centered_text(sd, f"{odd_r + 1}. Satır, {cols_lbl[odd_c]} Sütunu ({sol_desc})", y_center=1465, font_size=40, font_kind="bold", fill=theme["ok"], stroke_w=3, stroke_fill=(6, 8, 18))
    sol_img.convert("RGB").save(out_sol, "JPEG", quality=94)

    sfx_wav, audio_m4a = tmp_dir / "sfx.wav", tmp_dir / "audio.m4a"
    ticks = [("tick", count_t + s) for s in range(7)]
    build_arcade_sfx_wav(total_dur, [("go", count_t)] + ticks + end_cue, sfx_wav, style_idx=sfx_style)
    mix_audio(sfx_wav, [(f"Farklı {tr_lower(target_word)} yedi saniyede bulabilir misin?", 0.05), end_tts], audio_m4a, tmp_dir, voice_profile)
    finalize_mp4(silent_mp4, audio_m4a, out_mp4)

    return {
        "game_type": "FIND_ODD",
        "variant": kind,
        "first_comment": f"İlk doğru koordinatı (örn: {ex_coord}) yazanı sabitliyorum! ⏱️ Kaç saniyede buldun?",
        "caption": make_caption(
            diff_label,
            f"🔎 25 görselden farklı {tr_lower(target_word)} 7 saniyede bulabilir misin? (Bölüm #{ep:02d})",
            send_hook,
            due_label,
            ["farkliyibul", "objeyibul", "dikkattesti", "gorselzeka"],
        ),
    }


# ---------------- OYUN 5: İKİ GÖRSEL ARASINDAKİ 3 FARKI BUL (1-12) ----------------

def build_game_diff(ctx: dict, out_mp4: Path, out_cover: Path, out_sol: Path) -> dict:
    theme, ep, rng, tmp_dir = ctx["theme"], ctx["episode"], ctx["rng"], ctx["tmp_dir"]
    bg_video, bg_frame, use_vbg = ctx["bg_video"], ctx["bg_frame"], ctx["use_vbg"]
    hide_ans, due_label, diff_label = ctx["hide_answer"], ctx["due_label"], ctx["diff_label"]
    voice_profile, sfx_style, send_hook = ctx["voice_profile"], ctx["sfx_style"], ctx["send_hook"]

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
    alt_colors = list(OBJ_COLORS.values())

    items_a, items_b = [], []
    for i, (kind, col, acc, v_a, v_b) in enumerate(selected):
        items_a.append((kind, col, acc, v_a))
        if i in diff_indices:
            if diff_indices.index(i) == 1:
                items_b.append((kind, _pick_distinct_color(col, alt_colors), acc, v_a))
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

    render_cover_frame(theme, ep, bg_frame, diff_label, ["3 GİZLİ FARKI", "BUL!"], "A vs B · 9 SN", preview_fn, out_cover)

    def draw_ab_card(img_c: Image.Image, d_c: ImageDraw.ImageDraw, items: list, label: str, y_top: int, badge_col: tuple, revealed_count: int = 0, panel_alpha: int = 178):
        d_c.rounded_rectangle([72, y_top, W - 72, y_top + 415], radius=30, fill=_rgba(theme["panel"], panel_alpha), outline=badge_col, width=5)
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

    def draw_diff_frame(t_s: float, title: str, sub: str, badge_txt: str, revealed_count: int = 0, footer_hint: str = "", prog: float | None = None, urgent: bool = False) -> Image.Image:
        fr, d = new_frame_canvas(theme, ep, use_vbg, t_s)
        draw_header(d, theme, badge_txt, ep, title, sub, urgent=urgent)
        draw_ab_card(fr, d, items_a, "KART A", 468, theme["danger"] if urgent else theme["accent2"], revealed_count)
        draw_ab_card(fr, d, items_b, "KART B", 932, theme["danger"] if urgent else theme["accent"], revealed_count)
        draw_footer(d, theme, footer_hint, progress=prog)
        return fr

    silent_mp4 = tmp_dir / "silent.mp4"
    vw = VideoWriter(silent_mp4, tmp_dir / "ff.log", bg_video)

    for _ in range(15):
        vw.write(draw_diff_frame(vw.frames / FPS, "3 FARKI BUL!", "A ve B kartı arasında 3 gizli fark var", diff_label, footer_hint=f"Kutu no yaz (Ör: {ex_nums})", prog=1.0))

    count_t = vw.frames / FPS
    for step in range(9):
        sec_left = 9 - step
        urgent = sec_left <= 2
        for fi in range(30):
            vw.write(draw_diff_frame(vw.frames / FPS, "3 FARKI BUL!", f"KALAN SÜRE: {sec_left} SN", "SON SANİYELER" if urgent else "A vs B", footer_hint=f"Kutu no yaz (Ör: {ex_nums})", prog=1.0 - (step + fi / 30.0) / 9.0, urgent=(urgent and fi % 15 < 8)))

    susp_t = vw.frames / FPS
    cues = [("go", count_t)] + [("tick", count_t + s) for s in range(9)]
    if hide_ans:
        for _ in range(78):
            vw.write(draw_diff_frame(vw.frames / FPS, "3/3 YAPTIN MI?", f"Çözüm saat {due_label} Story'de!", "YORUMA YAZ", 0, f"Kutu no yaz (Ör: {ex_nums})", prog=0.0))
        cues.append(("whoosh", susp_t))
        end_tts = ("Üç farkı da buldun mu? Kutu numaralarını yoruma yaz!", susp_t + 0.05)
    else:
        for _ in range(21):
            vw.write(draw_diff_frame(vw.frames / FPS, "1. FARK!", f"Kutu #{diff_indices[0] + 1}", "1 / 3", 1, "Bunu gördün mü?"))
        w2_t = vw.frames / FPS
        for _ in range(21):
            vw.write(draw_diff_frame(vw.frames / FPS, "2. FARK!", f"Kutu #{diff_indices[1] + 1}", "2 / 3", 2, "Son fark geliyor..."))
        rev_t = vw.frames / FPS
        for _ in range(54):
            vw.write(draw_diff_frame(vw.frames / FPS, "TÜM FARKLAR!", f"KUTULAR: {diff_nums_str}", "ÇÖZÜM", 3, "3/3 yaptıysan arkadaşına gönder!"))
        cues += [("whoosh", susp_t), ("whoosh", w2_t), ("reveal", rev_t)]
        end_tts = (f"İşte üç fark: {diff_nums_str}!", rev_t + 0.05)
    total_dur = vw.close()

    sol_img, sd = render_solution_story_base(theme, ep, bg_frame, f"KUTULAR: {diff_nums_str}")
    draw_ab_card(sol_img, sd, items_a, "KART A", 480, theme["accent2"], 3, panel_alpha=214)
    draw_ab_card(sol_img, sd, items_b, "KART B", 960, theme["ok"], 3, panel_alpha=214)
    draw_centered_text(sd, "3/3 yakalayabildin mi?", y_center=1490, font_size=46, font_kind="bold", fill=theme["ok"], stroke_w=3, stroke_fill=(6, 8, 18))
    sol_img.convert("RGB").save(out_sol, "JPEG", quality=94)

    sfx_wav, audio_m4a = tmp_dir / "sfx.wav", tmp_dir / "audio.m4a"
    build_arcade_sfx_wav(total_dur, cues, sfx_wav, style_idx=sfx_style)
    mix_audio(sfx_wav, [("İki kart arasındaki üç farkı dokuz saniyede bul!", 0.05), end_tts], audio_m4a, tmp_dir, voice_profile)
    finalize_mp4(silent_mp4, audio_m4a, out_mp4)

    return {
        "game_type": "DIFF",
        "variant": f"{selected[diff_indices[0]][0]}_{selected[diff_indices[1]][0]}",
        "first_comment": f"3/3 yapanlar sadece kutu numaralarını yazsın (örn: {ex_nums})! Kaç tanesini yakaladın?",
        "caption": make_caption(
            diff_label,
            "👀 Kart A ve Kart B arasında tam 3 gizli fark var! 9 saniyede 3/3 yapabilir misin?",
            send_hook,
            due_label,
            ["farkibul", "dikkatoyunu", "gorselzeka", "bulmaca"],
        ),
    }


# ---------------- OYUN 6: KUTU TAKİBİ (HIZLI & TEMPOLU) ----------------

def build_game_shell(ctx: dict, out_mp4: Path, out_cover: Path, out_sol: Path) -> dict:
    theme, ep, rng, tmp_dir = ctx["theme"], ctx["episode"], ctx["rng"], ctx["tmp_dir"]
    bg_video, bg_frame, use_vbg = ctx["bg_video"], ctx["bg_frame"], ctx["use_vbg"]
    hide_ans, due_label, diff_label = ctx["hide_answer"], ctx["due_label"], ctx["diff_label"]
    voice_profile, sfx_style, send_hook = ctx["voice_profile"], ctx["sfx_style"], ctx["send_hook"]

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
    for i in range(10):
        choices = [(0, 1), (1, 2), (0, 2)]
        if prev_pair in choices:
            choices.remove(prev_pair)
        pair = rng.choice(choices)
        prev_pair = pair
        swaps.append((pair[0], pair[1], max(0.38, 0.68 - i * 0.032)))

    def preview_fn(c_img: Image.Image, c_draw: ImageDraw.ImageDraw):
        for i, sx in enumerate((300, 540, 780)):
            c_draw.ellipse([sx - 84, 1135, sx + 84, 1170], fill=(8, 12, 24, 210))
            if i == 1:
                paste_center(c_img, prize_sp, sx, 1100)
                paste_center(c_img, get_sprite("cup", 190, cup_col, "normal", theme["accent"]), sx, 930)
            else:
                paste_center(c_img, get_sprite("cup", 190, cup_col, f"n_{i + 1}", theme["accent"]), sx, 1055)

    render_cover_frame(theme, ep, bg_frame, diff_label, [prize_name, "NEREDE?"], "GÖZÜNÜ AYIRMA!", preview_fn, out_cover)

    def draw_shell_frame(t_s: float, title: str, sub: str, badge_txt: str, cup_positions: list, prize_pos: tuple | None, numbered: bool = False, winner_slot: int | None = None, footer_hint: str = "", prog: float | None = None) -> Image.Image:
        fr, d = new_frame_canvas(theme, ep, use_vbg, t_s)
        draw_header(d, theme, badge_txt, ep, title, sub)
        d.rounded_rectangle([68, 520, W - 68, 1300], radius=38, fill=_rgba(theme["panel"], 172), outline=theme["panel_border"], width=5)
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

    # Hızlı kaldırma (1.4s — Frame 0'da zaten kalkmaya başlıyor!)
    for i in range(42):
        if i < 12:
            lift = -180 * ease_in_out_cubic(i / 12)
        elif i < 28:
            lift = -180
        else:
            lift = -180 * (1 - ease_in_out_cubic((i - 28) / 14))
        pos = [(slot_x[s], base_y + (lift if s == start_slot else 0), cups_in_slots[s]) for s in range(3)]
        vw.write(draw_shell_frame(vw.frames / FPS, f"{prize_name} BURADA!", "Gözünü ayırma, başlıyor!", diff_label, pos, (slot_x[start_slot], base_y + 52), footer_hint="Takip et!"))

    swap_cues, cur_t = [], vw.frames / FPS
    total_swap_s, elapsed_swap = sum(ds for _, _, ds in swaps), 0.0
    for s_idx, (s1, s2, ds) in enumerate(swaps):
        swap_cues.append(("swap", cur_t + elapsed_swap))
        n_fr = max(9, int(round(ds * FPS)))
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
            vw.write(draw_shell_frame(vw.frames / FPS, "GÖZÜNÜ AYIRMA!", f"KARIŞTIRMA ({s_idx + 1}/{len(swaps)})", "TAKİP OYUNU", pos, None, footer_hint="Ödülü kaybetme!", prog=1.0 - (elapsed_swap + ds * p) / total_swap_s))
        cups_in_slots[s1], cups_in_slots[s2] = cups_in_slots[s2], cups_in_slots[s1]
        elapsed_swap += ds

    win_slot = cups_in_slots.index(target_cup_id)
    stop_pos = [(slot_x[s], base_y, cups_in_slots[s]) for s in range(3)]
    guess_t = vw.frames / FPS
    if hide_ans:
        for _ in range(90):
            vw.write(draw_shell_frame(vw.frames / FPS, "HANGİ KUTUDA?", "1 mi, 2 mi, 3 mü? Yoruma yaz!", "YORUMA YAZ", stop_pos, None, numbered=True, footer_hint="1, 2 ya da 3 yaz!"))
        cues_end = [("tick", guess_t + 0.6), ("tick", guess_t + 1.5), ("whoosh", guess_t + 2.3)]
        tts_tail = [("Hangi kutuda? 1, 2 ya da 3, yorumda yaz!", guess_t + 0.05)]
    else:
        for _ in range(69):
            vw.write(draw_shell_frame(vw.frames / FPS, "HANGİ KUTUDA?", "1 mi, 2 mi, 3 mü?", "SON KARAR", stop_pos, None, numbered=True, footer_hint="1, 2 ya da 3?"))
        rev_t = vw.frames / FPS
        for i in range(66):
            lift = -180 * ease_out_back(min(1.0, i / 18))
            pos = [(slot_x[s], base_y + (lift if s == win_slot else 0), cups_in_slots[s]) for s in range(3)]
            vw.write(draw_shell_frame(vw.frames / FPS, "DOĞRU CEVAP!", f"{prize_name} #{win_slot + 1}. kutudaydı", "ÇÖZÜM", pos, (slot_x[win_slot], base_y + 52), numbered=True, winner_slot=win_slot, footer_hint="Tek seferde bildin mi?"))
        cues_end = [("tick", guess_t + 0.5), ("tick", guess_t + 1.4), ("reveal", rev_t)]
        tts_tail = [
            ("Hangi kutuda?", guess_t + 0.05),
            (f"Doğru kutu {win_slot + 1} numara!", rev_t + 0.05),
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
    build_arcade_sfx_wav(total_dur, [("go", cur_t)] + swap_cues + cues_end, sfx_wav, style_idx=sfx_style)
    mix_audio(sfx_wav, [(f"Gözünü {tr_lower(prize_name)} ödülünden ayırma!", 0.05)] + tts_tail, audio_m4a, tmp_dir, voice_profile)
    finalize_mp4(silent_mp4, audio_m4a, out_mp4)

    return {
        "game_type": "SHELL",
        "variant": prize_kind,
        "first_comment": "1 mi, 2 mi, 3 mü? Sadece rakamı yaz, arkadaşına da gönder! 👇",
        "caption": make_caption(
            diff_label,
            f"🎁 {prize_name} hızla karışıyor! Gözünü kaybetmeden doğru kutuyu bulabilir misin?",
            send_hook,
            due_label,
            ["kututakibi", "takipoyunu", "dikkatoyunu", "refleks"],
        ),
    }


# ---------------- OYUN 7: HIZLI SAYIM (0.0s HIZLI BAŞLANGIÇ) ----------------

def build_game_count(ctx: dict, out_mp4: Path, out_cover: Path, out_sol: Path) -> dict:
    theme, ep, rng, tmp_dir = ctx["theme"], ctx["episode"], ctx["rng"], ctx["tmp_dir"]
    bg_video, bg_frame, use_vbg = ctx["bg_video"], ctx["bg_frame"], ctx["use_vbg"]
    hide_ans, due_label, diff_label = ctx["hide_answer"], ctx["due_label"], ctx["diff_label"]
    voice_profile, sfx_style, send_hook = ctx["voice_profile"], ctx["sfx_style"], ctx["send_hook"]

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

    target_count, decoy_count = rng.randint(5, 7), rng.randint(7, 9)
    kind_list = ["T"] * target_count + ["D"] * decoy_count
    rng.shuffle(kind_list)

    lanes_y, lane_next_t, travel_dur, items = [640, 905, 1170], [0.0, 0.25, 0.55], 1.85, []
    for k in kind_list:
        ln = min(range(3), key=lambda l_i: lane_next_t[l_i])
        st = lane_next_t[ln]
        lane_next_t[ln] += rng.uniform(0.82, 1.15)
        items.append((ln, st, target_sp if k == "T" else rng.choice(decoy_sps), 1 if ln % 2 == 0 else -1))
    play_dur = max(st for _, st, _, _ in items) + travel_dur + 0.15

    opt_set = _make_four_options(target_count, min_val=3, max_val=9)
    labels, correct_idx = ["A", "B", "C", "D"], opt_set.index(target_count)

    def preview_fn(c_img: Image.Image, c_draw: ImageDraw.ImageDraw):
        paste_center(c_img, get_sprite(t_shape, 185, t_col, "normal", (255, 255, 255)), 540, 975)
        paste_center(c_img, get_sprite(other_shapes[0][0], 115, other_colors[0][1], "normal", (255, 255, 255)), 260, 1020, 0.72)
        paste_center(c_img, get_sprite(other_shapes[1][0], 115, other_colors[1][1], "normal", (255, 255, 255)), 820, 1020, 0.72)
        draw_pill(c_draw, f"SADECE {t_col_name} {t_name}", y_center=1185, font_size=34, bg=_rgba(theme["bg1"], 232), fg=theme["accent"], outline=theme["accent"], outline_w=3, pad_x=28, pad_y=10, radius=14)

    render_cover_frame(theme, ep, bg_frame, diff_label, ["KAÇ TANE", "GEÇTİ?"], f"{t_col_name} {t_name} SAY", preview_fn, out_cover)

    def draw_arena(t_s: float, sub: str, badge_txt: str, cur_t: float | None = None, prog: float | None = None, footer_hint: str = "") -> tuple[Image.Image, ImageDraw.ImageDraw]:
        fr, d = new_frame_canvas(theme, ep, use_vbg, t_s)
        draw_header(d, theme, badge_txt, ep, f"{t_col_name} {t_name} SAY!", sub)
        d.rounded_rectangle([68, 480, W - 68, 1340], radius=36, fill=_rgba(theme["panel"], 170), outline=theme["panel_border"], width=5)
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

    # Kısa, hareketli hedef gösterimi (1.0s)
    for fi in range(30):
        f_intro, d_in = draw_arena(vw.frames / FPS, "Diğer renk ve şekilleri sayma!", diff_label, footer_hint="Başlıyor!")
        bounce_y = 930 + int(12 * math.sin(fi * 0.45))
        draw_centered_text(d_in, "SADECE BUNU SAY:", y_center=715, font_size=40, font_kind="bold", fill=theme["muted"])
        paste_center(f_intro, get_sprite(t_shape, 224, t_col, "normal", (255, 255, 255)), 540, bounce_y)
        draw_pill(d_in, f"{t_col_name} {t_name}", y_center=1135, font_size=42, bg=t_col, fg=(12, 14, 24), pad_x=38, pad_y=12, radius=16)
        vw.write(f_intro)

    play_t = vw.frames / FPS
    n_play = int(round(play_dur * FPS))
    for i in range(n_play):
        fr, _ = draw_arena(vw.frames / FPS, "SADECE HEDEFİ SAY", "SAYIM BAŞLADI", cur_t=i / FPS, prog=1.0 - i / n_play, footer_hint="Dikkatini dağıtma!")
        vw.write(fr)

    def draw_options_frame(t_s: float, show_answer: bool, mystery_end: bool = False) -> Image.Image:
        fr, d = new_frame_canvas(theme, ep, use_vbg, t_s)
        title_txt = f"TAM {target_count} TANE!" if show_answer else "KAÇ TANE GEÇTİ?"
        sub_txt = f"{t_col_name} {t_name} sayısı" if show_answer else (f"Çözüm saat {due_label} Story'de!" if mystery_end else "Doğru şıkkı seç!")
        badge_txt = "ÇÖZÜM" if show_answer else ("YORUMA YAZ" if mystery_end else "TAHMİN ANI")
        draw_header(d, theme, badge_txt, ep, title_txt, sub_txt)
        d.rounded_rectangle([68, 480, W - 68, 1340], radius=36, fill=_rgba(theme["panel"], 188), outline=theme["ok"] if show_answer else theme["panel_border"], width=6)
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
            draw_centered_text(d, "Doğru cevap birazdan...", y_center=1130, font_size=38, font_kind="bold", fill=theme["accent"])
        draw_footer(d, theme, "İlk seferde bildin mi?" if show_answer else "Şıkkını yoruma bırak!")
        return fr

    guess_t = vw.frames / FPS
    if hide_ans:
        for _ in range(90):
            vw.write(draw_options_frame(vw.frames / FPS, False, mystery_end=True))
        cues_end = [("tick", guess_t + 0.7), ("tick", guess_t + 1.6), ("whoosh", guess_t + 2.4)]
        tts_tail = [("Kaç tane geçti? Şıkkını yoruma yaz!", guess_t + 0.05)]
    else:
        for _ in range(66):
            vw.write(draw_options_frame(vw.frames / FPS, False))
        rev_t = vw.frames / FPS
        for _ in range(60):
            vw.write(draw_options_frame(vw.frames / FPS, True))
        cues_end = [("tick", guess_t + 0.6), ("tick", guess_t + 1.4), ("reveal", rev_t)]
        tts_tail = [
            ("Kaç tane geçti?", guess_t + 0.05),
            (f"Doğru cevap {target_count}!", rev_t + 0.05),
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
    build_arcade_sfx_wav(total_dur, [("go", play_t)] + cues_end, sfx_wav, style_idx=sfx_style)
    mix_audio(sfx_wav, [(f"Sadece {tr_lower(t_col_name)} {tr_lower(t_name)} say!", 0.05)] + tts_tail, audio_m4a, tmp_dir, voice_profile)
    finalize_mp4(silent_mp4, audio_m4a, out_mp4)

    return {
        "game_type": "COUNT",
        "variant": f"{t_shape}_{t_col_name}",
        "first_comment": "A, B, C, D? Doğru cevabı açmadan tahminini yorumda bırak! 👇",
        "caption": make_caption(
            diff_label,
            f"🎯 Ekrandan kaç tane {t_col_name} {t_name} geçti? Karıştırmadan sayabilir misin?",
            send_hook,
            due_label,
            ["sayimtesti", "dikkattesti", "gorselzeka", "odakoyunu"],
        ),
    }


# ---------------- MOD SEÇİMİ VE HAZIRLIK ----------------

GAME_BUILDERS = {
    "FIND_ODD": build_game_find_odd,
    "STROOP": build_game_stroop,
    "MEMORY": build_game_memory,
    "CATCH": build_game_catch,
    "DIFF": build_game_diff,
    "SHELL": build_game_shell,
    "COUNT": build_game_count,
}

MODE_ALIASES = {
    "FIND_ODD": "FIND_ODD",
    "FARKLIYI_BUL": "FIND_ODD",
    "OBJEYI_BUL": "FIND_ODD",
    "STROOP": "STROOP",
    "RENK_TUZAGI": "STROOP",
    "MEMORY": "MEMORY",
    "HAFIZA_SOKU": "MEMORY",
    "HAFIZA_TESTI": "MEMORY",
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
    # 7 oyunlu yüksek çeşitlilikli döngü (yeni viral modlar araya dağıtıldı)
    order = ["STROOP", "FIND_ODD", "MEMORY", "CATCH", "DIFF", "SHELL", "COUNT"]
    return order[episode % len(order)]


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
    voice_profile = TTS_PROFILES[episode % len(TTS_PROFILES)]
    sfx_style = episode % 3
    send_hook = SEND_HOOKS[episode % len(SEND_HOOKS)]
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
    print(f"[PREPARE] {now_trt.isoformat()} | ep=#{episode:02d} | game={game_type} | level={diff_label} | hide_ans={hide_answer} | voice={voice_profile[0]}({voice_profile[1]}) | sfx={sfx_style} | story={due_label} | video={'pixabay:' + used_vid if used_vid else (used_local_asset or 'fallback_theme')}")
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
        "voice_profile": voice_profile,
        "sfx_style": sfx_style,
        "send_hook": send_hook,
        "recent_variants": state.get("recent_variants", []),
    }
    meta = GAME_BUILDERS[game_type](ctx, OUTPUT_DIR / video_name, OUTPUT_DIR / cover_name, OUTPUT_DIR / sol_name)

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

    # cover_url ve thumb_offset birlikte gönderilmez; cover_url reddedilirse thumb_offset=0 fallback kullanılır
    reel_payload = {
        "media_type": "REELS",
        "video_url": video_url,
        "cover_url": cover_url,
        "caption": m["caption"],
        "share_to_feed": "true",
    }
    try:
        res = ig_post(f"{IG_USER_ID}/media", reel_payload)
    except Exception as exc:
        print(f"[WARN] cover_url reddedildi, thumb_offset=0 ile deneniyor: {exc}")
        reel_payload.pop("cover_url", None)
        reel_payload["thumb_offset"] = "0"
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
