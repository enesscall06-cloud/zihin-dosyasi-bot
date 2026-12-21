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
STORY_JPG_PATH = os.path.join(OUTPUT_DIR, "story.jpg")
STORY_MP4_PATH = os.path.join(OUTPUT_DIR, "story.mp4")
META_PATH = os.path.join(OUTPUT_DIR, "meta.json")

W, H = 1080, 1920
FPS = 30
HANDLE = "@zihindosyasi.ai"

os.makedirs(OUTPUT_DIR, exist_ok=True)

# Lüks premium renk paletleri
PALETTES = [
    {"name": "Lüks Altın & Obsidyen", "bg_top": (6, 8, 14), "bg_bot": (18, 14, 10), "card": (18, 20, 28), "accent": (255, 200, 40), "accent2": (0, 235, 255), "text_dark": (10, 12, 16)},
    {"name": "Siber Elektrik", "bg_top": (5, 10, 22), "bg_bot": (12, 8, 28), "card": (14, 22, 38), "accent": (0, 235, 255), "accent2": (255, 70, 140), "text_dark": (8, 12, 20)},
    {"name": "Yakut & Şampanya", "bg_top": (16, 6, 12), "bg_bot": (8, 6, 16), "card": (26, 14, 22), "accent": (255, 56, 96), "accent2": (255, 215, 90), "text_dark": (255, 255, 255)},
    {"name": "Zümrüt Neon", "bg_top": (5, 15, 13), "bg_bot": (6, 10, 18), "card": (12, 28, 24), "accent": (0, 240, 135), "accent2": (0, 225, 255), "text_dark": (6, 14, 12)},
    {"name": "Kraliyet Moru", "bg_top": (12, 7, 24), "bg_bot": (6, 8, 18), "card": (22, 16, 40), "accent": (195, 105, 255), "accent2": (0, 240, 160), "text_dark": (255, 255, 255)},
    {"name": "Magma Turuncu", "bg_top": (18, 9, 5), "bg_bot": (8, 6, 12), "card": (30, 16, 12), "accent": (255, 118, 20), "accent2": (255, 220, 60), "text_dark": (14, 10, 8)},
]

# =========================================================
# YEDEK İÇERİK HAVUZU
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
        "badge": "REFLEKS TESTİ",
        "hook": "ARABAYI TAM LAZERDE DURDUR!",
        "sub": "Videoya dokun ve SS al — %1'i ilk seferde yapıyor!",
        "voice": "Refleks testi başlıyor. Hızla kayan süper aracı tam ortadaki lazer nişangahında durdurabilir misin? Yakalarsan ekran görüntüsü alıp yoruma yaz!"
    },
    {
        "object_type": "character",
        "badge": "YAKALAMA OYUNU",
        "hook": "SİBER AJANI KİLİTLE!",
        "sub": "Doğru anda dokun — Kaç denemede yakaladın?",
        "voice": "Bu siber karakteri tam ortadaki radar çemberinde durdurmaya çalış. Ekrana doğru anda dokun, kaçıncı denemede yakaladığını yoruma yaz!"
    },
    {
        "object_type": "car",
        "badge": "GÖZ HIZI TESTİ",
        "hook": "HİPER ARACI PARK ET!",
        "sub": "Tam hedefin içine oturt — Kanıtı yorumda paylaş!",
        "voice": "Sadece yüzde biri ilk denemede park edebiliyor. Hiper aracı tam ortadaki kutunun içine durdur ve sonucunu yoruma yaz!"
    },
    {
        "object_type": "character",
        "badge": "DİKKAT OYUNU",
        "hook": "GİZEMLİ FİGÜRÜ YAKALA!",
        "sub": "Tam hedefte durdur ve yorumda belirt!",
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
# DURUM YÖNETİMİ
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
    return ["puzzle", "catch", "mystery"][post_count % 3]


def pick_palette(post_count: int) -> dict:
    return PALETTES[post_count % len(PALETTES)]


# =========================================================
# FONT & YARDIMCI FONKSİYONLAR
# =========================================================
def load_font(size: int, bold: bool = True):
    paths = (
        [
            "/usr/share/fonts/truetype/montserrat/Montserrat-ExtraBold.ttf",
            "/usr/share/fonts/truetype/montserrat/Montserrat-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/montserrat/Montserrat-Medium.ttf",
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
# LÜKS ARKA PLAN, GLASSMORPHISM KART & NEON EFEKTLERİ
# =========================================================
def make_luxury_canvas(palette: dict) -> Image.Image:
    # 1) Dikey gradyan taban
    arr = np.zeros((H, W, 4), dtype=np.uint8)
    y_norm = np.linspace(0, 1, H)[:, None]
    for c in range(3):
        arr[:, :, c] = np.clip(palette["bg_top"][c] * (1 - y_norm) + palette["bg_bot"][c] * y_norm, 0, 255).astype(np.uint8)
    arr[:, :, 3] = 255
    canvas = Image.fromarray(arr, mode="RGBA")

    # 2) Hacimli neon ışık küreleri (Volumetric Glow)
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([-180, 120, 780, 1080], fill=(*palette["accent"], 72))
    gd.ellipse([360, 820, 1260, 1740], fill=(*palette["accent2"], 64))
    gd.ellipse([180, 1450, 900, 2100], fill=(*palette["accent"], 45))
    glow = glow.filter(ImageFilter.GaussianBlur(170))
    canvas = Image.alpha_composite(canvas, glow)

    # 3) Perspektifli lüks zemin ızgarası (Cyber Floor)
    floor = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    fd = ImageDraw.Draw(floor)
    horizon_y = 1220
    # Yatay çizgiler (altta genişleyerek)
    for i in range(1, 14):
        yy = horizon_y + int((i ** 1.65) * 9)
        if yy < H:
            alpha = min(90, 16 + i * 6)
            fd.line([(0, yy), (W, yy)], fill=(*palette["accent"], alpha), width=2)
    # Perspektif dikey ışınlar
    for x in range(-600, W + 601, 140):
        fd.line([(W // 2, horizon_y), (x, H)], fill=(*palette["accent2"], 36), width=2)
    canvas = Image.alpha_composite(canvas, floor)

    # 4) Üst atmosfer ışık hüzmeleri & yıldız/toz parçacıkları
    sparks = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sparks)
    rng = random.Random(42)
    for _ in range(85):
        px = rng.randint(20, W - 20)
        py = rng.randint(20, H - 20)
        pr = rng.choice([2, 2, 3, 4])
        col = rng.choice([palette["accent"], palette["accent2"], (255, 255, 255)])
        al = rng.randint(35, 130)
        sd.ellipse([px - pr, py - pr, px + pr, py + pr], fill=(*col, al))
    canvas = Image.alpha_composite(canvas, sparks)

    # 5) Lüks kenar çerçevesi (ince HUD line)
    hud = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    hd = ImageDraw.Draw(hud)
    hd.rounded_rectangle([32, 32, W - 32, H - 32], radius=44, outline=(255, 255, 255, 26), width=2)
    # Köşe parlamaları
    for (cx, cy, sx, sy) in [(32, 32, 1, 1), (W - 32, 32, -1, 1), (32, H - 32, 1, -1), (W - 32, H - 32, -1, -1)]:
        hd.line([(cx, cy + sy * 80), (cx, cy)], fill=(*palette["accent"], 190), width=5)
        hd.line([(cx, cy), (cx + sx * 80, cy)], fill=(*palette["accent"], 190), width=5)
    return Image.alpha_composite(canvas, hud)


def draw_glass_card(img: Image.Image, box: tuple, palette: dict, radius: int = 44, accent_border: bool = True):
    x1, y1, x2, y2 = box
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    # Dış yumuşak gölge / neon halo
    if accent_border:
        ld.rounded_rectangle([x1 - 4, y1 - 4, x2 + 4, y2 + 4], radius=radius + 4, outline=(*palette["accent"], 90), width=8)
    # Cam taban
    ld.rounded_rectangle([x1, y1, x2, y2], radius=radius, fill=(*palette["card"], 215))
    # Üst parlaklık şeridi
    ld.rounded_rectangle([x1 + 2, y1 + 2, x2 - 2, y1 + 48], radius=radius, fill=(255, 255, 255, 16))
    # Çift ince kenarlık
    ld.rounded_rectangle([x1, y1, x2, y2], radius=radius, outline=(*palette["accent"], 220) if accent_border else (255, 255, 255, 65), width=3)
    ld.rounded_rectangle([x1 + 10, y1 + 10, x2 - 10, y2 - 10], radius=max(8, radius - 8), outline=(255, 255, 255, 28), width=1)
    return Image.alpha_composite(img, layer)


def draw_header_badge(draw: ImageDraw.ImageDraw, text: str, palette: dict, y: int = 190):
    fnt = load_font(28, bold=True)
    t = tr_upper(text)
    bb = draw.textbbox((0, 0), t, font=fnt)
    tw = (bb[2] - bb[0]) + 64
    th = 62
    x1 = (W - tw) // 2
    # Dış parıltı
    draw.rounded_rectangle([x1 - 4, y - 4, x1 + tw + 4, y + th + 4], radius=22, outline=(*palette["accent"], 100), width=4)
    draw.rounded_rectangle([x1, y, x1 + tw, y + th], radius=18, fill=palette["accent"])
    draw.text((x1 + 32, y + 15), t, fill=palette["text_dark"], font=fnt)


def draw_footer_handle(draw: ImageDraw.ImageDraw, palette: dict, y: int = 1710):
    fnt = load_font(28, bold=True)
    bb = draw.textbbox((0, 0), HANDLE, font=fnt)
    tw = bb[2] - bb[0]
    x = (W - tw) // 2
    draw.rounded_rectangle([x - 28, y - 10, x + tw + 28, y + 46], radius=20, fill=(10, 14, 24, 190), outline=(*palette["accent"], 120), width=2)
    draw.text((x, y), HANDLE, fill=(235, 242, 255), font=fnt)


def draw_target_zone(img: Image.Image, x1: int, y1: int, x2: int, y2: int, palette: dict) -> Image.Image:
    cx = (x1 + x2) // 2
    cy = (y1 + y2) // 2
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)

    # Dış neon hale
    ld.rounded_rectangle([x1 - 10, y1 - 10, x2 + 10, y2 + 10], radius=34, outline=(*palette["accent"], 70), width=14)
    # Koyu hedef camı
    ld.rounded_rectangle([x1, y1, x2, y2], radius=28, fill=(8, 12, 20, 195), outline=(*palette["accent"], 240), width=5)

    # Radar halkaları
    for r, al in [(135, 65), (90, 95), (42, 130)]:
        ld.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(*palette["accent2"], al), width=3)

    # Dikey lazer çizgisi
    ld.line([(cx, y1 - 18), (cx, y2 + 18)], fill=(*palette["accent"], 180), width=4)
    ld.line([(cx, y1 - 18), (cx, y2 + 18)], fill=(255, 255, 255, 220), width=2)

    # Köşe kilit braketleri (AAA HUD hissi)
    b = 48
    for (kx, ky, sx, sy) in [(x1, y1, 1, 1), (x2, y1, -1, 1), (x1, y2, 1, -1), (x2, y2, -1, -1)]:
        ld.line([(kx - sx * 6, ky + sy * b), (kx - sx * 6, ky - sy * 6)], fill=(255, 255, 255, 240), width=6)
        ld.line([(kx - sx * 6, ky - sy * 6), (kx + sx * b, ky - sy * 6)], fill=(255, 255, 255, 240), width=6)

    # Üst/Alt mini "HEDEF" etiketi
    f_mini = load_font(20, True)
    mt = "HEDEF ALANI"
    mb = ld.textbbox((0, 0), mt, font=f_mini)
    mw = mb[2] - mb[0]
    ld.rounded_rectangle([cx - mw // 2 - 18, y1 - 18, cx + mw // 2 + 18, y1 + 14], radius=10, fill=palette["accent"])
    ld.text((cx - mw // 2, y1 - 14), mt, fill=palette["text_dark"], font=f_mini)

    return Image.alpha_composite(img, layer)


# =========================================================
# ULTRA DETAYLI VEKTÖREL HİPER ARABA & SİBER KARAKTER
# =========================================================
def draw_luxury_car(img: Image.Image, cx: int, cy: int, scale: float, body_color: tuple, glow_color: tuple, direction: int = 1) -> Image.Image:
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    s = scale

    # Hız izi (Motion trail)
    trail_dir = -direction
    for i in range(5):
        tx1 = cx + trail_dir * int((125 + i * 38) * s)
        tx2 = tx1 + trail_dir * int(55 * s)
        ty = cy - int((22 - i * 11) * s)
        ld.line([(tx1, ty), (tx2, ty)], fill=(*glow_color, max(20, 150 - i * 28)), width=max(2, int((7 - i) * s)))

    # Alt neon aydınlatma (Underglow)
    ug = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ugd = ImageDraw.Draw(ug)
    ugd.ellipse([cx - int(165 * s), cy + int(22 * s), cx + int(165 * s), cy + int(72 * s)], fill=(*glow_color, 150))
    # Far ışık huzmesi (Headlight beam)
    fx = cx + int(155 * s) * direction
    beam_pts = [
        (fx, cy + int(2 * s)),
        (fx + int(210 * s) * direction, cy - int(35 * s)),
        (fx + int(210 * s) * direction, cy + int(55 * s)),
    ]
    ugd.polygon(beam_pts, fill=(255, 250, 200, 75))
    ug = ug.filter(ImageFilter.GaussianBlur(18))
    layer = Image.alpha_composite(layer, ug)
    ld = ImageDraw.Draw(layer)

    def pt(dx, dy):
        return (cx + int(dx * s * direction), cy + int(dy * s))

    # Arka spoyler (Wing)
    sp_pts = [pt(-152, -26), pt(-172, -62), pt(-138, -62), pt(-124, -22)]
    ld.polygon(sp_pts, fill=(20, 24, 34, 255))
    ld.line(sp_pts + [sp_pts[0]], fill=(*glow_color, 230), width=max(2, int(3 * s)))

    # Ana gövde (Aerodinamik hiper araba silueti)
    body_pts = [
        pt(-162, 34), pt(-158, -8), pt(-128, -22), pt(-68, -24),
        pt(-16, -68), pt(54, -66), pt(106, -22), pt(158, -4),
        pt(166, 20), pt(158, 36), pt(-152, 36),
    ]
    ld.polygon(body_pts, fill=(*body_color, 255))
    # Metalik üst parlaklık şeridi
    hi_pts = [pt(-64, -22), pt(-14, -62), pt(52, -60), pt(96, -24)]
    ld.polygon(hi_pts, fill=(255, 255, 255, 65))
    # Gövde alt koyu etek (Carbon diffuser)
    skirt_pts = [pt(-156, 36), pt(-148, 16), pt(150, 16), pt(158, 36)]
    ld.polygon(skirt_pts, fill=(14, 16, 22, 245))
    ld.line(body_pts + [body_pts[0]], fill=(255, 255, 255, 210), width=max(2, int(3 * s)))

    # Karartılmış kokpit camı
    win_pts = [pt(-56, -22), pt(-14, -56), pt(48, -54), pt(88, -22)]
    ld.polygon(win_pts, fill=(12, 20, 34, 255))
    ld.line([pt(-36, -30), pt(22, -48)], fill=(255, 255, 255, 130), width=max(2, int(4 * s)))

    # Yan hava girişi çizgisi
    ld.line([pt(-36, -4), pt(38, 10)], fill=(12, 16, 24, 200), width=max(2, int(5 * s)))
    ld.line([pt(-36, 2), pt(38, 14)], fill=(*glow_color, 180), width=max(1, int(2 * s)))

    # Ön LED far & Arka neon stop
    ld.polygon([pt(126, -2), pt(158, 4), pt(152, 14), pt(120, 8)], fill=(255, 255, 220, 255))
    ld.polygon([pt(-158, -4), pt(-132, 0), pt(-132, 12), pt(-158, 10)], fill=(255, 35, 65, 255))

    # Detaylı yarış jantları + fren kaliperi
    for wx in (-92, 92):
        wcx, wcy = pt(wx, 32)
        r = int(34 * s)
        ld.ellipse([wcx - r, wcy - r, wcx + r, wcy + r], fill=(14, 16, 22, 255), outline=(*glow_color, 255), width=max(2, int(4 * s)))
        ri = int(20 * s)
        ld.ellipse([wcx - ri, wcy - ri, wcx + ri, wcy + ri], fill=(32, 38, 52, 255), outline=(220, 232, 255, 220), width=max(2, int(3 * s)))
        # 5 kollu jant
        for ang in range(0, 360, 72):
            rad = math.radians(ang)
            ld.line([(wcx, wcy), (wcx + int(math.cos(rad) * ri), wcy + int(math.sin(rad) * ri))], fill=(230, 240, 255, 220), width=max(2, int(2 * s)))
        # Merkez bijon
        rc = int(6 * s)
        ld.ellipse([wcx - rc, wcy - rc, wcx + rc, wcy + rc], fill=(*body_color, 255))

    return Image.alpha_composite(img, layer)


def draw_cyber_character(img: Image.Image, cx: int, cy: int, scale: float, primary: tuple, secondary: tuple) -> Image.Image:
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    s = scale

    # Enerji aurası
    aura = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ad = ImageDraw.Draw(aura)
    ad.ellipse([cx - int(115 * s), cy - int(160 * s), cx + int(115 * s), cy + int(130 * s)], fill=(*secondary, 85))
    ad.ellipse([cx - int(90 * s), cy + int(90 * s), cx + int(90 * s), cy + int(135 * s)], fill=(*primary, 130))
    aura = aura.filter(ImageFilter.GaussianBlur(24))
    layer = Image.alpha_composite(layer, aura)
    ld = ImageDraw.Draw(layer)

    # Omuz zırhları
    for side in (-1, 1):
        ox = cx + int(76 * s * side)
        ld.ellipse([ox - int(28 * s), cy - int(16 * s), ox + int(28 * s), cy + int(34 * s)], fill=(26, 32, 48, 255), outline=(*primary, 240), width=max(2, int(4 * s)))

    # Gövde zırhı
    ld.rounded_rectangle(
        [cx - int(66 * s), cy - int(18 * s), cx + int(66 * s), cy + int(90 * s)],
        radius=int(28 * s), fill=(22, 26, 40, 255), outline=(*primary, 255), width=max(3, int(4 * s))
    )
    # Parlayan göğüs reaktörü
    ld.ellipse([cx - int(26 * s), cy + int(14 * s), cx + int(26 * s), cy + int(66 * s)], fill=(*secondary, 255), outline=(255, 255, 255, 230), width=max(2, int(3 * s)))
    ld.ellipse([cx - int(12 * s), cy + int(28 * s), cx + int(12 * s), cy + int(52 * s)], fill=(255, 255, 255, 255))

    # Kask / Kafa
    ld.rounded_rectangle(
        [cx - int(76 * s), cy - int(130 * s), cx + int(76 * s), cy - int(16 * s)],
        radius=int(36 * s), fill=(18, 22, 34, 255), outline=(*primary, 255), width=max(3, int(5 * s))
    )
    # Parlak neon vizör bandı
    ld.rounded_rectangle(
        [cx - int(58 * s), cy - int(96 * s), cx + int(58 * s), cy - int(48 * s)],
        radius=int(18 * s), fill=(10, 14, 24, 255), outline=(*secondary, 240), width=max(2, int(3 * s))
    )
    # LED gözler
    for ex in (cx - int(28 * s), cx + int(28 * s)):
        ld.ellipse([ex - int(16 * s), cy - int(84 * s), ex + int(16 * s), cy - int(58 * s)], fill=(*secondary, 255))
        ld.ellipse([ex - int(6 * s), cy - int(78 * s), ex + int(6 * s), cy - int(66 * s)], fill=(255, 255, 255, 255))

    # Çift siber anten
    for side in (-1, 1):
        ax = cx + int(42 * s * side)
        ld.line([(ax, cy - int(128 * s)), (ax + int(10 * s * side), cy - int(168 * s))], fill=(*primary, 240), width=max(3, int(4 * s)))
        ld.ellipse([ax + int(10 * s * side) - int(10 * s), cy - int(178 * s), ax + int(10 * s * side) + int(10 * s), cy - int(158 * s)], fill=(*secondary, 255))

    # Ayaklar
    for fx in (cx - int(34 * s), cx + int(34 * s)):
        ld.rounded_rectangle(
            [fx - int(20 * s), cy + int(86 * s), fx + int(20 * s), cy + int(116 * s)],
            radius=int(10 * s), fill=(220, 232, 255, 255), outline=(*primary, 240), width=max(2, int(3 * s))
        )

    return Image.alpha_composite(img, layer)


# =========================================================
# GEMINI İLE İÇERİK ÜRETİMİ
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
  "badge": "REFLEKS TESTİ",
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
        print("Gemini atlandı:", e)
    return {}


def get_content(content_mode: str, state: dict) -> dict:
    used = state.get("used_topics", [])
    item = generate_content_with_gemini(content_mode, used)
    if item:
        return item
    if content_mode == "puzzle":
        return random.choice([x for x in FALLBACK_PUZZLES if x["question"] not in used] or FALLBACK_PUZZLES)
    if content_mode == "catch":
        return random.choice(FALLBACK_CATCH_GAMES)
    return random.choice([x for x in FALLBACK_MYSTERY if x["hook"] not in used] or FALLBACK_MYSTERY)


# =========================================================
# SES (TTS + RİTİM)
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
        print("TTS üretilemedi:", e)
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
# KAPAK & STORY (1:1 PROFİLDE LÜKS GÖRÜNÜR)
# =========================================================
def build_cover_and_story(content_mode: str, item: dict, palette: dict, post_num: int):
    canvas = make_luxury_canvas(palette)
    canvas = draw_glass_card(canvas, (70, 440, W - 70, 1480), palette, radius=48, accent_border=True)

    if content_mode == "catch":
        canvas = draw_target_zone(canvas, 220, 845, 860, 1235, palette)
        if item.get("object_type") == "car":
            canvas = draw_luxury_car(canvas, W // 2, 1050, scale=1.42, body_color=palette["accent"], glow_color=palette["accent2"], direction=1)
        else:
            canvas = draw_cyber_character(canvas, W // 2, 1065, scale=1.28, primary=palette["accent"], secondary=palette["accent2"])

    d = ImageDraw.Draw(canvas)
    if content_mode == "catch":
        draw_header_badge(d, f"BÖLÜM #{post_num} • {item.get('badge', 'REFLEKS TESTİ')}", palette, y=315)
        f_title = load_font(60, bold=True)
        wrapped = textwrap.fill(tr_upper(item["hook"]), width=16)
        d.multiline_text((118, 515), wrapped, fill=(255, 255, 255), font=f_title, spacing=18)

        f_sub = load_font(34, bold=True)
        s_txt = "TAM LAZERDE DURDURABİLİR MİSİN?"
        sb = d.textbbox((0, 0), s_txt, font=f_sub)
        d.text(((W - (sb[2] - sb[0])) // 2, 1320), s_txt, fill=palette["accent"], font=f_sub)

    elif content_mode == "puzzle":
        draw_header_badge(d, f"BÖLÜM #{post_num} • {item.get('title', 'ZEKA TESTİ')}", palette, y=315)
        f_hook = load_font(56, bold=True)
        d.multiline_text((118, 515), textwrap.fill(tr_upper(item["hook"]), width=17), fill=palette["accent"], font=f_hook, spacing=16)
        f_q = load_font(42, bold=True)
        d.multiline_text((118, 790), textwrap.fill(item["question"], width=24), fill=(255, 255, 255), font=f_q, spacing=16)
        f_cta = load_font(36, bold=True)
        c_txt = "ÇÖZEBİLİR MİSİN? • YORUMA YAZ"
        cb = d.textbbox((0, 0), c_txt, font=f_cta)
        d.text(((W - (cb[2] - cb[0])) // 2, 1320), c_txt, fill=palette["accent2"], font=f_cta)

    else:
        draw_header_badge(d, f"BÖLÜM #{post_num} • {item.get('title', 'GİZEM DOSYASI')}", palette, y=315)
        f_big = load_font(62, bold=True)
        d.multiline_text((118, 560), textwrap.fill(tr_upper(item["hook"]), width=16), fill=(255, 255, 255), font=f_big, spacing=20)
        d.rounded_rectangle([118, 1140, W - 118, 1152], radius=6, fill=palette["accent"])
        d.text((118, 1200), "DETAYLAR REELS VİDEOSUNDA →", fill=palette["accent"], font=load_font(40, True))
        d.text((118, 1270), "KAYDET & ARKADAŞINA GÖNDER", fill=(215, 225, 245), font=load_font(30, False))

    draw_footer_handle(d, palette, y=1580)
    canvas.convert("RGB").save(COVER_PATH, "JPEG", quality=95)

    # Story görseli + MP4
    story = canvas.copy()
    sd = ImageDraw.Draw(story)
    sd.rounded_rectangle([175, 135, W - 175, 235], radius=24, fill=palette["accent"])
    f_st = load_font(38, bold=True)
    st_txt = "YENİ REELS YAYINDA! ▲"
    stb = sd.textbbox((0, 0), st_txt, font=f_st)
    sd.text(((W - (stb[2] - stb[0])) // 2, 162), st_txt, fill=palette["text_dark"], font=f_st)
    story.convert("RGB").save(STORY_JPG_PATH, "JPEG", quality=95)

    subprocess.run(
        [
            "ffmpeg", "-y",
            "-loop", "1", "-i", STORY_JPG_PATH,
            "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
            "-t", "5",
            "-vf", "scale=1080:1920,fps=30,format=yuv420p",
            "-c:v", "libx264", "-profile:v", "high", "-level:v", "4.0",
            "-crf", "23", "-preset", "fast",
            "-c:a", "aac", "-b:a", "128k", "-shortest",
            "-movflags", "+faststart",
            STORY_MP4_PATH
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )


# =========================================================
# VİDEO ÜRETİMİ (3 FORMAT)
# =========================================================
def build_reels_video(content_mode: str, item: dict, palette: dict, post_num: int):
    cover_clip = ImageClip(COVER_PATH).set_duration(0.25)

    if content_mode == "catch":
        total_dur = 10.0
        obj_type = item.get("object_type", "car")
        base_img = make_luxury_canvas(palette)
        base_img = draw_glass_card(base_img, (54, 780, W - 54, 1310), palette, radius=42, accent_border=False)
        base_img = draw_target_zone(base_img, W // 2 - 210, 825, W // 2 + 210, 1265, palette)
        base_img = draw_glass_card(base_img, (86, 1360, W - 86, 1520), palette, radius=28, accent_border=True)

        bd = ImageDraw.Draw(base_img)
        draw_header_badge(bd, f"BÖLÜM #{post_num} • {item.get('badge', 'REFLEKS TESTİ')}", palette, y=210)
        bd.multiline_text((90, 325), textwrap.fill(tr_upper(item["hook"]), width=16), fill=(255, 255, 255), font=load_font(60, True), spacing=16)
        bd.multiline_text((90, 610), textwrap.fill(item.get("sub", "Tam lazerde durdur!"), width=30), fill=palette["accent"], font=load_font(32, True), spacing=10)
        bd.text((135, 1398), "YAKALADIYSAN SS AL & YORUMA YAZ!", fill=palette["accent2"], font=load_font(32, True))
        bd.text((135, 1452), "Kaçırdıysan tekrar dene, takip etmeyi unutma.", fill=(220, 230, 245), font=load_font(26, False))
        draw_footer_handle(bd, palette, y=1660)
        base_rgba = base_img.convert("RGBA")

        def make_frame(t):
            phase = t * 4.5
            cx = int((W // 2) + math.sin(phase) * 380)
            direction = 1 if math.cos(phase) >= 0 else -1
            cy = 1050
            if obj_type == "car":
                frame = draw_luxury_car(base_rgba, cx, cy, scale=1.22, body_color=palette["accent"], glow_color=palette["accent2"], direction=direction)
            else:
                frame = draw_cyber_character(base_rgba, cx, cy + 12, scale=1.12, primary=palette["accent"], secondary=palette["accent2"])

            fd = ImageDraw.Draw(frame)
            pw = int((W - 180) * min(1.0, t / total_dur))
            fd.rounded_rectangle([90, 1565, W - 90, 1582], radius=8, fill=(36, 44, 62))
            fd.rounded_rectangle([90, 1565, 90 + pw, 1582], radius=8, fill=palette["accent"])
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
        scenes, tts_clips = [], []
        elapsed = 0.25

        s1_path = os.path.join(OUTPUT_DIR, "pz_1.png")
        c1 = draw_glass_card(make_luxury_canvas(palette), (70, 320, W - 70, 1540), palette, radius=44, accent_border=True)
        d1 = ImageDraw.Draw(c1)
        draw_header_badge(d1, f"BÖLÜM #{post_num} • {item.get('title', 'ZEKA TESTİ')}", palette, y=200)
        d1.multiline_text((115, 390), textwrap.fill(tr_upper(item["hook"]), width=18), fill=palette["accent"], font=load_font(52, True), spacing=14)
        d1.multiline_text((115, 620), textwrap.fill(item["question"], width=24), fill=(255, 255, 255), font=load_font(42, True), spacing=18)
        oy = 1040
        for opt in item.get("options", [])[:3]:
            d1.rounded_rectangle([115, oy, W - 115, oy + 100], radius=22, fill=(10, 14, 24, 230), outline=palette["accent2"], width=3)
            d1.text((150, oy + 28), opt, fill=(242, 246, 255), font=load_font(36, True))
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

        s2_path = os.path.join(OUTPUT_DIR, "pz_2.png")
        c2 = draw_glass_card(make_luxury_canvas(palette), (70, 360, W - 70, 1480), palette, radius=44, accent_border=True)
        d2 = ImageDraw.Draw(c2)
        draw_header_badge(d2, "DOĞRU CEVAP", palette, y=220)
        d2.multiline_text((115, 480), textwrap.fill(tr_upper(item["answer"]), width=16), fill=palette["accent"], font=load_font(62, True), spacing=18)
        d2.multiline_text((115, 820), textwrap.fill(item["explanation"], width=24), fill=(242, 246, 255), font=load_font(42, False), spacing=18)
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
        scenes, tts_clips = [], []
        elapsed = 0.25

        m1_path = os.path.join(OUTPUT_DIR, "my_1.png")
        c1 = draw_glass_card(make_luxury_canvas(palette), (70, 380, W - 70, 1460), palette, radius=44, accent_border=True)
        d1 = ImageDraw.Draw(c1)
        draw_header_badge(d1, f"BÖLÜM #{post_num} • {item.get('title', 'GİZEM DOSYASI')}", palette, y=220)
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

        m2_path = os.path.join(OUTPUT_DIR, "my_2.png")
        c2 = draw_glass_card(make_luxury_canvas(palette), (70, 300, W - 70, 1520), palette, radius=44, accent_border=True)
        d2 = ImageDraw.Draw(c2)
        draw_header_badge(d2, item.get("title", "GİZEM DOSYASI"), palette, y=190)
        fy = 370
        for idx, fact in enumerate(item.get("facts", [])[:4], 1):
            d2.text((115, fy), f"{idx}.", fill=palette["accent"], font=load_font(44, True))
            d2.multiline_text((175, fy), textwrap.fill(fact, width=26), fill=(242, 246, 255), font=load_font(36, False), spacing=10)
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

        m3_path = os.path.join(OUTPUT_DIR, "my_3.png")
        c3 = draw_glass_card(make_luxury_canvas(palette), (70, 420, W - 70, 1440), palette, radius=44, accent_border=True)
        d3 = ImageDraw.Draw(c3)
        draw_header_badge(d3, "TAKİP ET & KAYDET", palette, y=240)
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
# INSTAGRAM GRAPH API (RESUMABLE UPLOAD)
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
# AŞAMALAR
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

    story_id = ""
    try:
        story_id = ig_resumable_upload(STORY_MP4_PATH, "STORIES")
    except Exception as e:
        print("[UYARI] Story yüklenemedi ama Reels yayında:", e)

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
        f"• Story ID: {story_id or 'Atlandı'}"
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
