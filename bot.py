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
from google import genai
from PIL import Image, ImageDraw, ImageFilter, ImageFont

try:
    from google.genai import types
except ImportError:
    types = None

TRT = timezone(timedelta(hours=3))
OUTPUT_DIR = Path("output")
FONTS_DIR = Path(".fonts")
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
TTS_RATE = os.environ.get("TTS_RATE") or "+17%"
TTS_PITCH = os.environ.get("TTS_PITCH") or "-3Hz"
FPS = 30

PALETTES = [
    {
        "bg1": (10, 8, 12),
        "bg2": (38, 10, 18),
        "accent": (255, 46, 67),
        "accent2": (255, 145, 77),
        "card": (20, 16, 24),
        "muted": (196, 192, 206),
        "hex": "FF2E43",
    },
    {
        "bg1": (9, 12, 18),
        "bg2": (36, 22, 10),
        "accent": (255, 183, 3),
        "accent2": (255, 72, 66),
        "card": (18, 20, 28),
        "muted": (198, 204, 214),
        "hex": "FFB703",
    },
    {
        "bg1": (7, 13, 18),
        "bg2": (10, 42, 48),
        "accent": (0, 245, 212),
        "accent2": (255, 59, 92),
        "card": (12, 24, 30),
        "muted": (184, 208, 212),
        "hex": "00F5D4",
    },
    {
        "bg1": (12, 8, 20),
        "bg2": (44, 14, 52),
        "accent": (199, 125, 255),
        "accent2": (255, 56, 100),
        "card": (22, 16, 34),
        "muted": (202, 190, 218),
        "hex": "C77DFF",
    },
]

REEL_FORMATS = [
    {
        "name": "GİZEM VAKASI",
        "badge_hint": "GİZEM VAKASI",
        "focus": "tek bir mekânda geçen somut bir gizem/kayıp eşya/şüpheli vakası (ör. gece evde kaybolan zarf, kilitli odada kırık saat, son trende unutulan çanta)",
        "scene_labels": ["DURUM", "1. DETAY", "2. DETAY", "ÇELİŞKİ", "KIRILMA"],
        "decision_label": "TAHMİN ANI",
        "cta_label": "SENİN TAHMİNİN",
        "scene_guides": [
            "Olayı, mekânı ve şüphelileri/kişileri net kuran açılış sahnesi (15-20 kelime)",
            "Aynı olay yerinden dikkat çeken ilk somut ipucu (15-20 kelime)",
            "Aynı şüphelilerden veya eşyalardan gelen ikinci somut ipucu (15-20 kelime)",
            "1. ve 2. detay arasındaki doğrudan çelişkiyi gösteren kırıcı bilgi (15-20 kelime)",
            "Vakayı çözmeye en çok yaklaştıran son kritik ayrıntı (14-18 kelime)",
        ],
        "decision_guide": "Yalnızca bu vakadaki şüpheliler veya ipuçları arasından seçim yaptıran net cümle (12-16 kelime)",
        "cta_guide": "Bu vakada kimin yalan söylediğini veya ne olduğunu soran kapanış sorusu (10-14 kelime)",
    },
    {
        "name": "HAYATTA KALMA",
        "badge_hint": "HAYATTA KALMA",
        "focus": "tek bir karakterin aynı anda yaşadığı somut bir tehlike ve kaçış senaryosu (ör. karanlık otoparkta bozulan asansör, fırtınada dağ evi, gece boş metro)",
        "scene_labels": ["DURUM", "TEHLİKE", "1. SEÇENEK", "2. SEÇENEK", "KRİTİK DETAY"],
        "decision_label": "SON KARAR",
        "cta_label": "SEN NE YAPARDIN?",
        "scene_guides": [
            "İzleyicinin içinde olduğu tek mekânı ve başlangıç koşulunu kuran sahne (15-20 kelime)",
            "Tam bu mekânda ortaya çıkan somut tehlikeyi ve zaman baskısını anlatan sahne (15-20 kelime)",
            "Bu tehlikeden kurtulmak için ilk yol ve taşıdığı açık risk (15-20 kelime)",
            "Aynı tehlikeye karşı ikinci yol ve taşıdığı açık risk (15-20 kelime)",
            "İki seçenek arasındaki dengeyi değiştiren tek kritik ayrıntı (14-18 kelime)",
        ],
        "decision_guide": "Aynı senaryoda iki seçenekten birini seçmeye zorlayan net cümle (12-16 kelime)",
        "cta_guide": "Arkadaşına sorabileceği, doğrudan bu iki yolla ilgili kapanış sorusu (10-14 kelime)",
    },
    {
        "name": "KARAR TESTİ",
        "badge_hint": "KARAR TESTİ",
        "focus": "gerçek hayatta herkesin yaşayabileceği tek bir zorlu psikolojik ikilem ve iki zıt yol (ör. yakın arkadaşın sırrı, iş/sadakat seçimi, beklenmedik para teklifi)",
        "scene_labels": ["SENARYO", "GERİLİM", "1. YOL", "2. YOL", "BEDELİ"],
        "decision_label": "SEÇİM ANI",
        "cta_label": "SENİN KARARIN",
        "scene_guides": [
            "Tek bir ilişki veya olaya dayanan net ikilem senaryosunu başlat (15-20 kelime)",
            "Kararı zorlaştıran somut baskıyı ve kaybedilebilecek şeyi aynı olay üzerinden anlat (15-20 kelime)",
            "Birinci seçeneği seçersen aynı kişilere/olaya tam olarak ne olur (15-20 kelime)",
            "İkinci seçeneği seçersen aynı kişilere/olaya tam olarak ne olur (15-20 kelime)",
            "İki yolun da sakladığı asıl bedeli tek olaydan kopmadan açığa çıkar (14-18 kelime)",
        ],
        "decision_guide": "Bu tek ikilemde izleyiciden taraf seçmesini isteyen net cümle (12-16 kelime)",
        "cta_guide": "Aynı ikilemi arkadaşına sorup tartıştıracak net kapanış sorusu (10-14 kelime)",
    },
    {
        "name": "YALAN ANALİZİ",
        "badge_hint": "YALAN ANALİZİ",
        "focus": "tek bir sorgu veya konuşma içinde yakalanan somut bir yalan vakası (aynı kişi, aynı olay, birbirini tutmayan sözler)",
        "scene_labels": ["OLAY", "İFADE 1", "İFADE 2", "AÇIK NOKTA", "SON KANIT"],
        "decision_label": "YALAN NEREDE?",
        "cta_label": "SENİN TAHMİNİN",
        "scene_guides": [
            "Sorgulanan veya açıklama yapan kişiyi ve tek olayı net kur (15-20 kelime)",
            "Aynı kişinin olayın başlangıcı hakkında söylediği ilk net ifade (15-20 kelime)",
            "Aynı kişinin birkaç cümle sonra verdiği ikinci net ifade (15-20 kelime)",
            "İki ifade arasındaki mantık/zaman/mekân hatasını işaret eden sahne (15-20 kelime)",
            "Yalanı ortaya çıkaran doğrudan fiziksel veya zamansal detay (14-18 kelime)",
        ],
        "decision_guide": "Sadece bu konuşmadaki hangi cümlenin veya detayın yalan olduğunu seçtiren cümle (12-16 kelime)",
        "cta_guide": "Bu konuşmadaki yalanı ilk anda yakalayıp yakalayamadığını soran kapanış sorusu (10-14 kelime)",
    },
]

NON_REEL_CATEGORIES = [
    "tek bir konuya odaklanan psikolojik karar ve ikilem analizi",
    "tek bir olay üzerinden gizem ve yalan tespiti rehberi",
    "tek bir davranış kalıbını inceleyen manipülasyon farkındalık dosyası",
    "tek bir senaryoda hayatta kalma ve kriz stratejisi",
]

TOPIC_HASHTAG_RULES = [
    (("yalan", "aldat", "doğru", "dogru", "itiraf", "şüphe", "suphe", "ifade"), ["yalananalizi", "bedendili", "insanpsikolojisi"]),
    (("manipül", "manipul", "narsist", "gaslight", "kontrol", "tuzak"), ["manipulasyon", "karanlikpsikoloji", "farkindalik"]),
    (("cinayet", "katil", "suç", "suc", "ceset", "delil", "dedektif", "polis", "ipucu", "gizem", "vaka"), ["gizemvakalari", "dedektiflik", "sucvakalari", "gizem"]),
    (("kaçış", "kacis", "hayatta", "sığın", "sigin", "tutsak", "kilit", "ada", "orman", "deprem", "asansör"), ["hayattakalma", "strateji", "karartesti"]),
    (("ikilem", "seçim", "secim", "karar", "hangi", "kapı", "kapi", "düğme", "dugme"), ["karartesti", "ikilem", "senaryo"]),
    (("zaman", "saniye", "dakika", "saat", "acele"), ["zamanakarsi", "dikkattesti", "odak"]),
    (("ilişki", "iliski", "aşk", "ask", "sevgili", "arkadaş", "arkadas", "güven", "guven"), ["iliskipsikolojisi", "insaniliskileri", "psikoloji"]),
    (("hafıza", "hafiza", "rüya", "ruya", "bilinç", "bilinc", "zihin", "beyin", "zeka"), ["zihintesti", "zekasorusu", "bilincalti"]),
]

FONT_URLS = {
    "display": "https://fonts.googleapis.com/css?family=Oswald:700&subset=latin,latin-ext",
    "bold": "https://fonts.googleapis.com/css?family=Montserrat:800&subset=latin,latin-ext",
    "reg": "https://fonts.googleapis.com/css?family=Montserrat:600&subset=latin,latin-ext",
}

FONT_CACHE: dict[str, str] = {}


def tr_upper(text: str) -> str:
    return text.replace("i", "İ").replace("ı", "I").upper()


def tr_lower(text: str) -> str:
    return text.replace("İ", "i").replace("I", "ı").lower()


def clean_badge_text(raw: str, fallback: str = "GİZEM VAKASI") -> str:
    s = (raw or "").strip()
    if not s:
        return fallback
    first = re.split(r"[|/•]+", s)[0].strip()
    words = [w for w in first.split() if w]
    if not words:
        return fallback
    return tr_upper(" ".join(words[:3]))


def sanitize_hashtag(tag: str) -> str:
    t = tr_lower(tag.strip()).lstrip("#")
    if t.startswith("zihindosyasi"):
        return "zihindosyasi"
    t = re.sub(r"[^a-z0-9ğüşiöçı]", "", t)
    return t


def build_clean_caption(data: dict) -> str:
    raw_caption = (data.get("caption") or "").strip()
    inline_tags = re.findall(r"#([^\s#]+)", raw_caption)
    body = re.sub(r"(?:\s*#[^\s#]+)+", "", raw_caption).strip()
    body = re.sub(r"\n{3,}", "\n\n", body).strip()

    banned = {
        "fyp", "foryou", "foryoupage", "kesfet", "keşfet", "reels", "reelsinstagram",
        "viral", "explore", "explorepage", "instagram", "trending", "like", "follow",
        "takip", "begeni", "beğeni", "ai", "aivideo", "kesfetteyiz",
    }

    chosen: list[str] = []
    seen: set[str] = set()

    def _add(raw_tag: str) -> None:
        t = sanitize_hashtag(raw_tag)
        if not t or len(t) < 3 or t in banned or t == "zihindosyasi" or t in seen:
            return
        seen.add(t)
        chosen.append(t)

    raw_list = data.get("hashtags") or []
    if isinstance(raw_list, str):
        raw_list = re.split(r"[\s,]+", raw_list)
    for item in raw_list:
        _add(str(item))

    if len(chosen) < 4:
        for item in inline_tags:
            _add(item)

    if len(chosen) < 4:
        haystack = tr_lower(
            " ".join([
                str(data.get("topic_key", "")),
                str(data.get("core_story", "")),
                str(data.get("badge", "")),
                str(data.get("cover_tag", "")),
                str(data.get("cover_title", "")),
                str(data.get("cover_sub", "")),
                str(data.get("hook", "")),
                str(data.get("decision", "")),
                str(data.get("question_cta", "")),
                " ".join(str(s.get("text", "")) for s in (data.get("scenes") or []) if isinstance(s, dict)),
                " ".join(str(s.get("title", "")) for s in (data.get("slides") or []) if isinstance(s, dict)),
            ])
        )
        for keywords, tags in TOPIC_HASHTAG_RULES:
            if any(kw in haystack for kw in keywords):
                for tg in tags:
                    _add(tg)
                    if len(chosen) >= 4:
                        break
            if len(chosen) >= 4:
                break

    for default_tg in ("psikoloji", "gizem", "karartesti", "zihintesti"):
        if len(chosen) >= 4:
            break
        _add(default_tg)

    final_tags = chosen[:5] + ["zihindosyasi"]
    tag_line = " ".join(f"#{t}" for t in final_tags)
    return f"{body}\n\n{tag_line}".strip() if body else tag_line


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


def _font_supports_turkish(font_path: Path) -> bool:
    try:
        font = ImageFont.truetype(str(font_path), 48)
        missing_mask = font.getmask("\u0378")
        missing_bytes = bytes(missing_mask)
        missing_size = missing_mask.size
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
        matches = re.findall(r"url\((https://[^)]+\.ttf)\)", r.text)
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
            print(f"[FONT] Indirildi ({kind}): {dest.name} ({len(data)} byte)")
            return str(dest)
        dest.unlink(missing_ok=True)
    except Exception as exc:
        print(f"[WARN] Font indirilemedi ({kind}): {exc}")
    return None


def find_font(kind: str = "bold") -> str:
    if kind in FONT_CACHE:
        return FONT_CACHE[kind]

    if kind in FONT_URLS:
        dl = _download_google_font(kind, FONT_URLS[kind])
        if dl:
            FONT_CACHE[kind] = dl
            return dl

    fallbacks = {
        "display": [
            "/usr/share/fonts/truetype/noto/NotoSans-Black.ttf",
            "/usr/share/fonts/truetype/noto/NotoSans-ExtraBold.ttf",
            "/usr/share/fonts/truetype/roboto/unhinted/RobotoTTF/Roboto-Black.ttf",
            "/usr/share/fonts/truetype/ubuntu/Ubuntu-B.ttf",
            "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "C:/Windows/Fonts/impact.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
        ],
        "bold": [
            "/usr/share/fonts/truetype/noto/NotoSans-ExtraBold.ttf",
            "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
            "/usr/share/fonts/truetype/roboto/unhinted/RobotoTTF/Roboto-Bold.ttf",
            "/usr/share/fonts/truetype/ubuntu/Ubuntu-B.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
        ],
        "reg": [
            "/usr/share/fonts/truetype/noto/NotoSans-Medium.ttf",
            "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
            "/usr/share/fonts/truetype/roboto/unhinted/RobotoTTF/Roboto-Medium.ttf",
            "/usr/share/fonts/truetype/ubuntu/Ubuntu-M.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "C:/Windows/Fonts/arial.ttf",
        ],
    }
    for path in fallbacks.get(kind, fallbacks["bold"]):
        if Path(path).exists():
            FONT_CACHE[kind] = path
            return path
    raise FileNotFoundError("Sistemde Turkce destekli TTF font bulunamadi.")


def load_font(size: int, kind: str = "bold") -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(find_font(kind), size=size)


def draw_pill_badge(
    draw: ImageDraw.ImageDraw,
    text: str,
    x: int | None,
    y_center: int,
    font_size: int,
    font_kind: str,
    max_width: int,
    bg_fill: tuple[int, int, int, int],
    text_color: tuple[int, int, int, int],
    outline: tuple[int, int, int, int] | None = None,
    outline_w: int = 0,
    with_dot: bool = False,
    dot_color: tuple[int, int, int, int] | None = None,
    pad_x: int = 26,
    pad_y: int = 14,
    min_height: int = 62,
    radius: int = 14,
    canvas_w: int = 1080,
    align: str = "left",
) -> tuple[int, int, int, int]:
    label = text.strip() or "GİZEM VAKASI"
    dot_r = 9
    dot_gap = 14
    extra_left = pad_x + (dot_r * 2 + dot_gap if with_dot else 0)
    extra_w = extra_left + pad_x

    cur_size = font_size
    while True:
        font = load_font(cur_size, font_kind)
        bbox = draw.textbbox((0, 0), label, font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        if tw + extra_w <= max_width or cur_size <= 20:
            break
        cur_size -= 2

    pill_w = tw + extra_w
    pill_h = max(min_height, th + pad_y * 2)
    if align == "center":
        x1 = (canvas_w - pill_w) // 2
    else:
        x1 = 68 if x is None else x
    y1 = y_center - pill_h // 2
    x2 = x1 + pill_w
    y2 = y1 + pill_h

    draw.rounded_rectangle(
        [x1, y1, x2, y2],
        radius=radius,
        fill=bg_fill,
        outline=outline,
        width=outline_w,
    )
    if with_dot:
        dc = dot_color if dot_color is not None else text_color
        dx = x1 + pad_x + dot_r
        draw.ellipse([dx - dot_r, y_center - dot_r, dx + dot_r, y_center + dot_r], fill=dc)

    tx = x1 + extra_left - bbox[0]
    ty = y1 + (pill_h - th) / 2 - bbox[1]
    draw.text((tx, ty), label, font=font, fill=text_color)
    return (x1, y1, x2, y2)


def parse_highlight_tokens(text: str) -> list[tuple[str, bool]]:
    normalized = text.replace("**", "*")
    tokens: list[tuple[str, bool]] = []
    parts = re.split(r"(\*[^*]+\*)", normalized)
    for part in parts:
        if not part:
            continue
        is_hl = part.startswith("*") and part.endswith("*") and len(part) > 2
        clean = part[1:-1] if is_hl else part.replace("*", "")
        for w in clean.split():
            if w:
                tokens.append((w, is_hl))
    return tokens


def ensure_chunk_highlight(tokens: list[tuple[str, bool]]) -> list[tuple[str, bool]]:
    if any(hl for _, hl in tokens) or not tokens:
        return tokens
    stop = {"ama", "ve", "ile", "bir", "bu", "su", "o", "icin", "gibi", "daha", "cok", "her", "sen", "ben", "kadar"}
    best_idx = 0
    best_score = -1
    for i, (w, _) in enumerate(tokens):
        bare = re.sub(r"[^a-zA-Z0-9ğüşiöçİĞÜŞÖÇ]", "", w)
        low = tr_lower(bare)
        score = len(bare)
        if any(c.isdigit() for c in bare):
            score += 20
        if low in stop:
            score -= 8
        if score > best_score:
            best_score = score
            best_idx = i
    return [(w, i == best_idx) for i, (w, _) in enumerate(tokens)]


def split_tokens_into_chunks(tokens: list[tuple[str, bool]], max_words: int = 5) -> list[list[tuple[str, bool]]]:
    if len(tokens) <= max_words + 1:
        return [ensure_chunk_highlight(tokens)]
    n_chunks = max(2, math.ceil(len(tokens) / max_words))
    chunk_size = math.ceil(len(tokens) / n_chunks)
    chunks: list[list[tuple[str, bool]]] = []
    for i in range(0, len(tokens), chunk_size):
        seg = tokens[i : i + chunk_size]
        if seg:
            chunks.append(ensure_chunk_highlight(seg))
    return chunks


def wrap_tokens(
    draw: ImageDraw.ImageDraw,
    tokens: list[tuple[str, bool]],
    font: ImageFont.FreeTypeFont,
    max_width: int,
) -> list[list[tuple[str, bool]]]:
    lines: list[list[tuple[str, bool]]] = []
    cur: list[tuple[str, bool]] = []
    for tok in tokens:
        trial_str = " ".join([w for w, _ in cur] + [tok[0]])
        bbox = draw.textbbox((0, 0), trial_str, font=font)
        if (bbox[2] - bbox[0]) <= max_width or not cur:
            cur.append(tok)
        else:
            lines.append(cur)
            cur = [tok]
    if cur:
        lines.append(cur)
    return lines


def draw_highlighted_lines(
    draw: ImageDraw.ImageDraw,
    lines: list[list[tuple[str, bool]]],
    font: ImageFont.FreeTypeFont,
    y_start: int,
    line_step: int,
    canvas_w: int,
    accent: tuple[int, int, int],
    base_color: tuple[int, int, int] = (248, 250, 252),
    align: str = "center",
    x_left: int = 100,
    stroke_width: int = 5,
    shadow_offset: tuple[int, int] = (5, 7),
) -> int:
    space_w = draw.textlength(" ", font=font)
    y = y_start
    sx, sy = shadow_offset
    for line in lines:
        word_widths = [draw.textlength(w, font=font) for w, _ in line]
        total_w = sum(word_widths) + space_w * max(0, len(line) - 1)
        x = (canvas_w - total_w) / 2 if align == "center" else float(x_left)
        for (w, is_hl), ww in zip(line, word_widths):
            draw.text(
                (x + sx, y + sy),
                w,
                font=font,
                fill=(0, 0, 0, 185),
                stroke_width=stroke_width,
                stroke_fill=(0, 0, 0, 140),
            )
            color = (*accent, 255) if is_hl else (*base_color, 255)
            draw.text(
                (x, y),
                w,
                font=font,
                fill=color,
                stroke_width=stroke_width,
                stroke_fill=(6, 6, 10, 240),
            )
            x += ww + space_w
        y += line_step
    return y


def clean_for_tts(text: str) -> str:
    s = text.replace("**", "").replace("*", "")
    s = s.replace("—", ", ").replace("–", ", ").replace("//", ", ").replace("/", ", ")
    return re.sub(r"\s+", " ", s).strip()


def draw_cinematic_bg(
    width: int,
    height: int,
    palette: dict,
    motif_idx: int = 0,
    glow_shift: int = 0,
    intensity: float = 1.0,
) -> Image.Image:
    c1 = palette["bg1"]
    c2 = palette["bg2"]
    accent = palette["accent"]
    accent2 = palette["accent2"]

    base = Image.new("RGB", (width, height), c1)
    draw = ImageDraw.Draw(base)
    for y in range(0, height, 2):
        t = y / max(1, height - 1)
        wave_t = 0.5 + 0.5 * math.sin(t * math.pi + motif_idx * 0.6)
        r = int(c1[0] + (c2[0] - c1[0]) * (t * 0.65 + wave_t * 0.35))
        g = int(c1[1] + (c2[1] - c1[1]) * (t * 0.65 + wave_t * 0.35))
        b = int(c1[2] + (c2[2] - c1[2]) * (t * 0.65 + wave_t * 0.35))
        draw.rectangle([0, y, width, y + 2], fill=(r, g, b))

    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    positions = [
        ((int(width * 0.18), int(height * 0.20)), (int(width * 0.85), int(height * 0.78))),
        ((int(width * 0.82), int(height * 0.22)), (int(width * 0.15), int(height * 0.80))),
        ((int(width * 0.50), int(height * 0.16)), (int(width * 0.50), int(height * 0.86))),
        ((int(width * 0.22), int(height * 0.72)), (int(width * 0.84), int(height * 0.24))),
    ]
    p1, p2 = positions[(motif_idx + glow_shift) % len(positions)]
    r1 = int(width * 0.52)
    r2 = int(width * 0.48)
    a1 = min(145, int(92 * intensity))
    a2 = min(115, int(68 * intensity))
    gdraw.ellipse([p1[0] - r1, p1[1] - r1, p1[0] + r1, p1[1] + r1], fill=(*accent, a1))
    gdraw.ellipse([p2[0] - r2, p2[1] - r2, p2[0] + r2, p2[1] + r2], fill=(*accent2, a2))

    gdraw.polygon(
        [
            (-int(width * 0.1), int(height * 0.18)),
            (int(width * 0.42), 0),
            (int(width * 0.72), 0),
            (int(width * 0.15), int(height * 0.55)),
        ],
        fill=(*accent, min(55, int(34 * intensity))),
    )
    glow = glow.filter(ImageFilter.GaussianBlur(radius=int(width * 0.11)))
    img = Image.alpha_composite(base.convert("RGBA"), glow)

    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    mode = motif_idx % 4
    cx, cy = width // 2, int(height * 0.48)

    if mode == 0:
        for ring_i in range(1, 7):
            rad = int(width * (0.14 + ring_i * 0.095))
            start_a = (ring_i * 47 + motif_idx * 30 + glow_shift * 18) % 360
            alpha = max(24, 88 - ring_i * 9)
            odraw.arc(
                [cx - rad, cy - rad, cx + rad, cy + rad],
                start=start_a,
                end=start_a + 220,
                fill=(*accent, alpha),
                width=4 if ring_i % 2 == 0 else 2,
            )
            odraw.arc(
                [cx - rad, cy - rad, cx + rad, cy + rad],
                start=start_a + 245,
                end=start_a + 325,
                fill=(255, 255, 255, 26),
                width=2,
            )
    elif mode == 1:
        step = max(72, width // 11)
        for x in range(0, width, step):
            odraw.line([(x, 0), (x, height)], fill=(255, 255, 255, 18), width=1)
        for y in range(0, height, step):
            odraw.line([(0, y), (width, y)], fill=(255, 255, 255, 18), width=1)
        odraw.line([(0, int(height * 0.28)), (width, int(height * 0.12))], fill=(*accent, 80), width=3)
        odraw.line([(0, int(height * 0.82)), (width, int(height * 0.68))], fill=(*accent2, 65), width=3)
    elif mode == 2:
        for rad in range(160, width, 150):
            odraw.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], outline=(255, 255, 255, 24), width=2)
        odraw.line([(cx, 0), (cx, height)], fill=(*accent, 42), width=2)
        odraw.line([(0, cy), (width, cy)], fill=(*accent, 42), width=2)
        sweep_start = (215 + glow_shift * 24) % 360
        odraw.pieslice(
            [cx - int(width * 0.65), cy - int(width * 0.65), cx + int(width * 0.65), cy + int(width * 0.65)],
            start=sweep_start,
            end=sweep_start + 50,
            fill=(*accent, 28),
        )
    else:
        rng_d = random.Random(motif_idx + 99)
        for offset in range(-height, width + height, 120):
            odraw.line([(offset, 0), (offset - int(height * 0.45), height)], fill=(*accent, 22), width=18)
        for _ in range(10):
            x0, y0 = rng_d.randint(0, width), rng_d.randint(0, height)
            x1, y1 = x0 + rng_d.randint(-280, 280), y0 + rng_d.randint(-220, 220)
            odraw.line([(x0, y0), (x1, y1)], fill=(*accent2, 55), width=2)

    rng = random.Random(motif_idx * 131 + palette["bg2"][0])
    for _ in range(70):
        px = rng.randint(0, width)
        py = rng.randint(0, height)
        pr = rng.randint(2, 6)
        col = accent if rng.random() > 0.45 else (255, 255, 255)
        odraw.ellipse([px - pr, py - pr, px + pr, py + pr], fill=(*col, rng.randint(35, 115)))

    img = Image.alpha_composite(img, overlay)

    vig = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    vdraw = ImageDraw.Draw(vig)
    margin = int(width * 0.08)
    vdraw.ellipse(
        [-margin, -int(height * 0.06), width + margin, height + int(height * 0.06)],
        outline=(0, 0, 0, 200),
        width=int(width * 0.24),
    )
    vig = vig.filter(ImageFilter.GaussianBlur(radius=int(width * 0.09)))
    img = Image.alpha_composite(img, vig).convert("RGB")

    noise_l = Image.effect_noise((width, height), 14)
    noise_rgb = Image.merge("RGB", (noise_l, noise_l, noise_l))
    img = Image.blend(img, noise_rgb, 0.032)
    return img


def determine_mode(requested: str, now_trt: datetime) -> str:
    req = (requested or "auto").strip().upper()
    if req in ("REELS", "CAROUSEL", "STORY"):
        return req
    if now_trt.hour < 14 or now_trt.hour >= 21:
        return "STORY"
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


def validate_content_data(mode: str, data: dict) -> bool:
    if not isinstance(data, dict):
        return False
    if mode == "REELS":
        scenes = data.get("scenes")
        if not str(data.get("hook", "")).strip() or not str(data.get("question_cta", "")).strip():
            return False
        if not isinstance(scenes, list) or len(scenes) < 4:
            return False
        return all(isinstance(s, dict) and str(s.get("text", "")).strip() and str(s.get("label", "")).strip() for s in scenes[:5])
    if mode == "CAROUSEL":
        slides = data.get("slides")
        if not str(data.get("cover_title", "")).strip():
            return False
        return isinstance(slides, list) and len(slides) >= 3 and all(isinstance(s, dict) and str(s.get("body", "")).strip() for s in slides)
    return bool(str(data.get("main_text", "")).strip())


def build_prompt(mode: str, state: dict, now_trt: datetime, fmt: dict | None = None) -> str:
    used = state.get("used_topics", [])[-25:]
    time_hint = "sabah" if now_trt.hour < 14 else ("aksam" if now_trt.hour < 21 else "gece")
    episode_no = state.get("episode", 0) + 1

    if mode == "REELS" and fmt:
        category = fmt["focus"]
    else:
        category = random.choice(NON_REEL_CATEGORIES)

    base_rules = f"""
Sen Turkiye'deki yuksek izlenmeli, akici ve hikaye butunlugu kusursuz "Zihin Dosyasi" (@{IG_HANDLE}) Instagram hesabinin senaristisin.
Bolum numarasi: #{episode_no:02d}
Konu odagi: {category}
Zaman dilimi: {time_hint}
Asla su konulari tekrar etme: {json.dumps(used, ensure_ascii=False)}

En kritik kurallar:
- Bastan sona TEK BIR olay, AYNI karakterler, AYNI mekan ve AYNI soru islenecek.
- Konudan konuya atlamak, araya alakasiz genel psikoloji bilgisi veya baska bir ornek sikistirmak KESINLIKLE YASAK.
- Her cumle bir onceki cumlenin dogrudan devami olacak; izleyici tek bir mini hikaye/vaka izledigini net hissedecek.
- Dil keskin, kisa cumleli, merak uyandiran ve duzgun Turkce karakterli (ç, ğ, ı, İ, ö, ş, ü) olacak. Bos giris selami yok!
- "Beğen", "yorum yap", "takip et", "çift tıkla" gibi etkileşim tuzağı ifadelerini KESINLIKLE kullanma.
- Her ekranda dikkat cekecek 1-2 kilit kelimeyi tek yildiz icinde isaretle (ornek: *tuzak*, *kilit*, *yalan*).
- Hashtag alaninda `#kesfet`, `#viral`, `#reels`, `#fyp` gibi genel etiketler YASAK; yalnizca bu olayin konusuna uygun Turkce etiketler yaz (`#zihindosyasi` otomatik eklenecegi icin listeye yazma).
- Emoji kullanma veya en fazla 1 adet kullan.
- YALNIZCA gecerli JSON dondur, baska aciklama yazma.
"""

    if mode == "REELS" and fmt:
        s_labels = fmt["scene_labels"]
        s_guides = fmt["scene_guides"]
        scenes_schema = ",\n".join(
            f'    {{"label": "{lbl}", "text": "{guide} (*vurgu* kullan)"}}'
            for lbl, guide in zip(s_labels, s_guides)
        )
        return base_rules + (
            f'\nFormat: {fmt["name"]} — 42-55 saniyelik tek parca, baglantili sesli Instagram REELS senaryosu (toplam 115-145 kelime).\n'
            'Once `core_story`, `characters_and_setting` ve `twist_and_logic` alanlarini yaz; '
            'ardindan `hook`, `scenes`, `decision` ve `question_cta` alanlarinin TAMAMINI sadece bu tek olaydan uret.\n'
            'Istenen JSON semasi:\n{\n'
            '  "topic_key": "kisa-benzersiz-slug",\n'
            f'  "badge": "{fmt["badge_hint"]}",\n'
            '  "core_story": "Tek cumlelik ana olay ozeti (ornek: Gece elektrikler kesildiginde mutfakta kaybolan saati 3 ev arkadasindan hangisi aldi?)",\n'
            '  "characters_and_setting": "Bu bolum boyunca degismeyecek tek mekan ve kisiler",\n'
            '  "twist_and_logic": "Olaydaki gercek celiski veya secim dengesi (tum ipuclari buna baglanacak)",\n'
            '  "hook": "Ayni bu olayi ilk 2 saniyede merak ettiren 6-10 kelimelik kanca (*vurgu* ile)",\n'
            '  "scenes": [\n' + scenes_schema + '\n  ],\n'
            f'  "decision": "{fmt["decision_guide"]} (*vurgu* kullan)",\n'
            f'  "question_cta": "{fmt["cta_guide"]} (*vurgu* kullan)",\n'
            '  "caption": "Yalnizca bu olay hakkinda merak uyandiran kisa aciklama + tek soru (hashtag ekleme)",\n'
            '  "hashtags": ["bu_olaya_ozel_1", "bu_olaya_ozel_2", "bu_olaya_ozel_3", "bu_olaya_ozel_4"]\n'
            '}\n'
        )

    if mode == "CAROUSEL":
        return base_rules + """
Format: 6 slaytlik tek konuya odakli yuksek kaydetmeli Instagram CAROUSEL gonderisi (4:5).
Once `core_story` alaninda tek ana konuyu kilitle; 4 slayt ve kapanis yalnizca bu tek konuyu adim adim acsin.
Istenen JSON semasi:
{
  "topic_key": "kisa-benzersiz-slug",
  "core_story": "Tum 6 slaytin bagli oldugu tek konu ozeti",
  "cover_tag": "TEK bir kisa etiket (en fazla 2 kelime, ornek: PSİKOLOJİ veya GİZEM VAKASI — | isareti kullanma)",
  "cover_title": "Merak uyandiran kapak basligi (en fazla 7 kelime, *vurgu* kullan)",
  "cover_sub": "Alt satir aciklama (en fazla 12 kelime)",
  "slides": [
    {"title": "1. Madde veya Adım Başlığı", "body": "Net, somut, ayni konuyu acan analiz (22-34 kelime, *vurgu* kullan)"},
    {"title": "2. Madde veya Adım Başlığı", "body": "Net, somut, ayni konuyu acan analiz (22-34 kelime, *vurgu* kullan)"},
    {"title": "3. Madde veya Adım Başlığı", "body": "Net, somut, ayni konuyu acan analiz (22-34 kelime, *vurgu* kullan)"},
    {"title": "4. Madde veya Kırılma Noktası", "body": "Net, somut, ayni konuyu acan analiz (22-34 kelime, *vurgu* kullan)"}
  ],
  "cta_title": "Sonuç / Senin Kararın",
  "cta_body": "Ayni konuyu toparlayan ve arkadasina sormaya iten kisa kapanis notu (18-26 kelime, *vurgu* kullan)",
  "caption": "Kaydetme degeri yuksek kisa aciklama + tek soru (hashtag ekleme)",
  "hashtags": ["bu_konuya_ozel_1", "bu_konuya_ozel_2", "bu_konuya_ozel_3", "bu_konuya_ozel_4"]
}
"""
    return base_rules + """
Format: Instagram STORY (9:16) icin tek bir net olay veya ikilem sorusu karti.
Istenen JSON semasi:
{
  "topic_key": "kisa-benzersiz-slug",
  "kicker": "TEK bir kisa etiket (en fazla 2 kelime, ornek: GÜNÜN DOSYASI veya KARAR TESTİ — | isareti kullanma)",
  "main_text": "Tek bir net senaryo veya psikolojik soru (12-20 kelime, *vurgu* kullan)",
  "sub_text": "Ayni sorunun A/B secenegi veya kisa ipucu (8-14 kelime)",
  "tag": "Cevabını düşün — akşam devam dosyası geliyor."
}
"""


def _call_gemini(client: genai.Client, prompt: str, temperature: float = 0.55) -> str:
    if types is not None:
        try:
            cfg = types.GenerateContentConfig(
                temperature=temperature,
                response_mime_type="application/json",
            )
            resp = client.models.generate_content(
                model=GEMINI_MODEL,
                contents=prompt,
                config=cfg,
            )
            return resp.text or ""
        except Exception as exc:
            print(f"[WARN] Configli Gemini cagrisi basarisiz, sade cagri deneniyor: {exc}")
    resp = client.models.generate_content(model=GEMINI_MODEL, contents=prompt)
    return resp.text or ""


def verify_and_polish_story(client: genai.Client, mode: str, data: dict, fmt: dict | None) -> dict:
    if mode != "REELS" or not fmt:
        return data
    review_prompt = (
        "Sen titiz bir senaryo editorusun. Asagidaki Reels JSON taslagini bastan sona oku.\n"
        "Gorevin:\n"
        "1) Videonun BASI (hook), ORTASI (scenes) ve SONU (decision, question_cta) "
        "TEK BIR olay, AYNI karakterler, AYNI mekan ve AYNI soru etrafinda mi akiyor kontrol et.\n"
        "2) Eger arada konu kopuklugu, farkli bir senaryoya gecis, alakasiz genel psikoloji bilgisi "
        "veya celiskili bir sonuc varsa, core_story ve characters_and_setting omurgasina sadik kalarak "
        "sahneleri tek parca, surukleyici ve tamamen tutarli bicimde duzelt.\n"
        "3) *tek yildiz* vurgularini koru, 'beğen/yorum yap/takip et/çift tıkla' kullanma, "
        "duzgun Turkce karakter kullan ve toplam uzunlugu 110-145 kelime civarinda tut.\n"
        "4) JSON anahtarlarini, badge degerini ve 5 sahne sayisini koru; YALNIZCA gecerli JSON dondur.\n\n"
        "Format: " + fmt["name"] + "\n"
        "Taslak JSON:\n" + json.dumps(data, ensure_ascii=False)
    )
    try:
        raw = _call_gemini(client, review_prompt, temperature=0.3)
        reviewed = extract_json(raw)
        if validate_content_data(mode, reviewed):
            if not reviewed.get("topic_key"):
                reviewed["topic_key"] = data.get("topic_key", "")
            if not reviewed.get("hashtags"):
                reviewed["hashtags"] = data.get("hashtags", [])
            if not reviewed.get("core_story"):
                reviewed["core_story"] = data.get("core_story", "")
            reviewed["badge"] = fmt["badge_hint"]
            print("[COHERENCE] Tutarlilik kontrolu tamamlandi.")
            return reviewed
    except Exception as exc:
        print(f"[WARN] Tutarlilik kontrolu atlandi: {exc}")
    return data


def generate_content_json(mode: str, state: dict, now_trt: datetime) -> tuple[dict, dict | None]:
    if not GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY tanimli degil.")
    client = genai.Client(api_key=GEMINI_API_KEY)
    fmt = REEL_FORMATS[(state.get("episode", 0)) % len(REEL_FORMATS)] if mode == "REELS" else None
    prompt = build_prompt(mode, state, now_trt, fmt=fmt)
    last_err = None
    for attempt in range(2):
        try:
            raw_text = _call_gemini(client, prompt, temperature=0.55)
            data = extract_json(raw_text)
            if not validate_content_data(mode, data):
                raise ValueError(f"Eksik/gecersiz JSON semasi: {str(data)[:300]}")
            if not data.get("topic_key"):
                data["topic_key"] = f"{mode.lower()}-{int(time.time())}"
            if fmt:
                data["badge"] = fmt["badge_hint"]
                data = verify_and_polish_story(client, mode, data, fmt)
            return data, fmt
        except Exception as exc:
            last_err = exc
            print(f"[WARN] Gemini deneme {attempt + 1} basarisiz: {exc}")
            time.sleep(3)
    raise RuntimeError(f"Gemini icerik uretemedi: {last_err}")


def render_story_image(data: dict, episode: int, palette: dict, out_path: Path) -> None:
    w, h = 1080, 1920
    img = draw_cinematic_bg(w, h, palette, motif_idx=episode, glow_shift=0, intensity=1.1).convert("RGBA")
    draw = ImageDraw.Draw(img, "RGBA")

    f_ep = load_font(32, "display")
    f_main = load_font(68, "bold")
    f_sub = load_font(42, "reg")
    f_tag = load_font(30, "reg")

    ep_text = f"DOSYA #{episode:02d}"
    eb = draw.textbbox((0, 0), ep_text, font=f_ep)
    ep_w, ep_h = eb[2] - eb[0], eb[3] - eb[1]
    ep_x = w - 76 - ep_w
    draw.text((ep_x - eb[0], 184 - ep_h / 2 - eb[1]), ep_text, font=f_ep, fill=(*palette["muted"], 235))

    kicker_text = clean_badge_text(data.get("kicker", ""), fallback="GÜNÜN DOSYASI")
    draw_pill_badge(
        draw,
        kicker_text,
        x=76,
        y_center=184,
        font_size=34,
        font_kind="display",
        max_width=max(260, ep_x - 76 - 24),
        bg_fill=(*palette["accent"], 255),
        text_color=(10, 10, 14, 255),
        with_dot=True,
        dot_color=(12, 12, 16, 255),
        min_height=66,
        radius=16,
    )

    card_top, card_bot = 490, 1420
    draw.rounded_rectangle(
        [66, card_top, w - 66, card_bot],
        radius=36,
        fill=(10, 10, 16, 175),
        outline=(*palette["accent"], 220),
        width=4,
    )

    tokens = ensure_chunk_highlight(parse_highlight_tokens(data["main_text"]))
    lines = wrap_tokens(draw, tokens, f_main, w - 220)
    y = draw_highlighted_lines(
        draw,
        lines[:6],
        f_main,
        card_top + 115,
        88,
        w,
        palette["accent"],
        align="center",
        stroke_width=4,
        shadow_offset=(4, 6),
    )

    y += 30
    draw.rectangle([w // 2 - 90, y, w // 2 + 90, y + 7], fill=(*palette["accent"], 255))
    y += 50

    sub_clean = data.get("sub_text", "").replace("*", "")
    sub_toks = [(sw, False) for sw in sub_clean.split()]
    sub_lines = wrap_tokens(draw, sub_toks, f_sub, w - 230)
    draw_highlighted_lines(
        draw,
        sub_lines[:4],
        f_sub,
        y,
        58,
        w,
        palette["accent"],
        base_color=(226, 230, 238),
        align="center",
        stroke_width=3,
        shadow_offset=(3, 4),
    )

    tag_text = data.get("tag", "").replace("*", "")
    tag_lines = wrap_tokens(draw, [(tw, False) for tw in tag_text.split()], f_tag, w - 180)
    draw_highlighted_lines(
        draw,
        tag_lines[:2],
        f_tag,
        1560,
        46,
        w,
        palette["accent"],
        base_color=palette["muted"],
        align="center",
        stroke_width=2,
        shadow_offset=(2, 3),
    )

    handle_text = f"@{IG_HANDLE}"
    f_handle = load_font(32, "bold")
    hb = draw.textbbox((0, 0), handle_text, font=f_handle)
    hx = (w - (hb[2] - hb[0])) // 2 - hb[0]
    draw.text((hx, 1765), handle_text, font=f_handle, fill=(*palette["accent"], 255))
    img.convert("RGB").save(out_path, "JPEG", quality=92)


def render_carousel_slides(data: dict, episode: int, palette: dict) -> list[str]:
    w, h = 1080, 1350
    files: list[str] = []

    slides_to_render = [{"kind": "cover", **data}]
    for i, sl in enumerate(data.get("slides", [])[:4], start=1):
        slides_to_render.append({"kind": "body", "idx": i, **sl})
    slides_to_render.append({"kind": "cta", "title": data.get("cta_title", "Senin Kararın Ne?"), "body": data.get("cta_body", "")})

    total = len(slides_to_render)
    for n, item in enumerate(slides_to_render, start=1):
        img = draw_cinematic_bg(w, h, palette, motif_idx=episode, glow_shift=n, intensity=1.05).convert("RGBA")
        draw = ImageDraw.Draw(img, "RGBA")

        f_tag = load_font(32, "display")
        f_title = load_font(74 if item["kind"] == "cover" else 58, "display")
        f_body = load_font(40, "bold" if item["kind"] == "cover" else "reg")
        f_foot = load_font(26, "reg")

        pg_text = f"{n} / {total}"
        pb = draw.textbbox((0, 0), pg_text, font=f_tag)
        draw.text((84, 82), f"DOSYA #{episode:02d}", font=f_tag, fill=(*palette["accent"], 255))
        draw.text((w - 84 - (pb[2] - pb[0]) - pb[0], 82), pg_text, font=f_tag, fill=(*palette["muted"], 235))
        draw.rectangle([84, 142, w - 84, 149], fill=(255, 255, 255, 50))
        prog_w = int((w - 168) * (n / total))
        draw.rectangle([84, 142, 84 + prog_w, 149], fill=(*palette["accent"], 255))

        if item["kind"] == "cover":
            cover_tag = clean_badge_text(item.get("cover_tag", ""), fallback="PSİKOLOJİ")
            draw_pill_badge(
                draw,
                cover_tag,
                x=84,
                y_center=322,
                font_size=30,
                font_kind="display",
                max_width=w - 168,
                bg_fill=(*palette["accent"], 255),
                text_color=(10, 10, 14, 255),
                with_dot=True,
                dot_color=(12, 12, 16, 255),
                min_height=64,
                radius=14,
            )
            title_toks = ensure_chunk_highlight(parse_highlight_tokens(item["cover_title"]))
            t_lines = wrap_tokens(draw, title_toks, f_title, w - 168)
            y = draw_highlighted_lines(
                draw, t_lines[:4], f_title, 420, 92, w, palette["accent"], align="left", x_left=84, stroke_width=4, shadow_offset=(4, 6)
            )
            y += 28
            draw.rectangle([84, y, 270, y + 7], fill=(*palette["accent"], 255))
            y += 46
            sub_toks = [(sw, False) for sw in item.get("cover_sub", "").replace("*", "").split()]
            s_lines = wrap_tokens(draw, sub_toks, f_body, w - 168)
            draw_highlighted_lines(
                draw, s_lines[:3], f_body, y, 56, w, palette["accent"], base_color=palette["muted"], align="left", x_left=84, stroke_width=2, shadow_offset=(2, 3)
            )
            draw.text((84, 1155), "KAYDIR VE İNCELE  >>>", font=load_font(34, "display"), fill=(*palette["accent"], 255))
        elif item["kind"] == "body":
            draw.rounded_rectangle(
                [66, 224, w - 66, 1120],
                radius=34,
                fill=(10, 10, 16, 178),
                outline=(*palette["accent"], 170),
                width=3,
            )
            draw.text((118, 276), f"ADIM 0{item['idx']}", font=load_font(36, "display"), fill=(*palette["accent"], 255))
            t_lines = wrap_tokens(draw, parse_highlight_tokens(item["title"]), f_title, w - 236)
            y = draw_highlighted_lines(
                draw, t_lines[:3], f_title, 344, 74, w, palette["accent"], align="left", x_left=118, stroke_width=3, shadow_offset=(3, 5)
            )
            y += 24
            draw.rectangle([118, y, 280, y + 6], fill=(*palette["accent"], 255))
            y += 44
            b_toks = ensure_chunk_highlight(parse_highlight_tokens(item["body"]))
            b_lines = wrap_tokens(draw, b_toks, f_body, w - 236)
            draw_highlighted_lines(
                draw, b_lines[:8], f_body, y, 58, w, palette["accent"], base_color=(232, 234, 242), align="left", x_left=118, stroke_width=2, shadow_offset=(2, 3)
            )
        else:
            draw.rounded_rectangle(
                [66, 280, w - 66, 1030],
                radius=34,
                fill=(10, 10, 16, 185),
                outline=(*palette["accent"], 230),
                width=4,
            )
            t_lines = wrap_tokens(draw, parse_highlight_tokens(item["title"]), f_title, w - 236)
            y = draw_highlighted_lines(
                draw, t_lines[:3], f_title, 370, 76, w, palette["accent"], base_color=palette["accent"], align="left", x_left=118, stroke_width=3, shadow_offset=(3, 5)
            )
            y += 28
            b_toks = ensure_chunk_highlight(parse_highlight_tokens(item["body"]))
            b_lines = wrap_tokens(draw, b_toks, f_body, w - 236)
            draw_highlighted_lines(
                draw, b_lines[:6], f_body, y, 58, w, palette["accent"], base_color=(244, 246, 250), align="left", x_left=118, stroke_width=2, shadow_offset=(2, 3)
            )
            draw.text((118, 890), "Bunu bir arkadaşına gönder ve sor.", font=load_font(34, "display"), fill=(*palette["muted"], 255))

        draw.text((84, 1242), f"@{IG_HANDLE}", font=load_font(28, "bold"), fill=(*palette["muted"], 235))
        foot_text = "Sonraki analiz için kaydet"
        foot_bbox = draw.textbbox((0, 0), foot_text, font=f_foot)
        draw.text((w - 84 - (foot_bbox[2] - foot_bbox[0]), 1246), foot_text, font=f_foot, fill=(170, 174, 188, 220))

        fname = f"slide_{n:02d}.jpg"
        img.convert("RGB").save(OUTPUT_DIR / fname, "JPEG", quality=92)
        files.append(fname)
    return files


def draw_hud_brackets(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    length: int,
    color: tuple[int, int, int, int],
    width: int = 5,
) -> None:
    x1, y1, x2, y2 = box
    draw.line([(x1, y1), (x1 + length, y1)], fill=color, width=width)
    draw.line([(x1, y1), (x1, y1 + length)], fill=color, width=width)
    draw.line([(x2 - length, y1), (x2, y1)], fill=color, width=width)
    draw.line([(x2, y1), (x2, y1 + length)], fill=color, width=width)
    draw.line([(x1, y2), (x1 + length, y2)], fill=color, width=width)
    draw.line([(x1, y2 - length), (x1, y2)], fill=color, width=width)
    draw.line([(x2 - length, y2), (x2, y2)], fill=color, width=width)
    draw.line([(x2, y2 - length), (x2, y2)], fill=color, width=width)


def render_reel_chunk_overlay(
    badge: str,
    episode: int,
    label: str,
    chunk_tokens: list[tuple[str, bool]],
    beat_idx: int,
    total_beats: int,
    palette: dict,
    out_png: Path,
    is_hero: bool = False,
) -> None:
    w, h = 1080, 1920
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))

    band = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    bdraw = ImageDraw.Draw(band, "RGBA")
    bdraw.rectangle([0, 480, w, 1340], fill=(4, 4, 8, 92))
    band = band.filter(ImageFilter.GaussianBlur(radius=75))
    img = Image.alpha_composite(img, band)
    draw = ImageDraw.Draw(img, "RGBA")

    # Ust ince ilerleme cubugu rayi
    draw.rounded_rectangle([0, 124, w, 134], radius=0, fill=(255, 255, 255, 58))

    # Sag ust: Dosya no (sayac kaldirildi, sol rozetle ayni hizada ortalandi)
    ep_text = f"DOSYA #{episode:02d}"
    f_ep = load_font(34, "display")
    eb = draw.textbbox((0, 0), ep_text, font=f_ep)
    ep_w, ep_h = eb[2] - eb[0], eb[3] - eb[1]
    ep_x = w - 68 - ep_w
    draw.text((ep_x - eb[0], 202 - ep_h / 2 - eb[1]), ep_text, font=f_ep, fill=(235, 238, 245, 240))

    # Sol ust rozet — metnin gercek genisligine gore tam saran dinamik kutu
    clean_badge = clean_badge_text(badge, fallback="GİZEM VAKASI")
    draw_pill_badge(
        draw,
        clean_badge,
        x=68,
        y_center=202,
        font_size=34,
        font_kind="display",
        max_width=max(260, ep_x - 68 - 28),
        bg_fill=(*palette["accent"], 248),
        text_color=(10, 10, 14, 255),
        with_dot=True,
        dot_color=(12, 12, 16, 255),
        pad_x=26,
        pad_y=14,
        min_height=64,
        radius=14,
    )

    # Merkez vizor kose cizgileri
    draw_hud_brackets(draw, (64, 540, w - 64, 1290), 46, (*palette["accent"], 195), width=5)

    # Bolum etiketi — ortalanmis ve metni tam saran kutu
    draw_pill_badge(
        draw,
        tr_upper(label),
        x=None,
        y_center=646,
        font_size=38,
        font_kind="display",
        max_width=w - 180,
        bg_fill=(0, 0, 0, 185),
        text_color=(*palette["accent"], 255),
        outline=(*palette["accent"], 215),
        outline_w=2,
        with_dot=False,
        pad_x=28,
        pad_y=13,
        min_height=62,
        radius=12,
        canvas_w=w,
        align="center",
    )

    # Buyuk kinetik altyazi
    chunk_text_len = sum(len(cw) for cw, _ in chunk_tokens)
    if is_hero:
        display_tokens = [(tr_upper(cw), hl) for cw, hl in chunk_tokens]
        font_size = 94 if chunk_text_len <= 24 else 82
        f_main = load_font(font_size, "display")
        line_step = int(font_size * 1.18)
    else:
        display_tokens = chunk_tokens
        font_size = 76 if chunk_text_len <= 26 else (66 if chunk_text_len <= 40 else 58)
        f_main = load_font(font_size, "bold")
        line_step = int(font_size * 1.24)

    lines = wrap_tokens(draw, display_tokens, f_main, w - 190)
    total_h = len(lines[:4]) * line_step
    y_start = 710 + max(0, (510 - total_h) // 2)
    y_end = draw_highlighted_lines(
        draw,
        lines[:4],
        f_main,
        y_start,
        line_step,
        w,
        palette["accent"],
        base_color=(252, 252, 255),
        align="center",
        stroke_width=6 if is_hero else 5,
        shadow_offset=(6, 8),
    )

    line_y = min(1245, y_end + 20)
    draw.rounded_rectangle([w // 2 - 70, line_y, w // 2 + 70, line_y + 7], radius=4, fill=(*palette["accent"], 235))

    dot_y = 1380
    gap = 36
    start_x = w // 2 - ((total_beats - 1) * gap) // 2
    for i in range(1, total_beats + 1):
        cx = start_x + (i - 1) * gap
        rad = 10 if i == beat_idx else 6
        col = (*palette["accent"], 255) if i <= beat_idx else (255, 255, 255, 90)
        draw.ellipse([cx - rad, dot_y - rad, cx + rad, dot_y + rad], fill=col)

    # Alt kullanici adi — kucuk harfle @zihindosyasi.ai
    handle_text = f"@{IG_HANDLE}"
    f_handle = load_font(32, "bold")
    hb = draw.textbbox((0, 0), handle_text, font=f_handle)
    hx = (w - (hb[2] - hb[0])) // 2 - hb[0]
    draw.text((hx + 3, 1443), handle_text, font=f_handle, fill=(0, 0, 0, 180))
    draw.text((hx, 1440), handle_text, font=f_handle, fill=(238, 240, 246, 240))

    img.save(out_png, "PNG")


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


async def _synth_beat_tts(text: str, out_path: Path) -> None:
    last_err = None
    for _ in range(2):
        try:
            try:
                comm = edge_tts.Communicate(text=text, voice=TTS_VOICE, rate=TTS_RATE, pitch=TTS_PITCH)
                await comm.save(str(out_path))
            except Exception:
                comm = edge_tts.Communicate(text=text, voice=TTS_VOICE, rate=TTS_RATE)
                await comm.save(str(out_path))
            if out_path.exists() and out_path.stat().st_size > 200:
                return
        except Exception as exc:
            last_err = exc
            await asyncio.sleep(1.5)
    raise RuntimeError(f"TTS uretilemedi: {last_err}")


async def synth_all_beats(texts: list[str], tmp_dir: Path) -> list[Path]:
    paths: list[Path] = []
    for i, text in enumerate(texts, start=1):
        mp3_path = tmp_dir / f"beat_{i:02d}.mp3"
        await _synth_beat_tts(clean_for_tts(text), mp3_path)
        paths.append(mp3_path)
    return paths


def trim_to_wav(mp3_path: Path, wav_path: Path) -> float:
    try:
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(mp3_path),
                "-af",
                "silenceremove=start_periods=1:start_silence=0.03:start_threshold=-42dB,"
                "areverse,"
                "silenceremove=start_periods=1:start_silence=0.06:start_threshold=-42dB,"
                "areverse,"
                "aresample=44100",
                "-ac", "2", "-c:a", "pcm_s16le",
                str(wav_path),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        dur = get_audio_duration(wav_path)
        if dur >= 0.35:
            return dur
    except Exception:
        pass
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(mp3_path),
            "-ar", "44100", "-ac", "2", "-c:a", "pcm_s16le",
            str(wav_path),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return max(0.4, get_audio_duration(wav_path))


def concat_beat_wavs(wav_paths: list[Path], gaps_s: list[float], out_wav: Path) -> tuple[list[float], list[float], float]:
    sr = 44100
    n_channels = 2
    sampwidth = 2
    beat_starts: list[float] = []
    beat_durs: list[float] = []
    cur_frames = 0

    with wave.open(str(out_wav), "wb") as out_f:
        out_f.setnchannels(n_channels)
        out_f.setsampwidth(sampwidth)
        out_f.setframerate(sr)

        for wp, gap_s in zip(wav_paths, gaps_s):
            beat_starts.append(cur_frames / sr)
            with wave.open(str(wp), "rb") as in_f:
                raw = in_f.readframes(in_f.getnframes())
                frames_read = in_f.getnframes()
            out_f.writeframes(raw)
            cur_frames += frames_read

            gap_frames = int(round(gap_s * sr))
            if gap_frames > 0:
                out_f.writeframes(b"\x00" * (gap_frames * n_channels * sampwidth))
                cur_frames += gap_frames

            beat_durs.append((frames_read + gap_frames) / sr)

    return beat_starts, beat_durs, cur_frames / sr


def build_sfx_bed_wav(total_dur: float, beat_starts: list[float], out_wav: Path) -> None:
    sr = 22050
    n_samples = int(round(total_dur * sr))
    buf = array.array("h", [0]) * n_samples
    hit_set = [int(round(t * sr)) for t in beat_starts]

    # Sabit ritimli hafif gerilim nabzi (sayac gibi hizlanmaz)
    pulse_positions: set[int] = set()
    t_cursor = 0.0
    while t_cursor < total_dur:
        pulse_positions.add(int(round(t_cursor * sr)))
        t_cursor += 0.58

    two_pi = 2.0 * math.pi
    for i in range(n_samples):
        t = i / sr
        lfo = 0.65 + 0.35 * math.sin(two_pi * 0.35 * t)
        drone = (
            0.052 * math.sin(two_pi * 55.0 * t)
            + 0.028 * math.sin(two_pi * 82.41 * t)
            + 0.015 * math.sin(two_pi * 110.0 * t)
        ) * lfo
        val = int(drone * 32767)
        buf[i] = 32767 if val > 32767 else (-32767 if val < -32767 else val)

    pulse_len = int(0.028 * sr)
    for pos in pulse_positions:
        end = min(n_samples, pos + pulse_len)
        for j in range(pos, end):
            dt = (j - pos) / sr
            env = math.exp(-dt * 150.0)
            sig = env * (0.045 * math.sin(two_pi * 920.0 * dt) + 0.025 * math.sin(two_pi * 1840.0 * dt))
            v = buf[j] + int(sig * 32767)
            buf[j] = 32767 if v > 32767 else (-32767 if v < -32767 else v)

    hit_len = int(0.42 * sr)
    for pos in hit_set:
        end = min(n_samples, pos + hit_len)
        phase = 0.0
        for j in range(pos, end):
            dt = (j - pos) / sr
            freq = 115.0 * math.exp(-dt * 4.2) + 34.0
            phase += two_pi * freq / sr
            env = math.exp(-dt * 7.5)
            v = buf[j] + int(0.24 * env * math.sin(phase) * 32767)
            buf[j] = 32767 if v > 32767 else (-32767 if v < -32767 else v)

    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(buf.tobytes())


def render_reels_video(data: dict, episode: int, palette: dict, out_mp4: Path, fmt: dict | None = None) -> str:
    tmp_dir = OUTPUT_DIR / "tmp_reels"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    decision_label = fmt["decision_label"] if fmt else "KARAR ANI"
    cta_label = fmt["cta_label"] if fmt else "SENİN KARARIN"

    segments: list[dict] = [{"label": "DİKKAT", "text": data["hook"], "hero": True}]
    for sc in data.get("scenes", [])[:5]:
        segments.append({"label": sc["label"], "text": sc["text"], "hero": False})
    if data.get("decision"):
        segments.append({"label": decision_label, "text": data["decision"], "hero": True})
    segments.append({"label": cta_label, "text": data["question_cta"], "hero": True})

    raw_mp3s = asyncio.run(synth_all_beats([s["text"] for s in segments], tmp_dir))
    trimmed_wavs: list[Path] = []
    gaps_s: list[float] = []
    for i, mp3 in enumerate(raw_mp3s, start=1):
        wav = tmp_dir / f"beat_{i:02d}.wav"
        trim_to_wav(mp3, wav)
        trimmed_wavs.append(wav)
        if i == 1:
            gaps_s.append(0.18)
        elif i == len(raw_mp3s):
            gaps_s.append(0.32)
        elif i == len(raw_mp3s) - 1:
            gaps_s.append(0.24)
        else:
            gaps_s.append(0.14)

    voice_wav = tmp_dir / "voice_full.wav"
    beat_starts, beat_durs, total_dur = concat_beat_wavs(trimmed_wavs, gaps_s, voice_wav)
    sfx_wav = tmp_dir / "sfx_bed.wav"
    build_sfx_bed_wav(total_dur, beat_starts, sfx_wav)

    print(f"[REELS] toplam sure={total_dur:.2f}s | sahne={len(segments)} | handle=@{IG_HANDLE}")

    badge = clean_badge_text(data.get("badge", ""), fallback=(fmt["badge_hint"] if fmt else "GİZEM VAKASI"))
    total_beats = len(segments)
    seg_videos: list[Path] = []
    chunk_global_idx = 0
    frame_cursor = 0

    for b_idx, (seg, b_start, b_dur) in enumerate(zip(segments, beat_starts, beat_durs), start=1):
        is_twist = b_idx in (1, total_beats - 1, total_beats)
        # Bolum icinde ayni gorsel motif korunur, sadece isik acisi yumusak degisir
        bg_img = draw_cinematic_bg(1200, 2133, palette, motif_idx=episode, glow_shift=b_idx, intensity=1.22 if is_twist else 1.0)
        bg_path = tmp_dir / f"bg_{b_idx:02d}.jpg"
        bg_img.save(bg_path, "JPEG", quality=92)

        tokens = parse_highlight_tokens(seg["text"])
        if not tokens:
            tokens = [("...", False)]
        max_w = 4 if seg["hero"] else 5
        chunks = split_tokens_into_chunks(tokens, max_words=max_w)
        weights = [max(4, sum(len(w) for w, _ in ch)) for ch in chunks]
        w_sum = sum(weights)

        sub_cursor = b_start
        for c_idx, (ch_tokens, wt) in enumerate(zip(chunks, weights)):
            chunk_global_idx += 1
            is_last_of_all = b_idx == total_beats and c_idx == len(chunks) - 1
            ch_dur = b_dur * (wt / w_sum)
            target_end_t = total_dur if is_last_of_all else (sub_cursor + ch_dur)
            target_end_frame = int(round(target_end_t * FPS))
            frames = max(18, target_end_frame - frame_cursor)
            actual_start_t = frame_cursor / FPS
            actual_dur = frames / FPS
            frame_cursor += frames
            sub_cursor = target_end_t

            overlay_path = tmp_dir / f"ov_{chunk_global_idx:02d}.png"
            render_reel_chunk_overlay(
                badge=badge,
                episode=episode,
                label=seg["label"],
                chunk_tokens=ch_tokens,
                beat_idx=b_idx,
                total_beats=total_beats,
                palette=palette,
                out_png=overlay_path,
                is_hero=seg["hero"],
            )

            cam = (chunk_global_idx - 1) % 4
            if cam == 0:
                z_expr, x_expr, y_expr = "min(1.0+0.0020*on,1.16)", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
            elif cam == 1:
                z_expr, x_expr, y_expr = "max(1.14-0.0018*on,1.0)", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
            elif cam == 2:
                z_expr, x_expr, y_expr = "1.10", f"(iw-iw/zoom)*on/max(1,{frames})", "ih/2-(ih/zoom/2)"
            else:
                z_expr, x_expr, y_expr = "1.10", f"(iw-iw/zoom)*(1-on/max(1,{frames}))", "ih/2-(ih/zoom/2)"

            flash_filter = (
                ",eq=brightness='0.18*max(0,1-t/0.12)':eval=frame"
                if c_idx == 0
                else ""
            )
            filter_complex = (
                f"[0:v]scale=1200:2133,"
                f"zoompan=z='{z_expr}':x='{x_expr}':y='{y_expr}':d={frames}:s=1080x1920:fps={FPS}"
                f"{flash_filter}[bg];"
                f"[1:v]format=rgba,fade=t=in:st=0:d=0.09:alpha=1[fg];"
                f"[bg][fg]overlay=0:0:eof_action=repeat[comp];"
                f"[2:v]format=rgba[bar];"
                f"[comp][bar]overlay=x='-1080+1080*(t+{actual_start_t:.3f})/{total_dur:.3f}':y=124:eof_action=repeat,"
                f"format=yuv420p[vout]"
            )

            seg_mp4 = tmp_dir / f"seg_{chunk_global_idx:03d}.mp4"
            subprocess.run(
                [
                    "ffmpeg", "-y",
                    "-i", str(bg_path),
                    "-loop", "1", "-framerate", str(FPS), "-i", str(overlay_path),
                    "-f", "lavfi", "-i", f"color=c=0x{palette['hex']}:s=1080x10:d={actual_dur + 0.5:.2f}:r={FPS}",
                    "-filter_complex", filter_complex,
                    "-map", "[vout]",
                    "-frames:v", str(frames),
                    "-r", str(FPS),
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
                    "-video_track_timescale", "15360",
                    "-an",
                    str(seg_mp4),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            seg_videos.append(seg_mp4)

    concat_txt = tmp_dir / "concat.txt"
    with concat_txt.open("w", encoding="utf-8") as f:
        for vp in seg_videos:
            f.write(f"file '{vp.name}'\n")

    silent_mp4 = tmp_dir / "silent.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(silent_mp4)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    subprocess.run(
        [
            "ffmpeg", "-y",
            "-i", str(silent_mp4),
            "-i", str(voice_wav),
            "-i", str(sfx_wav),
            "-filter_complex",
            "[1:a]aresample=44100,aformat=channel_layouts=stereo,volume=1.45,alimiter=limit=0.95[v];"
            "[2:a]aresample=44100,aformat=channel_layouts=stereo,volume=0.85[s];"
            "[v][s]amix=inputs=2:duration=first:normalize=0[aout]",
            "-map", "0:v", "-map", "[aout]",
            "-c:v", "copy", "-c:a", "aac", "-ar", "44100", "-ac", "2", "-b:a", "160k",
            "-movflags", "+faststart", "-shortest",
            str(out_mp4),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    shutil.rmtree(tmp_dir, ignore_errors=True)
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

    print(f"[GEN] {now_trt.isoformat()} | mode={mode} | episode=#{episode:02d} | model={GEMINI_MODEL} | handle=@{IG_HANDLE}")
    data, fmt = generate_content_json(mode, state, now_trt)

    files: list[str] = []
    caption = ""
    if mode == "STORY":
        render_story_image(data, episode, palette, OUTPUT_DIR / "story.jpg")
        files = ["story.jpg"]
    elif mode == "CAROUSEL":
        files = render_carousel_slides(data, episode, palette)
        caption = build_clean_caption(data)
    else:
        fname = render_reels_video(data, episode, palette, OUTPUT_DIR / "latest.mp4", fmt=fmt)
        files = [fname]
        caption = build_clean_caption(data)

    manifest = {
        "mode": mode,
        "episode": episode,
        "topic_key": data.get("topic_key", ""),
        "core_story": data.get("core_story", ""),
        "caption": caption,
        "files": files,
        "generated_at": now_trt.isoformat(),
    }
    with MANIFEST_PATH.open("w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    tags_preview = " ".join(re.findall(r"#\S+", caption))
    print(f"[GEN OK] files={files} | topic={manifest['topic_key']} | core_story={manifest['core_story']} | tags={tags_preview}")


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
