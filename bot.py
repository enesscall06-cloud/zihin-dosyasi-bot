import argparse
import asyncio
import json
import os
import random
import re
import shutil
import subprocess
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import edge_tts
import requests
from google import genai
from PIL import Image, ImageDraw, ImageFont

TRT = timezone(timedelta(hours=3))
OUTPUT_DIR = Path("output")
STATE_PATH = Path("state.json")
MANIFEST_PATH = OUTPUT_DIR / "manifest.json"

IG_HANDLE = (os.environ.get("IG_HANDLE") or "zihindosyasi.ai").strip().lstrip("@")
GRAPH_VERSION = os.environ.get("IG_GRAPH_VERSION") or "v22.0"
GEMINI_MODEL = os.environ.get("GEMINI_MODEL") or "gemini-3.5-flash-lite"
IG_USER_ID = os.environ.get("IG_USER_ID", "").strip()
IG_ACCESS_TOKEN = os.environ.get("IG_ACCESS_TOKEN", "").strip()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
TG_BOT_TOKEN = os.environ.get("TG_BOT_TOKEN", "").strip()
TG_CHAT_ID = os.environ.get("TG_CHAT_ID", "").strip()
REPO_SLUG = (os.environ.get("REPO_SLUG") or os.environ.get("GITHUB_REPOSITORY") or "").strip()
TTS_VOICE = os.environ.get("TTS_VOICE") or "tr-TR-AhmetNeural"

PALETTES = [
    {"bg1": (12, 12, 18), "bg2": (34, 14, 22), "accent": (239, 68, 68), "card": (24, 22, 30), "muted": (180, 178, 192)},
    {"bg1": (10, 14, 20), "bg2": (18, 30, 44), "accent": (245, 158, 11), "card": (20, 26, 36), "muted": (175, 186, 200)},
    {"bg1": (9, 16, 20), "bg2": (12, 36, 42), "accent": (45, 212, 191), "card": (16, 28, 34), "muted": (168, 192, 195)},
    {"bg1": (14, 11, 22), "bg2": (32, 18, 48), "accent": (192, 132, 252), "card": (26, 20, 38), "muted": (186, 176, 204)},
]

SEED_CATEGORIES = [
    "psikolojik ikilem ve karar testi",
    "3 ipucuyla gizem / yalan tespiti vakası",
    "hayatta kalma strateji senaryosu",
    "karanlık psikoloji ve insan davranışı analizi",
    "sosyal zeka ve manipülasyon işaretleri",
]


def load_state() -> dict:
    if not STATE_PATH.exists():
        return {"episode": 0, "used_topics": [], "history": []}
    with STATE_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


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
        print(f"[WARN] Telegram bildirimi gonderilemedi: {exc}")


def find_font(bold: bool = False) -> str:
    candidates_bold = [
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
    ]
    candidates_reg = [
        "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "C:/Windows/Fonts/arial.ttf",
    ]
    for path in (candidates_bold if bold else candidates_reg):
        if Path(path).exists():
            return path
    raise FileNotFoundError("Sistemde Turkce destekli TTF font bulunamadi.")


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(find_font(bold=bold), size=size)


def wrap_lines(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    cur = ""
    for word in words:
        trial = word if not cur else f"{cur} {word}"
        bbox = draw.textbbox((0, 0), trial, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def draw_gradient_bg(
    width: int,
    height: int,
    c1: tuple[int, int, int],
    c2: tuple[int, int, int],
    accent: tuple[int, int, int],
) -> Image.Image:
    base = Image.new("RGB", (width, height), c1)
    draw = ImageDraw.Draw(base)
    for y in range(height):
        t = y / max(1, height - 1)
        r = int(c1[0] + (c2[0] - c1[0]) * t)
        g = int(c1[1] + (c2[1] - c1[1]) * t)
        b = int(c1[2] + (c2[2] - c1[2]) * t)
        draw.line([(0, y), (width, y)], fill=(r, g, b))

    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    glow_r = int(width * 0.48)
    for step in range(12, 0, -1):
        rad = int(glow_r * step / 12)
        alpha = max(2, int(20 * (1 - step / 13)))
        odraw.ellipse(
            [width // 2 - rad, int(height * 0.16) - rad, width // 2 + rad, int(height * 0.16) + rad],
            fill=(accent[0], accent[1], accent[2], alpha),
        )
    rng = random.Random(height + c2[0])
    for _ in range(90):
        px = rng.randint(0, width)
        py = rng.randint(0, height)
        pr = rng.randint(1, 3)
        odraw.ellipse([px - pr, py - pr, px + pr, py + pr], fill=(255, 255, 255, rng.randint(8, 22)))

    return Image.alpha_composite(base.convert("RGBA"), overlay).convert("RGB")


def determine_mode(requested: str, now_trt: datetime) -> str:
    req = (requested or "auto").strip().upper()
    if req in ("REELS", "CAROUSEL", "STORY"):
        return req
    if now_trt.hour < 14 or now_trt.hour >= 21:
        return "STORY"
    # 14:00 - 20:59 TRT -> Sal(1), Per(3), Cum(4), Paz(6) REELS; diger gunler CAROUSEL
    if now_trt.weekday() in (1, 3, 4, 6):
        return "REELS"
    return "CAROUSEL"


def extract_json(raw_text: str) -> dict:
    cleaned = raw_text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1:
        raise ValueError(f"Gemini yanitindan JSON cikarilamadi: {raw_text[:400]}")
    return json.loads(cleaned[start : end + 1])


def build_prompt(mode: str, state: dict, now_trt: datetime) -> str:
    used = state.get("used_topics", [])[-25:]
    category = random.choice(SEED_CATEGORIES)
    time_hint = "sabah" if now_trt.hour < 14 else ("aksam" if now_trt.hour < 21 else "gece")
    episode_no = state.get("episode", 0) + 1

    base_rules = f"""
Sen Turkiye'deki viral, yuksek DM paylasimli "Zihin Dosyasi" (@{IG_HANDLE}) Instagram hesabinin icerik yonetmenisin.
Bu bolum numarasi: #{episode_no:02d}
Kategori odagi: {category}
Zaman dilimi: {time_hint}
Asla su konulari tekrar etme: {json.dumps(used, ensure_ascii=False)}

Kritik kurallar:
- Dil dogal, akici, merak uyandiran ve zekice Turkce olacak.
- "Begen", "yorum yap", "takip et", "cift tikla" gibi etkilesim tuzagi (engagement bait) ifadelerini KESINLIKLE kullanma.
- Izleyiciyi arkadasina DM'den gondermeye ve dusunmeye iten acik uclu sorular kullan.
- Emoji sayisini abartma (en fazla 1-2 adet veya hic).
- YALNIZCA gecerli JSON dondur, baska aciklama yazma.
"""

    if mode == "REELS":
        return base_rules + """
Format: 25-35 saniyelik dinamik sesli Instagram REELS senaryosu (toplam 60-80 kelime).
Istenen JSON semasi:
{
  "topic_key": "kisa-benzersiz-slug",
  "badge": "GIZEM VAKASI | PSIKOLOJI | KARAR TESTI",
  "hook": "Ilk 2-3 saniyede durduracak en fazla 8 kelimelik vurucu giris cumlesi",
  "scenes": [
    {"label": "DURUM", "text": "Kisa, gerilimli ve net ilk sahne (14-18 kelime)"},
    {"label": "IPUCU 1", "text": "Dikkat ceken detay veya ilk psikolojik kural (14-18 kelime)"},
    {"label": "IPUCU 2", "text": "Celistiren detay veya beklenmedik kirilma noktasi (14-18 kelime)"},
    {"label": "HAMLE", "text": "Izleyiciyi ikileme sokan son kanca (12-16 kelime)"}
  ],
  "question_cta": "Arkadasinla tartisilacak acik uclu soru (10-14 kelime)",
  "caption": "Merak uyandiran kisa aciklama + tek soru + 4 alakali hashtag (ornek: #psikoloji #gizem #zekatesti #zihindosyasi)"
}
"""
    if mode == "CAROUSEL":
        return base_rules + """
Format: 6 slaytlik yuksek kaydetmeli Instagram CAROUSEL gonderisi (4:5).
Istenen JSON semasi:
{
  "topic_key": "kisa-benzersiz-slug",
  "cover_tag": "KISA ETIKET (ornek: DOSYA #01 / PSIKOLOJI)",
  "cover_title": "Merak uyandiran kapak basligi (en fazla 7 kelime)",
  "cover_sub": "Alt satir aciklama (en fazla 12 kelime)",
  "slides": [
    {"title": "1. Madde veya Ipucu Basligi", "body": "Net, somut, okunakli analiz (22-34 kelime)"},
    {"title": "2. Madde veya Ipucu Basligi", "body": "Net, somut, okunakli analiz (22-34 kelime)"},
    {"title": "3. Madde veya Ipucu Basligi", "body": "Net, somut, okunakli analiz (22-34 kelime)"},
    {"title": "4. Madde veya Kirilma Noktasi", "body": "Net, somut, okunakli analiz (22-34 kelime)"}
  ],
  "cta_title": "Sonuc / Senin Kararin",
  "cta_body": "Okuyucuyu dusunduren ve arkadasina sormaya iten kisa kapanis notu (18-26 kelime)",
  "caption": "Kaydetme degeri yuksek kisa aciklama + soru + 4 alakali hashtag (ornek: #psikoloji #gizem #zekatesti #zihindosyasi)"
}
"""
    return base_rules + """
Format: Instagram STORY (9:16) icin vurucu tek ekranlik gunluk soru/senaryo karti.
Istenen JSON semasi:
{
  "topic_key": "kisa-benzersiz-slug",
  "kicker": "GUNUN DOSYASI",
  "main_text": "Dikkat cekici senaryo veya psikolojik soru (12-20 kelime)",
  "sub_text": "A/B secenegi veya kisa dusunce notu (8-14 kelime)",
  "tag": "Cevabini dusun — aksam devam dosyasi geliyor."
}
"""


def generate_content_json(mode: str, state: dict, now_trt: datetime) -> dict:
    if not GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY tanimli degil.")
    client = genai.Client(api_key=GEMINI_API_KEY)
    prompt = build_prompt(mode, state, now_trt)
    last_err = None
    for attempt in range(2):
        try:
            resp = client.models.generate_content(model=GEMINI_MODEL, contents=prompt)
            data = extract_json(resp.text or "")
            if not data.get("topic_key"):
                data["topic_key"] = f"{mode.lower()}-{int(time.time())}"
            return data
        except Exception as exc:
            last_err = exc
            print(f"[WARN] Gemini deneme {attempt + 1} basarisiz: {exc}")
            time.sleep(3)
    raise RuntimeError(f"Gemini icerik uretemedi: {last_err}")


def render_story_image(data: dict, episode: int, palette: dict, out_path: Path) -> None:
    w, h = 1080, 1920
    img = draw_gradient_bg(w, h, palette["bg1"], palette["bg2"], palette["accent"])
    draw = ImageDraw.Draw(img)

    f_kicker = load_font(34, bold=True)
    f_ep = load_font(30, bold=False)
    f_main = load_font(62, bold=True)
    f_sub = load_font(40, bold=False)
    f_tag = load_font(30, bold=False)

    draw.rounded_rectangle([84, 150, 460, 214], radius=32, fill=palette["accent"])
    draw.text((112, 162), data.get("kicker", "GÜNÜN DOSYASI").upper()[:20], font=f_kicker, fill=(10, 10, 14))
    draw.text((w - 290, 166), f"DOSYA #{episode:02d}", font=f_ep, fill=palette["muted"])

    card_top, card_bot = 520, 1400
    draw.rounded_rectangle([72, card_top, w - 72, card_bot], radius=44, fill=palette["card"], outline=palette["accent"], width=3)

    main_lines = wrap_lines(draw, data["main_text"], f_main, w - 240)
    y = card_top + 110
    for line in main_lines[:6]:
        draw.text((120, y), line, font=f_main, fill=(248, 248, 252))
        y += 82

    y += 30
    draw.rectangle([120, y, 290, y + 6], fill=palette["accent"])
    y += 50

    sub_lines = wrap_lines(draw, data.get("sub_text", ""), f_sub, w - 240)
    for line in sub_lines[:4]:
        draw.text((120, y), line, font=f_sub, fill=(220, 224, 232))
        y += 58

    tag_lines = wrap_lines(draw, data.get("tag", ""), f_tag, w - 180)
    ty = 1560
    for line in tag_lines[:2]:
        bbox = draw.textbbox((0, 0), line, font=f_tag)
        tx = (w - (bbox[2] - bbox[0])) // 2
        draw.text((tx, ty), line, font=f_tag, fill=palette["muted"])
        ty += 44

    handle_text = f"@{IG_HANDLE}"
    f_handle = load_font(28, bold=True)
    h_bbox = draw.textbbox((0, 0), handle_text, font=f_handle)
    draw.text(((w - (h_bbox[2] - h_bbox[0])) // 2, 1775), handle_text, font=f_handle, fill=palette["accent"])
    img.save(out_path, "JPEG", quality=92)


def render_carousel_slides(data: dict, episode: int, palette: dict) -> list[str]:
    w, h = 1080, 1350
    files: list[str] = []

    slides_to_render = [{"kind": "cover", **data}]
    for i, sl in enumerate(data.get("slides", [])[:4], start=1):
        slides_to_render.append({"kind": "body", "idx": i, **sl})
    slides_to_render.append({"kind": "cta", "title": data.get("cta_title", "Senin Kararın Ne?"), "body": data.get("cta_body", "")})

    total = len(slides_to_render)
    for n, item in enumerate(slides_to_render, start=1):
        img = draw_gradient_bg(w, h, palette["bg1"], palette["bg2"], palette["accent"])
        draw = ImageDraw.Draw(img)

        f_tag = load_font(30, bold=True)
        f_title = load_font(62 if item["kind"] == "cover" else 52, bold=True)
        f_body = load_font(40, bold=False)
        f_foot = load_font(26, bold=False)

        draw.text((84, 86), f"DOSYA #{episode:02d}", font=f_tag, fill=palette["accent"])
        draw.text((w - 190, 86), f"{n} / {total}", font=f_tag, fill=palette["muted"])
        draw.rectangle([84, 146, w - 84, 149], fill=(55, 58, 72))
        prog_w = int((w - 168) * (n / total))
        draw.rectangle([84, 146, 84 + prog_w, 151], fill=palette["accent"])

        if item["kind"] == "cover":
            draw.rounded_rectangle([84, 300, 470, 360], radius=30, fill=palette["accent"])
            draw.text((112, 312), item.get("cover_tag", "ANALİZ").upper()[:18], font=load_font(28, bold=True), fill=(10, 10, 14))
            y = 430
            for line in wrap_lines(draw, item["cover_title"], f_title, w - 168)[:4]:
                draw.text((84, y), line, font=f_title, fill=(250, 250, 252))
                y += 82
            y += 30
            draw.rectangle([84, y, 250, y + 6], fill=palette["accent"])
            y += 46
            for line in wrap_lines(draw, item.get("cover_sub", ""), f_body, w - 168)[:3]:
                draw.text((84, y), line, font=f_body, fill=palette["muted"])
                y += 56
            draw.text((84, 1170), "KAYDIR VE İNCELE ->", font=load_font(30, bold=True), fill=palette["accent"])
        elif item["kind"] == "body":
            draw.rounded_rectangle([72, 230, w - 72, 1110], radius=40, fill=palette["card"], outline=(60, 62, 76), width=2)
            draw.text((120, 286), f"ADIM 0{item['idx']}", font=load_font(32, bold=True), fill=palette["accent"])
            y = 360
            for line in wrap_lines(draw, item["title"], f_title, w - 240)[:3]:
                draw.text((120, y), line, font=f_title, fill=(250, 250, 252))
                y += 70
            y += 28
            draw.rectangle([120, y, 260, y + 5], fill=palette["accent"])
            y += 48
            for line in wrap_lines(draw, item["body"], f_body, w - 240)[:8]:
                draw.text((120, y), line, font=f_body, fill=(224, 226, 234))
                y += 58
        else:
            draw.rounded_rectangle([72, 290, w - 72, 1020], radius=40, fill=palette["card"], outline=palette["accent"], width=3)
            y = 380
            for line in wrap_lines(draw, item["title"], f_title, w - 240)[:3]:
                draw.text((120, y), line, font=f_title, fill=palette["accent"])
                y += 72
            y += 30
            for line in wrap_lines(draw, item["body"], f_body, w - 240)[:6]:
                draw.text((120, y), line, font=f_body, fill=(242, 244, 248))
                y += 60
            draw.text((120, 880), "Bunu bir arkadaşına gönder ve sor.", font=load_font(32, bold=True), fill=palette["muted"])

        draw.text((84, 1245), f"@{IG_HANDLE}", font=load_font(26, bold=True), fill=palette["muted"])
        foot_text = "Sonraki analiz için kaydet"
        foot_bbox = draw.textbbox((0, 0), foot_text, font=f_foot)
        draw.text((w - 84 - (foot_bbox[2] - foot_bbox[0]), 1245), foot_text, font=f_foot, fill=(130, 134, 148))

        fname = f"slide_{n:02d}.jpg"
        img.save(OUTPUT_DIR / fname, "JPEG", quality=92)
        files.append(fname)
    return files


def render_reel_frame(
    badge: str,
    episode: int,
    label: str,
    text: str,
    step_idx: int,
    total_steps: int,
    palette: dict,
    out_path: Path,
) -> None:
    w, h = 1080, 1920
    img = draw_gradient_bg(w, h, palette["bg1"], palette["bg2"], palette["accent"])
    draw = ImageDraw.Draw(img)

    bar_w = w - 144
    draw.rounded_rectangle([72, 130, 72 + bar_w, 144], radius=7, fill=(52, 54, 68))
    fill_w = max(24, int(bar_w * (step_idx / total_steps)))
    draw.rounded_rectangle([72, 130, 72 + fill_w, 144], radius=7, fill=palette["accent"])

    draw.rounded_rectangle([72, 196, 480, 256], radius=30, fill=palette["accent"])
    draw.text((104, 208), badge.upper()[:22], font=load_font(30, bold=True), fill=(10, 10, 14))
    draw.text((w - 280, 210), f"DOSYA #{episode:02d}", font=load_font(30, bold=True), fill=palette["muted"])

    card_top, card_bot = 520, 1360
    draw.rounded_rectangle([68, card_top, w - 68, card_bot], radius=44, fill=palette["card"], outline=palette["accent"], width=3)

    draw.text((118, card_top + 74), label.upper(), font=load_font(34, bold=True), fill=palette["accent"])
    draw.rectangle([118, card_top + 128, 280, card_top + 134], fill=palette["accent"])

    f_main = load_font(58 if len(text) < 75 else 50, bold=True)
    lines = wrap_lines(draw, text, f_main, w - 236)
    line_step = 78 if len(text) < 75 else 68
    total_h = len(lines[:7]) * line_step
    y = card_top + 170 + max(0, (card_bot - (card_top + 220) - total_h) // 2)
    for line in lines[:7]:
        draw.text((118, y), line, font=f_main, fill=(248, 249, 252))
        y += line_step

    dot_y = 1490
    gap = 40
    start_x = w // 2 - ((total_steps - 1) * gap) // 2
    for i in range(1, total_steps + 1):
        cx = start_x + (i - 1) * gap
        rad = 10 if i == step_idx else 6
        color = palette["accent"] if i <= step_idx else (82, 86, 102)
        draw.ellipse([cx - rad, dot_y - rad, cx + rad, dot_y + rad], fill=color)

    handle_text = f"@{IG_HANDLE}"
    f_handle = load_font(28, bold=True)
    h_bbox = draw.textbbox((0, 0), handle_text, font=f_handle)
    draw.text(((w - (h_bbox[2] - h_bbox[0])) // 2, 1650), handle_text, font=f_handle, fill=palette["muted"])
    img.save(out_path, "JPEG", quality=92)


def get_audio_duration(path: Path) -> float:
    cmd = [
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(path),
    ]
    out = subprocess.check_output(cmd, text=True).strip()
    return float(out)


async def synth_tts(text: str, out_path: Path) -> None:
    comm = edge_tts.Communicate(text=text, voice=TTS_VOICE, rate="+6%")
    await comm.save(str(out_path))


def render_reels_video(data: dict, episode: int, palette: dict, out_mp4: Path) -> str:
    segments = [{"label": "DİKKAT", "text": data["hook"]}]
    for sc in data.get("scenes", [])[:4]:
        segments.append({"label": sc["label"], "text": sc["text"]})
    segments.append({"label": "SENİN KARARIN", "text": data["question_cta"]})

    full_script = " ... ".join(seg["text"] for seg in segments)
    voice_path = OUTPUT_DIR / "voice.mp3"
    asyncio.run(synth_tts(full_script, voice_path))

    total_dur = max(6.0, get_audio_duration(voice_path) + 0.4)
    weights = [max(10, len(seg["text"])) for seg in segments]
    w_sum = sum(weights)
    durs = [total_dur * (w_val / w_sum) for w_val in weights]

    seg_videos: list[Path] = []
    badge = data.get("badge", "ZİHİN DOSYASI")
    total_steps = len(segments)
    for idx, (seg, dur) in enumerate(zip(segments, durs), start=1):
        frame_path = OUTPUT_DIR / f"frame_{idx:02d}.jpg"
        render_reel_frame(badge, episode, seg["label"], seg["text"], idx, total_steps, palette, frame_path)
        seg_mp4 = OUTPUT_DIR / f"seg_{idx:02d}.mp4"
        frames = max(30, int(round(dur * 30)))
        vf = (
            "scale=1200:2133,"
            f"zoompan=z='min(zoom+0.0005,1.06)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
            f"d={frames}:s=1080x1920:fps=30,format=yuv420p"
        )
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(frame_path),
                "-vf", vf,
                "-frames:v", str(frames),
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-an",
                str(seg_mp4),
            ],
            check=True,
        )
        seg_videos.append(seg_mp4)

    concat_txt = OUTPUT_DIR / "concat.txt"
    with concat_txt.open("w", encoding="utf-8") as f:
        for vp in seg_videos:
            f.write(f"file '{vp.name}'\n")

    silent_mp4 = OUTPUT_DIR / "silent.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(silent_mp4)],
        check=True,
    )

    try:
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-i", str(silent_mp4),
                "-i", str(voice_path),
                "-f", "lavfi",
                "-i", f"aevalsrc='0.025*sin(2*PI*55*t)+0.015*sin(2*PI*82.41*t)':s=44100:d={total_dur:.2f}",
                "-filter_complex",
                "[1:a]aresample=44100,aformat=channel_layouts=stereo,volume=1.3[v];"
                "[2:a]aformat=channel_layouts=stereo,lowpass=f=220,volume=0.8[bg];"
                "[v][bg]amix=inputs=2:duration=first:dropout_transition=2[aout]",
                "-map", "0:v", "-map", "[aout]",
                "-c:v", "copy", "-c:a", "aac", "-ar", "44100", "-ac", "2", "-b:a", "128k",
                "-movflags", "+faststart", "-shortest",
                str(out_mp4),
            ],
            check=True,
        )
    except Exception as exc:
        print(f"[WARN] Ortam sesi miksi atlandi, yalnizca seslendirme kullaniliyor: {exc}")
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(silent_mp4), "-i", str(voice_path),
                "-map", "0:v", "-map", "1:a",
                "-c:v", "copy", "-c:a", "aac", "-ar", "44100", "-ac", "2", "-b:a", "128k",
                "-movflags", "+faststart", "-shortest",
                str(out_mp4),
            ],
            check=True,
        )

    for tmp in [voice_path, concat_txt, silent_mp4, *seg_videos]:
        tmp.unlink(missing_ok=True)
    for idx in range(1, total_steps + 1):
        (OUTPUT_DIR / f"frame_{idx:02d}.jpg").unlink(missing_ok=True)

    return out_mp4.name


def stage_generate(mode_arg: str) -> None:
    if OUTPUT_DIR.exists():
        shutil.rmtree(OUTPUT_DIR)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    now_trt = datetime.now(TRT)
    mode = determine_mode(mode_arg, now_trt)
    state = load_state()
    episode = state.get("episode", 0) + 1
    palette = PALETTES[episode % len(PALETTES)]

    print(f"[GEN] {now_trt.isoformat()} | mode={mode} | episode=#{episode:02d} | model={GEMINI_MODEL}")
    data = generate_content_json(mode, state, now_trt)

    files: list[str] = []
    caption = ""
    if mode == "STORY":
        render_story_image(data, episode, palette, OUTPUT_DIR / "story.jpg")
        files = ["story.jpg"]
    elif mode == "CAROUSEL":
        files = render_carousel_slides(data, episode, palette)
        caption = data.get("caption", "")
    else:
        fname = render_reels_video(data, episode, palette, OUTPUT_DIR / "latest.mp4")
        files = [fname]
        caption = data.get("caption", "")

    manifest = {
        "mode": mode,
        "episode": episode,
        "topic_key": data.get("topic_key", ""),
        "caption": caption,
        "files": files,
        "generated_at": now_trt.isoformat(),
    }
    with MANIFEST_PATH.open("w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print(f"[GEN OK] files={files} | topic={manifest['topic_key']}")


def wait_for_url(url: str, timeout_s: int = 90) -> None:
    deadline = time.time() + timeout_s
    last_status = None
    while time.time() < deadline:
        try:
            r = requests.head(url, timeout=15, allow_redirects=True)
            last_status = r.status_code
            if r.status_code == 200:
                return
        except Exception as exc:
            last_status = str(exc)
        time.sleep(5)
    raise RuntimeError(f"Medya URL erisilebilir degil ({last_status}): {url}")


def ig_post(endpoint: str, payload: dict) -> dict:
    url = f"https://graph.facebook.com/{GRAPH_VERSION}/{endpoint}"
    payload = {**payload, "access_token": IG_ACCESS_TOKEN}
    resp = requests.post(url, data=payload, timeout=60)
    data = resp.json()
    if resp.status_code >= 400 or "error" in data:
        raise RuntimeError(f"IG API POST hatasi ({endpoint}): {data}")
    return data


def ig_wait_container(container_id: str, timeout_s: int = 240) -> None:
    url = f"https://graph.facebook.com/{GRAPH_VERSION}/{container_id}"
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        resp = requests.get(
            url,
            params={"fields": "status_code,status", "access_token": IG_ACCESS_TOKEN},
            timeout=30,
        )
        data = resp.json()
        code = data.get("status_code")
        print(f"  [CONTAINER {container_id}] status={code}")
        if code == "FINISHED":
            return
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Container basarisiz ({container_id}): {data}")
        time.sleep(8)
    raise TimeoutError(f"Container zaman asimina ugradi: {container_id}")


def stage_publish() -> None:
    if not MANIFEST_PATH.exists():
        raise FileNotFoundError("output/manifest.json bulunamadi.")
    if not IG_USER_ID or not IG_ACCESS_TOKEN or not REPO_SLUG:
        raise ValueError("IG_USER_ID, IG_ACCESS_TOKEN veya REPO_SLUG eksik.")

    with MANIFEST_PATH.open("r", encoding="utf-8") as f:
        manifest = json.load(f)

    mode = manifest["mode"]
    caption = manifest.get("caption", "")
    urls = [f"https://raw.githubusercontent.com/{REPO_SLUG}/main/output/{fn}" for fn in manifest["files"]]
    for u in urls:
        print(f"[CHECK] {u}")
        wait_for_url(u)

    if mode == "STORY":
        res = ig_post(f"{IG_USER_ID}/media", {"image_url": urls[0], "media_type": "STORIES"})
        cid = res["id"]
        ig_wait_container(cid)
        pub = ig_post(f"{IG_USER_ID}/media_publish", {"creation_id": cid})
    elif mode == "CAROUSEL":
        child_ids = []
        for u in urls:
            cres = ig_post(f"{IG_USER_ID}/media", {"image_url": u, "is_carousel_item": "true"})
            ig_wait_container(cres["id"])
            child_ids.append(cres["id"])
        parent = ig_post(
            f"{IG_USER_ID}/media",
            {"media_type": "CAROUSEL", "children": ",".join(child_ids), "caption": caption},
        )
        cid = parent["id"]
        ig_wait_container(cid)
        pub = ig_post(f"{IG_USER_ID}/media_publish", {"creation_id": cid})
    else:
        res = ig_post(
            f"{IG_USER_ID}/media",
            {"media_type": "REELS", "video_url": urls[0], "caption": caption, "share_to_feed": "true"},
        )
        cid = res["id"]
        ig_wait_container(cid, timeout_s=360)
        pub = ig_post(f"{IG_USER_ID}/media_publish", {"creation_id": cid})

    state = load_state()
    state["episode"] = manifest["episode"]
    topic_key = manifest.get("topic_key", "")
    if topic_key:
        state.setdefault("used_topics", []).append(topic_key)
    state.setdefault("history", []).append(
        {
            "episode": manifest["episode"],
            "mode": mode,
            "topic_key": topic_key,
            "ig_media_id": pub.get("id"),
            "published_at": datetime.now(TRT).isoformat(),
        }
    )
    save_state(state)

    msg = f"@{IG_HANDLE} yayinlandi! #{manifest['episode']:02d} | {mode} | {topic_key} | ID={pub.get('id')}"
    print(f"[PUB OK] {msg}")
    notify_telegram(msg)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=["generate", "publish"], required=True)
    parser.add_argument("--mode", default="auto")
    args = parser.parse_args()

    if args.stage == "generate":
        stage_generate(args.mode)
    else:
        stage_publish()


if __name__ == "__main__":
    main()
