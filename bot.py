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

LOCAL_BASE_VIDEO = os.path.join(ASSETS_DIR, "luxury_desk.mp4")
PIXABAY_VIDEO_PATH = os.path.join(OUTPUT_DIR, "pixabay_bg.mp4")
REELS_PATH = os.path.join(OUTPUT_DIR, "reels.mp4")
COVER_PATH = os.path.join(OUTPUT_DIR, "cover.jpg")
STORY_JPG_PATH = os.path.join(OUTPUT_DIR, "story.jpg")
STORY_MP4_PATH = os.path.join(OUTPUT_DIR, "story.mp4")
META_PATH = os.path.join(OUTPUT_DIR, "meta.json")

W, H = 1080, 1920
FPS = 30
HANDLE = "@zihindosyasi.ai"

os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(ASSETS_DIR, exist_ok=True)

LUXURY_PALETTE = {
    "name": "Siyah Mermer & Altın & Zümrüt",
    "bg_top": (8, 12, 10),
    "bg_bot": (5, 7, 6),
    "gold": (218, 178, 92),
    "emerald": (16, 78, 58),
    "ivory": (245, 240, 228),
    "dark_text": (12, 14, 12),
}

PIXABAY_QUERIES = [
    "luxury gold",
    "pocket watch",
    "black marble",
    "dark clock",
    "mystery dark",
    "gold particles",
]

FALLBACK_ITEMS = [
    {
        "badge": "GİZEM & DİKKAT",
        "hook": "Altın anahtarı bulmak için 5 saniyen var.",
        "sub": "Bulduysan ekrana iki kez dokun ve yoruma yaz!",
        "voice": "Altın anahtarı bulmak için beş saniyen var.",
        "cta": "Gördün mü? Yoruma 'BULDUM' yaz 👇",
    },
    {
        "badge": "DEDEKTİF TESTİ",
        "hook": "Gizli detayı 5 saniyede fark edebilir misin?",
        "sub": "Sadece çok dikkatli gözler ilk seferde görüyor.",
        "voice": "Gizli detayı fark etmek için beş saniyen var.",
        "cta": "Fark ettiysen yoruma yaz, kaydetmeyi unutma!",
    },
    {
        "badge": "ZİHİN DOSYASI",
        "hook": "Bu sahnedeki sırrı çözmek için 5 saniyen var.",
        "sub": "Gözünü kırpmadan odaklan ve cevabını yoruma yaz.",
        "voice": "Bu sahnedeki sırrı bulmak için beş saniyen var.",
        "cta": "Bulabildin mi? Arkadaşına gönder ve onu test et!",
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
    return {"post_count": 0, "used_topics": []}


def save_state(state: dict):
    state["used_topics"] = state.get("used_topics", [])[-100:]
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


# =========================================================
# PIXABAY ÜCRETSİZ VİDEO İNDİRİCİ
# =========================================================
def fetch_pixabay_luxury_video(out_path: str) -> bool:
    if not PIXABAY_API_KEY:
        return False
    query = random.choice(PIXABAY_QUERIES)
    try:
        res = requests.get(
            "https://pixabay.com/api/videos/",
            params={
                "key": PIXABAY_API_KEY,
                "q": query,
                "video_type": "film",
                "per_page": 15,
                "safesearch": "true",
            },
            timeout=20,
        )
        if not res.ok:
            print("Pixabay API hatası:", res.status_code, res.text[:200])
            return False

        hits = res.json().get("hits", [])
        if not hits:
            return False

        random.shuffle(hits)
        for v in hits:
            videos_dict = v.get("videos", {})
            chosen = videos_dict.get("medium") or videos_dict.get("large") or videos_dict.get("small")
            if not chosen:
                continue
            link = chosen.get("url")
            if not link:
                continue
            print(f"[PIXABAY] İndiriliyor -> '{query}' ({v.get('duration')}s)")
            dl = requests.get(link, stream=True, timeout=60)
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
def load_font(size: int, bold: bool = True, serif: bool = False):
    if serif:
        paths = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
        ]
    else:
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
# GEMINI İLE LÜKS İÇERİK ÜRETİMİ
# =========================================================
def get_luxury_content(state: dict) -> dict:
    used = state.get("used_topics", [])
    if GEMINI_API_KEY:
        prompt = f"""
Türkçe Instagram Reels için lüks, karanlık, gizemli dikkat/bulmaca testi konseptli 1 kısa içerik üret.
Daha önce kullanılanlar: {", ".join(used[-15:])}
Sadece geçerli JSON döndür:
{{
  "badge": "GİZEM & DİKKAT",
  "hook": "Kısa, gizemli ve vurucu başlık (maksimum 7 kelime)",
  "sub": "Kısa alt açıklama (maksimum 8 kelime)",
  "voice": "Gizemli bir kadın sesinin okuyacağı 1 kısa Türkçe cümle",
  "cta": "Yoruma yazma çağrısı"
}}
"""
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={GEMINI_API_KEY}"
            res = requests.post(
                url,
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"responseMimeType": "application/json", "temperature": 0.85},
                },
                timeout=20,
            )
            if res.ok:
                raw = res.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
                raw = re.sub(r"^```json\s*|\s*```$", "", raw, flags=re.MULTILINE).strip()
                data = json.loads(raw)
                if data.get("hook") and data.get("voice"):
                    return data
        except Exception as e:
            print("Gemini atlandı:", e)

    choices = [x for x in FALLBACK_ITEMS if x["hook"] not in used] or FALLBACK_ITEMS
    return random.choice(choices)


# =========================================================
# SES: GİZEMLİ KADIN SESİ + SAAT TİK-TAK
# =========================================================
async def _tts_async(text: str, out_mp3: str):
    comm = edge_tts.Communicate(text, "tr-TR-EmelNeural", rate="-6%", pitch="-6Hz")
    await comm.save(out_mp3)


def make_mysterious_tts(text: str, out_mp3: str) -> float:
    if edge_tts is None or not text.strip():
        return 0.0
    raw = out_mp3 + ".raw.mp3"
    try:
        asyncio.run(_tts_async(text.strip(), raw))
        if os.path.exists(raw) and os.path.getsize(raw) > 1000:
            subprocess.run(
                [
                    "ffmpeg", "-y", "-i", raw,
                    "-af", "highpass=f=80,lowpass=f=7500,volume=1.35",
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


def make_clock_tick_wav(duration_sec: float = 8.0, out_wav: str = "output/clock_tick.wav") -> AudioFileClip:
    sr = 48000
    n = int(duration_sec * sr)
    with wave.open(out_wav, "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        frames = bytearray()
        for i in range(n):
            t = i / sr
            sec_phase = t % 1.0
            tick = math.sin(2 * math.pi * 1650.0 * sec_phase) * math.exp(-75.0 * sec_phase)
            tock = math.sin(2 * math.pi * 1320.0 * ((t + 0.5) % 1.0)) * math.exp(-85.0 * ((t + 0.5) % 1.0)) * 0.65
            amb = math.sin(2 * math.pi * 55.0 * t) * 0.05
            val = int(max(-32767, min(32767, (tick * 0.45 + tock * 0.4 + amb) * 32767 * 0.42)))
            frames.extend(struct.pack("<h", val))
        wf.writeframes(frames)
    return AudioFileClip(out_wav).set_duration(duration_sec)


# =========================================================
# LÜKS OVERLAY & FALLBACK ARKA PLAN
# =========================================================
def make_luxury_overlay_png(item: dict, out_png: str):
    p = LUXURY_PALETTE
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)

    for y in range(0, 480):
        alpha = int(185 * (1 - y / 480))
        d.line([(0, y), (W, y)], fill=(5, 8, 6, alpha))
    for y in range(H - 440, H):
        alpha = int(195 * ((y - (H - 440)) / 440))
        d.line([(0, y), (W, y)], fill=(5, 8, 6, alpha))

    d.rounded_rectangle([38, 38, W - 38, H - 38], radius=36, outline=(*p["gold"], 155), width=2)
    d.rounded_rectangle([48, 48, W - 48, H - 48], radius=30, outline=(*p["gold"], 60), width=1)

    f_badge = load_font(24, bold=True)
    bt = tr_upper(item.get("badge", "GİZEM & DİKKAT"))
    bb = d.textbbox((0, 0), bt, font=f_badge)
    bw = (bb[2] - bb[0]) + 56
    bx = (W - bw) // 2
    d.rounded_rectangle([bx, 130, bx + bw, 184], radius=27, fill=(*p["emerald"], 225), outline=(*p["gold"], 230), width=2)
    d.text((bx + 28, 143), bt, fill=p["gold"], font=f_badge)

    f_hook = load_font(54, bold=True, serif=True)
    d.multiline_text((W // 2, 230), textwrap.fill(item["hook"], width=22), fill=p["ivory"], font=f_hook, align="center", anchor="ma", spacing=14)

    f_cta = load_font(30, bold=False)
    cta = item.get("sub", "")
    cb = d.textbbox((0, 0), cta, font=f_cta)
    d.text(((W - (cb[2] - cb[0])) // 2, H - 235), cta, fill=p["gold"], font=f_cta)

    f_h = load_font(26, bold=True)
    hb = d.textbbox((0, 0), HANDLE, font=f_h)
    d.text(((W - (hb[2] - hb[0])) // 2, H - 145), HANDLE, fill=(*p["ivory"], 210), font=f_h)

    overlay.save(out_png, "PNG")


def make_fallback_luxury_bg(out_jpg: str):
    p = LUXURY_PALETTE
    arr = np.zeros((H, W, 3), dtype=np.uint8)
    y_norm = np.linspace(0, 1, H)[:, None]
    for c in range(3):
        arr[:, :, c] = np.clip(p["bg_top"][c] * (1 - y_norm) + p["bg_bot"][c] * y_norm, 0, 255).astype(np.uint8)
    img = Image.fromarray(arr, mode="RGB").convert("RGBA")

    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([140, 560, 940, 1360], fill=(*p["emerald"], 135))
    gd.ellipse([300, 740, 780, 1220], fill=(*p["gold"], 55))
    glow = glow.filter(ImageFilter.GaussianBlur(140))
    img = Image.alpha_composite(img, glow)
    img.convert("RGB").save(out_jpg, "JPEG", quality=95)


# =========================================================
# VİDEO, KAPAK & STORY ÜRETİMİ
# =========================================================
def build_luxury_reels(item: dict):
    total_dur = 8.0
    overlay_png = os.path.join(OUTPUT_DIR, "luxury_overlay.png")
    make_luxury_overlay_png(item, overlay_png)

    bg_source = None
    if os.path.exists(LOCAL_BASE_VIDEO) and os.path.getsize(LOCAL_BASE_VIDEO) > 10000:
        bg_source = LOCAL_BASE_VIDEO
    elif fetch_pixabay_luxury_video(PIXABAY_VIDEO_PATH):
        bg_source = PIXABAY_VIDEO_PATH

    if bg_source:
        print(f"[VIDEO] Arka plan video kullanılıyor: {bg_source}")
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
        print("[VIDEO] Yedek zümrüt/altın arka plan üretiliyor (PIXABAY_API_KEY veya assets/luxury_desk.mp4 ekle).")
        bg_jpg = os.path.join(OUTPUT_DIR, "fallback_bg.jpg")
        make_fallback_luxury_bg(bg_jpg)
        base = ImageClip(bg_jpg).set_duration(total_dur)

    cover_frame = base.get_frame(min(1.0, base.duration / 2))
    cover_img = Image.fromarray(cover_frame).convert("RGBA")
    ov_img = Image.open(overlay_png).convert("RGBA")
    cover_comp = Image.alpha_composite(cover_img, ov_img).convert("RGB")
    cover_comp.save(COVER_PATH, "JPEG", quality=95)

    story_img = cover_comp.copy()
    sd = ImageDraw.Draw(story_img)
    sd.rounded_rectangle([210, 68, W - 210, 120], radius=26, fill=LUXURY_PALETTE["gold"])
    f_st = load_font(26, bold=True)
    st_t = "YENİ REELS • 5 SANİYEN VAR"
    sb = sd.textbbox((0, 0), st_t, font=f_st)
    sd.text(((W - (sb[2] - sb[0])) // 2, 79), st_t, fill=LUXURY_PALETTE["dark_text"], font=f_st)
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

    overlay_clip = ImageClip(overlay_png).set_duration(total_dur)
    video = CompositeVideoClip([base, overlay_clip], size=(W, H)).set_duration(total_dur)

    tick_audio = make_clock_tick_wav(total_dur)
    tts_mp3 = os.path.join(OUTPUT_DIR, "luxury_voice.mp3")
    vdur = make_mysterious_tts(item["voice"], tts_mp3)

    if vdur > 0.3:
        voice_audio = AudioFileClip(tts_mp3).set_start(0.4).volumex(1.4)
        final_audio = CompositeAudioClip([tick_audio, voice_audio]).set_duration(total_dur)
    else:
        final_audio = tick_audio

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
    return (
        f"🗝️ BÖLÜM #{post_num} | {item['hook']}\n\n"
        f"{item.get('cta', 'Bulduysan yoruma yaz 👇')}\n\n"
        f"⚡ Her gün yeni gizem ve dikkat testleri için {HANDLE} profilini takip et!\n\n"
        f"#zihindosyasi #gizem #dikkattesti #dedektif #bulmaca #altınanahtar #keşfet #reels"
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
            print(last_err)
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
    item = get_luxury_content(state)
    caption = build_caption(item, post_num)

    build_luxury_reels(item)

    meta = {
        "post_num": post_num,
        "topic_key": item["hook"],
        "caption": caption,
    }
    with open(META_PATH, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    print(f"[PREPARE] Tamamlandı -> Bölüm #{post_num} | {item['hook']}")


def stage_publish():
    if not os.path.exists(META_PATH):
        raise RuntimeError("meta.json bulunamadı! Önce --stage prepare çalışmalı.")
    with open(META_PATH, "r", encoding="utf-8") as f:
        meta = json.load(f)

    if DRY_RUN:
        print(f"[DRY_RUN] Yayın atlandı. Bölüm #{meta['post_num']} hazır.")
        return

    if not IG_USER_ID or not IG_ACCESS_TOKEN:
        raise RuntimeError("IG_USER_ID veya IG_ACCESS_TOKEN eksik!")

    reels_id = ig_resumable_upload(REELS_PATH, "REELS", caption=meta["caption"])
    story_id = ""
    try:
        story_id = ig_resumable_upload(STORY_MP4_PATH, "STORIES")
    except Exception as e:
        print("[UYARI] Story yüklenemedi ama Reels yayında:", e)

    state = load_state()
    state["post_count"] = int(meta["post_num"])
    state.setdefault("used_topics", []).append(meta["topic_key"])
    save_state(state)

    report = (
        f"✅ Zihin Dosyası (Pixabay Lüks Video) Yayında! (Bölüm #{meta['post_num']})\n"
        f"• Başlık: {meta['topic_key']}\n"
        f"• Reels ID: {reels_id}\n"
        f"• Story ID: {story_id or 'Atlandı'}"
    )
    print(report)
    notify_telegram(report)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=["prepare", "publish", "all"], default="all")
    parser.add_argument("--mode", default="luxury")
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
