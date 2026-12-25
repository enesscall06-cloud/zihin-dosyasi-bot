import math
import subprocess
import wave
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFont

W, H, FPS = 1080, 1920, 30
RESAMPLE_LANCZOS = getattr(getattr(Image, "Resampling", Image), "LANCZOS")
RESAMPLE_BICUBIC = getattr(getattr(Image, "Resampling", Image), "BICUBIC")

# --- AYARLAR (Görseline göre sadece koordinatları uydur) ---
ASSET_DIR = Path("assets/pause_match/yilbasi")
SAD_PATH = ASSET_DIR / "sad.png"
HAPPY_PATH = ASSET_DIR / "happy.png"
PLUG_PATH = ASSET_DIR / "plug.png"
MUSIC_PATH = ASSET_DIR / "music.mp3"       # opsiyonel
OUT_VIDEO = Path("output/pause_match.mp4")

SOCKET_CENTER = (540, 620)   # sad.png'deki sarı prizin (x, y) merkezi
PIVOT = (540, -60)           # Sarkaç ipinin tavandaki bağlantı noktası
PLUG_WIDTH = 175             # Sallanan fiş genişliği (px)

PERIOD_SEC = 2.8             # 1 tam gidiş-geliş süresi (sn)
CYCLES = 3                   # 3 tam tur = 8.4 sn (kusursuz loop)
MAX_ANGLE_DEG = 34.0         # En fazla açılma açısı
HIT_ANGLE_DEG = 3.6          # Eşleşme penceresi (~3 kare / zor ama yakalanabilir)
TOP_CAPTION = "EKRANI DURDUR • IŞIĞI YAK!"


def cover_resize(img: Image.Image, tw: int, th: int) -> Image.Image:
    iw, ih = img.size
    scale = max(tw / iw, th / ih)
    nw, nh = int(round(iw * scale)), int(round(ih * scale))
    resized = img.resize((nw, nh), RESAMPLE_LANCZOS)
    x0 = (nw - tw) // 2
    y0 = (nh - th) // 2
    return resized.crop((x0, y0, x0 + tw, y0 + th))


def load_font(size: int) -> ImageFont.FreeTypeFont:
    for p in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
    ):
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def build_ding_wav(path: Path, duration: float, hit_times: list[float], sr: int = 44100) -> None:
    """Müzik yoksa tam priz geçiş anlarında temiz çınlama SFX'i üretir."""
    total = int(duration * sr)
    buf = np.zeros(total, dtype=np.float32)
    ding_len = int(0.28 * sr)
    t = np.linspace(0, 0.28, ding_len, endpoint=False)
    ding = (0.55 * np.sin(2 * np.pi * 1046.5 * t) + 0.30 * np.sin(2 * np.pi * 1568.0 * t)) * np.exp(-t * 14)
    for ht in hit_times:
        idx = int(ht * sr)
        end = min(total, idx + ding_len)
        if end > idx:
            buf[idx:end] += ding[: end - idx]
    buf = np.clip(buf, -0.95, 0.95)
    pcm = (buf * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def render_pause_match() -> None:
    OUT_VIDEO.parent.mkdir(parents=True, exist_ok=True)
    duration = PERIOD_SEC * CYCLES
    total_frames = int(round(duration * FPS))

    sad_bg = cover_resize(Image.open(SAD_PATH).convert("RGB"), W, H).convert("RGBA")
    happy_bg = cover_resize(Image.open(HAPPY_PATH).convert("RGB"), W, H).convert("RGBA")
    happy_glow = ImageEnhance.Brightness(happy_bg.convert("RGB")).enhance(1.12).convert("RGBA")

    plug_raw = Image.open(PLUG_PATH).convert("RGBA")
    pw = PLUG_WIDTH
    ph = int(round(plug_raw.height * (pw / plug_raw.width)))
    plug_base = plug_raw.resize((pw, ph), RESAMPLE_LANCZOS)

    arm_len = SOCKET_CENTER[1] - PIVOT[1]
    font = load_font(42)

    # Ding SFX için her merkez geçiş zamanını bul
    hit_times: list[float] = []
    was_hit = False
    for f in range(total_frames):
        sec = f / FPS
        theta_deg = MAX_ANGLE_DEG * math.cos(2 * math.pi * sec / PERIOD_SEC)
        is_hit = abs(theta_deg) <= HIT_ANGLE_DEG
        if is_hit and not was_hit:
            hit_times.append(sec)
        was_hit = is_hit

    sfx_wav = OUT_VIDEO.with_suffix(".wav")
    use_music = MUSIC_PATH.exists()
    if not use_music:
        build_ding_wav(sfx_wav, duration, hit_times)

    audio_in = str(MUSIC_PATH if use_music else sfx_wav)
    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{W}x{H}", "-r", str(FPS),
        "-i", "-",
        "-stream_loop", "-1", "-i", audio_in,
        "-t", f"{duration:.3f}",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-shortest",
        "-movflags", "+faststart",
        str(OUT_VIDEO),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None

    for f in range(total_frames):
        sec = f / FPS
        # cos ile başla ki 0. karede fiş sağda olsun, kapak/hook yüzü üzgün başlasın
        theta_deg = MAX_ANGLE_DEG * math.cos(2 * math.pi * sec / PERIOD_SEC)
        theta = math.radians(theta_deg)
        is_hit = abs(theta_deg) <= HIT_ANGLE_DEG

        frame = (happy_glow if is_hit else sad_bg).copy()
        draw = ImageDraw.Draw(frame, "RGBA")

        cx = PIVOT[0] + arm_len * math.sin(theta)
        cy = PIVOT[1] + arm_len * math.cos(theta)

        # Fişin üst bağlantı noktası (ip havada kalmasın)
        top_x = cx - (ph * 0.45) * math.sin(theta)
        top_y = cy - (ph * 0.45) * math.cos(theta)

        # Sarkaç kablosu (ince gölge + açık gri kablo)
        draw.line([PIVOT, (top_x, top_y)], fill=(15, 15, 22, 170), width=14)
        draw.line([PIVOT, (top_x, top_y)], fill=(210, 210, 220, 255), width=8)

        # Fiş döndürme (Pillow rotate() sadece NEAREST/BILINEAR/BICUBIC kabul eder!)
        rot_plug = plug_base.rotate(theta_deg, expand=True, resample=RESAMPLE_BICUBIC)
        px = int(round(cx - rot_plug.width / 2))
        py = int(round(cy - rot_plug.height / 2))
        frame.alpha_composite(rot_plug, (px, py))

        # Tam eşleşme anında priz çevresine sıcak parlama
        if is_hit:
            sx, sy = SOCKET_CENTER
            draw.ellipse((sx - 180, sy - 180, sx + 180, sy + 180), fill=(255, 232, 130, 65))
            draw.ellipse((sx - 115, sy - 115, sx + 115, sy + 115), fill=(255, 250, 200, 90))

        # Minimal üst yazı (görüntüyü boğmaz)
        if TOP_CAPTION:
            bb = draw.textbbox((0, 0), TOP_CAPTION, font=font)
            tw, th = bb[2] - bb[0], bb[3] - bb[1]
            bx, by = (W - tw) // 2, 118
            draw.rounded_rectangle(
                (bx - 34, by - 16, bx + tw + 34, by + th + 22),
                radius=28, fill=(8, 10, 20, 145),
                outline=(255, 220, 80, 210) if is_hit else (255, 255, 255, 85),
                width=3,
            )
            draw.text((bx, by), TOP_CAPTION, font=font, fill=(255, 240, 140) if is_hit else (255, 255, 255))

        proc.stdin.write(frame.convert("RGB").tobytes())

    proc.stdin.close()
    rc = proc.wait()
    if not use_music:
        sfx_wav.unlink(missing_ok=True)
    if rc != 0:
        raise RuntimeError(f"FFmpeg hata kodu: {rc}")
    print(f"[OK] Üretildi: {OUT_VIDEO} ({duration:.1f}s, {total_frames} kare)")


if __name__ == "__main__":
    render_pause_match()
