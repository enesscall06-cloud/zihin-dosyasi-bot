import argparse
import hashlib
import json
import math
import os
import random
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1080, 1920
FPS = 30
MODES = ("car_park_2d", "target_lock_2d", "hook_ring_2d", "box_catch_2d")

PALETTES = [
    {"bg": (12, 15, 28), "accent": (255, 196, 0), "secondary": (0, 229, 255), "ok": (46, 213, 115), "fail": (255, 71, 87)},
    {"bg": (18, 12, 26), "accent": (255, 120, 40), "secondary": (180, 90, 255), "ok": (56, 228, 148), "fail": (255, 64, 110)},
    {"bg": (10, 22, 24), "accent": (255, 215, 64), "secondary": (52, 231, 228), "ok": (11, 232, 129), "fail": (255, 94, 87)},
]

MODE_COPY = {
    "car_park_2d": {
        "top": "TEK DENEMEDE PARK ET",
        "caption": "2D refleks testi: aracı iki çizginin tam ortasında durdurabilir misin? 🚗⚡\n\n#parketme #2doyun #refleks #zihindosyasi #reels #keşfet",
        "comment": "İlk seferde park eden sayıyı yazsın 👇",
    },
    "target_lock_2d": {
        "top": "TAM MERKEZDE KİLİTLE",
        "caption": "İbre tam hedefteyken durdur! 🎯 Kaçıncı denemede tuttu?\n\n#hedefituttur #2d #odaklanma #zihindosyasi #reels",
        "comment": "Milimetrik kilitleyen var mı? 🔥",
    },
    "hook_ring_2d": {
        "top": "HALKAYI TAM YAKALA",
        "caption": "Hızlanıyor! Kancayı halkanın içine oturtabilir misin? ⚡\n\n#refleks #challenge #zihindosyasi #reels #keşfet",
        "comment": "Kaçıncı replay'de yakaladın? 👇",
    },
    "box_catch_2d": {
        "top": "DOĞRU KUTUYU DURDUR",
        "caption": "Gözünü ayırma! Altın kutuyu son anda yakalayabilecek misin? 🧠\n\n#dikkat #2doyun #zihindosyasi #reels",
        "comment": "Çözüm karesi hazır — kaçta tuttu? 👇",
    },
}


def load_font(size: int) -> ImageFont.ImageFont:
    for p in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
    ):
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def load_history(path: Path) -> list:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def pick_mode_and_seed(requested_mode: str, history: list) -> tuple[str, int]:
    last_mode = history[-1].get("mode") if history else None
    if requested_mode in MODES:
        mode = requested_mode
    else:
        idx = (MODES.index(last_mode) + 1) % len(MODES) if last_mode in MODES else 0
        mode = MODES[idx]

    used_hashes = {h.get("hash") for h in history if isinstance(h, dict)}
    for _ in range(50):
        seed = random.SystemRandom().randint(100_000, 999_999_999)
        digest = hashlib.sha256(f"{mode}:{seed}".encode()).hexdigest()[:16]
        if digest not in used_hashes:
            return mode, seed
    return mode, random.randint(1, 999_999)


def draw_car_2d(draw: ImageDraw.ImageDraw, cx: int, cy: int, color: tuple, accent: tuple) -> None:
    w, h = 130, 230
    x0, y0 = cx - w // 2, cy - h // 2
    draw.rounded_rectangle([x0, y0, x0 + w, y0 + h], radius=28, fill=color, outline=(255, 255, 255), width=4)
    draw.rounded_rectangle([x0 + 18, y0 + 48, x0 + w - 18, y0 + h - 48], radius=14, fill=(25, 32, 48))
    draw.rectangle([x0 + 14, y0 + 10, x0 + 42, y0 + 26], fill=accent)
    draw.rectangle([x0 + w - 42, y0 + 10, x0 + w - 14, y0 + 26], fill=accent)


def render_frame(mode: str, t: float, duration: float, pal: dict, rng: random.Random, hit_t: float, font_lg, font_md, font_sm) -> Image.Image:
    img = Image.new("RGB", (W, H), pal["bg"])
    draw = ImageDraw.Draw(img, "RGBA")

    # Hafif 2D grid
    grid_col = (255, 255, 255, 14)
    for x in range(0, W, 90):
        draw.line([(x, 0), (x, H)], fill=grid_col, width=1)
    for y in range(0, H, 90):
        draw.line([(0, y), (W, y)], fill=grid_col, width=1)

    # Üst başlık
    copy = MODE_COPY[mode]
    title = copy["top"]
    bbox = draw.textbbox((0, 0), title, font=font_lg)
    tw = bbox[2] - bbox[0]
    draw.rounded_rectangle([(W - tw) // 2 - 36, 170, (W + tw) // 2 + 36, 290], radius=28, fill=(255, 255, 255, 22), outline=pal["accent"], width=3)
    draw.text(((W - tw) // 2, 200), title, fill=(255, 255, 255), font=font_lg)

    cy = 1040
    locked = t >= hit_t

    if mode == "car_park_2d":
        # Park cebi
        draw.rounded_rectangle([360, cy - 160, 720, cy + 160], radius=20, outline=pal["accent"], width=8)
        speed = rng.uniform(2.2, 3.1)
        pos_x = int(540 + math.sin(t * speed) * 360) if not locked else 540
        draw_car_2d(draw, pos_x, cy, pal["ok"] if locked else pal["secondary"], pal["accent"])
    elif mode == "target_lock_2d":
        draw.ellipse([340, cy - 200, 740, cy + 200], outline=pal["secondary"], width=10)
        draw.rectangle([528, cy - 250, 552, cy + 250], fill=pal["accent"])
        angle = 0.0 if locked else math.sin(t * 4.2) * 1.15
        tip_x = int(540 + math.sin(angle) * 320)
        tip_y = int(cy - math.cos(angle) * 320)
        draw.line([(540, cy), (tip_x, tip_y)], fill=pal["ok"] if locked else (255, 255, 255), width=18)
        draw.ellipse([512, cy - 28, 568, cy + 28], fill=pal["accent"])
    elif mode == "hook_ring_2d":
        ring_x = int(540 + math.cos(t * 3.0) * 260) if not locked else 540
        draw.ellipse([ring_x - 110, cy - 110, ring_x + 110, cy + 110], outline=pal["accent"], width=16)
        hook_x = int(540 + math.sin(t * 5.0) * 310) if not locked else 540
        draw.line([(hook_x, 420), (hook_x, cy - 30)], fill=pal["secondary"], width=12)
        draw.arc([hook_x - 55, cy - 60, hook_x + 55, cy + 50], start=0, end=220, fill=pal["ok"] if locked else (255, 255, 255), width=16)
    else:
        boxes = [240, 540, 840]
        shift = 0 if locked else int((t * 4) % 3)
        for i, bx in enumerate(boxes):
            is_target = ((i + shift) % 3) == 1
            col = pal["ok"] if (locked and is_target) else (pal["accent"] if is_target else pal["secondary"])
            draw.rounded_rectangle([bx - 115, cy - 115, bx + 115, cy + 115], radius=24, fill=(255, 255, 255, 18), outline=col, width=8)
            draw.text((bx - 24, cy - 32), "★" if is_target else "?", fill=col, font=font_lg)

    # Geri sayım / durum
    remain = max(0.0, hit_t - t)
    status_txt = "KİLİTLENDİ • ÇÖZÜM ALTTA" if locked else f"DURDUR: {remain:.1f}s"
    sb = draw.textbbox((0, 0), status_txt, font=font_md)
    draw.text(((W - (sb[2] - sb[0])) // 2, 1460), status_txt, fill=pal["ok"] if locked else pal["accent"], font=font_md)

    sub_txt = "zihindosyasi.ai • 2D Pause Match"
    subb = draw.textbbox((0, 0), sub_txt, font=font_sm)
    draw.text(((W - (subb[2] - subb[0])) // 2, 1780), sub_txt, fill=(180, 190, 210), font=font_sm)

    return img.filter(ImageFilter.UnsharpMask(radius=1, percent=60, threshold=3))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", default="auto")
    parser.add_argument("--duration", type=float, default=6.0)
    parser.add_argument("--out-dir", default="output/pause_match")
    parser.add_argument("--history", default="pause_factory_history.json")
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    sol_dir = out_dir / "solutions"
    if out_dir.exists():
        shutil.rmtree(out_dir)
    sol_dir.mkdir(parents=True, exist_ok=True)

    hist_path = Path(args.history)
    history = load_history(hist_path)
    mode, seed = pick_mode_and_seed(args.mode, history)
    rng = random.Random(seed)
    pal = rng.choice(PALETTES)

    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    video_path = out_dir / f"pm2d_{mode}_{ts}.mp4"
    cover_path = out_dir / f"pm2d_{mode}_{ts}_cover.jpg"
    solution_path = sol_dir / f"sol_{mode}_{ts}.jpg"

    frames_dir = Path("output/_frames_2d")
    if frames_dir.exists():
        shutil.rmtree(frames_dir)
    frames_dir.mkdir(parents=True, exist_ok=True)

    font_lg = load_font(54)
    font_md = load_font(44)
    font_sm = load_font(28)

    total_frames = int(args.duration * FPS)
    hit_t = args.duration * 0.72

    for i in range(total_frames):
        t = i / FPS
        frame = render_frame(mode, t, args.duration, pal, rng, hit_t, font_lg, font_md, font_sm)
        if i == 0:
            frame.save(cover_path, quality=92)
        if i == total_frames - 1:
            frame.save(solution_path, quality=92)
        frame.save(frames_dir / f"f_{i:04d}.png")

    cmd = [
        "ffmpeg", "-y",
        "-framerate", str(FPS),
        "-i", str(frames_dir / "f_%04d.png"),
        "-f", "lavfi", "-i", f"anullsrc=channel_layout=stereo:sample_rate=44100:d={args.duration}",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast", "-crf", "21",
        "-c:a", "aac", "-ar", "44100", "-ac", "2", "-shortest",
        str(video_path),
    ]
    subprocess.run(cmd, check=True)
    shutil.rmtree(frames_dir, ignore_errors=True)

    digest = hashlib.sha256(f"{mode}:{seed}".encode()).hexdigest()[:16]
    copy = MODE_COPY[mode]
    meta = {
        "mode": mode,
        "seed": seed,
        "hash": digest,
        "video_file": video_path.as_posix(),
        "cover_file": cover_path.as_posix(),
        "solution_file": solution_path.as_posix(),
        "caption": copy["caption"],
        "comment": copy["comment"],
    }
    (out_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False))


if __name__ == "__main__":
    main()
