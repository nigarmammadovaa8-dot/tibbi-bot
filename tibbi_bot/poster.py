"""Afişa (Pillow) və Instagram post mətni. Hər fakt kataloqdan gəlir, model işlədilmir."""
import io
import urllib.request

from PIL import Image, ImageDraw, ImageFont

from . import catalog, config

FONT_URL = "https://raw.githubusercontent.com/JulietaUla/Montserrat/master/fonts/ttf/{}.ttf"
FONT_FILES = {"title": "Montserrat-ExtraBold", "bold": "Montserrat-Bold", "semi": "Montserrat-SemiBold"}
NAVY, WHITE = (30, 55, 104), (255, 255, 255)

# Yerləşmə: şəklin eninə (W) və hündürlüyünə (H) nisbətlə
LAYOUT = {
    "title":     {"x": 0.50, "top": 0.165, "bottom": 0.330, "width": 0.84, "size": 0.046, "min": 0.024},
    "pill":      {"box": (0.270, 0.375, 0.730, 0.465), "size": 0.038},
    "trainer_h": {"x": 0.50, "top": 0.515, "bottom": 0.565, "width": 0.60, "size": 0.034, "min": 0.026},
    "trainer":   {"x": 0.50, "top": 0.570, "bottom": 0.700, "width": 0.80, "size": 0.040, "min": 0.024},
    "footer_box": (0.140, 0.900, 0.960, 0.975),
    "footer":    {"size": 0.022},
}


def _ensure_fonts() -> None:
    config.FONTS_DIR.mkdir(parents=True, exist_ok=True)
    for name in FONT_FILES.values():
        path = config.FONTS_DIR / f"{name}.ttf"
        if not path.exists():
            urllib.request.urlretrieve(FONT_URL.format(name), path)


def font(kind: str, size: int):
    return ImageFont.truetype(str(config.FONTS_DIR / f"{FONT_FILES[kind]}.ttf"), size)


def wrap(text: str, fnt, max_width: float) -> list[str]:
    lines, line = [], ""
    for word in text.split():
        test = f"{line} {word}".strip()
        if fnt.getlength(test) <= max_width or not line:
            line = test
        else:
            lines.append(line)
            line = word
    return lines + ([line] if line else [])


def pick_color(img, box):
    """Mətnin altındakı fonun parlaqlığına görə rəng seçir: açıq fonda tünd göy, tünd fonda kölgəli ağ."""
    region = img.crop(tuple(int(v) for v in box)).convert("L")
    brightness = sum(region.getdata()) / max(region.width * region.height, 1)
    return (NAVY, None) if brightness > 150 else (WHITE, (0, 0, 0, 120))


def draw_block(img, draw, text, kind, W, H, spec):
    """Mətni qutuya sığdırır (şrifti lazım olduqca kiçildir), rəngi fona görə seçir."""
    box = ((spec["x"] - spec["width"] / 2) * W, spec["top"] * H, (spec["x"] + spec["width"] / 2) * W, spec["bottom"] * H)
    color, shadow = pick_color(img, box)
    size = int(spec["size"] * W)
    while True:
        fnt = font(kind, size)
        lines = wrap(text, fnt, spec["width"] * W)
        line_h = int(size * 1.25)
        if len(lines) * line_h <= box[3] - box[1] or size <= spec["min"] * W:
            break
        size -= 2
    y = box[1] + ((box[3] - box[1]) - len(lines) * line_h) / 2
    for line in lines:
        if shadow:
            draw.text((spec["x"] * W + 2, y + 2), line, font=fnt, fill=shadow, anchor="ma")
        draw.text((spec["x"] * W, y), line, font=fnt, fill=color, anchor="ma")
        y += line_h


def poster_texts(training_id: str) -> dict:
    """Afişaya yazılan bütün mətnlər — yalnız kataloqdan (testdə yoxlanılır)."""
    r = catalog.TRAININGS_BY_ID[training_id]
    return {"title": r["ad"].upper(),
            "dates": catalog.format_dates(r["baslama"], r.get("bitme")),
            "trainer": str(r.get("telimci", "")),
            "contact": f"{config.CONTACT_PHONE}   |   {config.CONTACT_EMAIL}   |   {config.CONTACT_SITE}"}


def make_poster(training_id: str) -> Image.Image:
    """İstənilən təlim üçün yüksək keyfiyyətli afişa (yaddaşda)."""
    _ensure_fonts()
    texts = poster_texts(training_id)
    img = Image.open(config.POSTER_TEMPLATE).convert("RGBA")
    if img.width < config.POSTER_WIDTH:
        img = img.resize((config.POSTER_WIDTH, round(img.height * config.POSTER_WIDTH / img.width)), Image.LANCZOS)
    W, H = img.size
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    draw_block(img, draw, texts["title"], "title", W, H, LAYOUT["title"])

    x1, y1, x2, y2 = LAYOUT["pill"]["box"]
    draw.rounded_rectangle((x1 * W, y1 * H, x2 * W, y2 * H), radius=int((y2 - y1) * H / 2), fill=(255, 255, 255, 235))
    draw.text(((x1 + x2) / 2 * W, (y1 + y2) / 2 * H), texts["dates"],
              font=font("bold", int(LAYOUT["pill"]["size"] * W)), fill=NAVY, anchor="mm")

    draw_block(img, draw, "Təlimçi:", "semi", W, H, LAYOUT["trainer_h"])
    draw_block(img, draw, texts["trainer"], "bold", W, H, LAYOUT["trainer"])

    fx1, fy1, fx2, fy2 = LAYOUT["footer_box"]
    draw.rounded_rectangle((fx1 * W, fy1 * H, fx2 * W, fy2 * H), radius=int((fy2 - fy1) * H / 2), fill=(255, 255, 255, 225))
    contact = texts["contact"]
    size = int(LAYOUT["footer"]["size"] * W)
    while font("semi", size).getlength(contact) > (fx2 - fx1) * W * 0.94 and size > 10:
        size -= 1
    draw.text(((fx1 + fx2) / 2 * W, (fy1 + fy2) / 2 * H), contact, font=font("semi", size), fill=NAVY, anchor="mm")

    return Image.alpha_composite(img, overlay).convert("RGB")


def poster_bytes(training_id: str) -> bytes:
    buffer = io.BytesIO()
    make_poster(training_id).save(buffer, "PNG")
    return buffer.getvalue()


def audience_text(r: dict) -> str:
    value = r.get("sahalar") or ""
    return ", ".join(value) if isinstance(value, list) else str(value)


def make_caption(training_id: str) -> str:
    """Instagram post mətni: məlumatlar kataloqdan götürülür, uydurma yoxdur."""
    r = catalog.TRAININGS_BY_ID[training_id]
    return (f"{r['ad']}\n\n"
            f"📅 Tarix: {catalog.format_dates(r['baslama'], r.get('bitme'))}\n"
            f"⏰ Saat: {r.get('gunluk_saat', '—')}\n"
            f"📍 Yer: {r.get('mekan', '—')}\n"
            f"💰 Qiymət: {r['qiymet_azn']} AZN\n"
            f"👥 Auditoriya: {audience_text(r)}\n\n"
            f"📝 Qeydiyyat və suallar üçün Telegram botumuz: {config.BOT_LINK}\n\n"
            f"#tibbitəlim #simulationcenter #tibb #həkim")
