import os
import re
import sys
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
from datetime import datetime, timezone, timedelta

import requests
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

if not hasattr(Image, "ANTIALIAS"):
    Image.ANTIALIAS = Image.Resampling.LANCZOS

from moviepy.editor import (
    ImageClip,
    VideoClip,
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
TG_BOT_TOKEN = os.environ.get("TG_BOT_TOKEN", "").strip()
TG_CHAT_ID = os.environ.get("TG_CHAT_ID", "").strip()
DRY_RUN = os.environ.get("DRY_RUN", "false").strip().lower() in ("1", "true", "yes")

OUTPUT_DIR = "output"
STATE_FILE = "state.json"
REELS_PATH = os.path.join(OUTPUT_DIR, "reels.mp4")
COVER_PATH = os.path.join(OUTPUT_DIR, "cover.jpg")
STORY_PATH = os.path.join(OUTPUT_DIR, "story.jpg")
META_PATH = os.path.join(OUTPUT_DIR, "meta.json")

W, H = 1080, 1920
FPS = 30
HANDLE = "@zihindosyasi.ai"

os.makedirs(OUTPUT_DIR, exist_ok=True)

# Her yayın için dönüşümlü koyu premium renk paletleri
PALETTES = [
    {"name": "Altın Siyah", "bg": (10, 12, 18), "card": (20, 24, 34), "accent": (255, 204, 0), "accent2": (0, 229, 255), "text_dark": (10, 12, 18)},
    {"name": "Elektrik Mavi", "bg": (8, 13, 24), "card": (16, 26, 44), "accent": (0, 229, 255), "accent2": (255, 204, 0), "text_dark": (8, 13, 24)},
    {"name": "Yakut Kırmızı", "bg": (18, 9, 14), "card": (32, 16, 26), "accent": (255, 64, 96), "accent2": (255, 214, 10), "text_dark": (255, 255, 255)},
    {"name": "Zümrüt Yeşil", "bg": (8, 16, 14), "card": (16, 30, 26), "accent": (0, 230, 118), "accent2": (0, 229, 255), "text_dark": (8, 16, 14)},
    {"name": "Siber Mor", "bg": (14, 9, 24), "card": (26, 18, 44), "accent": (185, 108, 255), "accent2": (0, 230, 118), "text_dark": (255, 255, 255)},
    {"name": "Turuncu Alev", "bg": (18, 11, 8), "card": (32, 20, 15), "accent": (255, 122, 0), "accent2": (255, 220, 0), "text_dark": (18, 11, 8)},
]

# =========================================================
# YEDEK İÇERİK HAVUZU (3 FARKLI KONSEPT)
# =========================================================
FALLBACK_PUZZLES = [
    {
        "title": "DİKKAT TESTİ",
        "hook": "Sadece %5'i 5 saniyede çözüyor!",
        "question": "Bir yarışta 2. olan kişiyi geçersen kaçıncı sıraya yerleşirsin?",
        "options": ["A) 1. Sıra", "B) 2. Sıra", "C) 3. Sıra"],
        "answer": "Cevap: B) 2. Sıra!",
        "explanation": "2. sıradakini geçtiğinde onun yerini alırsın, 1. hâlâ öndedir.",
        "voice_intro": "Bu soruyu sadece yüzde beşi beş saniyede doğru çözüyor. Bir yarışta ikinci olan kişiyi geçersen kaçıncı olursun?",
        "voice_outro": "Süren doldu. Doğru cevap ikinci sıra. Kaç saniyede bildin, yoruma yaz!"
    },
    {
        "title": "MANTIK BULMACASI",
        "hook": "Beynini yakacak klasik soru!",
        "question": "Bir odada 3 lamba var, dışarıda 3 anahtar. Odaya sadece 1 kez girip hangi anahtarın hangi lambaya ait olduğunu nasıl bulursun?",
        "options": ["A) İkisini açıp beklersin", "B) Hepsini açarsın", "C) Rastgele denersin"],
        "answer": "Cevap: A) Sıcaklık taktiği!",
        "explanation": "İlk anahtarı açıp 2 dk bekle, kapat. İkinciyi aç ve içeri gir. Yanan = 2, sıcak = 1, soğuk = 3!",
        "voice_intro": "Bu klasik mülakat sorusunu çözebilir misin? Bir odada üç lamba, dışarıda üç anahtar var. İçeri tek girişte hangisi hangisine ait nasıl bulursun?",
        "voice_outro": "Doğru cevap ısı taktiği. Birini açıp ısıt, kapat, diğerini aç. Bildiysen yoruma yaz!"
    },
    {
        "title": "ZEKA SORUSU",
        "hook": "İlk okuyuşta herkes yanılıyor!",
        "question": "Bir çiftçinin 17 koyunu vardı. 9'u hariç hepsi kaçtı. Çiftçinin kaç koyunu kaldı?",
        "options": ["A) 8 koyun", "B) 9 koyun", "C) 0 koyun"],
        "answer": "Cevap: B) 9 koyun!",
        "explanation": "Dikkatli oku: '9'u hariç hepsi kaçtı' diyor. Yani 9 koyun hâlâ orada.",
        "voice_intro": "İlk okuyuşta neredeyse herkes yanılıyor. Bir çiftçinin on yedi koyunu vardı, dokuzu hariç hepsi kaçtı. Kaç koyun kaldı?",
        "voice_outro": "Dikkatli okuduysan kolaydı. Cevap dokuz koyun. Yorumlarda buluşalım!"
    },
]

FALLBACK_CATCH_GAMES = [
    {
        "object_type": "car",
        "badge": "REFLEKS OYUNU",
        "hook": "ARABAYI TAM KUTUDA DURDUR!",
        "sub": "Videoya tıkla ve SS al — Başarabilecek misin?",
        "voice": "Refleks testi başlıyor. Hızla kayan arabayı tam ortadaki çizgide durdurmaya çalış. Yakalarsan ekran görüntüsü alıp yoruma yazdığını görelim!"
    },
    {
        "object_type": "character",
        "badge": "YAKALAMA OYUNU",
        "hook": "KARAKTERİ ÇEMBERDE YAKALA!",
        "sub": "Doğru anda dokun — Kaç denemede yaptın?",
        "voice": "Bu karakteri tam ortadaki çemberde durdurabilir misin? Ekrana doğru anda dokun, kaçıncı denemede yakaladığını yoruma yaz!"
    },
    {
        "object_type": "car",
        "badge": "GÖZ HIZI TESTİ",
        "hook": "SÜPER ARACI PARK ET!",
        "sub": "Tam çizginin içine oturt — %1'i ilk seferde yapıyor!",
        "voice": "Sadece yüzde biri ilk denemede park edebiliyor. Aracı tam ortadaki kutunun içine durdur ve sonucunu yoruma yaz!"
    },
    {
        "object_type": "character",
        "badge": "DİKKAT OYUNU",
        "hook": "GİZEMLİ FİGÜRÜ DURDUR!",
        "sub": "Tam hedefte yakala ve yorumda belirt!",
        "voice": "Hızla geçen gizemli figürü tam hedefte yakalamaya çalış. İlk seferde yakaladıysan yoruma yakaladım yaz!"
    },
]

FALLBACK_MYSTERY = [
    {
        "title": "PSİKOLOJİ VAKASI",
        "hook": "Birinin sana yalan söylediğini nasıl anlarsın?",
        "facts": [
            "Gereğinden fazla detay vermeye başlar.",
            "Soruyu cevaplamadan önce tekrar eder.",
            "Gözlerini kaçırmak yerine bazen aşırı sabit bakar.",
            "Savunmaya geçip ses tonunu aniden yükseltir."
        ],
        "twist": "İpucu: Tek bir işaret yeterli değil; kişinin normal davranışındaki ani değişime bak.",
        "voice_intro": "Birinin sana yalan söylediğini gösteren üç psikolojik işaret.",
        "voice_body": "Bir: gereksiz yere aşırı detay verir. İki: soruyu tekrar edip zaman kazanır. Üç: normalden fazla göz teması kurmaya çalışır.",
        "voice_outro": "Tek işaret kanıt değildir, ani değişime dikkat et. Daha fazlası için takip etmeyi unutma!"
    },
    {
        "title": "GİZEM DOSYASI",
        "hook": "Zihninin sana oynadığı en garip oyun!",
        "facts": [
            "Telefonun titremediği halde cebinde titrediğini hissedersin.",
            "Buna 'Hayalet Titreşim Sendromu' denir.",
            "Beyin, bildirim beklentisi yüzünden küçük kas hareketlerini yanlış yorumlar.",
            "Araştırmalara göre telefon kullanıcılarının büyük kısmı bunu yaşamıştır."
        ],
        "twist": "Bunu en son ne zaman yaşadın? Yorumlara yaz!",
        "voice_intro": "Telefonun hiç titremediği halde cebinde titrediğini hissettiğin oldu mu?",
        "voice_body": "Buna hayalet titreşim sendromu denir. Beynin bildirim beklentisi yüzünden sıradan kas hareketlerini yanlış yorumlar.",
        "voice_outro": "Eğer senin de başına geldiyse yoruma yaz ve kanalı takip et!"
    },
    {
        "title": "İNSAN PSİKOLOJİSİ",
        "hook": "Sessizlik neden herkesi rahatsız eder?",
        "facts": [
            "Bir tartışmada sustuğunda karşı taraf otomatik olarak kendini doldurma ihtiyacı hisseder.",
            "İnsan beyni sessizliği bir tür belirsizlik veya tehdit gibi algılar.",
            "Bu yüzden profesyonel müzakereciler soruyu sorup sadece susarlar.",
            "Sessiz kalan taraf çoğu zaman sohbetin kontrolünü elinde tutar."
        ],
        "twist": "Bir sonraki önemli konuşmanda sadece 4 saniye susmayı dene.",
        "voice_intro": "Bir sohbetin kontrolünü tek bir kelime bile etmeden nasıl alırsın?",
        "voice_body": "Soru sorduktan sonra sadece sus. İnsan beyni sessizlikten rahatsız olduğu için karşı taraf genelde daha fazla bilgi vermeye başlar.",
        "voice_outro": "Bunu denemek için videoyu kaydet ve takip etmeyi unutma!"
    },
]


# =========================================================
# DURUM YÖNETİMİ (STATE)
# =========================================================
def load_state() -> dict:
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"post_count": 0, "used_topics": [], "last_mode": ""}


def save_state(state: dict):
    state["used_topics"] = state.get("used_topics", [])[-120:]
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def pick_slot_mode(requested_mode: str, post_count: int) -> str:
    if requested_mode in ("puzzle", "catch", "mystery"):
        return requested_mode
    order = ["puzzle", "catch", "mystery"]
    return order[post_count % len(order)]


def pick_palette(post_count: int) -> dict:
    return PALETTES[post_count % len(PALETTES)]


# =========================================================
# FONT VE YARDIMCI ÇİZİM FONKSİYONLARI
# =========================================================
def load_font(size: int, bold: bool = True):
    if bold:
        paths = [
            "/usr/share/fonts/truetype/montserrat/Montserrat-ExtraBold.ttf",
            "/usr/share/fonts/truetype/montserrat/Montserrat-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]
    else:
        paths = [
            "/usr/share/fonts/truetype/montserrat/Montserrat-Medium.ttf",
            "/usr/share/fonts/truetype/montserrat/Montserrat-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
    for p in paths:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def tr_upper(text: str) -> str:
    return str(text).replace("i", "İ").replace("ı", "I").upper()


def make_dark_canvas(palette: dict) -> Image.Image:
    canvas = Image.new("RGBA", (W, H), (*palette["bg"], 255))
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([-120, 180, 760, 1080], fill=(*palette["accent"], 55))
    gd.ellipse([360, 900, 1200, 1780], fill=(*palette["accent2"], 48))
    glow = glow.filter(ImageFilter.GaussianBlur(150))
    canvas = Image.alpha_composite(canvas, glow)

    grid = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dd = ImageDraw.Draw(grid)
    for x in range(40, W, 60):
        for y in range(40, H, 60):
            dd.ellipse([x, y, x + 3, y + 3], fill=(255, 255, 255, 16))
    return Image.alpha_composite(canvas, grid)


def draw_header_badge(draw: ImageDraw.ImageDraw, text: str, palette: dict, y: int = 190):
    fnt = load_font(30, bold=True)
    t = tr_upper(text)
    bb = draw.textbbox((0, 0), t, font=fnt)
    tw = (bb[2] - bb[0]) + 56
    th = 64
    x1 = (W - tw) // 2
    draw.rounded_rectangle([x1, y, x1 + tw, y + th], radius=16, fill=palette["accent"])
    draw.text((x1 + 28, y + 15), t, fill=palette["text_dark"], font=fnt)


def draw_footer_handle(draw: ImageDraw.ImageDraw, palette: dict, y: int = 1710):
    fnt = load_font(28, bold=True)
    bb = draw.textbbox((0, 0), HANDLE, font=fnt)
    tw = bb[2] - bb[0]
    draw.text(((W - tw) // 2, y), HANDLE, fill=(210, 220, 240), font=fnt)


# =========================================================
# VEKTÖREL OBJE ÇİZİMLERİ (ARABA & KARAKTER)
# =========================================================
def draw_sport_car(draw: ImageDraw.ImageDraw, cx: int, cy: int, scale: float, body_color: tuple, glow_color: tuple):
    # Gölge
    sw, sh = int(155 * scale), int(22 * scale)
    draw.ellipse([cx - sw, cy + int(42 * scale), cx + sw, cy + int(42 * scale) + sh], fill=(0, 0, 0, 150))

    # Gövde
    body_pts = [
        (cx - int(150 * scale), cy + int(32 * scale)),
        (cx - int(140 * scale), cy - int(10 * scale)),
        (cx - int(75 * scale), cy - int(18 * scale)),
        (cx - int(25 * scale), cy - int(66 * scale)),
        (cx + int(55 * scale), cy - int(66 * scale)),
        (cx + int(102 * scale), cy - int(16 * scale)),
        (cx + int(150 * scale), cy + int(2 * scale)),
        (cx + int(155 * scale), cy + int(32 * scale)),
    ]
    draw.polygon(body_pts, fill=body_color)
    draw.line(body_pts + [body_pts[0]], fill=(255, 255, 255, 220), width=max(2, int(4 * scale)))

    # Cam
    win_pts = [
        (cx - int(58 * scale), cy - int(18 * scale)),
        (cx - int(20 * scale), cy - int(54 * scale)),
        (cx + int(46 * scale), cy - int(54 * scale)),
        (cx + int(84 * scale), cy - int(18 * scale)),
    ]
    draw.polygon(win_pts, fill=(14, 24, 38, 255))

    # Far & Stop
    draw.ellipse([cx + int(122 * scale), cy + int(2 * scale), cx + int(152 * scale), cy + int(18 * scale)], fill=(255, 255, 200))
    draw.ellipse([cx - int(148 * scale), cy + int(4 * scale), cx - int(126 * scale), cy + int(18 * scale)], fill=(255, 50, 70))

    # Tekerlekler
    for wx in (cx - int(86 * scale), cx + int(84 * scale)):
        r = int(32 * scale)
        wy = cy + int(30 * scale)
        draw.ellipse([wx - r, wy - r, wx + r, wy + r], fill=(18, 20, 26), outline=glow_color, width=max(2, int(4 * scale)))
        ri = int(14 * scale)
        draw.ellipse([wx - ri, wy - ri, wx + ri, wy + ri], fill=(220, 230, 245))


def draw_character_bot(draw: ImageDraw.ImageDraw, cx: int, cy: int, scale: float, primary: tuple, secondary: tuple):
    # Gölge
    draw.ellipse([cx - int(75 * scale), cy + int(105 * scale), cx + int(75 * scale), cy + int(128 * scale)], fill=(0, 0, 0, 145))

    # Gövde
    draw.rounded_rectangle(
        [cx - int(62 * scale), cy - int(15 * scale), cx + int(62 * scale), cy + int(88 * scale)],
        radius=int(26 * scale), fill=primary, outline=(255, 255, 255), width=max(2, int(4 * scale))
    )
    # Göğüs çekirdeği
    draw.ellipse([cx - int(22 * scale), cy + int(18 * scale), cx + int(22 * scale), cy + int(62 * scale)], fill=secondary)

    # Kafa
    draw.rounded_rectangle(
        [cx - int(74 * scale), cy - int(122 * scale), cx + int(74 * scale), cy - int(18 * scale)],
        radius=int(32 * scale), fill=(26, 32, 46), outline=primary, width=max(3, int(5 * scale))
    )
    # Gözler
    for ex in (cx - int(32 * scale), cx + int(32 * scale)):
        er = int(17 * scale)
        draw.ellipse([ex - er, cy - int(72 * scale) - er, ex + er, cy - int(72 * scale) + er], fill=secondary)
        pr = int(7 * scale)
        draw.ellipse([ex - pr, cy - int(72 * scale) - pr, ex + pr, cy - int(72 * scale) + pr], fill=(255, 255, 255))

    # Anten
    draw.line([(cx, cy - int(122 * scale)), (cx, cy - int(158 * scale))], fill=primary, width=max(3, int(5 * scale)))
    draw.ellipse([cx - int(12 * scale), cy - int(176 * scale), cx + int(12 * scale), cy - int(152 * scale)], fill=secondary)

    # Ayaklar
    for fx in (cx - int(32 * scale), cx + int(32 * scale)):
        draw.rounded_rectangle(
            [fx - int(18 * scale), cy + int(86 * scale), fx + int(18 * scale), cy + int(112 * scale)],
            radius=int(8 * scale), fill=(220, 230, 245)
        )


# =========================================================
# GEMINI İLE İÇERİK ÜRETİMİ (OPSİYONEL)
# =========================================================
def generate_content_with_gemini(content_mode: str, used_topics: list) -> dict:
    if not GEMINI_API_KEY:
        return {}
    used_str = ", ".join(used_topics[-25:])
    if content_mode == "puzzle":
        prompt = f"""
Türkçe Instagram Reels için 1 adet kısa, çok merak uyandırıcı zeka/dikkat/mantık bulmacası üret.
Daha önce kullanılanlar (tekrar etme): {used_str}
Sadece geçerli JSON döndür:
{{
  "title": "DİKKAT TESTİ",
  "hook": "Sadece %5'i 5 saniyede çözüyor!",
  "question": "Kısa ve net soru",
  "options": ["A) ...", "B) ...", "C) ..."],
  "answer": "Cevap: X) ...",
  "explanation": "1 cümlelik net açıklama",
  "voice_intro": "Soruyu doğal ve heyecanlı okuyan 2 kısa cümle",
  "voice_outro": "Cevabı ve yoruma yazma çağrısını içeren 2 kısa cümle"
}}
"""
    elif content_mode == "catch":
        obj = random.choice(["car", "character"])
        prompt = f"""
Türkçe Instagram Reels için ekranda hareket eden nesneyi doğru yerde durdurma/yakalama oyunu metni üret. Nesne türü: {obj}.
Sadece geçerli JSON döndür:
{{
  "object_type": "{obj}",
  "badge": "REFLEKS OYUNU",
  "hook": "KISA VURUCU BÜYÜK HARFLİ BAŞLIK (MAX 5 KELİME)",
  "sub": "Videoya dokun ve durdur — Kaç denemede yaptın?",
  "voice": "Oyunu heyecanlı anlatan ve yoruma yazma çağrısı yapan 2-3 kısa Türkçe cümle"
}}
"""
    else:
        prompt = f"""
Türkçe Instagram Reels için 1 adet kısa, şaşırtıcı psikoloji veya gizem bilgisi üret.
Daha önce kullanılanlar (tekrar etme): {used_str}
Sadece geçerli JSON döndür:
{{
  "title": "PSİKOLOJİ VAKASI",
  "hook": "Kısa vurucu soru veya başlık",
  "facts": ["Madde 1", "Madde 2", "Madde 3", "Madde 4"],
  "twist": "Kısa kapanış sorusu veya ipucu",
  "voice_intro": "Giriş kanca cümlesi",
  "voice_body": "3 maddeyi akıcı özetleyen 2-3 kısa cümle",
  "voice_outro": "Kapanış ve takip çağrısı"
}}
"""
    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={GEMINI_API_KEY}"
        res = requests.post(
            url,
            json={
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0.9},
            },
            timeout=25,
        )
        if res.ok:
            raw = res.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
            raw = re.sub(r"^```json\s*|\s*```$", "", raw, flags=re.MULTILINE).strip()
            return json.loads(raw)
    except Exception as e:
        print("Gemini atlandı (yedek havuz kullanılacak):", e)
    return {}


def get_content(content_mode: str, state: dict) -> dict:
    used = state.get("used_topics", [])
    item = generate_content_with_gemini(content_mode, used)
    if item:
        return item
    if content_mode == "puzzle":
        pool = [x for x in FALLBACK_PUZZLES if x["question"] not in used] or FALLBACK_PUZZLES
        return random.choice(pool)
    if content_mode == "catch":
        return random.choice(FALLBACK_CATCH_GAMES)
    pool = [x for x in FALLBACK_MYSTERY if x["hook"] not in used] or FALLBACK_MYSTERY
    return random.choice(pool)


# =========================================================
# SES (TTS + ARKA PLAN RİTMİ)
# =========================================================
async def _tts_async(text: str, out_mp3: str):
    comm = edge_tts.Communicate(text, "tr-TR-AhmetNeural", rate="+10%", pitch="-2Hz")
    await comm.save(out_mp3)


def make_tts(text: str, out_mp3: str) -> float:
    if edge_tts is None or not text.strip():
        return 0.0
    raw = out_mp3 + ".raw.mp3"
    try:
        asyncio.run(_tts_async(text.strip(), raw))
        if os.path.exists(raw) and os.path.getsize(raw) > 1000:
            subprocess.run(
                [
                    "ffmpeg", "-y", "-i", raw,
                    "-af", "silenceremove=start_periods=1:start_duration=0.04:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_duration=0.08:start_threshold=-45dB,areverse",
                    "-ar", "48000", "-b:a", "128k", out_mp3
                ],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
            os.remove(raw)
            c = AudioFileClip(out_mp3)
            d = float(c.duration)
            c.close()
            return d
    except Exception as e:
        print("TTS üretilemedi, sadece ritim kullanılacak:", e)
    return 0.0


def make_bg_beat(duration_sec: float, out_wav: str = "bg_beat.wav") -> AudioFileClip:
    sr = 48000
    n = int(duration_sec * sr)
    with wave.open(out_wav, "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        frames = bytearray()
        for i in range(n):
            t = i / sr
            pulse = math.exp(-6.5 * (t % 0.45))
            bass = math.sin(2 * math.pi * 62.0 * t) * 0.45 * pulse
            tick = math.sin(2 * math.pi * 880.0 * t) * 0.12 * math.exp(-35.0 * (t % 0.9))
            val = int(max(-32767, min(32767, (bass + tick) * 32767 * 0.18)))
            frames.extend(struct.pack("<h", val))
        wf.writeframes(frames)
    return AudioFileClip(out_wav).set_duration(duration_sec)


# =========================================================
# KAPAK & STORY GÖRSELİ (1:1 PROFİL IZGARASINDA NET GÖRÜNÜR)
# =========================================================
def build_cover_and_story(content_mode: str, item: dict, palette: dict, post_num: int):
    # 1:1 güvenli alan: y = 420 .. 1500
    canvas = make_dark_canvas(palette)
    d = ImageDraw.Draw(canvas)

    # Ortadaki 1:1 ana kart
    d.rounded_rectangle([70, 440, W - 70, 1480], radius=48, fill=(*palette["card"], 248), outline=palette["accent"], width=6)

    if content_mode == "catch":
        draw_header_badge(d, f"BÖLÜM #{post_num} • {item.get('badge', 'REFLEKS OYUNU')}", palette, y=310)
        f_title = load_font(62, bold=True)
        wrapped = textwrap.fill(tr_upper(item["hook"]), width=16)
        d.multiline_text((120, 520), wrapped, fill=(255, 255, 255), font=f_title, spacing=18)

        # Hedef kutusu + nesne çizimi
        d.rounded_rectangle([240, 860, 840, 1210], radius=32, fill=(10, 14, 22), outline=palette["accent"], width=7)
        if item.get("object_type") == "car":
            draw_sport_car(d, W // 2, 1045, scale=1.35, body_color=palette["accent"], glow_color=palette["accent2"])
        else:
            draw_character_bot(d, W // 2, 1065, scale=1.18, primary=palette["accent"], secondary=palette["accent2"])

        f_sub = load_font(34, bold=True)
        s_txt = "TAM ORTADA DURDURABİLİR MİSİN?"
        sb = d.textbbox((0, 0), s_txt, font=f_sub)
        d.text(((W - (sb[2] - sb[0])) // 2, 1300), s_txt, fill=palette["accent"], font=f_sub)

    elif content_mode == "puzzle":
        draw_header_badge(d, f"BÖLÜM #{post_num} • {item.get('title', 'ZEKA TESTİ')}", palette, y=310)
        f_hook = load_font(56, bold=True)
        wrapped_h = textwrap.fill(tr_upper(item["hook"]), width=17)
        d.multiline_text((120, 515), wrapped_h, fill=palette["accent"], font=f_hook, spacing=16)

        f_q = load_font(42, bold=True)
        wrapped_q = textwrap.fill(item["question"], width=24)
        d.multiline_text((120, 790), wrapped_q, fill=(255, 255, 255), font=f_q, spacing=16)

        f_cta = load_font(36, bold=True)
        c_txt = "ÇÖZEBİLİR MİSİN? • YORUMA YAZ"
        cb = d.textbbox((0, 0), c_txt, font=f_cta)
        d.text(((W - (cb[2] - cb[0])) // 2, 1320), c_txt, fill=palette["accent2"], font=f_cta)

    else:
        draw_header_badge(d, f"BÖLÜM #{post_num} • {item.get('title', 'GİZEM DOSYASI')}", palette, y=310)
        f_big = load_font(62, bold=True)
        wrapped = textwrap.fill(tr_upper(item["hook"]), width=16)
        d.multiline_text((120, 560), wrapped, fill=(255, 255, 255), font=f_big, spacing=20)

        # Büyük vurgu çizgisi
        d.rounded_rectangle([120, 1140, W - 120, 1154], radius=7, fill=palette["accent"])
        f_sub = load_font(40, bold=True)
        d.text((120, 1200), "DETAYLAR REELS VİDEOSUNDA →", fill=palette["accent"], font=f_sub)
        d.text((120, 1270), "KAYDET & ARKADAŞINA GÖNDER", fill=(210, 220, 240), font=load_font(30, bold=False))

    draw_footer_handle(d, palette, y=1580)
    canvas.convert("RGB").save(COVER_PATH, "JPEG", quality=95)

    # Story görseli (Reels kapağının üstüne "YENİ REELS YAYINDA" şeridi)
    story = canvas.copy()
    sd = ImageDraw.Draw(story)
    sd.rounded_rectangle([180, 135, W - 180, 235], radius=24, fill=palette["accent"])
    f_st = load_font(38, bold=True)
    st_txt = "YENİ REELS YAYINDA! ▲"
    stb = sd.textbbox((0, 0), st_txt, font=f_st)
    sd.text(((W - (stb[2] - stb[0])) // 2, 162), st_txt, fill=palette["text_dark"], font=f_st)
    story.convert("RGB").save(STORY_PATH, "JPEG", quality=95)


# =========================================================
# VİDEO ÜRETİMİ (3 FARKLI FORMAT)
# =========================================================
def build_reels_video(content_mode: str, item: dict, palette: dict, post_num: int):
    # İlk 0.25 sn kapak karesi konur → Instagram profilde renk bloğu asla çıkmaz!
    cover_clip = ImageClip(COVER_PATH).set_duration(0.25)

    if content_mode == "catch":
        total_dur = 10.0
        obj_type = item.get("object_type", "car")
        base_img = make_dark_canvas(palette)
        bd = ImageDraw.Draw(base_img)
        draw_header_badge(bd, f"BÖLÜM #{post_num} • {item.get('badge', 'REFLEKS OYUNU')}", palette, y=220)

        f_h = load_font(58, bold=True)
        wh = textwrap.fill(tr_upper(item["hook"]), width=16)
        bd.multiline_text((90, 340), wh, fill=(255, 255, 255), font=f_h, spacing=16)

        f_sub = load_font(32, bold=True)
        ws = textwrap.fill(item.get("sub", "Tam çizgide durdur!"), width=30)
        bd.multiline_text((90, 620), ws, fill=palette["accent"], font=f_sub, spacing=10)

        # Oyun pisti / çerçeve
        bd.rounded_rectangle([60, 810, W - 60, 1290], radius=36, fill=(10, 14, 22, 240), outline=(255, 255, 255, 65), width=4)
        # Ortadaki hedef kutusu
        bd.rounded_rectangle([W // 2 - 190, 840, W // 2 + 190, 1260], radius=28, outline=palette["accent"], width=8)
        bd.line([(W // 2, 820), (W // 2, 1280)], fill=(*palette["accent"], 120), width=4)

        bd.rounded_rectangle([90, 1360, W - 90, 1510], radius=24, fill=(*palette["card"], 255), outline=palette["accent2"], width=3)
        bd.text((135, 1392), "YAKALADIYSAN SS AL & YORUMA YAZ!", fill=palette["accent2"], font=load_font(32, bold=True))
        bd.text((135, 1445), "Kaçırdıysan tekrar dene, takip etmeyi unutma.", fill=(215, 225, 240), font=load_font(26, bold=False))
        draw_footer_handle(bd, palette, y=1660)

        base_rgba = base_img.convert("RGBA")

        def make_frame(t):
            frame = base_rgba.copy()
            fd = ImageDraw.Draw(frame)
            # Hızlı sağ-sol salınım (izleyiciyi tekrar izlemeye iter)
            cx = int((W // 2) + math.sin(t * 4.4) * 390)
            cy = 1055
            if obj_type == "car":
                draw_sport_car(fd, cx, cy, scale=1.18, body_color=palette["accent"], glow_color=palette["accent2"])
            else:
                draw_character_bot(fd, cx, cy + 15, scale=1.05, primary=palette["accent"], secondary=palette["accent2"])
            # Alt ilerleme çubuğu
            pw = int((W - 180) * min(1.0, t / total_dur))
            fd.rounded_rectangle([90, 1555, W - 90, 1572], radius=8, fill=(40, 48, 66))
            fd.rounded_rectangle([90, 1555, 90 + pw, 1572], radius=8, fill=palette["accent"])
            return np.array(frame.convert("RGB"))

        game_clip = VideoClip(make_frame, duration=total_dur)
        video = concatenate_videoclips([cover_clip, game_clip])

        v_path = os.path.join(OUTPUT_DIR, "tts_catch.mp3")
        vdur = make_tts(item.get("voice", ""), v_path)
        bg = make_bg_beat(video.duration)
        if vdur > 0.3:
            vclip = AudioFileClip(v_path).set_start(0.15).volumex(1.25)
            audio = CompositeAudioClip([bg, vclip]).set_duration(video.duration)
        else:
            audio = bg.volumex(1.5)

    elif content_mode == "puzzle":
        scenes = []
        tts_clips = []
        elapsed = 0.25

        # Sahne 1: Soru + Seçenekler
        s1_path = os.path.join(OUTPUT_DIR, "pz_1.png")
        c1 = make_dark_canvas(palette)
        d1 = ImageDraw.Draw(c1)
        draw_header_badge(d1, f"BÖLÜM #{post_num} • {item.get('title', 'ZEKA TESTİ')}", palette, y=200)
        d1.rounded_rectangle([70, 320, W - 70, 1540], radius=40, fill=(*palette["card"], 245), outline=palette["accent"], width=4)
        d1.multiline_text((115, 390), textwrap.fill(tr_upper(item["hook"]), width=18), fill=palette["accent"], font=load_font(52, True), spacing=14)
        d1.multiline_text((115, 620), textwrap.fill(item["question"], width=24), fill=(255, 255, 255), font=load_font(42, True), spacing=18)
        oy = 1040
        for opt in item.get("options", [])[:3]:
            d1.rounded_rectangle([115, oy, W - 115, oy + 100], radius=20, fill=(12, 16, 26), outline=palette["accent2"], width=3)
            d1.text((150, oy + 28), opt, fill=(240, 246, 255), font=load_font(36, True))
            oy += 126
        draw_footer_handle(d1, palette, y=1660)
        c1.convert("RGB").save(s1_path, "PNG")

        v1_path = os.path.join(OUTPUT_DIR, "tts_pz1.mp3")
        v1_dur = make_tts(item.get("voice_intro", item["question"]), v1_path)
        s1_dur = max(6.5, v1_dur + 1.8)
        if v1_dur > 0.3:
            tts_clips.append(AudioFileClip(v1_path).set_start(elapsed).volumex(1.25))
        scenes.append(ImageClip(s1_path).set_duration(s1_dur))
        elapsed += s1_dur

        # Sahne 2: Cevap & Açıklama
        s2_path = os.path.join(OUTPUT_DIR, "pz_2.png")
        c2 = make_dark_canvas(palette)
        d2 = ImageDraw.Draw(c2)
        draw_header_badge(d2, "DOĞRU CEVAP", palette, y=220)
        d2.rounded_rectangle([70, 360, W - 70, 1480], radius=40, fill=(*palette["card"], 248), outline=palette["accent2"], width=5)
        d2.multiline_text((115, 480), textwrap.fill(tr_upper(item["answer"]), width=16), fill=palette["accent"], font=load_font(62, True), spacing=18)
        d2.multiline_text((115, 820), textwrap.fill(item["explanation"], width=24), fill=(240, 246, 255), font=load_font(42, False), spacing=18)
        d2.text((115, 1300), "BİLDİN Mİ? YORUMA YAZ!", fill=palette["accent2"], font=load_font(38, True))
        draw_footer_handle(d2, palette, y=1660)
        c2.convert("RGB").save(s2_path, "PNG")

        v2_path = os.path.join(OUTPUT_DIR, "tts_pz2.mp3")
        v2_dur = make_tts(item.get("voice_outro", item["answer"]), v2_path)
        s2_dur = max(4.2, v2_dur + 0.5)
        if v2_dur > 0.3:
            tts_clips.append(AudioFileClip(v2_path).set_start(elapsed).volumex(1.25))
        scenes.append(ImageClip(s2_path).set_duration(s2_dur))

        video = concatenate_videoclips([cover_clip] + scenes)
        bg = make_bg_beat(video.duration)
        audio = CompositeAudioClip([bg] + tts_clips).set_duration(video.duration) if tts_clips else bg

    else:
        scenes = []
        tts_clips = []
        elapsed = 0.25

        # Sahne 1: Kanca
        m1_path = os.path.join(OUTPUT_DIR, "my_1.png")
        c1 = make_dark_canvas(palette)
        d1 = ImageDraw.Draw(c1)
        draw_header_badge(d1, f"BÖLÜM #{post_num} • {item.get('title', 'GİZEM DOSYASI')}", palette, y=220)
        d1.rounded_rectangle([70, 380, W - 70, 1460], radius=40, fill=(*palette["card"], 245), outline=palette["accent"], width=5)
        d1.multiline_text((115, 560), textwrap.fill(tr_upper(item["hook"]), width=16), fill=(255, 255, 255), font=load_font(62, True), spacing=20)
        draw_footer_handle(d1, palette, y=1660)
        c1.convert("RGB").save(m1_path, "PNG")

        v1_path = os.path.join(OUTPUT_DIR, "tts_m1.mp3")
        v1_dur = make_tts(item.get("voice_intro", item["hook"]), v1_path)
        d1_dur = max(3.0, v1_dur + 0.35)
        if v1_dur > 0.3:
            tts_clips.append(AudioFileClip(v1_path).set_start(elapsed).volumex(1.25))
        scenes.append(ImageClip(m1_path).set_duration(d1_dur))
        elapsed += d1_dur

        # Sahne 2: Maddeler
        m2_path = os.path.join(OUTPUT_DIR, "my_2.png")
        c2 = make_dark_canvas(palette)
        d2 = ImageDraw.Draw(c2)
        draw_header_badge(d2, item.get("title", "GİZEM DOSYASI"), palette, y=190)
        d2.rounded_rectangle([70, 300, W - 70, 1520], radius=40, fill=(*palette["card"], 245), outline=palette["accent2"], width=4)
        fy = 370
        for idx, fact in enumerate(item.get("facts", [])[:4], 1):
            d2.text((115, fy), f"{idx}.", fill=palette["accent"], font=load_font(44, True))
            wf = textwrap.fill(fact, width=26)
            d2.multiline_text((175, fy), wf, fill=(240, 246, 255), font=load_font(36, False), spacing=10)
            fy += 265
        draw_footer_handle(d2, palette, y=1660)
        c2.convert("RGB").save(m2_path, "PNG")

        v2_path = os.path.join(OUTPUT_DIR, "tts_m2.mp3")
        v2_dur = make_tts(item.get("voice_body", ""), v2_path)
        d2_dur = max(6.0, v2_dur + 0.4)
        if v2_dur > 0.3:
            tts_clips.append(AudioFileClip(v2_path).set_start(elapsed).volumex(1.25))
        scenes.append(ImageClip(m2_path).set_duration(d2_dur))
        elapsed += d2_dur

        # Sahne 3: Kapanış / Twist
        m3_path = os.path.join(OUTPUT_DIR, "my_3.png")
        c3 = make_dark_canvas(palette)
        d3 = ImageDraw.Draw(c3)
        draw_header_badge(d3, "TAKİP ET & KAYDET", palette, y=240)
        d3.rounded_rectangle([70, 420, W - 70, 1440], radius=40, fill=(*palette["card"], 248), outline=palette["accent"], width=5)
        d3.multiline_text((115, 620), textwrap.fill(item.get("twist", "Yoruma fikrini yaz!"), width=20), fill=palette["accent"], font=load_font(50, True), spacing=18)
        d3.text((115, 1180), "DAHA FAZLASI İÇİN TAKİP ET →", fill=(255, 255, 255), font=load_font(36, True))
        draw_footer_handle(d3, palette, y=1660)
        c3.convert("RGB").save(m3_path, "PNG")

        v3_path = os.path.join(OUTPUT_DIR, "tts_m3.mp3")
        v3_dur = make_tts(item.get("voice_outro", ""), v3_path)
        d3_dur = max(3.5, v3_dur + 0.4)
        if v3_dur > 0.3:
            tts_clips.append(AudioFileClip(v3_path).set_start(elapsed).volumex(1.25))
        scenes.append(ImageClip(m3_path).set_duration(d3_dur))

        video = concatenate_videoclips([cover_clip] + scenes)
        bg = make_bg_beat(video.duration)
        audio = CompositeAudioClip([bg] + tts_clips).set_duration(video.duration) if tts_clips else bg

    raw_mp4 = os.path.join(OUTPUT_DIR, "raw_reels.mp4")
    video.set_audio(audio).write_videofile(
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
            "-vf", "scale=1080:1920,fps=30,format=yuv420p",
            "-c:v", "libx264", "-profile:v", "high", "-level:v", "4.0",
            "-crf", "21", "-preset", "medium",
            "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2",
            "-movflags", "+faststart",
            REELS_PATH
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    if os.path.exists(raw_mp4):
        os.remove(raw_mp4)


def build_caption(content_mode: str, item: dict, post_num: int) -> str:
    tags = "#zihindosyasi #bulmaca #psikoloji #gizem #refleks #oyun #zekatesti #keşfet #reels"
    if content_mode == "catch":
        return (
            f"🎮 BÖLÜM #{post_num} | {item['hook']}\n\n"
            f"Doğru anda ekrana dokun ve durdur! İlk seferde yakaladıysan yoruma 'YAKALADIM' yaz 👇\n\n"
            f"⚡ Her gün yeni bulmaca, refleks oyunu ve gizem dosyası için {HANDLE} profilini takip et!\n\n{tags}"
        )
    if content_mode == "puzzle":
        return (
            f"🧩 BÖLÜM #{post_num} | {item['hook']}\n\n"
            f"{item['question']}\n\n"
            f"Cevabı görmeden tahminini yoruma yaz 👇\n"
            f"⚡ Her gün yeni içerikler için {HANDLE} hesabını takip et!\n\n{tags}"
        )
    return (
        f"🧠 BÖLÜM #{post_num} | {item['hook']}\n\n"
        f"{item.get('twist', 'Sen bu konuda ne düşünüyorsun? Yorumlarda paylaş!')}\n\n"
        f"💾 Kaybetmemek için kaydet, yeni bölümler için {HANDLE} profilini takip et!\n\n{tags}"
    )


# =========================================================
# INSTAGRAM GRAPH API (RESUMABLE UPLOAD — REELS + STORY)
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
        payload["thumb_offset"] = "0"  # 0.0 saniye -> oluşturduğumuz net kapak karesi!

    res = requests.post(create_url, data=payload, timeout=45)
    if not res.ok:
        raise RuntimeError(f"IG API konteyner hatası ({media_type}): {res.text}")
    j = res.json()
    cid = j["id"]
    uri = j.get("uri", f"https://rupload.facebook.com/ig-api-upload/{IG_GRAPH_VERSION}/{cid}")

    with open(local_path, "rb") as f:
        data = f.read()
    up = requests.post(
        uri,
        headers={"Authorization": f"OAuth {IG_ACCESS_TOKEN}", "offset": "0", "file_size": str(size)},
        data=data,
        timeout=180,
    )
    if not up.ok:
        raise RuntimeError(f"IG API dosya yükleme hatası ({media_type}): {up.text}")

    if not ig_wait_ready(cid):
        raise RuntimeError(f"IG konteyner hazır olmadı ({media_type}): {cid}")

    pub = requests.post(
        f"https://graph.facebook.com/{IG_GRAPH_VERSION}/{IG_USER_ID}/media_publish",
        data={"creation_id": cid, "access_token": IG_ACCESS_TOKEN},
        timeout=45,
    )
    if not pub.ok:
        raise RuntimeError(f"IG API yayınlama hatası ({media_type}): {pub.text}")
    return pub.json().get("id", "")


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
# AŞAMALAR: PREPARE & PUBLISH
# =========================================================
def stage_prepare(requested_mode: str):
    state = load_state()
    post_num = int(state.get("post_count", 0)) + 1
    content_mode = pick_slot_mode(requested_mode, post_num - 1)
    palette = pick_palette(post_num - 1)
    item = get_content(content_mode, state)
    caption = build_caption(content_mode, item, post_num)

    build_cover_and_story(content_mode, item, palette, post_num)
    build_reels_video(content_mode, item, palette, post_num)

    meta = {
        "post_num": post_num,
        "mode": content_mode,
        "palette": palette["name"],
        "topic_key": item.get("question") or item.get("hook") or f"{content_mode}_{post_num}",
        "caption": caption,
    }
    with open(META_PATH, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    print(f"[PREPARE] Tamamlandı -> Bölüm #{post_num} | Konu: {content_mode} | Palet: {palette['name']}")


def stage_publish():
    if not os.path.exists(META_PATH):
        raise RuntimeError("meta.json bulunamadı! Önce --stage prepare çalışmalı.")
    with open(META_PATH, "r", encoding="utf-8") as f:
        meta = json.load(f)

    if DRY_RUN:
        print(f"[DRY_RUN] Yayın atlandı. Bölüm #{meta['post_num']} ({meta['mode']}) hazırlandı.")
        return

    if not IG_USER_ID or not IG_ACCESS_TOKEN:
        raise RuntimeError("IG_USER_ID veya IG_ACCESS_TOKEN eksik!")

    reels_id = ig_resumable_upload(REELS_PATH, "REELS", caption=meta["caption"])
    story_id = ig_resumable_upload(STORY_PATH, "STORIES")

    state = load_state()
    state["post_count"] = int(meta["post_num"])
    state["last_mode"] = meta["mode"]
    state.setdefault("used_topics", []).append(meta["topic_key"])
    save_state(state)

    report = (
        f"✅ Zihin Dosyası Yayında! (Bölüm #{meta['post_num']})\n"
        f"• Konu: {meta['mode'].upper()}\n"
        f"• Renk: {meta['palette']}\n"
        f"• Reels ID: {reels_id}\n"
        f"• Story ID: {story_id}"
    )
    print(report)
    notify_telegram(report)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=["prepare", "publish", "all"], default="all")
    parser.add_argument("--mode", choices=["auto", "puzzle", "catch", "mystery"], default="auto")
    args = parser.parse_args()

    if args.stage == "prepare":
        stage_prepare(args.mode)
    elif args.stage == "publish":
        stage_publish()
    else:
        stage_prepare(args.mode)
        stage_publish()


if __name__ == "__main__":
    main()
