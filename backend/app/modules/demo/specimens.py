"""Realistic High-Resolution Document Specimen Generator (Phase 9C).

Renders high-resolution fictional demonstration specimens across all five PS 8
document categories (Passport, Visa, National Identity Card, Driving Licence,
Entry Permit) using photorealistic fictional portraits, algorithmic guilloche
wave textures, paper grain, subtle scanner lighting, and prominent
'SPECIMEN — NOT VALID' markings.

Deterministic regression fixtures in `sample_data/synthetic_*` remain separate.
"""
from __future__ import annotations

import io
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

ROOT_DIR = Path(__file__).resolve().parents[4]
PORTRAITS_DIR = ROOT_DIR / "sample_data" / "demo_library" / "portraits"


def _load_font(size: int, *, kind: str = "sans") -> ImageFont.ImageFont:
    candidates_map = {
        "mono": (
            r"C:\Windows\Fonts\consola.ttf",
            r"C:\Windows\Fonts\cour.ttf",
        ),
        "mono_bold": (
            r"C:\Windows\Fonts\consolab.ttf",
            r"C:\Windows\Fonts\consola.ttf",
        ),
        "serif_bold": (
            r"C:\Windows\Fonts\georgiab.ttf",
            r"C:\Windows\Fonts\timesbd.ttf",
            r"C:\Windows\Fonts\segoeuib.ttf",
        ),
        "sans_bold": (
            r"C:\Windows\Fonts\segoeuib.ttf",
            r"C:\Windows\Fonts\arialbd.ttf",
        ),
        "sans": (
            r"C:\Windows\Fonts\segoeui.ttf",
            r"C:\Windows\Fonts\arial.ttf",
        ),
    }
    for candidate in candidates_map.get(kind, candidates_map["sans"]):
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size=size)
    return ImageFont.load_default()


def _icao_check(data: str) -> str:
    weights = (7, 3, 1)
    total = 0
    for i, ch in enumerate(data):
        v = 0 if ch == "<" else (ord(ch) - 48 if ch.isdigit() else ord(ch) - 55)
        total += v * weights[i % 3]
    return str(total % 10)


def build_mrz(
    surname: str,
    given: str,
    doc_no: str,
    dob_yymmdd: str,
    exp_yymmdd: str,
    *,
    sex: str = "M",
) -> tuple[str, str]:
    l1 = (f"P<IND{surname}<<{given}" + "<" * 44)[:44]
    doc_padded = (doc_no + "<" * 9)[:9]
    c_doc = _icao_check(doc_padded)
    c_dob = _icao_check(dob_yymmdd)
    c_exp = _icao_check(exp_yymmdd)
    l2_body = f"{doc_padded}{c_doc}IND{dob_yymmdd}{c_dob}{sex}{exp_yymmdd}{c_exp}{'<' * 14}0"
    c_comp = _icao_check(l2_body[0:10] + l2_body[13:20] + l2_body[21:43])
    return l1, l2_body + c_comp


def _verhoeff_demo_uid(prefix11: str = "98765432109") -> str:
    d_tbl = (
        (0,1,2,3,4,5,6,7,8,9),(1,2,3,4,0,6,7,8,9,5),(2,3,4,0,1,7,8,9,5,6),
        (3,4,0,1,2,8,9,5,6,7),(4,0,1,2,3,9,5,6,7,8),(5,9,8,7,6,0,4,3,2,1),
        (6,5,9,8,7,1,0,4,3,2),(7,6,5,9,8,2,1,0,4,3),(8,7,6,5,9,3,2,1,0,4),
        (9,8,7,6,5,4,3,2,1,0),
    )
    p_tbl = (
        (0,1,2,3,4,5,6,7,8,9),(1,5,7,6,2,8,3,0,9,4),(5,8,0,3,7,9,6,1,4,2),
        (8,9,1,6,0,4,3,5,2,7),(9,4,5,3,1,2,6,8,7,0),(4,2,8,6,5,7,3,9,0,1),
        (2,7,9,3,8,0,6,4,1,5),(7,0,4,6,9,1,3,2,5,8),
    )
    inv = (0,4,3,2,1,5,6,7,8,9)
    c = 0
    for i, ch in enumerate(reversed(prefix11)):
        c = d_tbl[c][p_tbl[(i + 1) % 8][int(ch)]]
    return prefix11 + str(inv[c])


def _load_portrait_pil(portrait_key: str, target_size: tuple[int, int], *, seed: int = 100) -> Image.Image:
    """Load realistic studio portrait from PORTRAITS_DIR, falling back cleanly if absent."""
    p = PORTRAITS_DIR / f"{portrait_key}.jpg"
    if p.is_file():
        with Image.open(p) as im:
            rgb = im.convert("RGB")
        # Subtle aspect-preserving center crop to match target frame
        tw, th = target_size
        sw, sh = rgb.size
        target_ratio = tw / max(1, th)
        src_ratio = sw / max(1, sh)
        if src_ratio > target_ratio:
            new_w = int(sh * target_ratio)
            left = (sw - new_w) // 2
            rgb = rgb.crop((left, 0, left + new_w, sh))
        else:
            new_h = int(sw / max(0.01, target_ratio))
            top = max(0, (sh - new_h) // 4)
            rgb = rgb.crop((0, top, sw, min(sh, top + new_h)))
        return rgb.resize(target_size, Image.Resampling.LANCZOS)

    # Fallback procedural portrait if portraits directory is stripped
    arr = np.full((target_size[1], target_size[0], 3), (225, 228, 232), dtype=np.uint8)
    rng = np.random.default_rng(seed)
    arr = np.clip(arr.astype(np.int16) + rng.integers(-4, 5, arr.shape), 0, 255).astype(np.uint8)
    return Image.fromarray(arr)


def _create_security_paper(
    width: int,
    height: int,
    *,
    base_rgb: tuple[int, int, int] = (247, 245, 238),
    wave_rgb: tuple[int, int, int] = (212, 221, 232),
    accent_wave_rgb: tuple[int, int, int] = (223, 212, 198),
    seed: int = 42,
) -> Image.Image:
    """Create paper-grain security canvas with smooth algorithmic guilloche wave contours."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)

    # Subtle ambient scanner illumination roll-off (natural non-flat illumination)
    cx, cy = width * 0.48, height * 0.44
    radial = np.sqrt(((xx - cx) / width) ** 2 + ((yy - cy) / height) ** 2)
    illum = 1.0 - 0.045 * np.clip(radial, 0.0, 1.0)

    canvas = np.zeros((height, width, 3), dtype=np.float32)
    for c in range(3):
        canvas[..., c] = base_rgb[c] * illum

    # Fine paper fiber micro-grain (kept mild so OCR and ELA baseline remain clean)
    grain = rng.normal(0.0, 1.35, (height, width, 1)).astype(np.float32)
    canvas = np.clip(canvas + grain, 0, 255)

    # Algorithmic guilloche harmonic wave bands
    wave1 = np.sin(xx * 0.018 + np.sin(yy * 0.032) * 2.2) * np.cos(yy * 0.021)
    mask1 = np.exp(-((wave1 * 6.0) ** 2)) * 0.35
    wave2 = np.cos(xx * 0.011 - np.cos(yy * 0.026) * 1.9)
    mask2 = np.exp(-(((wave2 - 0.35) * 7.0) ** 2)) * 0.25

    for c in range(3):
        canvas[..., c] = canvas[..., c] * (1.0 - mask1) + wave_rgb[c] * mask1
        canvas[..., c] = canvas[..., c] * (1.0 - mask2) + accent_wave_rgb[c] * mask2

    return Image.fromarray(np.clip(canvas, 0, 255).astype(np.uint8))


def _paste_ghost_portrait(base: Image.Image, portrait: Image.Image, box: tuple[int, int, int, int]) -> None:
    """Blend a faint grayscale low-contrast security ghost portrait onto paper."""
    x, y, w, h = box
    ghost = portrait.convert("L").resize((w, h), Image.Resampling.LANCZOS)
    ghost = ImageEnhance.Contrast(ghost).enhance(0.28)
    ghost_rgb = Image.merge("RGB", (ghost, ghost, ghost))
    crop = base.crop((x, y, x + w, y + h))
    blended = Image.blend(crop, ghost_rgb, alpha=0.22)
    base.paste(blended, (x, y))


def _draw_specimen_watermark(img: Image.Image, text: str = "SPECIMEN — NOT VALID") -> None:
    """Stamp a clear diagonal translucent SPECIMEN watermark layer across the card."""
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    font_wm = _load_font(42, kind="sans_bold")
    w, h = img.size

    txt_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    tdraw = ImageDraw.Draw(txt_layer)
    tdraw.text((int(w * 0.14), int(h * 0.42)), text, fill=(148, 27, 27, 28), font=font_wm)
    rotated = txt_layer.rotate(18, resample=Image.Resampling.BICUBIC)
    combined = Image.alpha_composite(overlay, rotated)
    out = Image.alpha_composite(img.convert("RGBA"), combined).convert("RGB")
    img.paste(out)


def _apply_realistic_capture(
    img: Image.Image,
    *,
    blur_low_res: bool = False,
) -> Image.Image:
    """Apply mild realistic scan micro-softness, or strong degradation when blur_low_res=True."""
    if blur_low_res:
        w, h = img.size
        return (
            img.resize((max(240, int(w * 0.24)), max(160, int(h * 0.24))), Image.Resampling.BILINEAR)
            .filter(ImageFilter.GaussianBlur(radius=2.1))
        )
    return img


def render_realistic_passport(
    path: Path,
    *,
    doc_no: str,
    surname: str,
    given: str,
    dob_display: str,
    dob_mrz: str,
    exp_display: str,
    exp_mrz: str,
    portrait_key: str = "aarav_studio",
    sex: str = "M",
    corrupt_mrz_check: bool = False,
    replace_portrait_key: str | None = None,
    blur_low_res: bool = False,
) -> None:
    """Render high-resolution 1100x740 realistic fictional passport specimen."""
    img = _create_security_paper(1100, 740, base_rgb=(246, 247, 250), wave_rgb=(208, 219, 235), seed=11)
    draw = ImageDraw.Draw(img)

    font_header = _load_font(22, kind="sans_bold")
    font_sub = _load_font(13, kind="sans_bold")
    font_label = _load_font(13, kind="sans_bold")
    font_val = _load_font(22, kind="sans_bold")
    font_mrz = _load_font(25, kind="mono_bold")

    # Security outer border & header band
    draw.rectangle([(18, 18), (1082, 722)], outline=(16, 42, 92), width=3)
    draw.rectangle([(21, 21), (1079, 86)], fill=(15, 29, 66))
    draw.rectangle([(21, 82), (1079, 86)], fill=(15, 118, 110))
    draw.text((38, 32), "PRAMAANLENS FICTIONAL PASSPORT  ·  SPECIMEN — NOT VALID", fill=(255, 255, 255), font=font_header)
    draw.text((38, 60), "AUTHORITY CODE: IND-DEMO  ·  DOCUMENT TYPE: P  ·  ZERO OFFICIAL STATUS", fill=(167, 243, 208), font=font_sub)

    # Portrait box positioned at exact compatible [125:420, 45:275] frame
    portrait_pil = _load_portrait_pil(portrait_key, (220, 285), seed=101).filter(
        ImageFilter.UnsharpMask(radius=1.1, percent=110, threshold=2)
    )
    draw.rectangle([(45, 125), (275, 420)], outline=(16, 42, 92), width=2, fill=(228, 232, 238))
    img.paste(portrait_pil, (50, 130))
    # Authentic passport-style asymmetric engraved corner rosette + bottom portrait micro-caption strip
    rx, ry = 84, 370
    draw.ellipse([(rx - 22, ry - 22), (rx + 22, ry + 22)], fill=(246, 248, 252), outline=(15, 29, 66), width=2)
    for deg in range(0, 360, 20):
        ang = np.deg2rad(deg)
        draw.line(
            [(int(rx + 10 * np.cos(ang)), int(ry + 10 * np.sin(ang))), (int(rx + 20 * np.cos(ang)), int(ry + 20 * np.sin(ang)))],
            fill=(15, 29, 66),
            width=1,
        )
    draw.rectangle([(50, 395), (270, 415)], fill=(244, 247, 252), outline=(15, 29, 66), width=1)
    draw.text(
        (54, 399),
        f"IND·{doc_no}·SPECIMEN",
        fill=(15, 29, 66),
        font=_load_font(12, kind="mono_bold"),
    )

    # Faint translucent security ghost portrait below y=420 (non-overlapping with clone test zone)
    _paste_ghost_portrait(img, portrait_pil, (915, 428, 96, 122))

    # Structured typographic biodata layout (kept clearly formatted for RapidOCR)
    rows = [
        ("PASSPORT NUMBER", f"Passport No: {doc_no}"),
        ("SURNAME", f"Surname: {surname}"),
        ("GIVEN NAMES", f"Given Names: {given}"),
        ("NATIONALITY", "Nationality: IND"),
        ("DATE OF BIRTH", f"Date of Birth: {dob_display}"),
        ("SEX", f"Gender: {'Female' if sex == 'F' else 'Male'}"),
        ("DATE OF ISSUE", "Date of Issue: 15/05/2022"),
        ("DATE OF EXPIRY", f"Date of Expiry: {exp_display}"),
        ("PLACE OF ISSUE", "Place of Issue: VADODARA"),
    ]
    y = 116
    for lbl, value_line in rows:
        draw.text((312, y), lbl, fill=(100, 116, 139), font=font_label)
        draw.text((312, y + 14), value_line, fill=(15, 23, 42), font=font_val)
        y += 45

    l1, l2 = build_mrz(surname, given, doc_no, dob_mrz, exp_mrz, sex=sex)
    if corrupt_mrz_check:
        flipped = "9" if l2[9] != "9" else "1"
        l2 = l2[:9] + flipped + l2[10:]

    # High-contrast Machine Readable Zone strip
    draw.rectangle([(36, 558), (1064, 694)], fill=(238, 241, 246), outline=(148, 163, 184), width=2)
    draw.text((54, 582), l1, fill=(15, 23, 42), font=font_mrz)
    draw.text((54, 630), l2, fill=(15, 23, 42), font=font_mrz)

    _draw_specimen_watermark(img, "SPECIMEN — NOT VALID")

    # Simulate portrait replacement tampering if requested:
    # Base compressed at typical scan quality (Q74), then spliced portrait inserted at Q93
    if replace_portrait_key:
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=74)
        buf.seek(0)
        img = Image.open(buf).convert("RGB")
        new_face = _load_portrait_pil(replace_portrait_key, (220, 285), seed=205)
        img.paste(new_face, (50, 130))
        d_tamper = ImageDraw.Draw(img)
        d_tamper.rectangle([(48, 128), (272, 417)], outline=(200, 35, 35), width=2)

    img = _apply_realistic_capture(img, blur_low_res=blur_low_res)

    exif = img.getexif()
    exif[0x010F] = "PramaanLens Flatbed Specimen Scanner"
    exif[0x0131] = (
        "Adobe Photoshop CC (Specimen Evaluation)"
        if replace_portrait_key
        else "PramaanLens-Specimen-Studio-9C"
    )
    img.save(path, format="JPEG", quality=93 if not blur_low_res else 54, exif=exif)


def render_realistic_national_id(
    path: Path,
    *,
    name: str = "AARAV SHARMA",
    dob: str = "14/05/1992",
    gender: str = "Male",
    portrait_key: str = "aarav_studio",
) -> None:
    """Render high-resolution 1120x700 fictional National ID (Aadhaar) specimen with embedded QR."""
    img = _create_security_paper(1120, 700, base_rgb=(250, 248, 242), wave_rgb=(204, 229, 224), seed=22)
    draw = ImageDraw.Draw(img)

    font_header = _load_font(22, kind="sans_bold")
    font_sub = _load_font(13, kind="sans_bold")
    font_val = _load_font(23, kind="sans_bold")
    font_sm = _load_font(18, kind="mono_bold")

    uid = _verhoeff_demo_uid("98765432109")
    uid_spaced = f"{uid[:4]} {uid[4:8]} {uid[8:]}"

    draw.rectangle([(18, 18), (1102, 682)], outline=(15, 118, 110), width=3)
    draw.rectangle([(21, 21), (1099, 86)], fill=(15, 118, 110))
    draw.rectangle([(21, 82), (1099, 88)], fill=(180, 83, 9))
    draw.text((38, 32), "NATIONAL IDENTITY SPECIMEN (AADHAAR)  ·  SPECIMEN — NOT VALID", fill=(255, 255, 255), font=font_header)
    draw.text((38, 60), "PRAMAANLENS FICTIONAL ISSUANCE DEMO  ·  SYNTHETIC VERHOEFF TEST IDENTIFIER", fill=(236, 253, 245), font=font_sub)

    portrait_pil = _load_portrait_pil(portrait_key, (230, 295), seed=102)
    draw.rectangle([(48, 128), (288, 433)], outline=(100, 116, 139), width=2, fill=(226, 232, 240))
    img.paste(portrait_pil, (53, 133))
    _paste_ghost_portrait(img, portrait_pil, (52, 456, 95, 120))

    fields = [
        f"Name: {name}",
        f"Date of Birth: {dob}",
        f"Gender: {gender}",
        f"Aadhaar No: {uid_spaced}",
        "Tax Code: ABCDE1234F",
        "Address: 14 Alkapuri Demo Lane, Vadodara 390007",
    ]
    y = 138
    for line in fields:
        draw.text((332, y), line, fill=(15, 23, 42), font=font_val)
        y += 56

    draw.rectangle([(48, 598), (1072, 654)], fill=(240, 253, 250), outline=(153, 246, 228), width=2)
    draw.text((70, 616), f"SYNTHETIC ID: {uid_spaced}   |   SPECIMEN — NOT VALID", fill=(15, 118, 110), font=font_sm)

    # Scannable QR matching extracted name & Verhoeff UID
    payload = f'{{"name":"{name}","uid":"{uid}"}}'
    enc = cv2.QRCodeEncoder.create()
    qr_mat = enc.encode(payload)
    qr_big = cv2.resize(qr_mat, (175, 175), interpolation=cv2.INTER_NEAREST)
    qr_pil = Image.fromarray(qr_big).convert("RGB")
    img.paste(qr_pil, (882, 392))

    _draw_specimen_watermark(img, "SPECIMEN — NOT VALID")
    img.save(path, format="PNG")


def render_realistic_visa(
    path: Path,
    *,
    visa_no: str = "V9988776",
    name: str = "AARAV SHARMA",
    dob: str = "14/05/1992",
    issue_date: str = "01/06/2025",
    expiry_date: str = "30/06/2028",
    portrait_key: str = "aarav_studio",
) -> None:
    """Render high-resolution 1120x720 realistic Entry Visa specimen."""
    img = _create_security_paper(
        1120,
        720,
        base_rgb=(252, 248, 238),
        wave_rgb=(236, 214, 180),
        accent_wave_rgb=(210, 224, 216),
        seed=33,
    )
    draw = ImageDraw.Draw(img)

    font_header = _load_font(22, kind="sans_bold")
    font_sub = _load_font(13, kind="sans_bold")
    font_val = _load_font(23, kind="sans_bold")

    draw.rectangle([(18, 18), (1102, 702)], outline=(146, 64, 14), width=3)
    draw.rectangle([(21, 21), (1099, 86)], fill=(120, 53, 15))
    draw.rectangle([(21, 82), (1099, 88)], fill=(15, 118, 110))
    draw.text((38, 32), "PRAMAANLENS FICTIONAL ENTRY VISA  ·  SPECIMEN — NOT VALID", fill=(255, 255, 255), font=font_header)
    draw.text((38, 60), "CONSULAR EVALUATION FOIL  ·  NON-GOVERNMENT SYNTHETIC DEMONSTRATION", fill=(254, 243, 199), font=font_sub)

    portrait_pil = _load_portrait_pil(portrait_key, (220, 285), seed=103)
    draw.rectangle([(48, 130), (278, 425)], outline=(120, 53, 15), width=2, fill=(238, 232, 220))
    img.paste(portrait_pil, (53, 135))
    _paste_ghost_portrait(img, portrait_pil, (920, 140, 110, 140))

    lines = [
        f"Visa Number: {visa_no}",
        "Visa Type: Business / Multiple Entry",
        "No. of Entries: MULTIPLE",
        "Duration of Stay: 90 DAYS",
        f"Name: {name}",
        f"Date of Birth: {dob}",
        "Nationality: IND",
        f"Date of Issue: {issue_date}",
        f"Date of Expiry: {expiry_date}",
    ]
    y = 130
    for line in lines:
        draw.text((320, y), line, fill=(15, 23, 42), font=font_val)
        y += 56

    _draw_specimen_watermark(img, "SPECIMEN — NOT VALID")
    img.save(path, format="JPEG", quality=93)


def render_realistic_driving_licence(
    path: Path,
    *,
    dl_no: str = "GJ06 20200012345",
    name: str = "AARAV SHARMA",
    dob: str = "14/05/1992",
    issue_date: str = "15/05/2020",
    valid_till: str = "14/05/2040",
    portrait_key: str = "aarav_studio",
    tamper_text_region: bool = False,
) -> None:
    """Render high-resolution 1120x700 Driving Licence specimen (with optional spliced text tamper)."""
    img = _create_security_paper(1120, 700, base_rgb=(244, 249, 245), wave_rgb=(206, 228, 214), seed=44)
    draw = ImageDraw.Draw(img)

    font_header = _load_font(22, kind="sans_bold")
    font_sub = _load_font(13, kind="sans_bold")
    font_val = _load_font(23, kind="sans_bold")

    draw.rectangle([(18, 18), (1102, 682)], outline=(20, 83, 45), width=3)
    draw.rectangle([(21, 21), (1099, 86)], fill=(17, 66, 38))
    draw.rectangle([(21, 82), (1099, 88)], fill=(15, 118, 110))
    draw.text((38, 32), "FICTIONAL DRIVING LICENCE  ·  SPECIMEN — NOT VALID", fill=(255, 255, 255), font=font_header)
    draw.text((38, 60), "PRAMAANLENS TRANSPORT EVALUATION CARD  ·  SYNTHETIC DATA ONLY", fill=(187, 247, 208), font=font_sub)

    portrait_pil = _load_portrait_pil(portrait_key, (220, 285), seed=104)
    draw.rectangle([(48, 130), (278, 425)], outline=(22, 101, 52), width=2, fill=(228, 236, 231))
    img.paste(portrait_pil, (53, 135))
    _paste_ghost_portrait(img, portrait_pil, (925, 455, 100, 130))

    lines = [
        f"DL No: {dl_no}",
        f"Name: {'AARAV SHARMA' if tamper_text_region else name}",
        f"Date of Birth: {dob}",
        f"Date of Issue: {issue_date}",
        f"Valid Till: {valid_till}",
        "Vehicle Class: LMV · MCWG",
        "Issuing Authority: VADODARA DEMO RTO",
    ]
    y = 140
    for line in lines:
        draw.text((322, y), line, fill=(15, 23, 42), font=font_val)
        y += 62

    _draw_specimen_watermark(img, "SPECIMEN — NOT VALID")

    exif_editor = "PramaanLens-Specimen-Studio-9C"
    if tamper_text_region:
        # Simulate localized text alteration: compress baseline strongly at Q45,
        # then overwrite Name + DOB zone cleanly with altered bright background at Q98
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=45)
        buf.seek(0)
        img = Image.open(buf).convert("RGB")
        td = ImageDraw.Draw(img)
        td.rectangle([(316, 195), (840, 320)], fill=(255, 255, 250), outline=(220, 38, 38), width=2)
        td.text((322, 202), f"Name: {name}", fill=(10, 15, 30), font=font_val)
        td.text((322, 264), f"Date of Birth: {dob}", fill=(10, 15, 30), font=font_val)
        exif_editor = "GIMP 2.10.36 (Text Alteration Simulation)"

    exif = img.getexif()
    exif[0x0131] = exif_editor
    img.save(path, format="JPEG", quality=94, exif=exif)


def render_realistic_entry_permit(
    path: Path,
    *,
    permit_no: str = "PRM-2026-0042",
    name: str = "MEERA PATEL",
    dob: str = "20/08/1995",
    valid_from: str = "01/01/2026",
    valid_till: str = "31/12/2028",
    portrait_key: str = "meera_studio",
    stamp_anomaly: bool = True,
) -> None:
    """Render high-resolution 1120x700 Fictional Entry Permit with realistic ink stamp region."""
    img = _create_security_paper(1120, 700, base_rgb=(245, 246, 252), wave_rgb=(210, 216, 238), seed=55)
    draw = ImageDraw.Draw(img)

    font_header = _load_font(22, kind="sans_bold")
    font_sub = _load_font(13, kind="sans_bold")
    font_val = _load_font(23, kind="sans_bold")
    font_stamp = _load_font(20, kind="sans_bold")

    draw.rectangle([(18, 18), (1102, 682)], outline=(55, 48, 163), width=3)
    draw.rectangle([(21, 21), (1099, 86)], fill=(30, 41, 82))
    draw.rectangle([(21, 82), (1099, 88)], fill=(15, 118, 110))
    draw.text((38, 32), "FICTIONAL ENTRY PERMIT  ·  SPECIMEN — NOT VALID", fill=(255, 255, 255), font=font_header)
    draw.text((38, 60), "BORDER TRANSIT EVALUATION SPECIMEN  ·  SYNTHETIC TEST DATA", fill=(199, 210, 254), font=font_sub)

    portrait_pil = _load_portrait_pil(portrait_key, (220, 285), seed=105)
    draw.rectangle([(48, 130), (278, 425)], outline=(67, 56, 202), width=2, fill=(228, 232, 244))
    img.paste(portrait_pil, (53, 135))

    lines = [
        f"Permit No: {permit_no}",
        "Permit Type: Border Entry Permit",
        f"Issued To: {name}",
        f"Date of Birth: {dob}",
        "Nationality: IND",
        f"Valid From: {valid_from}",
        f"Valid Till: {valid_till}",
    ]
    y = 135
    for line in lines:
        draw.text((320, y), line, fill=(15, 23, 42), font=font_val)
        y += 62

    if stamp_anomaly:
        # Solid crimson circular stamp region with internal cross-text to exercise HSV stamp detector
        draw.ellipse([(805, 345), (1035, 575)], outline=(190, 18, 60), width=6)
        draw.ellipse([(820, 360), (1020, 560)], outline=(190, 18, 60), width=3)
        draw.text((852, 430), "SPECIMEN\nENTRY SEAL", fill=(190, 18, 60), font=font_stamp)
        # Double-ink overlapping irregular smudge spot inside stamp boundary
        draw.rectangle([(845, 480), (985, 515)], fill=(190, 18, 60))
        draw.text((855, 486), "ALTERED SEAL", fill=(255, 245, 245), font=font_sub)

    _draw_specimen_watermark(img, "SPECIMEN — NOT VALID")
    img.save(path, format="PNG")
