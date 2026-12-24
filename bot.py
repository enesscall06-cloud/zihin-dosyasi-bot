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
SCENARIOS_PATH = Path("scenarios.json")
MANIFEST_PATH = OUTPUT_DIR / "manifest.json"
RESAMPLE_LANCZOS = getattr(getattr(Image, "Resampling", Image), "LANCZOS")
RESAMPLE_BICUBIC = getattr(getattr(Image, "Resampling", Image), "BICUBIC")
RESAMPLE_NEAREST = getattr(getattr(Image, "Resampling", Image), "NEAREST")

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

TTS_PROFILES = [
    ("tr-TR-AhmetNeural", "+15%"),
    ("tr-TR-EmelNeural", "+13%"),
    ("tr-TR-AhmetNeural", "+19%"),
    ("tr-TR-EmelNeural", "+16%"),
]

PIXABAY_VIDEO_QUERIES = [
    "city night drive rain",
    "colorful ink water",
    "ocean waves aerial",
    "glowing sparks dark",
    "retro synthwave grid",
    "bright bokeh lights",
    "colorful smoke abstract",
    "aurora borealis night",
    "neon tunnel loop",
    "abstract liquid paint",
]

THEMES = [
    {
        "name": "cobalt", "bg1": (10, 20, 52), "bg2": (20, 46, 102),
        "panel": (12, 22, 52), "panel_border": (78, 156, 255),
        "accent": (255, 206, 0), "accent2": (0, 232, 255),
        "danger": (255, 62, 88), "ok": (0, 238, 146),
        "text": (255, 255, 255), "muted": (206, 222, 248), "grid_dot": (58, 98, 174),
    },
    {
        "name": "emerald", "bg1": (6, 32, 36), "bg2": (14, 68, 66),
        "panel": (8, 36, 40), "panel_border": (0, 240, 180),
        "accent": (255, 218, 10), "accent2": (0, 246, 204),
        "danger": (255, 76, 82), "ok": (46, 255, 152),
        "text": (255, 255, 255), "muted": (200, 236, 230), "grid_dot": (38, 122, 116),
    },
    {
        "name": "crimson", "bg1": (38, 10, 28), "bg2": (82, 20, 50),
        "panel": (42, 12, 32), "panel_border": (255, 92, 128),
        "accent": (255, 218, 12), "accent2": (255, 116, 146),
        "danger": (255, 56, 90), "ok": (0, 242, 154),
        "text": (255, 255, 255), "muted": (244, 214, 224), "grid_dot": (126, 46, 82),
    },
    {
        "name": "violet", "bg1": (22, 12, 52), "bg2": (54, 26, 108),
        "panel": (26, 14, 60), "panel_border": (186, 134, 255),
        "accent": (0, 245, 212), "accent2": (255, 162, 24),
        "danger": (255, 68, 108), "ok": (64, 255, 164),
        "text": (255, 255, 255), "muted": (224, 214, 248), "grid_dot": (92, 58, 162),
    },
    {
        "name": "sunset", "bg1": (36, 14, 34), "bg2": (96, 34, 28),
        "panel": (38, 16, 32), "panel_border": (255, 148, 62),
        "accent": (255, 224, 48), "accent2": (255, 102, 156),
        "danger": (255, 52, 82), "ok": (40, 246, 160),
        "text": (255, 255, 255), "muted": (248, 222, 206), "grid_dot": (132, 66, 56),
    },
    {
        "name": "ocean", "bg1": (6, 24, 42), "bg2": (12, 62, 92),
        "panel": (8, 28, 48), "panel_border": (56, 222, 255),
        "accent": (255, 198, 24), "accent2": (92, 255, 206),
        "danger": (255, 78, 102), "ok": (54, 250, 168),
        "text": (255, 255, 255), "muted": (200, 232, 248), "grid_dot": (38, 110, 146),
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
    "Grubun en zeki bildiği arkadaşına gönder, bakalım yakalayabilecek mi?",
    "Bunu ilk seferde bilen az çıkıyor. En yakın arkadaşına atıp kapışın!",
    "Senin cevabın ne? Kardeşine ya da arkadaşına yolla, iddiaya girin!",
    "Gözü keskin olduğunu iddia eden kişiye gönder, hodri meydan!",
    "Bunu gören ikiye bölünüyor. Senin arkadaş grubun ne diyecek?",
]

# ---------------- İÇERİK HAVUZLARI (TAMAMEN ÖZGÜN & ÇEŞİTLİ) ----------------

DETECTIVE_CASES = [
    {
        "id": "elevator_blackout",
        "title": "ELEKTRİK KESİNTİSİ",
        "setup": "Saat 03:00'te tüm şehirde elektrikler kesildi ve 05:00'e kadar gelmedi. Kasa tam 03:30'da boşaltıldı.",
        "suspects": [
            ("KEREM", "Salonda mum ışığında eski dergilere bakıyordum."),
            ("DENİZ", "Gürültüyü duyunca fenerle balkondan sokağı izledim."),
            ("MERT", "03:30'da asansöre binip lobiye indim, kimse yoktu."),
        ],
        "liar": 2,
        "proof": "Elektrik kesikken asansör çalışmaz!",
    },
    {
        "id": "rain_sunbath",
        "title": "SAĞANAK VAKASI",
        "setup": "Sabah 08:00'den beri dışarıda fırtına ve sağanak yağmur vardı. Evdeki saat 09:00'da çalındı.",
        "suspects": [
            ("AYLİN", "Mutfakta sıcak çorba yapıyordum, hiç çıkmadım."),
            ("EMRE", "08:45'te bahçede güneşte şezlonga uzanıp kitap okuyordum."),
            ("SEDA", "Üst katta ıslak çamaşırları kurutma odasına aldım."),
        ],
        "liar": 1,
        "proof": "Fırtına ve sağanak yağmurda bahçede güneşlenilmez!",
    },
    {
        "id": "page_45_46",
        "title": "KAYIP ZARF",
        "setup": "Mühürlü zarf kasa defterinin içindeydi ama sabah kayboldu. Üç kişi sorguya alındı.",
        "suspects": [
            ("TARIK", "Zarfı 45. ve 46. sayfanın tam arasına koydum, hâlâ oradaydı."),
            ("BURCU", "Odanın anahtarını dün akşam 18:00'de müdüre verdim."),
            ("ONUR", "Kamera ekranına baktım, koridordan kimse geçmedi."),
        ],
        "liar": 0,
        "proof": "45. ve 46. sayfalar aynı yaprağın ön ve arka yüzüdür, aralarına zarf konulamaz!",
    },
    {
        "id": "fresh_snow",
        "title": "KARDAN İZLER",
        "setup": "Dağ evindeki kasa 14:00'te soyuldu. Kapının önündeki taze karda tek bir ayak izi bile yoktu.",
        "suspects": [
            ("CAN", "13:45'te dışarıdan eve koşa koşa girip kapıyı kilitledim."),
            ("ECE", "Öğleden önce hiç dışarı çıkmadım, şöminenin yanındaydım."),
            ("BORA", "12:30'da mutfakta çay demliyordum, kimseyi görmedim."),
        ],
        "liar": 0,
        "proof": "Taze kar varken dışarıdan giren birinin kapı önünde ayak izi kalırdı!",
    },
    {
        "id": "new_moon_shadow",
        "title": "GALERİ HIRSIZI",
        "setup": "Tablo gece 01:00'de çalındı. O gece dolunay değil, zifiri karanlık yeni ay vardı.",
        "suspects": [
            ("LEVENT", "Kulübede el feneriyle giriş kapısını kontrol ettim."),
            ("NİSA", "Acil çıkışın kilidine baktım, içeriden sağlamdı."),
            ("HALİL", "Parlak ay ışığında heykelin arkasında gölge gördüm."),
        ],
        "liar": 2,
        "proof": "Zifiri karanlık yeni ay gecesinde parlak ay ışığı olmaz!",
    },
    {
        "id": "feb_31",
        "title": "OTEL REZERVASYONU",
        "setup": "Resepsiyon kasasındaki zarf gece kayboldu. Sabah üç görevlinin ifadesi alındı.",
        "suspects": [
            ("SELİN", "Teras kattaki saksıları suluyordum, lobiye inmedim."),
            ("KADİR", "31 Şubat tarihli oda kayıtlarını düzenliyordum."),
            ("ARDA", "402 numaralı odanın damlatan musluğunu sıktım."),
        ],
        "liar": 1,
        "proof": "Şubat ayı hiçbir zaman 31 çekmez!",
    },
    {
        "id": "dry_bicycle",
        "title": "KAFE SOYGUNU",
        "setup": "Kasadaki para 14:30'da alındı. Sabah 10:00'dan beri dışarıda aralıksız yağmur yağıyor.",
        "suspects": [
            ("MELİS", "Tezgâhın altına düşen peçeteleri temizliyordum."),
            ("FURKAN", "Depoya inip yeni süt kolilerini yukarı taşıdım."),
            ("YALIN", "14:25'te bisikletimi dışarı kilitledim, selesi bile kupkuruydu."),
        ],
        "liar": 2,
        "proof": "Saatlerdir yağan yağmurun altında bisiklet selesi kupkuru kalmaz!",
    },
    {
        "id": "tinted_window",
        "title": "SAATÇİ VAKASI",
        "setup": "Altın saat 16:00'da çalındı. Dükkânın bütün camları içeriden kapkara filmle kapatılmıştı.",
        "suspects": [
            ("İREM", "Camdan dışarı baktım, kırmızı bir kamyonet kaçıyordu."),
            ("OZAN", "Kasanın yanında günlük fişleri dosyaya yerleştiriyordum."),
            ("YİĞİT", "Arka depoda boş saat kutularını üst üste dizdim."),
        ],
        "liar": 0,
        "proof": "İçeriden kapkara filmle kapatılmış camdan dışarısı görülmez!",
    },
    {
        "id": "airplane_mode",
        "title": "KAYIP TELEFON",
        "setup": "Kafedeki telefon 12:10'da çalındı. Sahibi cihazın 15 dakikadır uçak modunda olduğundan emindi.",
        "suspects": [
            ("TUĞÇE", "Masada oturup kahve menüsünü inceliyordum."),
            ("BERK", "Az önce telefonu çaldı, ekranda 'Annem' yazıyordu."),
            ("PELİN", "Siparişim gelince kalkıp lavaboya gittim."),
        ],
        "liar": 1,
        "proof": "Uçak modundaki telefona normal arama düşmez!",
    },
    {
        "id": "silent_bell",
        "title": "ÇALINTI SINAV",
        "setup": "Öğretmenler odasından cevaplar 19:00'da alındı. Okulun zili her gün 18:00'de kapatılıyor.",
        "suspects": [
            ("RÜYA", "18:30'da spor salonunda çantamı toplayıp çıktım."),
            ("KAAN", "18:15'te panoya kulüp afişini yapıştırdım."),
            ("CANSU", "Tam 19:00 zilini duyunca sınıftan fırlayıp eve koştum."),
        ],
        "liar": 2,
        "proof": "18:00'de kapatılan zil sistemi 19:00'da çalmaz!",
    },
    {
        "id": "morning_sunset",
        "title": "KIRIK VAZO",
        "setup": "Antika vazo sabah 07:00'de kırıldı. Mutfaktaki tek pencere doğuya bakıyor.",
        "suspects": [
            ("DİDEM", "Pencere önündeydim, batan güneş doğrudan gözümü aldı."),
            ("SAMET", "Tezgâhta çay suyu kaynatıp bardakları dizdim."),
            ("ALİ", "Koridordaki dolaptan elektrik süpürgesini arıyordum."),
        ],
        "liar": 0,
        "proof": "Sabah 07:00'de doğuya bakan pencerede güneş batmaz, doğar!",
    },
    {
        "id": "empty_pool",
        "title": "KUPA HIRSIZI",
        "setup": "Spor kulübünün kupası çalındı. O gün bakım yüzünden havuzun tüm suyu tamamen boşaltılmıştı.",
        "suspects": [
            ("SİBEL", "Soyunma odasında ıslak havluları sepete attım."),
            ("TOLGA", "1 numaralı kulvarda su altında nefes tutma çalışıyordum."),
            ("MİNE", "Tribünde oturup maç listesini kontrol ettim."),
        ],
        "liar": 1,
        "proof": "Suyu tamamen boşaltılmış havuzda su altında yüzülmez!",
    },
]

RIDDLES = [
    {"id": "race_2nd", "q": "Koşu yarışında 2. sıradaki kişiyi geçersen kaçıncı sıraya yerleşirsin?", "opts": ["1. sıra", "2. sıra", "3. sıra", "Sonuncu"], "ans": 1, "why": "2. sıradakini geçince onun yerini alırsın!"},
    {"id": "days_28", "q": "Yılın hangi ayında 28 gün vardır?", "opts": ["Sadece Şubat", "Ocak", "Hepsinde", "Aralık"], "ans": 2, "why": "Yılın bütün aylarında en az 28 gün vardır!"},
    {"id": "sheep_17", "q": "Bir çiftçinin 17 koyunu var. 9'u hariç hepsi kaçtı. Kaç koyun kaldı?", "opts": ["8 koyun", "9 koyun", "0 koyun", "10 koyun"], "ans": 1, "why": "'9'u hariç' demek, geride 9 koyun kaldı demek!"},
    {"id": "single_match", "q": "Karanlık odada tek kibritin var. Mum, gaz lambası ve sobadan ilk hangisini yakarsın?", "opts": ["Mumu", "Gaz lambasını", "Sobayı", "Kibriti"], "ans": 3, "why": "Önce kibriti yakmadan diğerlerini yakamazsın!"},
    {"id": "iron_cotton", "q": "1 kilo demir mi daha ağırdır, yoksa 1 kilo pamuk mu?", "opts": ["Demir", "Pamuk", "İkisi eşittir", "Hacmine göre"], "ans": 2, "why": "İkisi de 1 kilodur, ağırlıkları eşittir!"},
    {"id": "rooster_egg", "q": "Bir horoz dik çatının tam ortasına yumurtladı. Yumurta hangi yöne yuvarlanır?", "opts": ["Sağa", "Sola", "Dümdüz aşağı", "Hiçbir yöne"], "ans": 3, "why": "Horoz yumurtlamaz!"},
    {"id": "broken_egg", "q": "Sadece kırıldığında gerçekten işe yarayan şey nedir?", "opts": ["Ayna", "Yumurta", "Tabak", "Saat"], "ans": 1, "why": "Yumurtayı kullanmak için kırmak gerekir!"},
    {"id": "always_forward", "q": "Durmadan ileri gider ama bir milim bile yerinden kıpırdamaz. Nedir?", "opts": ["Tren", "Gölge", "Zaman", "Rüzgâr"], "ans": 2, "why": "Zaman hep ileri akar ama yerinde durur!"},
    {"id": "aleyna_dad", "q": "Aleyna'nın babasının 4 kızı var: Ada, Aslı, Aylin... Dördüncü kızın adı ne?", "opts": ["Ayşe", "Azra", "Aleyna", "Arzu"], "ans": 2, "why": "Cümlenin başında zaten Aleyna yazıyor!"},
    {"id": "sum_4100", "q": "1000'e 40, bir 1000 daha, 30, bir 1000 daha, 20, bir 1000 daha ve 10 ekle. Toplam kaç?", "opts": ["5000", "4100", "4010", "5100"], "ans": 1, "why": "4090 + 10 = 4100 eder! Acele eden 5000 der!"},
    {"id": "electric_train", "q": "Elektrikli tren güneye gidiyor, rüzgâr batıdan esiyor. Dumanı ne tarafa gider?", "opts": ["Doğuya", "Batıya", "Kuzeye", "Dumanı çıkmaz"], "ans": 3, "why": "Elektrikli trenin dumanı olmaz!"},
    {"id": "two_apples", "q": "Masada 3 elma var. Sen 2 tanesini alıp cebine koydun. Elinde kaç elma var?", "opts": ["1 elma", "2 elma", "3 elma", "0 elma"], "ans": 1, "why": "2 tanesini alan sensin, elinde 2 elma var!"},
    {"id": "your_name", "q": "Senin olan ama senden çok başkalarının kullandığı şey nedir?", "opts": ["Telefonun", "Adın", "Ayakkabın", "Cüzdanın"], "ans": 1, "why": "Adını en çok başkaları söyler!"},
    {"id": "stick_ends", "q": "Bir sopanın 2 ucu vardır. Tam ortasından kırarsan toplam kaç uç olur?", "opts": ["2 uç", "3 uç", "4 uç", "6 uç"], "ans": 2, "why": "Ortadan kırılınca 2 sopa × 2 uç = 4 uç olur!"},
    {"id": "machines_5", "q": "5 makine 5 dakikada 5 ürün üretiyor. 100 makine 100 ürünü kaç dakikada üretir?", "opts": ["100 dakika", "5 dakika", "20 dakika", "1 dakika"], "ans": 1, "why": "Her makine 1 ürünü yine 5 dakikada üretir!"},
    {"id": "silence_word", "q": "Adını söyler söylemez ortadan kaybolan şey nedir?", "opts": ["Sır", "Sessizlik", "Karanlık", "Rüya"], "ans": 1, "why": "Sessizliği söylediğin an bozulur!"},
]

DILEMMAS = [
    {"id": "sleep_fat", "title": "TEK HAKKIN OLSA?", "a": "Ömür boyu hiç uykuya ihtiyaç duymamak", "b": "Ne yersen ye hiç kilo almamak"},
    {"id": "time_jump", "title": "ZAMAN MAKİNESİ", "a": "10 yıl ileri gidip her şeyi görüp dönmek", "b": "10 yıl geri gidip 1 hatanı düzeltmek"},
    {"id": "mind_read", "title": "GİZLİ GÜÇ", "a": "Herkesin aklını okuyabilmek", "b": "Kimsenin sana asla yalan söyleyememesi"},
    {"id": "money_travel", "title": "PARA MI ÖZGÜRLÜK MÜ?", "a": "Sınırsız para ama şehrinden çıkamamak", "b": "Normal gelir ama tüm uçak ve oteller bedava"},
    {"id": "tea_music", "title": "BİRİ GİDECEK!", "a": "Bir daha asla çay ve kahve içememek", "b": "Bir daha asla müzik dinleyememek"},
    {"id": "lang_sport", "title": "HANGİ YETENEK?", "a": "Dünyadaki tüm dilleri anında konuşabilmek", "b": "Bütün sporları şampiyon gibi yapabilmek"},
    {"id": "alone_crowd", "title": "1 YIL SÜRECEK!", "a": "Sakin bir evde tek başına 1 yıl", "b": "Sevdiğin 10 kişiyle aynı evde 1 yıl"},
    {"id": "cash_monthly", "title": "HANGİSİ DAHA AKILLICA?", "a": "Bugün tek seferde dev bir toplu para", "b": "Ömür boyu her ay artan düzenli gelir"},
    {"id": "social_secret", "title": "CESARETİN VAR MI?", "a": "2 yıl boyunca sosyal medyayı tamamen silmek", "b": "Tüm eski sohbetlerinin herkese açılması"},
    {"id": "teleport_invis", "title": "SÜPER GÜÇ DÜELLOSU", "a": "Daha önce gittiğin her yere ışınlanmak", "b": "Günde 10 dakika tamamen görünmez olmak"},
    {"id": "happy_famous", "title": "NASIL BİR HAYAT?", "a": "Çok mutlu ama kimsenin tanımadığı biri olmak", "b": "Zorlu hayat ama tarihe adını yazdırmak"},
    {"id": "food_rule", "title": "MUTFAK CEZASI", "a": "Yemeklerin hep tuzsuz ve sossuz olması", "b": "Ömür boyu sadece seçtiğin 3 yemeği yemek"},
    {"id": "secrets_trade", "title": "HANGİ SIR?", "a": "En yakın arkadaşının en büyük sırrını bilmek", "b": "Kendi hiçbir sırrının asla ortaya çıkmaması"},
    {"id": "winter_summer", "title": "MEVSİM KİLİDİ", "a": "Hayat boyu hep serin sonbahar/kış yaşamak", "b": "Hayat boyu hep güneşli yaz yaşamak"},
]

PHOTO_TOPICS = [
    ("tiger", "KAPLAN", ["KAPLAN", "ASLAN", "ÇİTA", "LEOPAR"]),
    ("strawberry", "ÇİLEK", ["ÇİLEK", "AHUDUDU", "KİRAZ", "NAR"]),
    ("pizza", "PİZZA", ["PİZZA", "LAHMACUN", "PİDE", "BÖREK"]),
    ("lighthouse", "DENİZ FENERİ", ["DENİZ FENERİ", "SAAT KULESİ", "YEL DEĞİRMENİ", "MİNARE"]),
    ("pineapple", "ANANAS", ["ANANAS", "MANGO", "KAVUN", "HİNDİSTAN CEVİZİ"]),
    ("penguin", "PENGUEN", ["PENGUEN", "MARTI", "FLAMİNGO", "PELİKAN"]),
    ("guitar", "GİTAR", ["GİTAR", "KEMAN", "BAĞLAMA", "UD"]),
    ("butterfly", "KELEBEK", ["KELEBEK", "YUSUFÇUK", "ARI", "UĞUR BÖCEĞİ"]),
    ("sunflower", "AYÇİÇEĞİ", ["AYÇİÇEĞİ", "PAPATYA", "LALE", "GÜL"]),
    ("honeycomb", "BAL PETEĞİ", ["BAL PETEĞİ", "MERCAN", "SÜNGER", "KARPİT"]),
    ("watermelon", "KARPUZ", ["KARPUZ", "KAVUN", "EJDER MEYVESİ", "DOMATES"]),
    ("owl", "BAYKUŞ", ["BAYKUŞ", "KARTAL", "ŞAHİN", "KARGA"]),
    ("flamingo", "FLAMİNGO", ["FLAMİNGO", "KUĞU", "LELEK", "PENGUEN"]),
    ("avocado", "AVOKADO", ["AVOKADO", "KİVİ", "ARMUT", "MİSKET LİMONU"]),
    ("violin", "KEMAN", ["KEMAN", "GİTAR", "ÇELLO", "PİYANO"]),
    ("cactus", "KAKTÜS", ["KAKTÜS", "ALOE VERA", "ÇAM AĞACI", "BAMBU"]),
    ("peacock", "TAVUS KUŞU", ["TAVUS KUŞU", "PAPAGAN", "FLAMİNGO", "HİNDİ"]),
    ("hedgehog", "KİRPİ", ["KİRPİ", "SİNCAP", "KÖSTEBEK", "TAVŞAN"]),
    ("tulip", "LALE", ["LALE", "GÜL", "ORKİDE", "ZAMBAK"]),
    ("croissant", "KRUVASAN", ["KRUVASAN", "SİMİT", "POĞAÇA", "AÇMA"]),
    ("hot air balloon", "SICAK HAVA BALONU", ["SICAK HAVA BALONU", "PARAŞÜT", "ZEPLİN", "UÇURTMA"]),
    ("broccoli", "BROKOLİ", ["BROKOLİ", "KARNABAHAR", "ISPANAK", "KUŞKONMAZ"]),
    ("sushi", "SUŞİ", ["SUŞİ", "MANTI", "BÖREK", "RAMEN"]),
    ("coffee beans", "KAHVE ÇEKİRDEĞİ", ["KAHVE ÇEKİRDEĞİ", "FINDIK", "BADEM", "ZEYTİN"]),
    ("vintage camera", "FOTOĞRAF MAKİNESİ", ["FOTOĞRAF MAKİNESİ", "DÜRBÜN", "RADYO", "PROJEKTÖR"]),
    ("chess", "SATRANÇ", ["SATRANÇ", "DAMA", "TAVLA", "DOMİNO"]),
    ("octopus", "AHTAPOT", ["AHTAPOT", "DENİZANASI", "KALAMAR", "YILDIZ BALIĞI"]),
    ("donut", "DONUT", ["DONUT", "SİMİT", "CUPCAKE", "MAKARON"]),
    ("eiffel tower", "EYFEL KULESİ", ["EYFEL KULESİ", "GALATA KULESİ", "PİSA KULESİ", "BİG BEN"]),
    ("soccer ball", "FUTBOL TOPU", ["FUTBOL TOPU", "BASKETBOL TOPU", "VOLEYBOL TOPU", "TENİS TOPU"]),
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
        "used_photo_ids": [],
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


def load_custom_scenarios() -> dict:
    """Opsiyonel scenarios.json dosyasından ekstra Türkçe vakalar/bilmeceler/ikilemler yükler."""
    out = {"detective": list(DETECTIVE_CASES), "riddle": list(RIDDLES), "dilemma": list(DILEMMAS)}
    if not SCENARIOS_PATH.exists():
        return out
    try:
        extra = json.loads(SCENARIOS_PATH.read_text(encoding="utf-8"))
        if isinstance(extra, dict):
            for k in ("detective", "riddle", "dilemma"):
                if isinstance(extra.get(k), list):
                    out[k].extend([x for x in extra[k] if isinstance(x, dict)])
    except Exception as exc:
        print(f"[WARN] scenarios.json okunamadı: {exc}")
    return out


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


# ---------------- FONT VE ÇOK SATIRLI METİN YÖNETİMİ ----------------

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
    key = (kind, max(10, int(size)))
    if key not in FONT_OBJ_CACHE:
        FONT_OBJ_CACHE[key] = ImageFont.truetype(find_font(kind), size=key[1])
    return FONT_OBJ_CACHE[key]


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    words = text.split()
    if not words:
        return [""]
    lines: list[str] = []
    cur = words[0]
    for w in words[1:]:
        test = f"{cur} {w}"
        bw = draw.textbbox((0, 0), test, font=font)[2]
        if bw <= max_width:
            cur = test
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def draw_wrapped_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    box: tuple[int, int, int, int],
    font_size: int,
    font_kind: str,
    fill: tuple,
    align: str = "center",
    line_gap: float = 1.24,
    stroke_w: int = 0,
    stroke_fill: tuple = (6, 8, 18),
    shadow: tuple[int, int] | None = None,
) -> int:
    x1, y1, x2, y2 = box
    mw, mh = max(40, x2 - x1), max(30, y2 - y1)
    cur = font_size
    lines: list[str] = [text]
    font = load_font(cur, font_kind)
    step_h = cur * line_gap
    while cur >= 18:
        font = load_font(cur, font_kind)
        lines = wrap_text(draw, text, font, mw)
        ascent = draw.textbbox((0, 0), "AgŞİğÖçÜ", font=font)
        line_h = max(1, ascent[3] - ascent[1])
        step_h = line_h * line_gap
        total_h = line_h + step_h * (len(lines) - 1)
        too_wide = any((draw.textbbox((0, 0), ln, font=font)[2] - draw.textbbox((0, 0), ln, font=font)[0]) > mw for ln in lines)
        if total_h <= mh and not too_wide:
            break
        cur -= 2
    ascent = draw.textbbox((0, 0), "AgŞİğÖçÜ", font=font)
    line_h = max(1, ascent[3] - ascent[1])
    total_h = line_h + step_h * (len(lines) - 1)
    cy = y1 + (mh - total_h) / 2 - ascent[1]
    fg = _rgba(fill, 255) if len(fill) == 3 else fill
    sf = _rgba(stroke_fill, 240) if len(stroke_fill) == 3 else stroke_fill
    for ln in lines:
        bb = draw.textbbox((0, 0), ln, font=font)
        lw = bb[2] - bb[0]
        if align == "center":
            lx = x1 + (mw - lw) / 2 - bb[0]
        else:
            lx = x1 - bb[0]
        if shadow:
            draw.text((lx + shadow[0], cy + shadow[1]), ln, font=font, fill=(0, 0, 0, 190), stroke_width=stroke_w, stroke_fill=(0, 0, 0, 160))
        draw.text((lx, cy), ln, font=font, fill=fg, stroke_width=stroke_w, stroke_fill=sf)
        cy += step_h
    return cur


# ---------------- PİXABAY VİDEO + GERÇEK FOTOĞRAF API ----------------

def probe_video_ok(path: Path) -> bool:
    if not path.exists() or path.stat().st_size < 50_000:
        return False
    try:
        out = subprocess.check_output(
            ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0:s=x", str(path)],
            text=True, timeout=15,
        ).strip()
        return "x" in out
    except Exception:
        return False


def _pick_pixabay_stream(videos: dict, prefer_vertical: bool = True) -> dict | None:
    candidates = []
    for key in ("large", "medium", "small", "tiny"):
        info = videos.get(key)
        if not isinstance(info, dict) or not info.get("url"):
            continue
        vw, vh = int(info.get("width") or 0), int(info.get("height") or 0)
        if max(vw, vh) < 480 or (prefer_vertical and vh <= vw):
            continue
        candidates.append((vw * vh, info))
    if not candidates:
        return None
    ideal = [c for c in candidates if c[0] <= 2_600_000]
    chosen = max(ideal, key=lambda x: x[0]) if ideal else min(candidates, key=lambda x: x[0])
    return chosen[1]


def fetch_pixabay_video(state: dict, out_path: Path) -> tuple[Path | None, str, int]:
    if not PIXABAY_API_KEY:
        return None, "", int(state.get("query_idx", 0))
    used_ids = {str(x) for x in state.get("used_video_ids", [])}
    q_idx = int(state.get("query_idx", 0))
    n_q = len(PIXABAY_VIDEO_QUERIES)
    for offset in range(min(5, n_q)):
        cur_idx = (q_idx + offset) % n_q
        query = PIXABAY_VIDEO_QUERIES[cur_idx]
        try:
            resp = requests.get(
                "https://pixabay.com/api/videos/",
                params={"key": PIXABAY_API_KEY, "q": query, "video_type": "all", "per_page": 25, "safesearch": "true"},
                timeout=20,
            )
            if resp.status_code != 200:
                continue
            hits = resp.json().get("hits") or []
        except Exception:
            continue
        ordered = []
        for pv in (True, False):
            for hit in hits:
                vid, dur = str(hit.get("id", "")), int(hit.get("duration") or 0)
                if not vid or vid in used_ids or dur < 5:
                    continue
                st = _pick_pixabay_stream(hit.get("videos") or {}, prefer_vertical=pv)
                if st:
                    ordered.append((vid, st["url"]))
            if ordered:
                break
        for vid, vurl in ordered[:3]:
            try:
                with requests.get(vurl, stream=True, timeout=45) as dr:
                    if dr.status_code != 200:
                        continue
                    with out_path.open("wb") as fp:
                        for chunk in dr.iter_content(chunk_size=128 * 1024):
                            if chunk:
                                fp.write(chunk)
                if probe_video_ok(out_path):
                    print(f"[VIDEO OK] Pixabay id={vid} | q='{query}'")
                    return out_path, vid, (cur_idx + 1) % n_q
                out_path.unlink(missing_ok=True)
            except Exception:
                out_path.unlink(missing_ok=True)
    return None, "", (q_idx + 1) % n_q


def fetch_pixabay_photo(query: str, state: dict, out_path: Path) -> tuple[Image.Image | None, str]:
    if not PIXABAY_API_KEY:
        return None, ""
    used = {str(x) for x in state.get("used_photo_ids", [])}
    try:
        resp = requests.get(
            "https://pixabay.com/api/",
            params={"key": PIXABAY_API_KEY, "q": query, "image_type": "photo", "safesearch": "true", "per_page": 25},
            timeout=20,
        )
        if resp.status_code != 200:
            print(f"[WARN] Pixabay Photo HTTP {resp.status_code} ({query})")
            return None, ""
        hits = resp.json().get("hits") or []
    except Exception as exc:
        print(f"[WARN] Pixabay Photo hata ({query}): {exc}")
        return None, ""

    candidates = []
    for h in hits:
        pid = str(h.get("id", ""))
        iw, ih = int(h.get("imageWidth") or 0), int(h.get("imageHeight") or 0)
        if not pid or pid in used or min(iw, ih) < 400:
            continue
        ratio = max(iw, ih) / max(1, min(iw, ih))
        if ratio > 2.0:
            continue
        url = h.get("largeImageURL") or h.get("webformatURL")
        if url:
            candidates.append((pid, url))

    for pid, url in candidates[:4]:
        try:
            r = requests.get(url, timeout=30)
            if r.status_code != 200 or len(r.content) < 15_000:
                continue
            out_path.write_bytes(r.content)
            im = Image.open(out_path).convert("RGB")
            print(f"[PHOTO OK] Pixabay id={pid} | q='{query}' | {im.size}")
            return im, pid
        except Exception as exc:
            print(f"[WARN] Photo indirilemedi ({pid}): {exc}")
    return None, ""


def _region_variance(im: Image.Image) -> float:
    sm = im.resize((36, 36))
    px = list(sm.getdata())
    n = max(1, len(px))
    mr = sum(p[0] for p in px) / n
    mg = sum(p[1] for p in px) / n
    mb = sum(p[2] for p in px) / n
    return sum((p[0] - mr) ** 2 + (p[1] - mg) ** 2 + (p[2] - mb) ** 2 for p in px) / n


def prepare_zoom_square(photo: Image.Image, target_size: int = 880) -> tuple[Image.Image, tuple[float, float]]:
    pw, ph = photo.size
    side = min(pw, ph)
    if pw >= ph:
        max_off = pw - side
        cands = [photo.crop((int(max_off * f), 0, int(max_off * f) + side, side)) for f in (0.5, 0.25, 0.75)]
    else:
        max_off = ph - side
        cands = [photo.crop((0, int(max_off * f), side, int(max_off * f) + side)) for f in (0.5, 0.25, 0.75)]
    sq = max(cands, key=_region_variance).resize((target_size, target_size), RESAMPLE_LANCZOS)
    sq = ImageEnhance.Contrast(sq).enhance(1.06)
    sq = ImageEnhance.Color(sq).enhance(1.08)

    best_xy, best_sc = (0.5, 0.5), -1.0
    r = int(target_size * 0.17)
    for fx in (0.35, 0.5, 0.65):
        for fy in (0.35, 0.5, 0.65):
            cx, cy = int(target_size * fx), int(target_size * fy)
            patch = sq.crop((max(0, cx - r), max(0, cy - r), min(target_size, cx + r), min(target_size, cy + r)))
            sc = _region_variance(patch)
            if sc > best_sc:
                best_sc = sc
                best_xy = (fx, fy)
    return sq, best_xy


def make_zoom_view(sq: Image.Image, focus_xy: tuple[float, float], p: float, out_size: int = 880) -> Image.Image:
    p = max(0.0, min(1.0, p))
    ep = ease_in_out_cubic(p)
    side = sq.width
    crop_sz = max(int(side * 0.28), int(round(side * (0.28 + 0.72 * ep))))
    cx, cy = side * focus_xy[0], side * focus_xy[1]
    x1 = int(round(cx - crop_sz / 2))
    y1 = int(round(cy - crop_sz / 2))
    x1 = max(0, min(side - crop_sz, x1))
    y1 = max(0, min(side - crop_sz, y1))
    cropped = sq.crop((x1, y1, x1 + crop_sz, y1 + crop_sz))
    if p < 0.88:
        blocks = max(18, int(20 + 185 * (p ** 1.65)))
        tiny = cropped.resize((blocks, blocks), RESAMPLE_LANCZOS)
        return tiny.resize((out_size, out_size), RESAMPLE_NEAREST)
    return cropped.resize((out_size, out_size), RESAMPLE_LANCZOS)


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
        return None, ""
    recent = set(state.get("used_local_assets", [])[-max(0, len(candidates) - 1):])
    fresh = [p for p in candidates if p.name not in recent] or candidates
    chosen = fresh[0]
    shutil.copy2(chosen, out_path)
    if probe_video_ok(out_path):
        return out_path, chosen.name
    out_path.unlink(missing_ok=True)
    return None, ""


def extract_bg_frame(video_path: Path, out_jpg: Path) -> Image.Image | None:
    for ss in ("1.0", "0.2"):
        try:
            subprocess.run(
                ["ffmpeg", "-y", "-ss", ss, "-i", str(video_path), "-frames:v", "1",
                 "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1", "-q:v", "2", str(out_jpg)],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            if out_jpg.exists() and out_jpg.stat().st_size > 10_000:
                img = Image.open(out_jpg).convert("RGB")
                img = ImageEnhance.Brightness(img).enhance(0.70)
                return ImageEnhance.Color(img).enhance(1.15)
        except Exception:
            continue
    return None


# ---------------- TEMEL ÇİZİM & HAREKET ----------------

def ease_in_out_cubic(p: float) -> float:
    p = max(0.0, min(1.0, p))
    return 4 * p * p * p if p < 0.5 else 1 - pow(-2 * p + 2, 3) / 2


def ease_out_back(p: float) -> float:
    p = max(0.0, min(1.0, p))
    c1 = 1.70158
    return 1 + (c1 + 1) * pow(p - 1, 3) + c1 * pow(p - 1, 2)


def _safe_theme(theme):
    if not isinstance(theme, dict):
        return theme
    out = dict(THEMES[0])
    out.update(theme)
    if theme.get('accent2') is None:
        out['accent2'] = out['accent']
    if theme.get('panel_border') is None:
        out['panel_border'] = out['accent']
    if theme.get('grid_dot') is None:
        out['grid_dot'] = _blend_rgb(out['bg2'], out['accent'], 0.25)
    return out


def draw_sharp_bg(theme: dict) -> Image.Image:
    theme = _safe_theme(theme)
    c1, c2 = theme["bg1"], theme["bg2"]
    img = Image.new("RGB", (W, H), c1)
    draw = ImageDraw.Draw(img)
    for y in range(0, H, 3):
        draw.rectangle([0, y, W, y + 3], fill=_blend_rgb(c1, c2, y / max(1, H - 1)))
    dot_col = theme["grid_dot"]
    for gy in range(44, H, 68):
        for gx in range(36, W, 68):
            draw.ellipse([gx - 2, gy - 2, gx + 2, gy + 2], fill=dot_col)
    ac, ac2 = theme["accent"], theme["accent2"]
    draw.line([(0, 290), (350, 0)], fill=ac, width=5)
    draw.line([(W - 370, H), (W, H - 300)], fill=ac2, width=5)
    return img


def draw_ambient_particles(draw: ImageDraw.ImageDraw, ac1: tuple, ac2: tuple, t_s: float) -> None:
    for i in range(10):
        px = (i * 119 + 70 + 34 * math.sin(t_s * 1.1 + i * 1.7)) % W
        py = H - ((t_s * (46 + (i % 4) * 18) + i * 195) % H)
        r = 3 + (i % 3) * 2
        draw.ellipse([px - r, py - r, px + r, py + r], fill=_rgba(ac1 if i % 2 == 0 else ac2, 68 + (i % 3) * 18))


def new_frame_canvas(theme: dict, use_video_bg: bool, t_s: float = 0.0) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    theme = _safe_theme(theme)
    if use_video_bg:
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    else:
        img = draw_sharp_bg(theme).convert("RGBA")
    d = ImageDraw.Draw(img, "RGBA")
    draw_ambient_particles(d, theme["accent"], theme["accent2"], t_s)
    return img, d


def new_static_canvas(theme: dict, bg_frame: Image.Image | None) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    theme = _safe_theme(theme)
    if bg_frame is not None:
        img = bg_frame.convert("RGBA")
        img = Image.alpha_composite(img, Image.new("RGBA", (W, H), (8, 12, 24, 92)))
    else:
        img = draw_sharp_bg(theme).convert("RGBA")
    return img, ImageDraw.Draw(img, "RGBA")


def draw_frame_corners(draw: ImageDraw.ImageDraw, color: tuple) -> None:
    margin, ln = 34, 58
    col = _rgba(color, 235)
    for x0, y0, dx, dy in [(margin, margin, 1, 1), (W - margin, margin, -1, 1), (margin, H - margin, 1, -1), (W - margin, H - margin, -1, -1)]:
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
    tx, ty = x_center - tw / 2 - bbox[0], y_center - th / 2 - bbox[1]
    if shadow:
        draw.text((tx + shadow[0], ty + shadow[1]), text, font=font, fill=(0, 0, 0, 205), stroke_width=stroke_w, stroke_fill=(0, 0, 0, 175))
    draw.text(
        (tx, ty), text, font=font,
        fill=_rgba(fill, 255) if len(fill) == 3 else fill,
        stroke_width=stroke_w,
        stroke_fill=_rgba(stroke_fill, 240) if len(stroke_fill) == 3 else stroke_fill,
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
    max_width: int = 880,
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
        [x1, y1, x2, y2], radius=radius,
        fill=_rgba(bg, 255) if len(bg) == 3 else bg,
        outline=(_rgba(outline, 255) if len(outline) == 3 else outline) if outline else None,
        width=outline_w,
    )
    draw.text((x1 + pad_x - bbox[0], y1 + pad_y - bbox[1]), text, font=font, fill=_rgba(fg, 255) if len(fg) == 3 else fg)
    return (x1, y1, x2, y2)


def draw_header(draw: ImageDraw.ImageDraw, theme: dict, badge_text: str, episode: int, title_text: str, sub_text: str = "", urgent: bool = False) -> None:
    theme = _safe_theme(theme)
    draw_frame_corners(draw, theme["danger"] if urgent else theme["accent"])
    draw_pill(draw, f"BÖLÜM #{episode:02d}", y_center=212, x_center=205, font_size=30, bg=_rgba(theme["panel"], 220), fg=theme["muted"], outline=theme["panel_border"], outline_w=3, pad_x=26, pad_y=12, radius=14)
    draw_pill(draw, tr_upper(badge_text), y_center=212, x_center=795, font_size=30, bg=theme["danger"] if urgent else theme["accent"], fg=(255, 255, 255) if urgent else (12, 14, 24), pad_x=28, pad_y=12, radius=14)
    draw_centered_text(draw, tr_upper(title_text), y_center=324, font_size=76, font_kind="display", fill=theme["text"], max_width=920, stroke_w=5, stroke_fill=(6, 8, 18), shadow=(0, 6))
    if sub_text:
        draw_centered_text(draw, sub_text, y_center=404, font_size=33, font_kind="bold", fill=theme["danger"] if urgent else theme["accent2"], max_width=920, stroke_w=3, stroke_fill=(6, 8, 18))


def draw_footer(draw: ImageDraw.ImageDraw, theme: dict, hint_text: str = "", progress: float | None = None, bar_y: int = 1412) -> None:
    theme = _safe_theme(theme)
    if progress is not None:
        bx1, bx2 = 92, W - 92
        draw.rounded_rectangle([bx1, bar_y, bx2, bar_y + 24], radius=12, fill=(255, 255, 255, 240))
        draw.rounded_rectangle([bx1 + 3, bar_y + 3, bx2 - 3, bar_y + 21], radius=9, fill=(14, 18, 28, 230))
        fill_w = max(14, int((bx2 - bx1 - 6) * max(0.0, min(1.0, progress))))
        bar_col = theme["danger"] if progress < 0.30 else theme["accent"]
        draw.rounded_rectangle([bx1 + 3, bar_y + 3, bx1 + 3 + fill_w, bar_y + 21], radius=9, fill=_rgba(bar_col, 255))
    if hint_text:
        draw_centered_text(draw, hint_text, y_center=bar_y + 78, font_size=33, font_kind="bold", fill=theme["text"], max_width=920, stroke_w=3, stroke_fill=(6, 8, 18), shadow=(0, 3))
    draw_centered_text(draw, f"@{IG_HANDLE}", y_center=bar_y + 152, font_size=32, font_kind="bold", fill=theme["accent"], max_width=500, stroke_w=3, stroke_fill=(6, 8, 18))


def render_story_shell(theme: dict, episode: int, bg_frame: Image.Image | None, top_pill: str, subtitle: str, accent_col: tuple | None = None) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    theme = _safe_theme(theme)
    ac = accent_col or theme["ok"]
    img, d = new_static_canvas(theme, bg_frame)
    draw_frame_corners(d, ac)
    draw_pill(d, tr_upper(top_pill), y_center=240, font_size=38, bg=ac, fg=(10, 16, 16), pad_x=38, pad_y=15, radius=18)
    draw_centered_text(d, tr_upper(subtitle), y_center=348, font_size=54, font_kind="display", fill=(255, 255, 255), max_width=920, stroke_w=4, stroke_fill=(6, 8, 18))
    draw_centered_text(d, "Yeni bölüm için takip et, arkadaşlarınla kapış!", y_center=1596, font_size=32, font_kind="bold", fill=theme["muted"], max_width=900, stroke_w=3, stroke_fill=(6, 8, 18))
    draw_centered_text(d, f"@{IG_HANDLE}", y_center=1680, font_size=38, font_kind="bold", fill=theme["accent"], max_width=500, stroke_w=3, stroke_fill=(6, 8, 18))
    return img, d


def draw_suspect_avatar(draw: ImageDraw.ImageDraw, cx: int, cy: int, size: int, bg: tuple, letter: str) -> None:
    r = size // 2
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=_rgba(bg, 255), outline=(255, 255, 255, 225), width=4)
    # Silüet kafa + omuz
    hr = int(size * 0.17)
    draw.ellipse([cx - hr, cy - int(size * 0.28), cx + hr, cy - int(size * 0.28) + hr * 2], fill=(16, 20, 32, 160))
    draw.chord([cx - int(size * 0.30), cy + int(size * 0.02), cx + int(size * 0.30), cy + int(size * 0.60)], 180, 360, fill=(16, 20, 32, 160))
    draw_centered_text(draw, letter, y_center=cy + 4, x_center=cx, font_size=int(size * 0.44), font_kind="display", fill=(255, 255, 255), stroke_w=3, stroke_fill=(10, 14, 24))


def choose_fresh(options: list, key_fn, game_type: str, recent_variants: list[str], rng: random.Random):
    recent_set = set(recent_variants[-18:])
    fresh = [opt for opt in options if f"{game_type}:{key_fn(opt)}" not in recent_set]
    return rng.choice(fresh or options)


# ---------------- HAFIZA OYUNU İÇİN 2X VEKTÖR SPRİTELER ----------------

def _new_hi(size: int) -> tuple[Image.Image, ImageDraw.ImageDraw, int]:
    s = size * 2
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    return im, ImageDraw.Draw(im), s


def get_sprite(kind: str, size: int, color: tuple[int, int, int], variant: str = "normal", accent: tuple[int, int, int] = (255, 255, 255)) -> Image.Image:
    key = (kind, size, color, variant, accent)
    if key in SPRITE_CACHE:
        return SPRITE_CACHE[key]
    img, d, s = _new_hi(size)
    u = s / 100.0
    dark, c, a = (14, 18, 28, 255), (*color, 255), (*accent, 255)

    if kind == "car":
        body = [(8 * u, 68 * u), (8 * u, 52 * u), (22 * u, 48 * u), (38 * u, 30 * u), (66 * u, 30 * u), (84 * u, 49 * u), (94 * u, 54 * u), (94 * u, 68 * u)]
        d.polygon(body, fill=c, outline=dark)
        d.line(body + [body[0]], fill=dark, width=max(2, int(2.6 * u)))
        d.polygon([(30 * u, 48 * u), (41 * u, 35 * u), (63 * u, 35 * u), (75 * u, 48 * u)], fill=(140, 224, 255, 255))
        d.rounded_rectangle([16 * u, 55 * u, 84 * u, 60 * u], radius=int(2 * u), fill=a)
        for wx in (28 * u, 74 * u):
            d.ellipse([wx - 12 * u, 56 * u, wx + 12 * u, 80 * u], fill=(22, 24, 34, 255), outline=dark, width=int(2 * u))
            d.ellipse([wx - 6 * u, 62 * u, wx + 6 * u, 74 * u], fill=(225, 232, 244, 255))
        out = img.resize((size, size), RESAMPLE_LANCZOS)
        if variant == "flip":
            out = out.transpose(Image.FLIP_LEFT_RIGHT)
    elif kind == "robot":
        d.rounded_rectangle([8 * u, 44 * u, 20 * u, 70 * u], radius=int(5 * u), fill=a, outline=dark, width=int(2 * u))
        d.rounded_rectangle([80 * u, 44 * u, 92 * u, 70 * u], radius=int(5 * u), fill=a, outline=dark, width=int(2 * u))
        d.line([(50 * u, 28 * u), (50 * u, 14 * u)], fill=dark, width=max(3, int(3.2 * u)))
        d.ellipse([42 * u, 6 * u, 58 * u, 20 * u], fill=a, outline=dark, width=int(2 * u))
        d.rounded_rectangle([18 * u, 26 * u, 82 * u, 86 * u], radius=int(18 * u), fill=c, outline=dark, width=int(3 * u))
        d.rounded_rectangle([26 * u, 38 * u, 74 * u, 68 * u], radius=int(10 * u), fill=(18, 22, 38, 255))
        d.ellipse([34 * u, 46 * u, 46 * u, 58 * u], fill=(0, 240, 255, 255))
        if variant == "wink":
            d.line([(54 * u, 53 * u), (67 * u, 53 * u)], fill=(0, 240, 255, 255), width=max(3, int(4.2 * u)))
        else:
            d.ellipse([54 * u, 46 * u, 66 * u, 58 * u], fill=(0, 240, 255, 255))
        d.arc([38 * u, 64 * u, 62 * u, 80 * u], start=15, end=165, fill=dark, width=max(3, int(3.5 * u)))
        out = img.resize((size, size), RESAMPLE_LANCZOS)
    elif kind == "diamond":
        light = tuple(min(255, ch + 65) for ch in color) + (255,)
        deep = tuple(max(0, ch - 58) for ch in color) + (255,)
        d.polygon([(26 * u, 18 * u), (74 * u, 18 * u), (90 * u, 42 * u), (10 * u, 42 * u)], fill=light, outline=dark)
        d.polygon([(10 * u, 42 * u), (90 * u, 42 * u), (50 * u, 88 * u)], fill=c, outline=dark)
        d.polygon([(30 * u, 42 * u), (70 * u, 42 * u), (50 * u, 88 * u)], fill=deep)
        d.line([(26 * u, 18 * u), (74 * u, 18 * u), (90 * u, 42 * u), (50 * u, 88 * u), (10 * u, 42 * u), (26 * u, 18 * u)], fill=dark, width=int(2.6 * u))
        out = img.resize((size, size), RESAMPLE_LANCZOS)
    elif kind == "rocket":
        if variant != "no_flame":
            d.polygon([(40 * u, 76 * u), (60 * u, 76 * u), (50 * u, 95 * u)], fill=(255, 195, 0, 255))
            d.polygon([(44 * u, 76 * u), (56 * u, 76 * u), (50 * u, 88 * u)], fill=(255, 70, 50, 255))
        d.polygon([(34 * u, 54 * u), (16 * u, 74 * u), (34 * u, 70 * u)], fill=a, outline=dark)
        d.polygon([(66 * u, 54 * u), (84 * u, 74 * u), (66 * u, 70 * u)], fill=a, outline=dark)
        d.polygon([(50 * u, 8 * u), (68 * u, 32 * u), (66 * u, 74 * u), (34 * u, 74 * u), (32 * u, 32 * u)], fill=c, outline=dark)
        d.ellipse([39 * u, 34 * u, 61 * u, 56 * u], fill=(135, 225, 255, 255), outline=dark, width=int(2.8 * u))
        out = img.resize((size, size), RESAMPLE_LANCZOS)
    elif kind == "padlock":
        if variant == "open":
            d.arc([34 * u, 8 * u, 80 * u, 54 * u], start=180, end=355, fill=(224, 232, 244, 255), width=max(6, int(10 * u)))
            d.line([(38 * u, 31 * u), (38 * u, 46 * u)], fill=(224, 232, 244, 255), width=max(6, int(10 * u)))
        else:
            d.arc([28 * u, 12 * u, 72 * u, 56 * u], start=180, end=360, fill=(224, 232, 244, 255), width=max(6, int(10 * u)))
            d.line([(32 * u, 34 * u), (32 * u, 50 * u)], fill=(224, 232, 244, 255), width=max(6, int(10 * u)))
            d.line([(68 * u, 34 * u), (68 * u, 50 * u)], fill=(224, 232, 244, 255), width=max(6, int(10 * u)))
        d.rounded_rectangle([18 * u, 42 * u, 82 * u, 90 * u], radius=int(10 * u), fill=c, outline=dark, width=int(2.8 * u))
        d.ellipse([43 * u, 56 * u, 57 * u, 70 * u], fill=dark)
        d.polygon([(46 * u, 65 * u), (54 * u, 65 * u), (56 * u, 80 * u), (44 * u, 80 * u)], fill=dark)
        out = img.resize((size, size), RESAMPLE_LANCZOS)
    elif kind == "clock":
        hour, minute = (int(variant.split("_")[1]), int(variant.split("_")[2])) if variant.startswith("t_") else (3, 0)
        d.ellipse([10 * u, 10 * u, 90 * u, 90 * u], fill=c, outline=dark, width=int(2.6 * u))
        d.ellipse([19 * u, 19 * u, 81 * u, 81 * u], fill=(248, 250, 255, 255))
        h_ang = math.radians((hour % 12 + minute / 60.0) * 30 - 90)
        m_ang = math.radians(minute * 6 - 90)
        d.line([(50 * u, 50 * u), (50 * u + 16 * u * math.cos(h_ang), 50 * u + 16 * u * math.sin(h_ang))], fill=dark, width=max(4, int(5 * u)))
        d.line([(50 * u, 50 * u), (50 * u + 23 * u * math.cos(m_ang), 50 * u + 23 * u * math.sin(m_ang))], fill=(230, 46, 70, 255), width=max(3, int(3.4 * u)))
        d.ellipse([45 * u, 45 * u, 55 * u, 55 * u], fill=dark)
        out = img.resize((size, size), RESAMPLE_LANCZOS)
    elif kind == "arrow":
        d.polygon([(14 * u, 37 * u), (56 * u, 37 * u), (56 * u, 16 * u), (90 * u, 50 * u), (56 * u, 84 * u), (56 * u, 63 * u), (14 * u, 63 * u)], fill=c, outline=dark)
        out = img.resize((size, size), RESAMPLE_LANCZOS)
        if variant.startswith("a_"):
            out = out.rotate(int(variant.split("_")[1]), resample=RESAMPLE_BICUBIC)
    elif kind == "crown":
        pts = [(14 * u, 74 * u), (10 * u, 30 * u), (32 * u, 50 * u), (50 * u, 20 * u), (68 * u, 50 * u), (90 * u, 30 * u), (86 * u, 74 * u)]
        d.polygon(pts, fill=c, outline=dark)
        d.rounded_rectangle([14 * u, 68 * u, 86 * u, 82 * u], radius=int(4 * u), fill=c, outline=dark, width=int(2.4 * u))
        if variant != "missing_jewel":
            d.ellipse([44 * u, 56 * u, 56 * u, 68 * u], fill=(255, 50, 90, 255), outline=dark, width=int(1.6 * u))
        out = img.resize((size, size), RESAMPLE_LANCZOS)
    else:
        pts = []
        for i in range(10):
            ang = math.radians(i * 36 - 90)
            rad = (42 if i % 2 == 0 else 19) * u
            pts.append((50 * u + rad * math.cos(ang), 50 * u + rad * math.sin(ang)))
        d.polygon(pts, fill=c, outline=dark)
        out = img.resize((size, size), RESAMPLE_LANCZOS)

    SPRITE_CACHE[key] = out
    return out


def paste_center(canvas: Image.Image, sprite: Image.Image, cx: float, cy: float, alpha: float = 1.0) -> None:
    if alpha <= 0.01:
        return
    sp = sprite
    if alpha < 0.99:
        sp = sprite.copy()
        sp.putalpha(sp.getchannel("A").point(lambda p: int(p * alpha)))
    x, y = int(round(cx - sp.width / 2)), int(round(cy - sp.height / 2))
    sx1, sy1 = max(0, -x), max(0, -y)
    sx2, sy2 = min(sp.width, canvas.width - x), min(sp.height, canvas.height - y)
    if sx1 >= sx2 or sy1 >= sy2:
        return
    crop = sp.crop((sx1, sy1, sx2, sy2)) if (sx1 or sy1 or sx2 != sp.width or sy2 != sp.height) else sp
    dx, dy = max(0, x), max(0, y)
    if canvas.mode == "RGBA":
        canvas.alpha_composite(crop, dest=(dx, dy))
    else:
        canvas.paste(crop, (dx, dy), crop)


# ---------------- SES: 4 MÜZİK STİLİ + ÖLÇÜLÜ TTS SENKRON ----------------

def build_sfx_wav(total_dur: float, cues: list[tuple[str, float]], out_wav: Path, style_idx: int = 0) -> None:
    sr = 22050
    n = max(1, int(round(total_dur * sr)))
    buf = array.array("h", [0]) * n
    two_pi = 2.0 * math.pi

    def add_tone(start_s: float, dur_s: float, f0: float, f1: float, amp: float, decay: float = 7.0):
        pos = max(0, int(round(start_s * sr)))
        end = min(n, pos + int(round(dur_s * sr)))
        phase = 0.0
        for j in range(pos, end):
            dt = (j - pos) / sr
            freq = f0 + (f1 - f0) * (dt / max(0.001, dur_s))
            phase += two_pi * freq / sr
            env = math.exp(-dt * decay) * min(1.0, dt * 80.0)
            v = buf[j] + int(amp * env * math.sin(phase) * 32767)
            buf[j] = 32767 if v > 32767 else (-32767 if v < -32767 else v)

    mode = style_idx % 4
    if mode == 0:
        # Dedektif noir nabız (derin bas + hafif tick)
        t_b, i = 0.0, 0
        notes = [92.5, 92.5, 110.0, 82.4]
        while t_b < total_dur - 0.2:
            if i % 2 == 0:
                add_tone(t_b, 0.28, notes[(i // 2) % 4], notes[(i // 2) % 4] * 0.96, 0.085, decay=8.5)
            add_tone(t_b, 0.04, 760.0 if i % 2 == 0 else 610.0, 420.0, 0.025, decay=50.0)
            t_b += 0.42
            i += 1
    elif mode == 1:
        # Yarışma / quiz gerilim ritmi
        t_b, i = 0.0, 0
        while t_b < total_dur - 0.2:
            if i % 4 == 0:
                add_tone(t_b, 0.16, 102.0, 44.0, 0.11, decay=16.0)
            add_tone(t_b, 0.05, 650.0 if i % 2 == 0 else 530.0, 420.0, 0.036, decay=42.0)
            if i % 4 == 2:
                add_tone(t_b, 0.12, 220.0, 196.0, 0.028, decay=18.0)
            t_b += 0.30
            i += 1
    elif mode == 2:
        # Hızlı arcade bass
        bass = [110.0, 110.0, 130.8, 146.8, 110.0, 164.8, 146.8, 130.8]
        t_b, i = 0.0, 0
        while t_b < total_dur - 0.2:
            if i % 2 == 0:
                add_tone(t_b, 0.12, 128.0, 48.0, 0.10, decay=18.0)
            add_tone(t_b, 0.15, bass[i % len(bass)], bass[i % len(bass)] * 0.98, 0.038, decay=14.0)
            t_b += 0.34
            i += 1
    else:
        # Neon arpeggio ritim
        arp = [220.0, 261.6, 329.6, 392.0, 329.6, 261.6]
        t_b, i = 0.0, 0
        while t_b < total_dur - 0.2:
            if i % 2 == 0:
                add_tone(t_b, 0.12, 118.0, 50.0, 0.09, decay=19.0)
            add_tone(t_b, 0.14, arp[i % len(arp)], arp[i % len(arp)], 0.030, decay=16.0)
            t_b += 0.32
            i += 1

    for kind, ts in cues:
        if kind == "tick":
            add_tone(ts, 0.065, 960.0, 880.0, 0.12, decay=28.0)
        elif kind == "pop":
            add_tone(ts, 0.08, 420.0, 780.0, 0.10, decay=22.0)
        elif kind == "go":
            add_tone(ts, 0.22, 660.0, 1320.0, 0.15, decay=6.5)
        elif kind == "whoosh":
            add_tone(ts, 0.20, 220.0, 580.0, 0.09, decay=10.0)
        elif kind == "stamp":
            add_tone(ts, 0.16, 175.0, 58.0, 0.18, decay=14.0)
        elif kind == "reveal":
            for dt, fq, amp in ((0.0, 523.25, 0.12), (0.07, 659.25, 0.12), (0.14, 783.99, 0.13), (0.22, 1046.5, 0.15)):
                add_tone(ts + dt, 0.42, fq, fq, amp, decay=4.0)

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
        print(f"[WARN] TTS atlandı ({text[:28]}...): {exc}")
        return False


def get_audio_dur(path: Path, fallback_text: str = "") -> float:
    try:
        out = subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
            text=True, timeout=10,
        ).strip()
        val = float(out)
        if val > 0.1:
            return val
    except Exception:
        pass
    return max(1.6, len(fallback_text.split()) * 0.34)


def synth_tts(text: str, out_mp3: Path, voice_profile: tuple[str, str]) -> tuple[Path | None, float]:
    voice, rate = voice_profile
    try:
        if asyncio.run(_make_tts_clip(text, out_mp3, voice, rate)):
            return out_mp3, get_audio_dur(out_mp3, text)
    except Exception as exc:
        print(f"[WARN] TTS sentez hatası: {exc}")
    return None, max(1.6, len(text.split()) * 0.34)


def mix_audio_clips(sfx_wav: Path, clips: list[tuple[Path | None, float]], out_m4a: Path) -> None:
    valid = [(p, st) for p, st in clips if p is not None and p.exists()]
    if not valid:
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(sfx_wav), "-c:a", "aac", "-ar", "44100", "-ac", "2", "-b:a", "128k", str(out_m4a)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        return
    cmd = ["ffmpeg", "-y", "-i", str(sfx_wav)]
    filters = ["[0:a]aresample=44100,aformat=channel_layouts=stereo,volume=0.78[sfx]"]
    mix_inputs = ["[sfx]"]
    for idx, (mp3, st) in enumerate(valid, start=1):
        cmd += ["-i", str(mp3)]
        ms = max(0, int(round(st * 1000)))
        filters.append(f"[{idx}:a]aresample=44100,aformat=channel_layouts=stereo,volume=1.65,adelay={ms}|{ms}[t{idx}]")
        mix_inputs.append(f"[t{idx}]")
    filters.append(f"{''.join(mix_inputs)}amix=inputs={len(mix_inputs)}:duration=first:normalize=0,alimiter=limit=0.95[aout]")
    cmd += ["-filter_complex", ";".join(filters), "-map", "[aout]", "-c:a", "aac", "-ar", "44100", "-ac", "2", "-b:a", "160k", str(out_m4a)]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def mix_audio_from_cues(sfx_wav: Path, tts_cues: list[tuple[str, float]], out_m4a: Path, tmp_dir: Path, voice_profile: tuple[str, str]) -> None:
    clips = []
    for i, (text, start_s) in enumerate(tts_cues):
        p, _ = synth_tts(str(text), tmp_dir / f"tts_{i:02d}.mp3", voice_profile)
        clips.append((p, float(start_s)))
    mix_audio_clips(sfx_wav, clips, out_m4a)


class VideoWriter:
    def __init__(self, out_silent_mp4: Path, err_log: Path, bg_video_path: Path | None = None):
        self.use_video_bg = bg_video_path is not None
        self.err_log = err_log
        self.err_fp = err_log.open("wb")
        if self.use_video_bg:
            cmd = [
                "ffmpeg", "-y", "-stream_loop", "-1", "-i", str(bg_video_path),
                "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                "-filter_complex",
                f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,"
                f"eq=brightness=-0.16:contrast=1.08:saturation=1.18,fps={FPS},setpts=PTS-STARTPTS[bg];"
                f"[1:v]setpts=PTS-STARTPTS[ov];[bg][ov]overlay=0:0:shortest=1,format=yuv420p[vout]",
                "-map", "[vout]", "-c:v", "libx264", "-profile:v", "main", "-level", "4.0",
                "-preset", "veryfast", "-crf", "21", "-an", str(out_silent_mp4),
            ]
        else:
            cmd = [
                "ffmpeg", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                "-c:v", "libx264", "-profile:v", "main", "-level", "4.0",
                "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p", "-an", str(out_silent_mp4),
            ]
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=self.err_fp)
        self.frames = 0

    def write(self, img: Image.Image, repeat: int = 1) -> None:
        raw = (img.convert("RGBA") if self.use_video_bg else img.convert("RGB")).tobytes()
        assert self.proc.stdin is not None
        for _ in range(repeat):
            self.proc.stdin.write(raw)
        self.frames += repeat

    def close(self) -> float:
        assert self.proc.stdin is not None
        self.proc.stdin.close()
        rc = self.proc.wait()
        self.err_fp.close()
        if rc != 0:
            raise RuntimeError(f"FFmpeg encode hatası (rc={rc}): {self.err_log.read_text(encoding='utf-8', errors='ignore')[-1200:]}")
        return self.frames / FPS


def finalize_mp4(silent_mp4: Path, audio_m4a: Path, out_mp4: Path) -> None:
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(silent_mp4), "-i", str(audio_m4a), "-map", "0:v", "-map", "1:a",
         "-c:v", "copy", "-c:a", "copy", "-movflags", "+faststart", "-shortest", str(out_mp4)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def make_caption(diff_label: str, hook_line: str, send_hook: str, due_label: str, hashtags: list[str], story_note: str = "Çözüm") -> str:
    clean_tags: list[str] = []
    for t in ["zihindosyasi"] + hashtags:
        tc = re.sub(r"[^a-zA-Z0-9_çğıöşüÇĞİÖŞÜ]", "", t).lower()
        if tc and tc not in clean_tags:
            clean_tags.append(tc)
        if len(clean_tags) == 5:
            break
    return (
        f"{hook_line}\n\n"
        f"{send_hook}\n"
        f"⏱️ [{diff_label}] {story_note} {due_label} gibi Story'de.\n\n"
        f"{' '.join(f'#{t}' for t in clean_tags)}"
    )


# ---------------- FORMAT 1: MİNİ DEDEKTİF DOSYASI (YENİ — VAKA ESTETİĞİ) ----------------

def build_game_detective(ctx: dict, out_mp4: Path, out_cover: Path, out_sol: Path) -> dict:
    ep, rng, tmp_dir = ctx["episode"], ctx["rng"], ctx["tmp_dir"]
    hide_ans, due_label, diff_label = ctx["hide_answer"], ctx["due_label"], ctx["diff_label"]
    voice_profile, send_hook = ctx["voice_profile"], ctx["send_hook"]

    case = choose_fresh(ctx["scenarios"]["detective"], lambda x: x["id"], "DETECTIVE", ctx["recent_variants"], rng)
    labels = ["A", "B", "C"]
    avatar_cols = [(228, 72, 86), (48, 168, 224), (240, 178, 36)]
    liar_idx = int(case["liar"])
    liar_name, liar_letter = case["suspects"][liar_idx][0], labels[liar_idx]

    # Dosya kağıdı + koyu masa estetiği
    desk = Image.new("RGB", (W, H), (22, 18, 18))
    dd = ImageDraw.Draw(desk)
    for y in range(0, H, 4):
        dd.rectangle([0, y, W, y + 4], fill=_blend_rgb((28, 20, 20), (14, 14, 20), y / H))
    for gy in range(80, H, 90):
        dd.line([(0, gy), (W, gy)], fill=(44, 34, 34), width=1)
    paper_rect = [58, 168, W - 58, 1528]
    dd.rounded_rectangle([paper_rect[0] + 10, paper_rect[1] + 12, paper_rect[2] + 10, paper_rect[3] + 12], radius=24, fill=(8, 6, 8))
    dd.rounded_rectangle(paper_rect, radius=24, fill=(244, 236, 218), outline=(196, 178, 142), width=5)
    # Üst dosya şeridi
    dd.rounded_rectangle([58, 168, W - 58, 256], radius=24, fill=(186, 36, 48))
    dd.rectangle([58, 226, W - 58, 256], fill=(186, 36, 48))
    draw_centered_text(dd, f"GİZLİ DOSYA  #{ep:02d}  ·  {tr_upper(case['title'])}", y_center=212, font_size=34, font_kind="display", fill=(255, 250, 240), max_width=880)
    # Olay kutusu
    dd.rounded_rectangle([94, 290, W - 94, 520], radius=18, fill=(230, 218, 192), outline=(120, 96, 68), width=3)
    draw_pill(dd, "OLAY ÖZETİ", y_center=294, x_center=224, font_size=24, bg=(28, 24, 22), fg=(244, 236, 218), pad_x=20, pad_y=6, radius=10)
    draw_wrapped_text(dd, case["setup"], (122, 326, W - 122, 496), font_size=38, font_kind="bold", fill=(32, 26, 24), align="center", line_gap=1.22)

    card_boxes = [(94, 560, W - 94, 795), (94, 825, W - 94, 1060), (94, 1090, W - 94, 1325)]

    def compose_case_frame(active_idx: int | None, reveal_liar: bool, banner_txt: str, banner_bg: tuple, prog: float | None = None, stamp_txt: str = "", t_s: float = 0.0) -> Image.Image:
        fr = desk.copy()
        d = ImageDraw.Draw(fr, "RGBA")
        for idx, (cx1, cy1, cx2, cy2) in enumerate(card_boxes):
            name, statement = case["suspects"][idx]
            is_act = (active_idx == idx)
            is_liar = (reveal_liar and idx == liar_idx)
            if is_liar:
                fill_c, out_c, bw = (255, 222, 222, 255), (206, 30, 46, 255), 8
            elif is_act:
                fill_c, out_c, bw = (255, 248, 212, 255), (214, 132, 16, 255), 8
            else:
                alpha_dim = 225 if (active_idx is None and not reveal_liar) else 190
                fill_c, out_c, bw = (252, 247, 236, alpha_dim), (186, 170, 140, 255), 3
            d.rounded_rectangle([cx1, cy1, cx2, cy2], radius=22, fill=fill_c, outline=out_c, width=bw)
            draw_suspect_avatar(d, cx1 + 88, (cy1 + cy2) // 2, 106, (206, 30, 46) if is_liar else avatar_cols[idx], labels[idx])
            draw_pill(d, f"ŞÜPHELİ {labels[idx]}  ·  {name}", y_center=cy1 + 44, x_center=cx1 + 335, font_size=26, bg=(206, 30, 46) if is_liar else (30, 26, 24), fg=(255, 255, 255), pad_x=18, pad_y=6, radius=10)
            draw_wrapped_text(d, f"\"{statement}\"", (cx1 + 162, cy1 + 80, cx2 - 32, cy2 - 20), font_size=34, font_kind="reg", fill=(28, 22, 22), align="left", line_gap=1.20)
            if is_liar:
                draw_pill(d, "YALANCI!", y_center=cy1 + 44, x_center=cx2 - 110, font_size=26, bg=(206, 30, 46), fg=(255, 255, 255), pad_x=16, pad_y=6, radius=10)

        # Alt durum şeridi / kanıt
        draw_pill(d, tr_upper(banner_txt), y_center=1418, font_size=36, bg=banner_bg, fg=(255, 255, 255) if banner_bg[0] < 190 or banner_bg[1] < 120 else (18, 16, 16), pad_x=34, pad_y=14, radius=16, max_width=860)
        if stamp_txt:
            stamp_bg = Image.new("RGBA", (480, 110), (0, 0, 0, 0))
            sd = ImageDraw.Draw(stamp_bg)
            sd.rounded_rectangle([6, 6, 474, 104], radius=16, outline=(200, 28, 42, 235), width=8)
            draw_centered_text(sd, stamp_txt, y_center=55, x_center=240, font_size=48, font_kind="display", fill=(200, 28, 42, 235))
            rot = stamp_bg.rotate(12, expand=True, resample=Image.Resampling.BICUBIC)
            paste_center(fr, rot, 795, 385)
        if prog is not None:
            bx1, bx2, by = 94, W - 94, 1480
            d.rounded_rectangle([bx1, by, bx2, by + 20], radius=10, fill=(210, 196, 170))
            fw = max(12, int((bx2 - bx1 - 4) * max(0.0, min(1.0, prog))))
            d.rounded_rectangle([bx1 + 2, by + 2, bx1 + 2 + fw, by + 18], radius=8, fill=(206, 30, 46) if prog < 0.30 else (30, 26, 24))
        draw_centered_text(d, f"@{IG_HANDLE}", y_center=1596, font_size=34, font_kind="bold", fill=(244, 212, 112), max_width=500, stroke_w=3, stroke_fill=(10, 8, 8))
        return fr

    # Kapak görseli (Feed'de hemen göze çarpan vaka kapağı!)
    cover = compose_case_frame(None, False, "KİM YALAN SÖYLÜYOR? (A, B, C)", (186, 36, 48), stamp_txt="DOSYA AÇILDI")
    cover.save(out_cover, "JPEG", quality=94)

    # Önce TTS kliplerini üretip gerçek sürelerini ölç (sıfır üst üste binme!)
    tts_texts = [
        (f"Kim yalan söylüyor? {case['setup']}", voice_profile),
        (f"A, {tr_lower(case['suspects'][0][0])}: {case['suspects'][0][1]}", ("tr-TR-EmelNeural", "+14%")),
        (f"B, {tr_lower(case['suspects'][1][0])}: {case['suspects'][1][1]}", ("tr-TR-AhmetNeural", "+16%")),
        (f"C, {tr_lower(case['suspects'][2][0])}: {case['suspects'][2][1]}", ("tr-TR-EmelNeural", "+14%")),
    ]
    end_text = f"Yalancı kim? A, B ya da C, yoruma yaz! Kanıt {due_label} hikayede." if hide_ans else f"Yalancı {liar_letter}, {tr_lower(liar_name)}! Çünkü {case['proof']}"
    tts_texts.append((end_text, voice_profile))

    synth_results = [synth_tts(tx, tmp_dir / f"det_{i}.mp3", vp) for i, (tx, vp) in enumerate(tts_texts)]
    t_setup = max(2.8, synth_results[0][1] + 0.25)
    t_cards = [max(2.3, synth_results[i + 1][1] + 0.22) for i in range(3)]
    t_think = 3.2
    t_end = max(2.8, synth_results[4][1] + 0.45)

    clips: list[tuple[Path | None, float]] = []
    cues: list[tuple[str, float]] = [("stamp", 0.06)]
    silent_mp4 = tmp_dir / "silent.mp4"
    vw = VideoWriter(silent_mp4, tmp_dir / "ff.log", None)

    cur_t = 0.0
    clips.append((synth_results[0][0], cur_t + 0.05))
    n_f = int(round(t_setup * FPS))
    for i in range(n_f):
        vw.write(compose_case_frame(None, False, "OLAYI DİKKATLE OKU!", (30, 26, 24), stamp_txt="GİZLİ DOSYA" if i > 8 else ""))
    cur_t += t_setup

    for s_i in range(3):
        cues.append(("pop", cur_t))
        clips.append((synth_results[s_i + 1][0], cur_t + 0.05))
        for i in range(int(round(t_cards[s_i] * FPS))):
            vw.write(compose_case_frame(s_i, False, f"ŞÜPHELİ {labels[s_i]} İFADE VERİYOR", avatar_cols[s_i]))
        cur_t += t_cards[s_i]

    cues += [("go", cur_t), ("tick", cur_t + 1.0), ("tick", cur_t + 2.0)]
    n_th = int(round(t_think * FPS))
    for i in range(n_th):
        sec_l = max(1, 3 - (i // FPS))
        vw.write(compose_case_frame(None, False, f"YALANCI KİM? A / B / C  ({sec_l})", (186, 36, 48), prog=1.0 - i / n_th))
    cur_t += t_think

    if hide_ans:
        cues.append(("whoosh", cur_t))
        clips.append((synth_results[4][0], cur_t + 0.05))
        for _ in range(int(round(t_end * FPS))):
            vw.write(compose_case_frame(None, False, f"HARFİ YAZ (A, B, C) · ÇÖZÜM {due_label}", (186, 36, 48), prog=0.0, stamp_txt="SEN ÇÖZ!"))
    else:
        cues.append(("reveal", cur_t))
        clips.append((synth_results[4][0], cur_t + 0.05))
        for _ in range(int(round(t_end * FPS))):
            vw.write(compose_case_frame(None, True, f"YALANCI: {liar_letter}) {liar_name}", (18, 138, 86), stamp_txt="YAKALANDI!"))
    total_dur = vw.close()

    # Çözüm Story: Yalancı kırmızı çerçeve + altta net kanıt kartı
    det_theme = {"bg1": (24, 18, 18), "bg2": (12, 12, 16), "accent": (244, 212, 112), "muted": (232, 220, 200), "ok": (42, 226, 136), "grid_dot": (64, 44, 44)}
    sol_img, sd = render_story_shell(det_theme, ep, None, f"DOSYA #{ep:02d} ÇÖZÜLDÜ", f"YALANCI: {liar_letter}) {liar_name}", (228, 72, 86))
    sd.rounded_rectangle([68, 460, W - 68, 1140], radius=28, fill=(244, 236, 218), outline=(228, 72, 86), width=8)
    draw_pill(sd, tr_upper(case["title"]), y_center=520, font_size=34, bg=(30, 26, 24), fg=(244, 236, 218), pad_x=28, pad_y=10, radius=12)
    draw_suspect_avatar(sd, 540, 680, 150, (206, 30, 46), liar_letter)
    draw_wrapped_text(sd, f"\"{case['suspects'][liar_idx][1]}\"", (110, 785, W - 110, 995), font_size=40, font_kind="bold", fill=(32, 24, 24), align="center", line_gap=1.22)
    draw_pill(sd, "ÇELİŞKİ / KANIT", y_center=1060, font_size=28, bg=(206, 30, 46), fg=(255, 255, 255), pad_x=26, pad_y=8, radius=12)
    sd.rounded_rectangle([68, 1185, W - 68, 1465], radius=26, fill=(22, 62, 48), outline=(42, 226, 136), width=6)
    draw_wrapped_text(sd, case["proof"], (110, 1220, W - 110, 1435), font_size=44, font_kind="bold", fill=(255, 255, 255), align="center", line_gap=1.24)
    sol_img.convert("RGB").save(out_sol, "JPEG", quality=94)

    sfx_wav, audio_m4a = tmp_dir / "sfx.wav", tmp_dir / "audio.m4a"
    build_sfx_wav(total_dur, cues, sfx_wav, style_idx=0)
    mix_audio_clips(sfx_wav, clips, audio_m4a)
    finalize_mp4(silent_mp4, audio_m4a, out_mp4)

    return {
        "game_type": "DETECTIVE",
        "variant": case["id"],
        "first_comment": "Yalancı kim? A, B ya da C? Sadece harfi değil, yakaladığın açığı da yaz! 🕵️",
        "caption": make_caption(
            diff_label,
            f"🕵️ GİZLİ DOSYA #{ep:02d}: {case['title']} — 3 şüpheliden biri açık verdi! Kim yalan söylüyor?",
            send_hook,
            due_label,
            ["dedektifoyunu", "kimyalansoyluyor", "mantiksorusu", "zekatesti"],
        ),
    }


# ---------------- FORMAT 2: GERÇEK FOTOĞRAF ZOOM-OUT (PIXABAY PHOTO API) ----------------

def build_game_zoom_photo(ctx: dict, out_mp4: Path, out_cover: Path, out_sol: Path) -> dict:
    theme, ep, rng, tmp_dir = ctx["theme"], ctx["episode"], ctx["rng"], ctx["tmp_dir"]
    hide_ans, due_label, diff_label = ctx["hide_answer"], ctx["due_label"], ctx["diff_label"]
    voice_profile, send_hook = ctx["voice_profile"], ctx["send_hook"]

    topic = choose_fresh(PHOTO_TOPICS, lambda x: x[0], "ZOOM_PHOTO", ctx["recent_variants"], rng)
    query, tr_answer, raw_opts = topic
    raw_photo, photo_id = fetch_pixabay_photo(query, ctx["state"], tmp_dir / "raw_photo.jpg")
    if raw_photo is None:
        print("[FALLBACK] Pixabay Photo alınamadı; bu bölüm DETECTIVE moduna geçiyor.")
        return build_game_detective(ctx, out_mp4, out_cover, out_sol)

    sq_full, focus_xy = prepare_zoom_square(raw_photo, 880)
    opts = list(raw_opts)
    rng.shuffle(opts)
    labels = ["A", "B", "C", "D"]
    correct_idx = opts.index(tr_answer)

    # Kapak görseli: Kamera vizörü + gizemli yakın çekim
    cov, cd = new_static_canvas(theme, None)
    draw_frame_corners(cd, theme["accent"])
    draw_pill(cd, f"BÖLÜM #{ep:02d}  ·  GERÇEK FOTOĞRAF", y_center=260, font_size=30, bg=_rgba(theme["panel"], 230), fg=theme["accent"], outline=theme["accent"], outline_w=3, pad_x=28, pad_y=12, radius=14)
    draw_centered_text(cd, "BU FOTOĞRAF", y_center=395, font_size=88, font_kind="display", fill=(255, 255, 255), stroke_w=5, stroke_fill=(6, 8, 18))
    draw_centered_text(cd, "NE?!", y_center=490, font_size=102, font_kind="display", fill=theme["accent2"], stroke_w=5, stroke_fill=(6, 8, 18))
    cd.rounded_rectangle([130, 580, W - 130, 1400], radius=34, fill=(246, 244, 240))
    teaser = make_zoom_view(sq_full, focus_xy, 0.14, 760)
    cov.paste(teaser, (160, 610))
    draw_pill(cd, "İLK 3 SANİYEDE BİL!", y_center=1445, font_size=38, bg=theme["accent"], fg=(10, 14, 24), pad_x=40, pad_y=14, radius=18)
    draw_centered_text(cd, f"@{IG_HANDLE}", y_center=1538, font_size=32, font_kind="bold", fill=(255, 255, 255))
    cov.convert("RGB").save(out_cover, "JPEG", quality=94)

    def render_zoom_frame(p_zoom: float, show_opts: bool, reveal: bool, mystery: bool, sec_left: int, prog: float | None, t_s: float) -> Image.Image:
        fr, d = new_frame_canvas(theme, False, t_s)
        title = tr_answer if reveal else ("BULDUN MU?" if mystery else "BU FOTOĞRAF NE?")
        sub = "Gerçek fotoğraf netleşti!" if reveal else (f"Çözüm {due_label} Story'de!" if mystery else ("Şıklar açıldı!" if show_opts else f"Şıksız bil! ({sec_left} sn)"))
        badge = "ÇÖZÜM" if reveal else ("YORUMA YAZ" if mystery else diff_label)
        draw_header(d, theme, badge, ep, title, sub, urgent=(not reveal and not mystery and sec_left <= 2))

        frame_sz = 640 if (show_opts or reveal or mystery) else 800
        fy = 470 if (show_opts or reveal or mystery) else 505
        fx = (W - frame_sz) // 2
        d.rounded_rectangle([fx - 18, fy - 18, fx + frame_sz + 18, fy + frame_sz + 18], radius=30, fill=(246, 244, 240), outline=theme["ok"] if reveal else theme["accent"], width=7)
        view = sq_full.resize((frame_sz, frame_sz), RESAMPLE_LANCZOS) if reveal else make_zoom_view(sq_full, focus_xy, p_zoom, frame_sz)
        fr.paste(view, (fx, fy))

        if show_opts or reveal or mystery:
            for i, (cx, cy) in enumerate(((300, 1205), (780, 1205), (300, 1318), (780, 1318))):
                is_ok = reveal and i == correct_idx
                d.rounded_rectangle([cx - 210, cy - 44, cx + 210, cy + 44], radius=18, fill=theme["ok"] if is_ok else _rgba(theme["panel"], 235), outline=theme["ok"] if is_ok else theme["panel_border"], width=5)
                draw_centered_text(d, f"{labels[i]})  {opts[i]}", y_center=cy, x_center=cx, font_size=34, font_kind="bold", fill=(10, 18, 16) if is_ok else (255, 255, 255), max_width=380)
        draw_footer(d, theme, "Bunu arkadaşına at, kaç saniyede bilecek?" if reveal else "Şıkkını veya saniyeni yoruma yaz!", progress=prog, bar_y=1412)
        return fr

    silent_mp4 = tmp_dir / "silent.mp4"
    vw = VideoWriter(silent_mp4, tmp_dir / "ff.log", None)
    zoom_s = 7.5
    n_zoom = int(round(zoom_s * FPS))
    for i in range(n_zoom):
        p = i / max(1, n_zoom - 1)
        sec_left = max(1, int(math.ceil(zoom_s * (1.0 - p))))
        show_opts = (i / FPS) >= 3.3
        vw.write(render_zoom_frame(p * 0.80, show_opts, False, False, sec_left, 1.0 - p, vw.frames / FPS))

    end_t = vw.frames / FPS
    cues = [("go", 0.05), ("whoosh", 3.3)] + [("tick", float(s)) for s in (1, 2, 4, 5, 6, 7)]
    if hide_ans:
        for _ in range(78):
            vw.write(render_zoom_frame(0.80, True, False, True, 0, 0.0, vw.frames / FPS))
        cues.append(("whoosh", end_t))
        tts_cues = [("Bu gerçek fotoğraf ne? İlk üç saniyede bilen var mı?", 0.06), ("Şıklar açıldı!", 3.35), (f"Şıkkını yoruma yaz, net hali {due_label} hikayede!", end_t + 0.05)]
    else:
        for _ in range(75):
            vw.write(render_zoom_frame(1.0, True, True, False, 0, None, vw.frames / FPS))
        cues.append(("reveal", end_t))
        tts_cues = [("Bu gerçek fotoğraf ne? İlk üç saniyede bilen var mı?", 0.06), ("Şıklar açıldı!", 3.35), (f"Cevap {tr_lower(tr_answer)}! Kaçıncı saniyede bildin?", end_t + 0.05)]
    total_dur = vw.close()

    sol_img, sd = render_story_shell(theme, ep, None, f"BÖLÜM #{ep:02d} ÇÖZÜMÜ", f"{labels[correct_idx]}) {tr_answer}")
    sd.rounded_rectangle([110, 445, W - 110, 1295], radius=32, fill=(246, 244, 240), outline=theme["ok"], width=8)
    sol_img.paste(sq_full.resize((810, 810), RESAMPLE_LANCZOS), (135, 465))
    draw_pill(sd, f"DOĞRU CEVAP: {tr_answer}", y_center=1375, font_size=44, bg=theme["ok"], fg=(10, 18, 16), pad_x=40, pad_y=15, radius=18)
    draw_centered_text(sd, "Kaçıncı saniyede tahmin edebildin?", y_center=1480, font_size=36, font_kind="bold", fill=(255, 255, 255))
    sol_img.convert("RGB").save(out_sol, "JPEG", quality=94)

    sfx_wav, audio_m4a = tmp_dir / "sfx.wav", tmp_dir / "audio.m4a"
    build_sfx_wav(total_dur, cues, sfx_wav, style_idx=1)
    mix_audio_from_cues(sfx_wav, tts_cues, audio_m4a, tmp_dir, voice_profile)
    finalize_mp4(silent_mp4, audio_m4a, out_mp4)

    return {
        "game_type": "ZOOM_PHOTO",
        "variant": query,
        "used_photo_id": photo_id,
        "first_comment": "İlk 3 saniyede şıklar açılmadan bilenler saniyesini ve cevabını yazsın! 🔍",
        "caption": make_caption(
            diff_label,
            f"🔍 Gerçek fotoğraf yavaşça netleşiyor! Şıklar açılmadan ne olduğunu bilebilir misin?",
            send_hook,
            due_label,
            ["fotograftahmini", "zoomtesti", "bulmaca", "bilmece"],
        ),
    }


# ---------------- FORMAT 3: TERS KÖŞE BİLMECE (EDİTORİAL KART) ----------------

def build_game_riddle(ctx: dict, out_mp4: Path, out_cover: Path, out_sol: Path) -> dict:
    ep, rng, tmp_dir = ctx["episode"], ctx["rng"], ctx["tmp_dir"]
    hide_ans, due_label, diff_label = ctx["hide_answer"], ctx["due_label"], ctx["diff_label"]
    voice_profile, send_hook = ctx["voice_profile"], ctx["send_hook"]

    item = choose_fresh(ctx["scenarios"]["riddle"], lambda x: x["id"], "RIDDLE", ctx["recent_variants"], rng)
    labels = ["A", "B", "C", "D"]
    ans_idx = int(item["ans"])

    # Yüksek kontrastlı sarı/siyah editoryal tarz (diğerlerinden bambaşka!)
    base_bg = Image.new("RGB", (W, H), (16, 18, 22))
    bd = ImageDraw.Draw(base_bg)
    for y in range(0, H, 4):
        bd.rectangle([0, y, W, y + 4], fill=_blend_rgb((24, 24, 30), (12, 12, 16), y / H))
    bd.polygon([(0, 0), (W, 0), (W, 255), (0, 200)], fill=(255, 208, 0))
    bd.line([(0, 200), (W, 255)], fill=(255, 255, 255), width=6)

    def compose_riddle(show_opts: bool, reveal: bool, mystery: bool, sec_left: int, prog: float | None, t_s: float) -> Image.Image:
        fr = base_bg.copy()
        d = ImageDraw.Draw(fr, "RGBA")
        draw_ambient_particles(d, (255, 208, 0), (255, 86, 98), t_s)
        draw_centered_text(d, f"TERS KÖŞE #{ep:02d}  ·  {diff_label}", y_center=108, font_size=36, font_kind="display", fill=(16, 16, 18))
        # Dev soru kartı
        d.rounded_rectangle([68, 300, W - 68, 760], radius=34, fill=(255, 255, 255), outline=(255, 208, 0), width=10)
        draw_pill(d, "TUZAK SORU!", y_center=300, font_size=34, bg=(255, 62, 82), fg=(255, 255, 255), pad_x=32, pad_y=10, radius=14)
        draw_wrapped_text(d, item["q"], (112, 348, W - 112, 725), font_size=56, font_kind="display", fill=(16, 18, 22), align="center", line_gap=1.22)

        if show_opts or reveal or mystery:
            for i in range(4):
                cy = 855 + i * 124
                is_ok = reveal and i == ans_idx
                bg = (0, 226, 134) if is_ok else (34, 38, 48)
                fg = (12, 20, 18) if is_ok else (255, 255, 255)
                out_c = (255, 255, 255) if is_ok else (255, 208, 0) if i % 2 == 0 else (90, 96, 112)
                d.rounded_rectangle([88, cy - 48, W - 88, cy + 48], radius=22, fill=bg, outline=out_c, width=6 if is_ok else 3)
                draw_pill(d, labels[i], y_center=cy, x_center=156, font_size=36, bg=(12, 20, 18) if is_ok else (255, 208, 0), fg=(0, 226, 134) if is_ok else (16, 16, 18), pad_x=22, pad_y=8, radius=14)
                draw_centered_text(d, item["opts"][i], y_center=cy, x_center=575, font_size=42, font_kind="bold", fill=fg, max_width=700)

        if reveal:
            draw_pill(d, item["why"], y_center=1378, font_size=32, bg=(255, 208, 0), fg=(14, 16, 18), pad_x=28, pad_y=12, radius=14, max_width=920)
        elif mystery:
            draw_pill(d, f"A, B, C, D? · ÇÖZÜM {due_label}", y_center=1378, font_size=36, bg=(255, 62, 82), fg=(255, 255, 255), pad_x=34, pad_y=14, radius=16)
        elif prog is not None:
            bx1, bx2, by = 88, W - 88, 1365
            d.rounded_rectangle([bx1, by, bx2, by + 26], radius=13, fill=(255, 255, 255))
            fw = max(14, int((bx2 - bx1 - 6) * max(0.0, min(1.0, prog))))
            d.rounded_rectangle([bx1 + 3, by + 3, bx1 + 3 + fw, by + 23], radius=10, fill=(255, 62, 82) if sec_left <= 2 else (255, 208, 0))

        draw_centered_text(d, "Acele eden düşer! Şıkkını yoruma yaz!" if not reveal else "Bunu arkadaşına at, bakalım düşecek mi?", y_center=1465, font_size=33, font_kind="bold", fill=(255, 255, 255), max_width=920)
        draw_centered_text(d, f"@{IG_HANDLE}", y_center=1545, font_size=32, font_kind="bold", fill=(255, 208, 0))
        return fr

    compose_riddle(True, False, False, 5, 1.0, 0.0).save(out_cover, "JPEG", quality=94)

    q_clip, q_dur = synth_tts(item["q"], tmp_dir / "rq.mp3", voice_profile)
    end_say = f"Cevabı yakaladın mı? Şıkkını yoruma yaz! Doğru cevap {due_label} hikayede." if hide_ans else f"Cevap {labels[ans_idx]}! {item['why']}"
    e_clip, e_dur = synth_tts(end_say, tmp_dir / "re.mp3", voice_profile)

    t_read = max(3.6, q_dur + 0.3)
    t_count = 4.5
    t_end = max(3.0, e_dur + 0.4)

    silent_mp4 = tmp_dir / "silent.mp4"
    vw = VideoWriter(silent_mp4, tmp_dir / "ff.log", None)
    for _ in range(int(round(t_read * FPS))):
        vw.write(compose_riddle(True, False, False, 5, 1.0, vw.frames / FPS))
    cnt_t = vw.frames / FPS
    n_c = int(round(t_count * FPS))
    for i in range(n_c):
        sec_l = max(1, int(math.ceil(t_count * (1 - i / n_c))))
        vw.write(compose_riddle(True, False, False, sec_l, 1 - i / n_c, vw.frames / FPS))
    end_t = vw.frames / FPS
    for _ in range(int(round(t_end * FPS))):
        vw.write(compose_riddle(True, not hide_ans, hide_ans, 0, None, vw.frames / FPS))
    total_dur = vw.close()

    r_theme = {"bg1": (16, 18, 22), "bg2": (28, 28, 34), "accent": (255, 208, 0), "muted": (230, 232, 240), "ok": (0, 226, 134), "grid_dot": (64, 64, 72)}
    sol_img, sd = render_story_shell(r_theme, ep, None, "TERS KÖŞE ÇÖZÜMÜ", f"DOĞRU ŞIK: {labels[ans_idx]}) {item['opts'][ans_idx]}", (0, 226, 134))
    sd.rounded_rectangle([76, 480, W - 76, 940], radius=32, fill=(255, 255, 255), outline=(255, 208, 0), width=8)
    draw_wrapped_text(sd, item["q"], (116, 520, W - 116, 900), font_size=48, font_kind="display", fill=(16, 18, 22), align="center", line_gap=1.22)
    sd.rounded_rectangle([76, 1005, W - 76, 1400], radius=32, fill=(14, 72, 48), outline=(0, 226, 134), width=8)
    draw_pill(sd, "NEDEN?", y_center=1068, font_size=34, bg=(0, 226, 134), fg=(10, 18, 16), pad_x=32, pad_y=10, radius=14)
    draw_wrapped_text(sd, item["why"], (116, 1120, W - 116, 1365), font_size=46, font_kind="bold", fill=(255, 255, 255), align="center", line_gap=1.24)
    sol_img.convert("RGB").save(out_sol, "JPEG", quality=94)

    sfx_wav, audio_m4a = tmp_dir / "sfx.wav", tmp_dir / "audio.m4a"
    cues = [("pop", 0.06), ("go", cnt_t)] + [("tick", cnt_t + s) for s in range(1, 5)] + [("whoosh" if hide_ans else "reveal", end_t)]
    build_sfx_wav(total_dur, cues, sfx_wav, style_idx=1)
    mix_audio_clips(sfx_wav, [(q_clip, 0.08), (e_clip, end_t + 0.05)], audio_m4a)
    finalize_mp4(silent_mp4, audio_m4a, out_mp4)

    return {
        "game_type": "RIDDLE",
        "variant": item["id"],
        "first_comment": "Acele etmeden oku! A, B, C, D — doğru şıkkı bulduysan yorumda bırak! 🧠",
        "caption": make_caption(
            diff_label,
            f"🤯 {item['q']} — Acele edenlerin çoğu ters köşeye düşüyor!",
            send_hook,
            due_label,
            ["bilmece", "terskose", "mantiksorusu", "zekatesti"],
        ),
    }


# ---------------- FORMAT 4: İMKÂNSIZ İKİLEM (BÖLÜNMÜŞ 1 vs 2 EKRAN) ----------------

def build_game_dilemma(ctx: dict, out_mp4: Path, out_cover: Path, out_sol: Path) -> dict:
    ep, rng, tmp_dir = ctx["episode"], ctx["rng"], ctx["tmp_dir"]
    due_label, diff_label = ctx["due_label"], ctx["diff_label"]
    voice_profile, send_hook = ctx["voice_profile"], ctx["send_hook"]

    item = choose_fresh(ctx["scenarios"]["dilemma"], lambda x: x["id"], "DILEMMA", ctx["recent_variants"], rng)

    def compose_split(sec_left: int, prog: float | None, pulse_idx: int = -1, t_s: float = 0.0) -> Image.Image:
        img = Image.new("RGB", (W, H), (14, 16, 22))
        d = ImageDraw.Draw(img, "RGBA")
        # Üst (1): Mercan kırmızısı, Alt (2): Elektrik mavisi
        top_c1, top_c2 = (242, 62, 86), (186, 28, 62)
        bot_c1, bot_c2 = (14, 138, 228), (12, 86, 178)
        for y in range(0, H // 2, 4):
            d.rectangle([0, y, W, y + 4], fill=_blend_rgb(top_c1, top_c2, y / (H / 2)))
        for y in range(H // 2, H, 4):
            d.rectangle([0, y, W, y + 4], fill=_blend_rgb(bot_c1, bot_c2, (y - H / 2) / (H / 2)))
        d.line([(0, H // 2), (W, H // 2)], fill=(255, 255, 255), width=12)
        if pulse_idx == 0:
            d.rectangle([16, 16, W - 16, H // 2 - 12], outline=(255, 232, 84), width=14)
        elif pulse_idx == 1:
            d.rectangle([16, H // 2 + 12, W - 16, H - 16], outline=(255, 232, 84), width=14)

        draw_ambient_particles(d, (255, 255, 255), (255, 224, 60), t_s)
        draw_pill(d, f"BÖLÜM #{ep:02d}  ·  {tr_upper(item['title'])}", y_center=210, font_size=34, bg=(14, 16, 24), fg=(255, 218, 42), pad_x=34, pad_y=12, radius=16)

        draw_pill(d, "1. SEÇENEK", y_center=370, font_size=34, bg=(255, 255, 255), fg=(186, 28, 62), pad_x=34, pad_y=10, radius=16)
        draw_wrapped_text(d, item["a"], (96, 445, W - 96, 800), font_size=62, font_kind="display", fill=(255, 255, 255), align="center", line_gap=1.20, stroke_w=4, stroke_fill=(32, 8, 16))

        # Orta VEYA rozeti
        d.ellipse([440, H // 2 - 92, 640, H // 2 + 92], fill=(255, 218, 12), outline=(255, 255, 255), width=10)
        draw_centered_text(d, "VEYA", y_center=H // 2, font_size=56, font_kind="display", fill=(16, 18, 22))

        draw_pill(d, "2. SEÇENEK", y_center=1130, font_size=34, bg=(255, 255, 255), fg=(12, 86, 178), pad_x=34, pad_y=10, radius=16)
        draw_wrapped_text(d, item["b"], (96, 1195, W - 96, 1500), font_size=62, font_kind="display", fill=(255, 255, 255), align="center", line_gap=1.20, stroke_w=4, stroke_fill=(8, 20, 42))

        if prog is not None:
            bx1, bx2, by = 92, W - 92, 1545
            d.rounded_rectangle([bx1, by, bx2, by + 22], radius=11, fill=(255, 255, 255, 240))
            fw = max(14, int((bx2 - bx1 - 6) * max(0.0, min(1.0, prog))))
            d.rounded_rectangle([bx1 + 3, by + 3, bx1 + 3 + fw, by + 19], radius=8, fill=(255, 218, 12))
        draw_centered_text(d, "YORUMA '1' YA DA '2' YAZ!", y_center=1615, font_size=38, font_kind="display", fill=(255, 255, 255), stroke_w=3, stroke_fill=(10, 12, 20))
        draw_centered_text(d, f"@{IG_HANDLE}", y_center=1688, font_size=30, font_kind="bold", fill=(255, 228, 100))
        return img

    compose_split(5, 1.0, -1, 0.0).save(out_cover, "JPEG", quality=94)

    c0, d0 = synth_tts(f"{item['title']}. Bir: {item['a']}.", tmp_dir / "d0.mp3", voice_profile)
    c1, d1 = synth_tts(f"Yoksa iki: {item['b']}?", tmp_dir / "d1.mp3", ("tr-TR-EmelNeural", "+14%"))
    c2, d2 = synth_tts("Seçimin ne? Yoruma bir ya da iki yaz, sebebini savun!", tmp_dir / "d2.mp3", voice_profile)

    t0 = max(2.6, d0 + 0.15)
    t1 = max(2.6, d1 + 0.15)
    t2 = max(3.6, d2 + 0.60)

    silent_mp4 = tmp_dir / "silent.mp4"
    vw = VideoWriter(silent_mp4, tmp_dir / "ff.log", None)
    for _ in range(int(round(t0 * FPS))):
        vw.write(compose_split(5, 1.0, 0, vw.frames / FPS))
    t_b = vw.frames / FPS
    for _ in range(int(round(t1 * FPS))):
        vw.write(compose_split(5, 1.0, 1, vw.frames / FPS))
    t_end = vw.frames / FPS
    n_e = int(round(t2 * FPS))
    for i in range(n_e):
        vw.write(compose_split(max(1, 3 - (i // FPS)), 1.0 - i / n_e, -1, vw.frames / FPS))
    total_dur = vw.close()

    # Story: Uydurma istatistik yok — dürüst tartışma & oy çağrısı!
    dl_theme = {"bg1": (16, 20, 32), "bg2": (30, 18, 36), "accent": (255, 218, 12), "muted": (222, 228, 244), "ok": (255, 218, 12), "grid_dot": (64, 58, 92)}
    sol_img, sd = render_story_shell(dl_theme, ep, None, "TARTIŞMA ZAMANI!", tr_upper(item["title"]), (255, 218, 12))
    sd.rounded_rectangle([82, 480, W - 82, 830], radius=32, fill=(214, 42, 72), outline=(255, 255, 255), width=6)
    draw_pill(sd, "1. SEÇENEK", y_center=540, font_size=30, bg=(255, 255, 255), fg=(186, 28, 62), pad_x=28, pad_y=8, radius=12)
    draw_wrapped_text(sd, item["a"], (120, 585, W - 120, 795), font_size=48, font_kind="display", fill=(255, 255, 255), align="center", line_gap=1.22)
    sd.rounded_rectangle([82, 920, W - 82, 1270], radius=32, fill=(14, 114, 204), outline=(255, 255, 255), width=6)
    draw_pill(sd, "2. SEÇENEK", y_center=980, font_size=30, bg=(255, 255, 255), fg=(12, 86, 178), pad_x=28, pad_y=8, radius=12)
    draw_wrapped_text(sd, item["b"], (120, 1025, W - 120, 1235), font_size=48, font_kind="display", fill=(255, 255, 255), align="center", line_gap=1.22)
    draw_pill(sd, "SEN 1 Mİ, 2 Mİ SEÇTİN?", y_center=1380, font_size=40, bg=(255, 218, 12), fg=(14, 16, 18), pad_x=38, pad_y=14, radius=18)
    draw_centered_text(sd, "En ikna edici gerekçeyi yorumda sabitliyoruz!", y_center=1482, font_size=32, font_kind="bold", fill=(255, 255, 255))
    sol_img.convert("RGB").save(out_sol, "JPEG", quality=94)

    sfx_wav, audio_m4a = tmp_dir / "sfx.wav", tmp_dir / "audio.m4a"
    build_sfx_wav(total_dur, [("pop", 0.06), ("whoosh", t_b), ("go", t_end), ("tick", t_end + 1.0), ("tick", t_end + 2.0)], sfx_wav, style_idx=3)
    mix_audio_clips(sfx_wav, [(c0, 0.05), (c1, t_b + 0.05), (c2, t_end + 0.05)], audio_m4a)
    finalize_mp4(silent_mp4, audio_m4a, out_mp4)

    return {
        "game_type": "DILEMMA",
        "variant": item["id"],
        "first_comment": "1 mi, 2 mi? Sadece rakamı değil, nedenini de yaz — bakalım kim ikna edecek! 🔥",
        "caption": make_caption(
            diff_label,
            f"⚔️ ZOR SEÇİM: 1) {item['a']}  |  2) {item['b']}",
            send_hook,
            due_label,
            ["hangisinisecersin", "ikilem", "anket", "tartisma"],
            story_note="Tartışma kartı",
        ),
    }


# ---------------- FORMAT 5: RENK TUZAĞI (STROOP — HIZLI VİRAL) ----------------

def build_game_stroop(ctx: dict, out_mp4: Path, out_cover: Path, out_sol: Path) -> dict:
    theme, ep, rng, tmp_dir = ctx["theme"], ctx["episode"], ctx["rng"], ctx["tmp_dir"]
    bg_video, bg_frame, use_vbg = ctx["bg_video"], ctx["bg_frame"], ctx["use_vbg"]
    hide_ans, due_label, diff_label = ctx["hide_answer"], ctx["due_label"], ctx["diff_label"]
    voice_profile, send_hook = ctx["voice_profile"], ctx["send_hook"]

    color_items = list(OBJ_COLORS.items())
    target_name, target_rgb = choose_fresh(color_items, lambda x: x[0], "STROOP", ctx["recent_variants"], rng)
    other_cols = [(n, c) for n, c in color_items if n != target_name]
    n_items, target_count = rng.randint(10, 12), rng.randint(3, 5)
    slots = ["T"] * target_count + ["D"] * (n_items - target_count)
    rng.shuffle(slots)
    sequence = []
    for k in slots:
        if k == "T":
            sequence.append((rng.choice(other_cols)[0], target_name, target_rgb, True))
        else:
            ink_n, ink_c = rng.choice(other_cols)
            word_n = target_name if rng.random() < 0.55 else rng.choice([n for n, _ in color_items if n != ink_n])
            sequence.append((word_n, ink_n, ink_c, False))
    opt_set = _make_four_options(target_count, 1, min(8, n_items - 1))
    labels, correct_idx = ["A", "B", "C", "D"], opt_set.index(target_count)
    hit_nums = [i + 1 for i, it in enumerate(sequence) if it[3]]

    cov, cd = new_static_canvas(theme, bg_frame)
    draw_frame_corners(cd, theme["accent"])
    draw_pill(cd, f"BÖLÜM #{ep:02d}  ·  RENK TUZAĞI", y_center=300, font_size=34, bg=theme["accent"], fg=(12, 14, 24), pad_x=34, pad_y=12, radius=16)
    draw_centered_text(cd, "BEYNİN YANACAK!", y_center=460, font_size=90, font_kind="display", fill=(255, 255, 255), stroke_w=5, stroke_fill=(6, 8, 18))
    cd.rounded_rectangle([120, 620, W - 120, 1180], radius=34, fill=(10, 14, 28, 236), outline=target_rgb, width=8)
    draw_centered_text(cd, other_cols[0][0], y_center=900, font_size=160, font_kind="display", fill=target_rgb, max_width=740, stroke_w=5, stroke_fill=(4, 6, 12))
    draw_pill(cd, f"YAZIYI DEĞİL · {target_name} RENGİ SAY", y_center=1310, font_size=36, bg=target_rgb, fg=(10, 14, 24), pad_x=34, pad_y=14, radius=16)
    draw_centered_text(cd, f"@{IG_HANDLE}", y_center=1440, font_size=32, font_kind="bold", fill=(255, 255, 255))
    cov.convert("RGB").save(out_cover, "JPEG", quality=94)

    def draw_flash(t_s: float, idx: int | None, word_txt: str, ink_rgb: tuple, sub_txt: str, prog: float, pop_scale: float = 1.0) -> Image.Image:
        fr, d = new_frame_canvas(theme, use_vbg, t_s)
        draw_header(d, theme, "RENK TUZAĞI", ep, f"{target_name} RENGİ SAY!", sub_txt, urgent=(prog < 0.25))
        d.rounded_rectangle([72, 480, W - 72, 1340], radius=36, fill=_rgba(theme["panel"], 172), outline=theme["panel_border"], width=5)
        draw_pill(d, f"HEDEF: {target_name}", y_center=558, font_size=34, bg=target_rgb, fg=(10, 14, 24), pad_x=32, pad_y=10, radius=14)
        if idx is not None:
            pd = int(18 * (1.0 - pop_scale))
            d.rounded_rectangle([120 + pd, 650 + pd, W - 120 - pd, 1140 - pd], radius=32, fill=(10, 14, 26, 242), outline=theme["accent"], width=7)
            draw_centered_text(d, word_txt, y_center=895, font_size=int(156 * max(0.82, pop_scale)), font_kind="display", fill=ink_rgb, max_width=760, stroke_w=5, stroke_fill=(4, 6, 12))
            draw_pill(d, f"#{idx + 1}", y_center=708, x_center=190, font_size=30, bg=_rgba(theme["panel"], 235), fg=theme["muted"], pad_x=16, pad_y=6, radius=10)
        else:
            d.rounded_rectangle([120, 650, W - 120, 1140], radius=32, fill=(10, 14, 26, 215), outline=_rgba(theme["grid_dot"], 220), width=4)
            draw_centered_text(d, "•", y_center=895, font_size=120, font_kind="display", fill=theme["muted"])
        spacing = min(62, 820 // max(1, n_items))
        x0 = W / 2 - ((n_items - 1) * spacing) / 2
        cur_i = idx if idx is not None else -1
        for k in range(n_items):
            cx = x0 + k * spacing
            col_d = theme["accent"] if k == cur_i else (_rgba(theme["ok"], 210) if k < cur_i else _rgba(theme["grid_dot"], 200))
            r = 14 if k == cur_i else 10
            d.ellipse([cx - r, 1240 - r, cx + r, 1240 + r], fill=col_d)
        draw_footer(d, theme, "YAZIYI DEĞİL, RENGİ SAY!", progress=prog)
        return fr

    silent_mp4 = tmp_dir / "silent.mp4"
    vw = VideoWriter(silent_mp4, tmp_dir / "ff.log", bg_video)
    for fi in range(18):
        vw.write(draw_flash(vw.frames / FPS, None, "", target_rgb, "Başladı!", 1.0, ease_out_back(fi / 17.0)))
    cues = [("go", vw.frames / FPS)]
    show_f, gap_f = 20, 3
    tot_f = n_items * (show_f + gap_f)
    el = 0
    for idx, (w_n, _, ink_c, _) in enumerate(sequence):
        cues.append(("pop", vw.frames / FPS))
        for sf in range(show_f):
            vw.write(draw_flash(vw.frames / FPS, idx, w_n, ink_c, f"KART {idx + 1} / {n_items}", 1.0 - (el + sf) / tot_f, ease_out_back(min(1.0, (sf + 1) / 4.0))))
        el += show_f
        for gf in range(gap_f):
            vw.write(draw_flash(vw.frames / FPS, None, "", target_rgb, "...", 1.0 - (el + gf) / tot_f))
        el += gap_f

    def draw_opts(t_s: float, show_ans: bool, myst: bool) -> Image.Image:
        fr, d = new_frame_canvas(theme, use_vbg, t_s)
        title = f"TAM {target_count} KEZ!" if show_ans else f"KAÇ KEZ {target_name}?"
        sub = f"Kartlar: {', '.join(f'#{n}' for n in hit_nums)}" if show_ans else (f"Çözüm {due_label} Story'de!" if myst else "Yazıya değil renge göre seç!")
        draw_header(d, theme, "ÇÖZÜM" if show_ans else ("YORUMA YAZ" if myst else "SON KARAR"), ep, title, sub)
        d.rounded_rectangle([68, 480, W - 68, 1340], radius=36, fill=_rgba(theme["panel"], 186), outline=theme["ok"] if show_ans else theme["panel_border"], width=6)
        for i, (cx, cy) in enumerate(((320, 690), (760, 690), (320, 910), (760, 910))):
            ok = show_ans and i == correct_idx
            d.rounded_rectangle([cx - 185, cy - 82, cx + 185, cy + 82], radius=24, fill=theme["ok"] if ok else _rgba(theme["bg1"], 224), outline=theme["ok"] if ok else theme["grid_dot"], width=6)
            draw_centered_text(d, f"{labels[i]})  {opt_set[i]}", y_center=cy, x_center=cx, font_size=66, font_kind="display", fill=(10, 18, 16) if ok else (255, 255, 255))
        draw_pill(d, f"DOĞRU: {labels[correct_idx]}) {target_count}" if show_ans else f"A, B, C, D? · ÇÖZÜM {due_label}", y_center=1150, font_size=38, bg=theme["ok"] if show_ans else theme["accent"], fg=(10, 16, 18), pad_x=36, pad_y=14, radius=18)
        draw_footer(d, theme, "Hangi şık? Yorumda bırak!")
        return fr

    gt = vw.frames / FPS
    if hide_ans:
        for _ in range(90):
            vw.write(draw_opts(vw.frames / FPS, False, True))
        cues += [("tick", gt + 0.7), ("tick", gt + 1.6), ("whoosh", gt + 2.4)]
        tail = [(f"Kaç kez {tr_lower(target_name)} renk geçti? Yoruma yaz!", gt + 0.05)]
    else:
        for _ in range(72):
            vw.write(draw_opts(vw.frames / FPS, False, False))
        rt = vw.frames / FPS
        for _ in range(60):
            vw.write(draw_opts(vw.frames / FPS, True, False))
        cues += [("tick", gt + 0.7), ("tick", gt + 1.5), ("reveal", rt)]
        tail = [(f"Kaç kez {tr_lower(target_name)} renk?", gt + 0.05), (f"Doğru cevap {target_count}!", rt + 0.05)]
    total_dur = vw.close()

    sol_img, sd = render_story_shell(theme, ep, bg_frame, f"BÖLÜM #{ep:02d} ÇÖZÜMÜ", f"{target_name}: {target_count} KEZ ({labels[correct_idx]})")
    sd.rounded_rectangle([64, 468, W - 64, 1340], radius=34, fill=_rgba(theme["panel"], 214), outline=theme["ok"], width=7)
    cw, ch, g = 212, 224, 14
    gx0, gy0 = (W - (4 * cw + 3 * g)) // 2, 516
    for i, (w_n, _, ink_c, is_hit) in enumerate(sequence):
        r, c = divmod(i, 4)
        bx, by = gx0 + c * (cw + g), gy0 + r * (ch + g)
        sd.rounded_rectangle([bx, by, bx + cw, by + ch], radius=20, fill=(18, 66, 56, 240) if is_hit else (12, 16, 28, 220), outline=theme["ok"] if is_hit else _rgba(theme["grid_dot"], 190), width=8 if is_hit else 3)
        draw_pill(sd, f"#{i + 1}", y_center=by + 30, x_center=bx + 42, font_size=22, bg=theme["ok"] if is_hit else theme["panel"], fg=(10, 18, 16) if is_hit else theme["muted"], pad_x=10, pad_y=3, radius=8)
        draw_centered_text(sd, w_n, y_center=by + ch / 2 + 6, x_center=bx + cw / 2, font_size=40, font_kind="display", fill=ink_c, max_width=cw - 24, stroke_w=2, stroke_fill=(4, 6, 12))
    sol_img.convert("RGB").save(out_sol, "JPEG", quality=94)

    sfx_wav, audio_m4a = tmp_dir / "sfx.wav", tmp_dir / "audio.m4a"
    build_sfx_wav(total_dur, cues, sfx_wav, style_idx=2)
    mix_audio_from_cues(sfx_wav, [(f"Yazıyı okuma! Sadece {tr_lower(target_name)} rengi say!", 0.08)] + tail, audio_m4a, tmp_dir, voice_profile)
    finalize_mp4(silent_mp4, audio_m4a, out_mp4)

    return {
        "game_type": "STROOP",
        "variant": target_name,
        "first_comment": f"Yazıya kanmadan {tr_lower(target_name)} rengi kaç kez gördün? Şıkkını yaz! 🎨",
        "caption": make_caption(diff_label, f"🧠 Yazıyı DEĞİL sadece {target_name} yazı rengini say! Kaçıncı kartta şaşırdın?", send_hook, due_label, ["renktuzagi", "strooptesti", "beyinoyunu", "dikkattesti"]),
    }


# ---------------- FORMAT 6: HAFIZA ŞOKU (MEMORY — HIZLI VİRAL) ----------------

def build_game_memory(ctx: dict, out_mp4: Path, out_cover: Path, out_sol: Path) -> dict:
    theme, ep, rng, tmp_dir = ctx["theme"], ctx["episode"], ctx["rng"], ctx["tmp_dir"]
    bg_video, bg_frame, use_vbg = ctx["bg_video"], ctx["bg_frame"], ctx["use_vbg"]
    hide_ans, due_label, diff_label = ctx["hide_answer"], ctx["due_label"], ctx["diff_label"]
    voice_profile, send_hook = ctx["voice_profile"], ctx["send_hook"]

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
    ]
    rng.shuffle(catalog)
    changed_idx = rng.randint(0, 8)
    before_items = [(k, c, a, va) for k, c, a, va, _, _ in catalog]
    after_items = list(before_items)
    ck, cc, ca, cva, cvb, cdesc = catalog[changed_idx]
    if cvb and rng.random() < 0.55:
        after_items[changed_idx] = (ck, cc, ca, cvb)
        sol_desc = cdesc
    else:
        after_items[changed_idx] = (ck, _pick_distinct_color(cc, list(OBJ_COLORS.values())), ca, cva)
        sol_desc = "Rengi değişti"
    win_num = changed_idx + 1
    ex_num = "7" if win_num != 7 else "4"

    def draw_grid(img_c: Image.Image, d_c: ImageDraw.ImageDraw, items: list, reveal: bool = False, urgent: bool = False, alpha: int = 180):
        d_c.rounded_rectangle([96, 480, W - 96, 1344], radius=34, fill=_rgba(theme["panel"], alpha), outline=theme["ok"] if reveal else (theme["danger"] if urgent else theme["panel_border"]), width=7 if (reveal or urgent) else 5)
        cell, gap = 246, 24
        x0, y0 = (W - (3 * cell + 2 * gap)) // 2, 516
        for idx, (k, c, a, v) in enumerate(items):
            r, col_i = divmod(idx, 3)
            bx, by = x0 + col_i * (cell + gap), y0 + r * (cell + gap)
            chg = reveal and idx == changed_idx
            d_c.rounded_rectangle([bx, by, bx + cell, by + cell], radius=26, fill=(18, 66, 56, 242) if chg else _rgba(theme["bg1"], 224), outline=theme["ok"] if chg else _rgba(theme["grid_dot"], 235), width=9 if chg else 4)
            draw_pill(d_c, str(idx + 1), y_center=by + 30, x_center=bx + 36, font_size=26, bg=theme["ok"] if chg else _rgba(theme["panel"], 238), fg=(10, 18, 16) if chg else theme["accent"], pad_x=12, pad_y=4, radius=10)
            paste_center(img_c, get_sprite(k, 160, c, v, a), bx + cell / 2, by + cell / 2 + 8, 1.0 if (not reveal or chg) else 0.42)

    cov, cd = new_static_canvas(theme, bg_frame)
    draw_frame_corners(cd, theme["accent"])
    draw_pill(cd, f"BÖLÜM #{ep:02d}  ·  HAFIZA ŞOKU", y_center=260, font_size=34, bg=theme["accent"], fg=(12, 14, 24), pad_x=34, pad_y=12, radius=16)
    draw_centered_text(cd, "HANGİSİ DEĞİŞTİ?", y_center=385, font_size=80, font_kind="display", fill=(255, 255, 255), stroke_w=5, stroke_fill=(6, 8, 18))
    draw_grid(cov, cd, before_items, False, False, 200)
    draw_pill(cd, "4 SANİYEN VAR!", y_center=1430, font_size=38, bg=theme["accent2"], fg=(10, 14, 24), pad_x=38, pad_y=14, radius=18)
    cov.convert("RGB").save(out_cover, "JPEG", quality=94)

    silent_mp4 = tmp_dir / "silent.mp4"
    vw = VideoWriter(silent_mp4, tmp_dir / "ff.log", bg_video)
    for i in range(120):
        sec_l = 4 - (i // 30)
        fr, d = new_frame_canvas(theme, use_vbg, vw.frames / FPS)
        draw_header(d, theme, diff_label if sec_l > 1 else "DİKKAT!", ep, "AKLINDA TUT!", f"EZBERLE: {sec_l} SN", urgent=(sec_l <= 1))
        draw_grid(fr, d, before_items, False, sec_l <= 1)
        draw_footer(d, theme, "Tüm kutulara ve renklerine dikkat!", progress=1.0 - i / 120)
        vw.write(fr)
    wipe_t = vw.frames / FPS
    for i in range(24):
        fr, d = new_frame_canvas(theme, use_vbg, vw.frames / FPS)
        draw_header(d, theme, "HAFIZA ŞOKU", ep, "1 KUTU DEĞİŞTİ!", "Gözünü aç!")
        d.rounded_rectangle([96, 480, W - 96, 1344], radius=34, fill=_rgba(theme["accent"], 240 if i % 6 < 3 else 200), outline=(255, 255, 255), width=8)
        draw_centered_text(d, "HANGİSİ DEĞİŞTİ?", y_center=900, font_size=82, font_kind="display", fill=(10, 14, 24), max_width=760)
        draw_footer(d, theme, "Açılıyor...")
        vw.write(fr)
    after_t = vw.frames / FPS
    for i in range(120):
        sec_l = 4 - (i // 30)
        fr, d = new_frame_canvas(theme, use_vbg, vw.frames / FPS)
        draw_header(d, theme, "HANGİSİ?", ep, "DEĞİŞEN KUTUYU BUL!", f"KALAN: {sec_l} SN", urgent=(sec_l <= 1))
        draw_grid(fr, d, after_items, False, sec_l <= 1)
        draw_footer(d, theme, f"Rakamı yaz (Ör: {ex_num})", progress=1.0 - i / 120)
        vw.write(fr)
    end_t = vw.frames / FPS
    if hide_ans:
        for _ in range(78):
            fr, d = new_frame_canvas(theme, use_vbg, vw.frames / FPS)
            draw_header(d, theme, "YORUMA YAZ", ep, "BULDUN MU?", f"Çözüm {due_label} Story'de!")
            draw_grid(fr, d, after_items)
            draw_footer(d, theme, f"Kutu no yaz (Ör: {ex_num})", progress=0.0)
            vw.write(fr)
        cues_e, tts_e = [("whoosh", end_t)], [("Hangi kutu değişti? Rakamını yoruma yaz!", end_t + 0.05)]
    else:
        for _ in range(72):
            fr, d = new_frame_canvas(theme, use_vbg, vw.frames / FPS)
            draw_header(d, theme, "ÇÖZÜM", ep, f"KUTU #{win_num} DEĞİŞTİ!", sol_desc)
            draw_grid(fr, d, after_items, True)
            draw_footer(d, theme, "Geri sarmadan bildin mi?")
            vw.write(fr)
        cues_e, tts_e = [("reveal", end_t)], [(f"Değişen kutu {win_num} numara!", end_t + 0.05)]
    total_dur = vw.close()

    sol_img, sd = render_story_shell(theme, ep, bg_frame, f"BÖLÜM #{ep:02d} ÇÖZÜMÜ", f"KUTU #{win_num} ({sol_desc})")
    draw_grid(sol_img, sd, after_items, True, alpha=214)
    b_it, a_it = before_items[changed_idx], after_items[changed_idx]
    sd.rounded_rectangle([140, 1380, 450, 1528], radius=22, fill=_rgba(theme["bg1"], 236), outline=theme["accent2"], width=4)
    sd.rounded_rectangle([630, 1380, 940, 1528], radius=22, fill=_rgba(theme["bg1"], 236), outline=theme["ok"], width=5)
    paste_center(sol_img, get_sprite(b_it[0], 108, b_it[1], b_it[3], b_it[2]), 295, 1456)
    paste_center(sol_img, get_sprite(a_it[0], 108, a_it[1], a_it[3], a_it[2]), 785, 1456)
    draw_centered_text(sd, "→", y_center=1456, x_center=540, font_size=64, font_kind="display", fill=theme["accent"])
    sol_img.convert("RGB").save(out_sol, "JPEG", quality=94)

    sfx_wav, audio_m4a = tmp_dir / "sfx.wav", tmp_dir / "audio.m4a"
    build_sfx_wav(total_dur, [("go", 0.05)] + [("tick", float(s)) for s in range(4)] + [("whoosh", wipe_t)] + [("tick", after_t + s) for s in range(4)] + cues_e, sfx_wav, style_idx=3)
    mix_audio_from_cues(sfx_wav, [("Hafıza şoku! Dört saniye ezberle!", 0.05), ("Bir tanesi değişti! Hangisi?", wipe_t + 0.05)] + tts_e, audio_m4a, tmp_dir, voice_profile)
    finalize_mp4(silent_mp4, audio_m4a, out_mp4)

    return {
        "game_type": "MEMORY",
        "variant": f"{ck}_{sol_desc[:6]}",
        "first_comment": f"Geri sarmadan bulanlar rakamı yazsın (örn: {ex_num})! 🧠",
        "caption": make_caption(diff_label, "🧠 4 saniyede ezberle! Perde kalkınca TEK bir kutu değişti — hangisi? (1–9)", send_hook, due_label, ["hafizatesti", "hafizaoyunu", "dikkattesti", "gorselzeka"]),
    }


# ---------------- MOD SEÇİMİ VE HAZIRLIK ----------------

GAME_BUILDERS = {
    "DETECTIVE": build_game_detective,
    "ZOOM_PHOTO": build_game_zoom_photo,
    "DILEMMA": build_game_dilemma,
    "RIDDLE": build_game_riddle,
    "STROOP": build_game_stroop,
    "MEMORY": build_game_memory,
}

MODE_ALIASES = {
    "DETECTIVE": "DETECTIVE", "DEDEKTIF": "DETECTIVE", "KIM_YALAN": "DETECTIVE",
    "ZOOM_PHOTO": "ZOOM_PHOTO", "ZOOM": "ZOOM_PHOTO", "FOTO_TAHMIN": "ZOOM_PHOTO",
    "DILEMMA": "DILEMMA", "IKILEM": "DILEMMA", "ANKET": "DILEMMA",
    "RIDDLE": "RIDDLE", "BILMECE": "RIDDLE", "TERS_KOSE": "RIDDLE",
    "STROOP": "STROOP", "RENK_TUZAGI": "STROOP",
    "MEMORY": "MEMORY", "HAFIZA_SOKU": "MEMORY",
}


def pick_game_type(requested: str, episode: int) -> str:
    req = tr_upper((requested or "auto").strip())
    if req in MODE_ALIASES:
        return MODE_ALIASES[req]
    # 6 tamamen farklı ritim ve görsel tarz: 4 yeni format + 2 favori hızlı mod
    order = ["DETECTIVE", "ZOOM_PHOTO", "DILEMMA", "RIDDLE", "STROOP", "MEMORY"]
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
    send_hook = SEND_HOOKS[episode % len(SEND_HOOKS)]
    ts = int(time.time())

    is_boss = now_trt.hour >= 20
    diff_label = "ZOR · BOSS" if is_boss else ("ORTA" if now_trt.hour >= 15 else "ISINMA")
    hide_answer = True if HIDE_SOLUTION_MODE == "all" else (False if HIDE_SOLUTION_MODE == "none" else is_boss)
    due_label = next_story_label(now_trt)

    bg_video, used_vid, next_q_idx, used_local_asset, bg_frame = None, "", int(state.get("query_idx", 0)), "", None
    if game_type in ("STROOP", "MEMORY"):
        bg_raw = tmp_dir / "bg_raw.mp4"
        bg_video, used_vid, next_q_idx = fetch_pixabay_video(state, bg_raw)
        if bg_video is None:
            bg_video, used_local_asset = pick_local_asset(state, bg_raw)
        bg_frame = extract_bg_frame(bg_video, tmp_dir / "bg_frame.jpg") if bg_video else None

    video_name = f"reel_ep{episode:02d}_{ts}.mp4"
    cover_name = f"cover_ep{episode:02d}_{ts}.jpg"
    sol_name = f"solution_ep{episode:02d}_{ts}.jpg"

    rng = random.Random(ts ^ (episode * 7919))
    print(f"[PREPARE] ep=#{episode:02d} | game={game_type} | level={diff_label} | hide_ans={hide_answer} | voice={voice_profile[0]} | story={due_label}")

    ctx = {
        "theme": theme, "episode": episode, "rng": rng, "tmp_dir": tmp_dir, "state": state,
        "scenarios": load_custom_scenarios(), "bg_video": bg_video, "bg_frame": bg_frame,
        "use_vbg": bg_video is not None, "hide_answer": hide_answer, "due_label": due_label,
        "diff_label": diff_label, "voice_profile": voice_profile, "send_hook": send_hook,
        "recent_variants": state.get("recent_variants", []),
    }
    meta = GAME_BUILDERS[game_type](ctx, OUTPUT_DIR / video_name, OUTPUT_DIR / cover_name, OUTPUT_DIR / sol_name)

    shutil.copy2(OUTPUT_DIR / sol_name, SOLUTIONS_DIR / sol_name)
    keep_files = {sol_name}
    prev_pend = state.get("pending_solution")
    if isinstance(prev_pend, dict) and prev_pend.get("file"):
        keep_files.add(prev_pend["file"])
    for old_f in sorted(SOLUTIONS_DIR.glob("solution_*.jpg"), key=lambda p: p.stat().st_mtime)[:-4]:
        if old_f.name not in keep_files:
            old_f.unlink(missing_ok=True)
    shutil.rmtree(tmp_dir, ignore_errors=True)

    manifest = {
        "episode": episode, "game_type": meta.get("game_type", game_type),
        "difficulty": diff_label, "hide_answer": hide_answer, "due_label": due_label,
        "variant": meta.get("variant", ""), "used_video_id": used_vid,
        "used_photo_id": meta.get("used_photo_id", ""), "used_local_asset": used_local_asset,
        "next_query_idx": next_q_idx, "video_file": video_name, "cover_file": cover_name,
        "solution_file": sol_name, "first_comment": meta.get("first_comment", ""),
        "caption": meta["caption"], "generated_at": now_trt.isoformat(),
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[PREPARE OK] video={video_name} | game={manifest['game_type']} | variant={manifest['variant']}")


# ---------------- INSTAGRAM GRAPH API YAYIN ----------------

def wait_for_url(url: str, timeout_s: int = 90) -> None:
    deadline, last_status = time.time() + timeout_s, None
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
    resp = requests.post(f"https://graph.facebook.com/{GRAPH_VERSION}/{endpoint}", data={**payload, "access_token": IG_ACCESS_TOKEN}, timeout=60)
    data = resp.json()
    if resp.status_code >= 400 or "error" in data:
        raise RuntimeError(f"IG API POST hatası ({endpoint}): {data}")
    return data


def ig_wait_container(container_id: str, timeout_s: int = 300) -> None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        data = requests.get(f"https://graph.facebook.com/{GRAPH_VERSION}/{container_id}", params={"fields": "status_code,status", "access_token": IG_ACCESS_TOKEN}, timeout=30).json()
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
        return ig_post(f"{media_id}/comments", {"message": message}).get("id")
    except Exception as exc:
        print(f"[WARN] İlk yorum atılamadı: {exc}")
        return None


def _publish_story_file(sol_file: str, ep_num: int | str) -> str:
    sol_url = f"https://raw.githubusercontent.com/{REPO_SLUG}/main/solutions/{sol_file}"
    wait_for_url(sol_url, timeout_s=90)
    scid = ig_post(f"{IG_USER_ID}/media", {"media_type": "STORIES", "image_url": sol_url})["id"]
    ig_wait_container(scid, timeout_s=180)
    return ig_post(f"{IG_USER_ID}/media_publish", {"creation_id": scid}).get("id")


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
    ep_num, sol_file = pending.get("episode"), pending["file"]
    if DRY_RUN:
        print(f"[SKIP DRY_RUN] Story: #{ep_num} | file={sol_file} | local_ok={(SOLUTIONS_DIR / sol_file).exists()}")
        return
    if not IG_USER_ID or not IG_ACCESS_TOKEN or not REPO_SLUG:
        raise ValueError("IG_USER_ID, IG_ACCESS_TOKEN veya REPO_SLUG eksik.")
    story_id = _publish_story_file(sol_file, ep_num)
    _attach_story_to_history(state, ep_num, story_id)
    state["pending_solution"] = None
    save_state(state)
    notify_telegram(f"@{IG_HANDLE} #{ep_num} Çözüm Story yayında! ID={story_id}")


def stage_publish_reel() -> None:
    if DRY_RUN:
        print("[SKIP] DRY_RUN=true olduğu için yayın atlandı.")
        return
    if not MANIFEST_PATH.exists():
        raise FileNotFoundError("output/manifest.json bulunamadı.")
    if not IG_USER_ID or not IG_ACCESS_TOKEN or not REPO_SLUG:
        raise ValueError("IG_USER_ID, IG_ACCESS_TOKEN veya REPO_SLUG eksik.")

    m = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    state = load_state()

    prev = state.get("pending_solution")
    if isinstance(prev, dict) and prev.get("file") and prev.get("episode") != m["episode"]:
        try:
            _attach_story_to_history(state, prev.get("episode"), _publish_story_file(prev["file"], prev.get("episode")))
            state["pending_solution"] = None
        except Exception as exc:
            print(f"[WARN] Önceki bekleyen Story atılamadı: {exc}")

    base = f"https://raw.githubusercontent.com/{REPO_SLUG}/main/output"
    video_url, cover_url = f"{base}/{m['video_file']}", f"{base}/{m['cover_file']}"
    for u in (video_url, cover_url):
        wait_for_url(u)

    payload = {"media_type": "REELS", "video_url": video_url, "cover_url": cover_url, "caption": m["caption"], "share_to_feed": "true"}
    try:
        cid = ig_post(f"{IG_USER_ID}/media", payload)["id"]
    except Exception as exc:
        print(f"[WARN] cover_url reddedildi, thumb_offset=0 ile deneniyor: {exc}")
        payload.pop("cover_url", None)
        payload["thumb_offset"] = "0"
        cid = ig_post(f"{IG_USER_ID}/media", payload)["id"]

    ig_wait_container(cid, timeout_s=360)
    reel_id = ig_post(f"{IG_USER_ID}/media_publish", {"creation_id": cid}).get("id")
    comment_id = post_first_comment(reel_id, m.get("first_comment", ""))

    story_id = None
    if IMMEDIATE_STORY:
        try:
            time.sleep(8)
            story_id = _publish_story_file(m["solution_file"], m["episode"])
            state["pending_solution"] = None
        except Exception:
            state["pending_solution"] = {"episode": m["episode"], "file": m["solution_file"], "game_type": m["game_type"], "due_label": m.get("due_label", ""), "reel_id": reel_id, "queued_at": datetime.now(TRT).isoformat()}
    else:
        state["pending_solution"] = {"episode": m["episode"], "file": m["solution_file"], "game_type": m["game_type"], "due_label": m.get("due_label", ""), "reel_id": reel_id, "queued_at": datetime.now(TRT).isoformat()}

    state["episode"] = m["episode"]
    state["query_idx"] = m.get("next_query_idx", state.get("query_idx", 0))
    if m.get("used_video_id"):
        state["used_video_ids"] = (state.get("used_video_ids", []) + [str(m["used_video_id"])])[-50:]
    if m.get("used_photo_id"):
        state["used_photo_ids"] = (state.get("used_photo_ids", []) + [str(m["used_photo_id"])])[-80:]
    if m.get("used_local_asset"):
        state["used_local_assets"] = (state.get("used_local_assets", []) + [m["used_local_asset"]])[-10:]
    state["recent_games"] = (state.get("recent_games", []) + [m["game_type"]])[-20:]
    state["recent_variants"] = (state.get("recent_variants", []) + [f"{m['game_type']}:{m.get('variant', '')}"])[-24:]
    state.setdefault("history", []).append({
        "episode": m["episode"], "game_type": m["game_type"], "difficulty": m.get("difficulty", ""),
        "variant": m.get("variant", ""), "ig_media_id": reel_id, "first_comment_id": comment_id,
        "solution_story_id": story_id, "published_at": datetime.now(TRT).isoformat(),
    })
    save_state(state)

    st_note = f"Story={story_id}" if story_id else f"Story {m.get('due_label', '')} saatinde otomatik"
    msg = f"@{IG_HANDLE} #{m['episode']:02d} yayında! Format={m['game_type']} | Reels={reel_id} | {st_note}"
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
