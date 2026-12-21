import os
import re
import json
import math
import time
import wave
import random
import struct
import asyncio
import textwrap
import argparse
import subprocess

import requests
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

if not hasattr(Image, "ANTIALIAS"):
    Image.ANTIALIAS = Image.Resampling.LANCZOS

from moviepy.editor import (
    ImageClip,
    VideoClip,
    VideoFileClip,
    AudioFileClip,
    CompositeVideoClip,
    CompositeAudioClip,
    concatenate_videoclips,
)

try:
    import edge_tts
except ImportError:
    edge_tts = None

# =========================================================
# AYARLAR & ORTAM DEĞİŞKENLERİ
# =========================================================
IG_USER_ID = os.environ.get("IG_USER_ID", "").strip()
IG_ACCESS_TOKEN = os.environ.get("IG_ACCESS_TOKEN", "").strip()
IG_GRAPH_VERSION = os.environ.get("IG_GRAPH_VERSION", "v21.0").strip() or "v21.0"
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
PIXABAY_API_KEY = os.environ.get("PIXABAY_API_KEY", "").strip()
TG_BOT_TOKEN = os.environ.get("TG_BOT_TOKEN", "").strip()
TG_CHAT_ID = os.environ.get("TG_CHAT_ID", "").strip()
DRY_RUN = os.environ.get("DRY_RUN", "false").strip().lower() in ("1", "true", "yes")

OUTPUT_DIR = "output"
ASSETS_DIR = "assets"
STATE_FILE = "state.json"

LOCAL_BASE_VIDEO = os.path.join(ASSETS_DIR, "fun_bg.mp4")
PIXABAY_VIDEO_PATH = os.path.join(OUTPUT_DIR, "pixabay_bg.mp4")
REELS_PATH = os.path.join(OUTPUT_DIR, "reels.mp4")
COVER_PATH = os.path.join(OUTPUT_DIR, "cover.jpg")
STORY_JPG_PATH = os.path.join(OUTPUT_DIR, "story.jpg")
STORY_MP4_PATH = os.path.join(OUTPUT_DIR, "story.mp4")
SOLUTION_STORY_JPG_PATH = os.path.join(OUTPUT_DIR, "story_solution.jpg")
SOLUTION_STORY_MP4_PATH = os.path.join(OUTPUT_DIR, "story_solution.mp4")
META_PATH = os.path.join(OUTPUT_DIR, "meta.json")

W, H = 1080, 1920
FPS = 30
HANDLE = "@zihindosyasi.ai"

os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(ASSETS_DIR, exist_ok=True)

FUN_PALETTE = {
    "name": "Enerjik Lacivert & Mercan & Altın",
    "bg_top": (18, 22, 56),
    "bg_bot": (10, 12, 32),
    "card": (22, 28, 66),
    "accent": (255, 107, 74),     # Canlı Mercan
    "gold": (255, 212, 71),       # Enerjik Sarı / Altın
    "teal": (36, 209, 178),       # Turkuaz
    "ivory": (250, 248, 244),
    "dark_text": (16, 18, 36),
}

PIXABAY_QUERIES = [
    "colorful neon abstract",
    "bright bokeh lights",
    "retro gaming neon",
    "glowing colorful particles",
    "city lights hyperlapse",
]

# Farklıyı Bul (Odd-One-Out) Oyun Seti
ODD_PAIRS = [
    ("O", "Q"),
    ("8", "B"),
    ("5", "S"),
    ("E", "F"),
    ("M", "W"),
    ("C", "G"),
    ("P", "R"),
    ("9", "6"),
]

# Sabit Sıralı Etkileşimli Oyun Döngüsü
SERIES_ROTATION = [
    {
        "game_type": "odd_one_out",
        "category": "FARKLIYI BUL",
        "hook": "5 saniyede farklı karakteri bulabilir misin?",
        "sub": "Bulduğun an ekranı durdur ve yerini yoruma yaz!",
        "voice": "Beş saniyede tablodaki farklı karakteri bulabilir misin? Süren başladı!",
        "cta": "Kaçıncı satır ve sütunda? Yoruma yaz 👇",
    },
    {
        "game_type": "timing_stop",
        "category": "REFLEKS OYUNU",
        "hook": "İşaretçiyi tam ortada durdurabilir misin?",
        "sub": "Tam yeşil çizgide ekranı durdur ve kanıtla!",
        "voice": "Refleks testi! Kayan işaretçiyi tam ortadaki yeşil çizgide durdurmaya çalış!",
        "cta": "Kaçıncı denemede tam ortada tutturdun? Yoruma yaz 🎮",
    },
]


# =========================================================
# DURUM YÖNETİMİ
# =========================================================
def load_state() -> dict:
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"post_count": 0, "used_topics": [], "history": []}


def save_state(state: dict):
    state["used_topics"] = state.get("used_topics", [])[-100:]
    state["history"] = state.get("history", [])[-50:]
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


# =========================================================
# PIXABAY ÜCRETSİZ VİDEO İNDİRİCİ
# =========================================================
def fetch_pixabay_fun_video(out_path: str, post_num: int) -> bool:
    if not PIXABAY_API_KEY:
        return False
    query = PIXABAY_QUERIES[(post_num - 1) % len(PIXABAY_QUERIES)]
    try:
        res = requests.get(
            "https://pixabay.com/api/videos/",
            params={
                "key": PIXABAY_API_KEY,
                "q": query,
                "video_type": "film",
                "per_page": 20,
                "safesearch": "true",
            },
            timeout=20,
        )
        if not res.ok:
            return False
        hits = res.json().get("hits", [])
        if not hits:
            return False
        chosen_hit = hits[(post_num - 1) % len(hits)]
        videos_dict = chosen_hit.get("videos", {})
        chosen = videos_dict.get("medium") or videos_dict.get("large") or videos_dict.get("small")
        if not chosen or not chosen.get("url"):
            return False
        dl = requests.get(chosen["url"], stream=True, timeout=60)
        if dl.ok:
            with open(out_path, "wb") as f:
                for chunk in dl.iter_content(chunk_size=65536):
                    if chunk:
                        f.write(chunk)
            return os.path.exists(out_path) and os.path.getsize(out_path) > 50000
    except Exception as e:
        print("Pixabay indirme hatası:", e)
    return False


# =========================================================
# FONT & YARDIMCILAR
# =========================================================
def load_font(size: int, bold: bool = True):
    paths = (
        [
            "/usr/share/fonts/truetype/montserrat/Montserrat-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/montserrat/Montserrat-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
    )
    for p in paths:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def tr_upper(text: str) -> str:
    return str(text).replace("i", "İ").replace("ı", "I").upper()


# =========================================================
# SES: ENERJİK TÜRKÇE KADIN SESİ + HAFİF OYUN RİTMİ
# =========================================================
async def _tts_async(text: str, out_mp3: str):
    comm = edge_tts.Communicate(text, "tr-TR-EmelNeural", rate="+6%", pitch="+2Hz")
    await comm.save(out_mp3)


def make_fun_tts(text: str, out_mp3: str) -> float:
    if edge_tts is None or not text.strip():
        return 0.0
    raw = out_mp3 + ".raw.mp3"
    try:
        asyncio.run(_tts_async(text.strip(), raw))
        if os.path.exists(raw) and os.path.getsize(raw) > 1000:
            subprocess.run(
                [
                    "ffmpeg", "-y", "-i", raw,
                    "-af", "highpass=f=85,lowpass=f=9000,volume=1.35",
                    "-ar", "48000", "-b:a", "128k", out_mp3,
                ],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            os.remove(raw)
            c = AudioFileClip(out_mp3)
            d = float(c.duration)
            c.close()
            return d
    except Exception as e:
        print("TTS üretilemedi:", e)
    return 0.0


def make_soft_game_bg_wav(duration_sec: float = 8.0, out_wav: str = "output/game_bg.wav") -> AudioFileClip:
    sr = 48000
    n = int(duration_sec * sr)
    notes = [523.25, 659.25, 783.99, 1046.5]
    with wave.open(out_wav, "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        frames = bytearray()
        for i in range(n):
            t = i / sr
            beat_idx = int(t * 2) % len(notes)
            phase = (t * 2) % 1.0
            pluck = math.sin(2 * math.pi * notes[beat_idx] * t) * math.exp(-6.0 * phase)
            tick = math.sin(2 * math.pi * 1500.0 * (t % 1.0)) * math.exp(-80.0 * (t % 1.0)) * 0.25
            val = int(max(-32767, min(32767, (pluck * 0.28 + tick) * 32767 * 0.25)))
            frames.extend(struct.pack("<h", val))
        wf.writeframes(frames)
    return AudioFileClip(out_wav).set_duration(duration_sec)


# =========================================================
# ARKA PLAN & OYUN KATMANLARI
# =========================================================
def make_fallback_fun_bg(out_jpg: str):
    p = FUN_PALETTE
    arr = np.zeros((H, W, 3), dtype=np.uint8)
    y_norm = np.linspace(0, 1, H)[:, None]
    for c in range(3):
        arr[:, :, c] = np.clip(p["bg_top"][c] * (1 - y_norm) + p["bg_bot"][c] * y_norm, 0, 255).astype(np.uint8)
    img = Image.fromarray(arr, mode="RGB").convert("RGBA")

    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([80, 420, 780, 1120], fill=(*p["accent"], 110))
    gd.ellipse([320, 780, 1020, 1480], fill=(*p["teal"], 100))
    glow = glow.filter(ImageFilter.GaussianBlur(150))
    img = Image.alpha_composite(img, glow)
    img.convert("RGB").save(out_jpg, "JPEG", quality=95)


def make_game_frame_drawer(item: dict, post_num: int):
    p = FUN_PALETTE
    game_type = item["game_type"]

    # Farklıyı Bul (Odd-One-Out) için sabit rastgele konum
    rng = random.Random(post_num * 1337)
    rows, cols = 5, 4
    base_ch, odd_ch = ODD_PAIRS[(post_num - 1) % len(ODD_PAIRS)]
    odd_r = rng.randint(0, rows - 1)
    odd_c = rng.randint(0, cols - 1)

    if game_type == "odd_one_out":
        item["solution"] = (
            f"Farklı olan karakter '{odd_ch}' idi! "
            f"{odd_r + 1}. satır, {odd_c + 1}. sütunda saklanıyordu. "
            f"Diğerlerinin tamamı '{base_ch}' karakteriydi."
        )
    else:
        item["solution"] = (
            "İşaretçi her 1.2 saniyede bir tam ortadaki yeşil hedef alanından geçiyor. "
            "Ritmi sayıp dokunduğunda ilk denemede bile yakalayabilirsin!"
        )

    f_badge = load_font(26, bold=True)
    f_hook = load_font(50, bold=True)
    f_sub = load_font(32, bold=True)
    f_cell = load_font(78, bold=True)
    f_h = load_font(26, bold=True)
    f_timer = load_font(34, bold=True)

    def render_overlay(t: float) -> np.ndarray:
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(overlay)

        # Üst/alt yumuşak karartma
        for y in range(0, 480):
            alpha = int(165 * (1 - y / 480))
            d.line([(0, y), (W, y)], fill=(10, 12, 30, alpha))
        for y in range(H - 420, H):
            alpha = int(175 * ((y - (H - 420)) / 420))
            d.line([(0, y), (W, y)], fill=(10, 12, 30, alpha))

        # Dış çerçeve
        d.rounded_rectangle([34, 34, W - 34, H - 34], radius=40, outline=(*p["gold"], 155), width=3)

        # Üst rozet
        bt = f"BÖLÜM #{post_num} • {tr_upper(item['category'])}"
        bb = d.textbbox((0, 0), bt, font=f_badge)
        bw = (bb[2] - bb[0]) + 64
        bx = (W - bw) // 2
        d.rounded_rectangle([bx, 118, bx + bw, 178], radius=30, fill=(*p["accent"], 245))
        d.text((bx + 32, 133), bt, fill=p["ivory"], font=f_badge)

        # Başlık
        d.multiline_text(
            (W // 2, 220),
            textwrap.fill(item["hook"], width=22),
            fill=p["ivory"],
            font=f_hook,
            align="center",
            anchor="ma",
            spacing=12,
        )

        # --- OYUN ALANI ---
        if game_type == "odd_one_out":
            card_x1, card_y1, card_x2, card_y2 = 90, 490, W - 90, 1390
            d.rounded_rectangle([card_x1, card_y1, card_x2, card_y2], radius=44, fill=(*p["card"], 225), outline=(*p["gold"], 220), width=4)

            cell_w = (card_x2 - card_x1 - 80) // cols
            cell_h = (card_y2 - card_y1 - 80) // rows
            start_x = card_x1 + 40
            start_y = card_y1 + 40

            for r in range(rows):
                for c in range(cols):
                    cx = start_x + c * cell_w + cell_w // 2
                    cy = start_y + r * cell_h + cell_h // 2
                    ch = odd_ch if (r == odd_r and c == odd_c) else base_ch
                    is_reveal = (t >= 6.5 and r == odd_r and c == odd_c)
                    if is_reveal:
                        d.ellipse([cx - 64, cy - 64, cx + 64, cy + 64], outline=p["teal"], width=8)
                        color = p["teal"]
                    else:
                        color = p["gold"] if (r == odd_r and c == odd_c and t >= 6.5) else p["ivory"]
                    d.text((cx, cy), ch, fill=color, font=f_cell, anchor="mm")

        else:
            # TIMING STOP (Kayan İşaretçi Refleks Oyunu)
            bar_x1, bar_y1, bar_x2, bar_y2 = 100, 860, W - 100, 1020
            d.rounded_rectangle([bar_x1, bar_y1, bar_x2, bar_y2], radius=45, fill=(*p["card"], 235), outline=(*p["ivory"], 180), width=4)

            # Ortadaki yeşil hedef bölgesi
            mid_x = W // 2
            target_half = 68
            d.rounded_rectangle([mid_x - target_half, bar_y1 + 10, mid_x + target_half, bar_y2 - 10], radius=30, fill=(*p["teal"], 210))
            d.line([(mid_x, bar_y1 - 35), (mid_x, bar_y2 + 35)], fill=p["gold"], width=6)

            # Hızla gidip gelen işaretçi
            travel = (bar_x2 - bar_x1 - 70)
            phase = (math.sin(t * 2.6 * math.pi / 1.5) + 1) / 2.0
            px = int(bar_x1 + 35 + phase * travel)
            d.rounded_rectangle([px - 26, bar_y1 - 24, px + 26, bar_y2 + 24], radius=22, fill=p["accent"], outline=p["ivory"], width=4)

            lbl = "TAM YEŞİLDE DURDUR!"
            d.text((mid_x, 760), lbl, fill=p["gold"], font=load_font(42, bold=True), anchor="mm")

        # --- 5 SANİYELİK GERİ SAYIM ÇUBUĞU ---
        countdown = max(0.0, 5.0 - t)
        prog = countdown / 5.0
        tb_x1, tb_y1, tb_x2, tb_y2 = 120, 1475, W - 120, 1515
        d.rounded_rectangle([tb_x1, tb_y1, tb_x2, tb_y2], radius=20, fill=(255, 255, 255, 55))
        if prog > 0:
            fill_x = int(tb_x1 + (tb_x2 - tb_x1) * prog)
            bar_color = p["gold"] if prog > 0.35 else p["accent"]
            d.rounded_rectangle([tb_x1, tb_y1, fill_x, tb_y2], radius=20, fill=bar_color)

        timer_txt = f"{math.ceil(countdown)} SANİYE" if countdown > 0 else "SÜRE DOLDU!"
        d.text((W // 2, 1565), timer_txt, fill=p["gold"] if countdown > 0 else p["accent"], font=f_timer, anchor="mm")

        # Alt çağrı
        d.multiline_text(
            (W // 2, 1650),
            textwrap.fill(item["sub"], width=26),
            fill=p["ivory"],
            font=f_sub,
            align="center",
            anchor="ma",
            spacing=10,
        )

        hb = d.textbbox((0, 0), HANDLE, font=f_h)
        d.text(((W - (hb[2] - hb[0])) // 2, H - 115), HANDLE, fill=(*p["ivory"], 220), font=f_h)

        return np.array(overlay)

    return render_overlay


def make_solution_story(item: dict, post_num: int):
    p = FUN_PALETTE
    arr = np.zeros((H, W, 3), dtype=np.uint8)
    y_norm = np.linspace(0, 1, H)[:, None]
    for c in range(3):
        arr[:, :, c] = np.clip(p["bg_top"][c] * (1 - y_norm) + p["bg_bot"][c] * y_norm, 0, 255).astype(np.uint8)
    img = Image.fromarray(arr, mode="RGB").convert("RGBA")

    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([80, 380, 960, 1260], fill=(*p["accent"], 95))
    gd.ellipse([240, 700, 980, 1440], fill=(*p["teal"], 95))
    glow = glow.filter(ImageFilter.GaussianBlur(150))
    img = Image.alpha_composite(img, glow)

    card = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    cd = ImageDraw.Draw(card)
    cd.rounded_rectangle([38, 38, W - 38, H - 38], radius=40, outline=(*p["gold"], 160), width=3)
    cd.rounded_rectangle([72, 330, W - 72, 1520], radius=44, fill=(*p["card"], 232), outline=(*p["gold"], 235), width=3)
    img = Image.alpha_composite(img, card)

    d = ImageDraw.Draw(img)

    f_badge = load_font(30, bold=True)
    bt = f"BÖLÜM #{post_num} • CEVAP & İPUCU"
    bb = d.textbbox((0, 0), bt, font=f_badge)
    bw = (bb[2] - bb[0]) + 72
    bx = (W - bw) // 2
    d.rounded_rectangle([bx, 200, bx + bw, 272], radius=36, fill=p["gold"])
    d.text((bx + 36, 217), bt, fill=p["dark_text"], font=f_badge)

    f_cat = load_font(28, bold=True)
    cat_t = tr_upper(item.get("category", "OYUN"))
    cb = d.textbbox((0, 0), cat_t, font=f_cat)
    d.text(((W - (cb[2] - cb[0])) // 2, 415), cat_t, fill=p["accent"], font=f_cat)

    f_hook = load_font(44, bold=True)
    d.multiline_text((W // 2, 485), textwrap.fill(item["hook"], width=22), fill=p["ivory"], font=f_hook, align="center", anchor="ma", spacing=14)

    d.rounded_rectangle([180, 745, W - 180, 752], radius=4, fill=p["gold"])

    f_sol = load_font(40, bold=False)
    sol_text = textwrap.fill(item.get("solution", ""), width=25)
    d.multiline_text((W // 2, 855), sol_text, fill=p["ivory"], font=f_sol, align="center", anchor="ma", spacing=18)

    f_cta = load_font(30, bold=True)
    cta_t = "Doğru bildin mi? Önceki oyunlar profilde!"
    ctb = d.textbbox((0, 0), cta_t, font=f_cta)
    d.text(((W - (ctb[2] - ctb[0])) // 2, 1385), cta_t, fill=p["gold"], font=f_cta)

    f_h = load_font(26, bold=True)
    hb = d.textbbox((0, 0), HANDLE, font=f_h)
    d.text(((W - (hb[2] - hb[0])) // 2, 1620), HANDLE, fill=(*p["ivory"], 220), font=f_h)

    img.convert("RGB").save(SOLUTION_STORY_JPG_PATH, "JPEG", quality=95)

    subprocess.run(
        [
            "ffmpeg", "-y", "-loop", "1", "-i", SOLUTION_STORY_JPG_PATH,
            "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
            "-t", "6", "-vf", "scale=1080:1920,fps=30,format=yuv420p",
            "-c:v", "libx264", "-profile:v", "high", "-level:v", "4.0",
            "-crf", "23", "-preset", "fast",
            "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart",
            SOLUTION_STORY_MP4_PATH,
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


# =========================================================
# VİDEO, KAPAK & STORY ÜRETİMİ
# =========================================================
def build_game_reels(item: dict, post_num: int):
    total_dur = 8.0
    render_overlay = make_game_frame_drawer(item, post_num)

    bg_source = None
    if os.path.exists(LOCAL_BASE_VIDEO) and os.path.getsize(LOCAL_BASE_VIDEO) > 10000:
        bg_source = LOCAL_BASE_VIDEO
    elif fetch_pixabay_fun_video(PIXABAY_VIDEO_PATH, post_num):
        bg_source = PIXABAY_VIDEO_PATH

    if bg_source:
        base = VideoFileClip(bg_source).without_audio()
        bw, bh = base.size
        scale = max(W / bw, H / bh)
        base = base.resize(scale)
        nw, nh = base.size
        base = base.crop(x_center=nw / 2, y_center=nh / 2, width=W, height=H)
        if base.duration >= total_dur:
            base = base.subclip(0, total_dur)
        else:
            loops = math.ceil(total_dur / base.duration)
            base = concatenate_videoclips([base] * loops).subclip(0, total_dur)
    else:
        bg_jpg = os.path.join(OUTPUT_DIR, "fallback_bg.jpg")
        make_fallback_fun_bg(bg_jpg)
        base = ImageClip(bg_jpg).set_duration(total_dur)

    # Canlı RGBA oyun katmanı (MoviePy VideoClip)
    overlay_rgb = VideoClip(lambda t: render_overlay(t)[:, :, :3], duration=total_dur)
    overlay_mask = VideoClip(lambda t: render_overlay(t)[:, :, 3] / 255.0, ismask=True, duration=total_dur)
    overlay_clip = overlay_rgb.set_mask(overlay_mask)

    video = CompositeVideoClip([base, overlay_clip], size=(W, H)).set_duration(total_dur)

    # Kapak görseli (t=1.2s)
    cover_frame = video.get_frame(1.2)
    Image.fromarray(cover_frame).save(COVER_PATH, "JPEG", quality=95)

    # 1. Story: Duyuru Kartı
    story_img = Image.fromarray(cover_frame).copy()
    sd = ImageDraw.Draw(story_img)
    sd.rounded_rectangle([190, 56, W - 190, 108], radius=26, fill=FUN_PALETTE["gold"])
    f_st = load_font(24, bold=True)
    st_t = f"BÖLÜM #{post_num} YAYINDA • {tr_upper(item['category'])}"
    sb = sd.textbbox((0, 0), st_t, font=f_st)
    sd.text(((W - (sb[2] - sb[0])) // 2, 68), st_t, fill=FUN_PALETTE["dark_text"], font=f_st)
    story_img.save(STORY_JPG_PATH, "JPEG", quality=95)

    subprocess.run(
        [
            "ffmpeg", "-y", "-loop", "1", "-i", STORY_JPG_PATH,
            "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
            "-t", "5", "-vf", "scale=1080:1920,fps=30,format=yuv420p",
            "-c:v", "libx264", "-profile:v", "high", "-level:v", "4.0",
            "-crf", "23", "-preset", "fast",
            "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart",
            STORY_MP4_PATH,
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )

    # 2. Story: Cevap / İpucu Kartı
    make_solution_story(item, post_num)

    # Ses miksajı
    tts_mp3 = os.path.join(OUTPUT_DIR, "game_voice.mp3")
    vdur = make_fun_tts(item["voice"], tts_mp3)
    bg_audio = make_soft_game_bg_wav(total_dur)

    if vdur > 0.3:
        voice_audio = AudioFileClip(tts_mp3).set_start(0.2).volumex(1.45)
        final_audio = CompositeAudioClip([bg_audio, voice_audio]).set_duration(total_dur)
    else:
        final_audio = bg_audio

    raw_mp4 = os.path.join(OUTPUT_DIR, "raw_reels.mp4")
    video.set_audio(final_audio).write_videofile(
        raw_mp4,
        fps=FPS,
        codec="libx264",
        audio_codec="aac",
        audio_fps=48000,
        ffmpeg_params=["-pix_fmt", "yuv420p"],
        verbose=False,
        logger=None,
    )

    subprocess.run(
        [
            "ffmpeg", "-y", "-i", raw_mp4,
            "-vf", "scale=1080:1920:flags=lanczos,fps=30,format=yuv420p",
            "-c:v", "libx264", "-profile:v", "high", "-level:v", "4.0",
            "-crf", "22", "-preset", "medium",
            "-maxrate", "6000k", "-bufsize", "12000k",
            "-g", "60", "-keyint_min", "60", "-sc_threshold", "0",
            "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2",
            "-shortest", "-movflags", "+faststart",
            REELS_PATH,
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    if os.path.exists(raw_mp4):
        os.remove(raw_mp4)


def build_caption(item: dict, post_num: int) -> str:
    cat = tr_upper(item.get("category", "OYUN"))
    return (
        f"🎮 BÖLÜM #{post_num} • {cat}\n"
        f"{item['hook']}\n\n"
        f"{item.get('cta', 'Yoruma yaz 👇')}\n\n"
        f"✨ Cevabı ve ipucu hemen Story'de! Yeni oyunlar için {HANDLE} hesabını takip et.\n\n"
        f"#zihindosyasi #minioyun #reflekstesti #farklıyıbul #eğlence #keşfet #reels #türkiye"
    )


# =========================================================
# INSTAGRAM GRAPH API (RESUMABLE UPLOAD + RETRY)
# =========================================================
def ig_wait_ready(creation_id: str, max_wait: int = 180) -> bool:
    url = f"https://graph.facebook.com/{IG_GRAPH_VERSION}/{creation_id}"
    t0 = time.time()
    while time.time() - t0 < max_wait:
        r = requests.get(url, params={"fields": "status_code,status", "access_token": IG_ACCESS_TOKEN}, timeout=20)
        if r.ok:
            code = r.json().get("status_code", "")
            if code == "FINISHED":
                return True
            if code in ("ERROR", "EXPIRED"):
                print("IG Konteyner Hatası:", r.json())
                return False
        time.sleep(5)
    return False


def ig_resumable_upload(local_path: str, media_type: str, caption: str = "") -> str:
    size = os.path.getsize(local_path)
    create_url = f"https://graph.facebook.com/{IG_GRAPH_VERSION}/{IG_USER_ID}/media"
    payload = {"media_type": media_type, "upload_type": "resumable", "access_token": IG_ACCESS_TOKEN}
    if caption:
        payload["caption"] = caption[:2200]
    if media_type == "REELS":
        payload["share_to_feed"] = "true"
        payload["thumb_offset"] = "0"

    last_err = ""
    for attempt in range(1, 4):
        res = requests.post(create_url, data=payload, timeout=45)
        if not res.ok:
            last_err = f"konteyner hatası: {res.text}"
            time.sleep(3 * attempt)
            continue

        j = res.json()
        cid = j["id"]
        uri = j.get("uri", f"https://rupload.facebook.com/ig-api-upload/{IG_GRAPH_VERSION}/{cid}")

        with open(local_path, "rb") as f:
            data = f.read()

        up = requests.post(
            uri,
            headers={
                "Authorization": f"OAuth {IG_ACCESS_TOKEN}",
                "offset": "0",
                "file_size": str(size),
                "Content-Type": "application/octet-stream",
            },
            data=data,
            timeout=180,
        )
        if not up.ok:
            last_err = f"dosya yükleme hatası (Deneme {attempt}): {up.text}"
            time.sleep(4 * attempt)
            continue

        if not ig_wait_ready(cid):
            last_err = f"konteyner hazır olmadı ({cid})"
            time.sleep(3 * attempt)
            continue

        pub = requests.post(
            f"https://graph.facebook.com/{IG_GRAPH_VERSION}/{IG_USER_ID}/media_publish",
            data={"creation_id": cid, "access_token": IG_ACCESS_TOKEN},
            timeout=45,
        )
        if pub.ok:
            return pub.json().get("id", "")
        last_err = f"yayınlama hatası: {pub.text}"
        time.sleep(3 * attempt)

    raise RuntimeError(f"IG API yükleme başarısız ({media_type}): {last_err}")


def notify_telegram(msg: str):
    if not TG_BOT_TOKEN or not TG_CHAT_ID:
        return
    try:
        requests.post(
            f"https://api.telegram.org/bot{TG_BOT_TOKEN}/sendMessage",
            json={"chat_id": TG_CHAT_ID, "text": msg},
            timeout=15,
        )
    except Exception:
        pass


# =========================================================
# AŞAMALAR
# =========================================================
def stage_prepare():
    state = load_state()
    post_num = int(state.get("post_count", 0)) + 1
    item = dict(SERIES_ROTATION[(post_num - 1) % len(SERIES_ROTATION)])
    build_game_reels(item, post_num)
    caption = build_caption(item, post_num)

    meta = {
        "post_num": post_num,
        "category": item["category"],
        "topic_key": item["hook"],
        "solution": item.get("solution", ""),
        "caption": caption,
    }
    with open(META_PATH, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    print(f"[PREPARE] Tamamlandı -> Bölüm #{post_num} • {meta['category']}")


def stage_publish():
    if not os.path.exists(META_PATH):
        raise RuntimeError("meta.json bulunamadı! Önce --stage prepare çalışmalı.")
    with open(META_PATH, "r", encoding="utf-8") as f:
        meta = json.load(f)

    if DRY_RUN:
        print(f"[DRY_RUN] Yayın atlandı. Bölüm #{meta['post_num']} • {meta.get('category', '')} hazır.")
        return

    if not IG_USER_ID or not IG_ACCESS_TOKEN:
        raise RuntimeError("IG_USER_ID veya IG_ACCESS_TOKEN eksik!")

    reels_id = ig_resumable_upload(REELS_PATH, "REELS", caption=meta["caption"])

    story_id = ""
    try:
        story_id = ig_resumable_upload(STORY_MP4_PATH, "STORIES")
    except Exception as e:
        print("[UYARI] Duyuru Story yüklenemedi:", e)

    solution_story_id = ""
    try:
        time.sleep(8)
        solution_story_id = ig_resumable_upload(SOLUTION_STORY_MP4_PATH, "STORIES")
    except Exception as e:
        print("[UYARI] Çözüm Story yüklenemedi:", e)

    state = load_state()
    state["post_count"] = int(meta["post_num"])
    state.setdefault("used_topics", []).append(meta["topic_key"])
    state.setdefault("history", []).append({
        "episode": int(meta["post_num"]),
        "category": meta.get("category", ""),
        "hook": meta["topic_key"],
        "solution": meta.get("solution", ""),
    })
    save_state(state)

    report = (
        f"🎮 Zihin Dosyası (Oynanabilir Mini Oyun) Yayında! (Bölüm #{meta['post_num']} • {meta.get('category', '')})\n"
        f"• Reels ID: {reels_id}\n"
        f"• Duyuru Story ID: {story_id or 'Atlandı'}\n"
        f"• Cevap Story ID: {solution_story_id or 'Atlandı'}"
    )
    print(report)
    notify_telegram(report)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=["prepare", "publish", "all"], default="all")
    parser.add_argument("--mode", default="fun")
    args = parser.parse_args()

    if args.stage == "prepare":
        stage_prepare()
    elif args.stage == "publish":
        stage_publish()
    else:
        stage_prepare()
        stage_publish()


if __name__ == "__main__":
    main()
