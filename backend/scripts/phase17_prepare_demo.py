"""Phase 17: Prepare DEMO_TEST_DOCUMENTS (14 upload-ready fictional specimens + portraits + index).

Reuses all 12 verified Phase 9C specimens and adds 2 clean realistic specimens
covering Tax ID (PAN) and visual-vs-MRZ inconsistent fields.
"""
from __future__ import annotations

import io
import shutil
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.modules.demo.library import DEMO_LIBRARY_DIR, ensure_demo_library  # noqa: E402
from app.modules.demo.specimens import (  # noqa: E402
    PORTRAITS_DIR,
    _apply_realistic_capture,
    _create_security_paper,
    _draw_specimen_watermark,
    _load_font,
    _load_portrait_pil,
    _paste_ghost_portrait,
    build_mrz,
)

DEMO_DOCS_DIR = ROOT / "DEMO_TEST_DOCUMENTS"


def render_realistic_pan_card(
    path: Path,
    *,
    pan_no: str = "ABCDE1234F",
    name: str = "AARAV SHARMA",
    father_name: str = "RAJESH SHARMA",
    dob: str = "14/05/1992",
    portrait_key: str = "aarav_studio",
) -> None:
    """Render high-resolution 1120x700 fictional Tax ID (PAN) specimen."""
    img = _create_security_paper(
        1120,
        700,
        base_rgb=(241, 246, 252),
        wave_rgb=(196, 214, 238),
        accent_wave_rgb=(216, 210, 238),
        seed=77,
    )
    draw = ImageDraw.Draw(img)

    font_header = _load_font(22, kind="sans_bold")
    font_sub = _load_font(13, kind="sans_bold")
    font_label = _load_font(14, kind="sans_bold")
    font_val = _load_font(23, kind="sans_bold")
    font_pan = _load_font(30, kind="mono_bold")

    draw.rectangle([(18, 18), (1102, 682)], outline=(49, 46, 129), width=3)
    draw.rectangle([(21, 21), (1099, 88)], fill=(30, 41, 82))
    draw.rectangle([(21, 84), (1099, 90)], fill=(67, 56, 202))
    draw.text(
        (38, 32),
        "FICTIONAL TAX ID CARD (PAN)  ·  SPECIMEN — NOT VALID",
        fill=(255, 255, 255),
        font=font_header,
    )
    draw.text(
        (38, 60),
        "PERMANENT ACCOUNT NUMBER EVALUATION SPECIMEN  ·  INCOME TAX DEMO REGISTRY ONLY",
        fill=(199, 210, 254),
        font=font_sub,
    )

    portrait_pil = _load_portrait_pil(portrait_key, (220, 285), seed=107)
    draw.rectangle([(48, 130), (278, 425)], outline=(49, 46, 129), width=2, fill=(226, 232, 240))
    img.paste(portrait_pil, (53, 135))
    _paste_ghost_portrait(img, portrait_pil, (930, 450, 96, 124))

    draw.text((322, 136), "PERMANENT ACCOUNT NUMBER", fill=(71, 85, 105), font=font_label)
    draw.rectangle([(320, 158), (690, 214)], fill=(238, 242, 255), outline=(165, 180, 252), width=2)
    draw.text((336, 170), f"PAN: {pan_no}", fill=(30, 27, 75), font=font_pan)

    fields = [
        ("CARDHOLDER", f"Name: {name}"),
        ("PARENT / GUARDIAN", f"Father: {father_name}"),
        ("BIRTH DATE", f"Date of Birth: {dob}"),
        ("CATEGORY", "Status: Individual (P)"),
    ]
    y = 242
    for lbl, val in fields:
        draw.text((322, y), lbl, fill=(71, 85, 105), font=font_label)
        draw.text((322, y + 18), val, fill=(15, 23, 42), font=font_val)
        y += 72

    draw.rectangle([(48, 594), (1072, 650)], fill=(238, 242, 255), outline=(199, 210, 254), width=2)
    draw.text(
        (70, 611),
        f"SYNTHETIC TAX ID: {pan_no}   |   SPECIMEN — NOT VALID",
        fill=(49, 46, 129),
        font=_load_font(18, kind="mono_bold"),
    )

    _draw_specimen_watermark(img, "SPECIMEN — NOT VALID")
    img.save(path, format="PNG")


def render_passport_inconsistent_fields(
    path: Path,
    *,
    doc_no: str = "E7788990",
    vis_surname: str = "ROSTOVA",
    vis_given: str = "ELENA",
    vis_dob: str = "12/04/1991",
    mrz_surname: str = "KULKARNI",
    mrz_given: str = "MEERA",
    mrz_dob_yymmdd: str = "880922",
    exp_display: str = "14/05/2032",
    exp_mrz: str = "320514",
    portrait_key: str = "elena_studio",
) -> None:
    """Render high-res passport where printed visual fields disagree with valid-checksum MRZ."""
    img = _create_security_paper(1100, 740, base_rgb=(246, 247, 250), wave_rgb=(208, 219, 235), seed=88)
    draw = ImageDraw.Draw(img)

    font_header = _load_font(22, kind="sans_bold")
    font_sub = _load_font(13, kind="sans_bold")
    font_label = _load_font(13, kind="sans_bold")
    font_val = _load_font(22, kind="sans_bold")
    font_mrz = _load_font(25, kind="mono_bold")

    draw.rectangle([(18, 18), (1082, 722)], outline=(16, 42, 92), width=3)
    draw.rectangle([(21, 21), (1079, 86)], fill=(15, 29, 66))
    draw.rectangle([(21, 82), (1079, 86)], fill=(67, 56, 202))
    draw.text(
        (38, 32),
        "PRAMAANLENS FICTIONAL PASSPORT  ·  SPECIMEN — NOT VALID",
        fill=(255, 255, 255),
        font=font_header,
    )
    draw.text(
        (38, 60),
        "AUTHORITY CODE: IND-DEMO  ·  DOCUMENT TYPE: P  ·  FIELD CONSISTENCY SPECIMEN",
        fill=(199, 210, 254),
        font=font_sub,
    )

    portrait_pil = _load_portrait_pil(portrait_key, (220, 285), seed=108)
    draw.rectangle([(45, 125), (275, 420)], outline=(16, 42, 92), width=2, fill=(228, 232, 238))
    img.paste(portrait_pil, (50, 130))
    _paste_ghost_portrait(img, portrait_pil, (915, 428, 96, 122))

    rows = [
        ("PASSPORT NUMBER", f"Passport No: {doc_no}"),
        ("SURNAME", f"Surname: {vis_surname}"),
        ("GIVEN NAMES", f"Given Names: {vis_given}"),
        ("NATIONALITY", "Nationality: IND"),
        ("DATE OF BIRTH", f"Date of Birth: {vis_dob}"),
        ("SEX", "Gender: Female"),
        ("DATE OF ISSUE", "Date of Issue: 15/05/2022"),
        ("DATE OF EXPIRY", f"Date of Expiry: {exp_display}"),
        ("PLACE OF ISSUE", "Place of Issue: MUMBAI"),
    ]
    y = 116
    for lbl, value_line in rows:
        draw.text((312, y), lbl, fill=(100, 116, 139), font=font_label)
        draw.text((312, y + 14), value_line, fill=(15, 23, 42), font=font_val)
        y += 45

    l1, l2 = build_mrz(mrz_surname, mrz_given, doc_no, mrz_dob_yymmdd, exp_mrz, sex="F")
    draw.rectangle([(36, 558), (1064, 694)], fill=(238, 241, 246), outline=(148, 163, 184), width=2)
    draw.text((54, 582), l1, fill=(15, 23, 42), font=font_mrz)
    draw.text((54, 630), l2, fill=(15, 23, 42), font=font_mrz)

    _draw_specimen_watermark(img, "SPECIMEN — NOT VALID")

    exif = img.getexif()
    exif[0x010F] = "PramaanLens Flatbed Specimen Scanner"
    exif[0x0131] = "PramaanLens-Specimen-Studio-17"
    img.save(path, format="JPEG", quality=93, exif=exif)


def render_clean_altered_dl(path: Path) -> None:
    """Render realistic Driving Licence with Q45->Q98 spliced text patch (no artificial red outline)."""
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

    portrait_pil = _load_portrait_pil("aarav_studio", (220, 285), seed=104)
    draw.rectangle([(48, 130), (278, 425)], outline=(22, 101, 52), width=2, fill=(228, 236, 231))
    img.paste(portrait_pil, (53, 135))
    _paste_ghost_portrait(img, portrait_pil, (925, 455, 100, 130))

    lines = [
        "DL No: GJ06 20200012345",
        "Name: AARAV SHARMA",
        "Date of Birth: 11/09/1990",
        "Date of Issue: 15/05/2020",
        "Valid Till: 14/05/2040",
        "Vehicle Class: LMV · MCWG",
        "Issuing Authority: VADODARA DEMO RTO",
    ]
    y = 140
    for line in lines:
        draw.text((322, y), line, fill=(15, 23, 42), font=font_val)
        y += 62

    _draw_specimen_watermark(img, "SPECIMEN — NOT VALID")

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=45)
    buf.seek(0)
    img = Image.open(buf).convert("RGB")
    td = ImageDraw.Draw(img)
    td.rectangle([(316, 195), (840, 320)], fill=(252, 253, 251))
    td.text((322, 202), "Name: KABIR VERMA", fill=(10, 15, 30), font=font_val)
    td.text((322, 264), "Date of Birth: 11/09/1990", fill=(10, 15, 30), font=font_val)

    exif = img.getexif()
    exif[0x0131] = "GIMP 2.10.36 (Text Alteration Simulation)"
    img.save(path, format="JPEG", quality=94, exif=exif)


def render_clean_portrait_replaced_passport(path: Path) -> None:
    """Render realistic Passport with spliced portrait at Q93 over Q68 base (no artificial red outline)."""
    img = _create_security_paper(1100, 740, base_rgb=(246, 247, 250), wave_rgb=(208, 219, 235), seed=11)
    draw = ImageDraw.Draw(img)
    font_header = _load_font(22, kind="sans_bold")
    font_sub = _load_font(13, kind="sans_bold")
    font_label = _load_font(13, kind="sans_bold")
    font_val = _load_font(22, kind="sans_bold")
    font_mrz = _load_font(25, kind="mono_bold")

    draw.rectangle([(18, 18), (1082, 722)], outline=(16, 42, 92), width=3)
    draw.rectangle([(21, 21), (1079, 86)], fill=(15, 29, 66))
    draw.rectangle([(21, 82), (1079, 86)], fill=(67, 56, 202))
    draw.text((38, 32), "PRAMAANLENS FICTIONAL PASSPORT  ·  SPECIMEN — NOT VALID", fill=(255, 255, 255), font=font_header)
    draw.text((38, 60), "AUTHORITY CODE: IND-DEMO  ·  DOCUMENT TYPE: P  ·  ZERO OFFICIAL STATUS", fill=(199, 210, 254), font=font_sub)

    portrait_pil = _load_portrait_pil("aarav_studio", (220, 285), seed=101).filter(
        ImageFilter.UnsharpMask(radius=1.1, percent=110, threshold=2)
    )
    draw.rectangle([(45, 125), (275, 420)], outline=(16, 42, 92), width=2, fill=(228, 232, 238))
    img.paste(portrait_pil, (50, 130))
    _paste_ghost_portrait(img, portrait_pil, (915, 428, 96, 122))

    rows = [
        ("PASSPORT NUMBER", "Passport No: Z9998887"),
        ("SURNAME", "Surname: SHARMA"),
        ("GIVEN NAMES", "Given Names: AARAV"),
        ("NATIONALITY", "Nationality: IND"),
        ("DATE OF BIRTH", "Date of Birth: 14/05/1992"),
        ("SEX", "Gender: Male"),
        ("DATE OF ISSUE", "Date of Issue: 15/05/2022"),
        ("DATE OF EXPIRY", "Date of Expiry: 14/05/2032"),
        ("PLACE OF ISSUE", "Place of Issue: VADODARA"),
    ]
    y = 116
    for lbl, value_line in rows:
        draw.text((312, y), lbl, fill=(100, 116, 139), font=font_label)
        draw.text((312, y + 14), value_line, fill=(15, 23, 42), font=font_val)
        y += 45

    l1, l2 = build_mrz("SHARMA", "AARAV", "Z9998887", "920514", "320514", sex="M")
    draw.rectangle([(36, 558), (1064, 694)], fill=(238, 241, 246), outline=(148, 163, 184), width=2)
    draw.text((54, 582), l1, fill=(15, 23, 42), font=font_mrz)
    draw.text((54, 630), l2, fill=(15, 23, 42), font=font_mrz)
    _draw_specimen_watermark(img, "SPECIMEN — NOT VALID")

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=68)
    buf.seek(0)
    img = Image.open(buf).convert("RGB")
    new_face = _load_portrait_pil("marcus_studio", (220, 285), seed=205)
    img.paste(new_face, (50, 130))
    img = _apply_realistic_capture(img, blur_low_res=False)

    exif = img.getexif()
    exif[0x010F] = "PramaanLens Flatbed Specimen Scanner"
    exif[0x0131] = "Adobe Photoshop CC (Specimen Evaluation)"
    img.save(path, format="JPEG", quality=93, exif=exif)


def prepare_demo_test_documents() -> dict[str, Path]:
    ensure_demo_library()
    DEMO_DOCS_DIR.mkdir(parents=True, exist_ok=True)
    portraits_out = DEMO_DOCS_DIR / "portraits"
    portraits_out.mkdir(parents=True, exist_ok=True)

    copy_map = {
        "01_passport_consistent_aarav.jpg": DEMO_LIBRARY_DIR / "demo_01_consistent_passport.jpg",
        "02_passport_mrz_inconsistency_ananya.jpg": DEMO_LIBRARY_DIR / "demo_02_inconsistent_mrz.jpg",
        "03_passport_expired_meera.jpg": DEMO_LIBRARY_DIR / "demo_03_expired_passport.jpg",
        "04_passport_poor_quality_scan.jpg": DEMO_LIBRARY_DIR / "demo_04_poor_quality.jpg",
        "05_passport_registry_conflict_vikram.jpg": DEMO_LIBRARY_DIR / "demo_05_registry_conflict.jpg",
        "06_passport_face_match_aarav.jpg": DEMO_LIBRARY_DIR / "demo_06_face_passport.jpg",
        "07_national_id_aadhaar_qr_aarav.png": DEMO_LIBRARY_DIR / "specimen_07_national_id_aarav.png",
        "08_visa_consistent_aarav.jpg": DEMO_LIBRARY_DIR / "specimen_08_visa_aarav.jpg",
        "10_border_permit_stamp_crossdoc_conflict.png": DEMO_LIBRARY_DIR / "specimen_10_permit_stamp_anomaly.png",
        "12_passport_face_mismatch_meera.jpg": DEMO_LIBRARY_DIR / "specimen_12_face_mismatch_passport.jpg",
    }

    out_paths: dict[str, Path] = {}
    for dest_name, src_path in copy_map.items():
        dst = DEMO_DOCS_DIR / dest_name
        shutil.copyfile(src_path, dst)
        out_paths[dest_name] = dst

    p09 = DEMO_DOCS_DIR / "09_driving_licence_altered_text.jpg"
    render_clean_altered_dl(p09)
    out_paths["09_driving_licence_altered_text.jpg"] = p09

    p11 = DEMO_DOCS_DIR / "11_passport_portrait_replaced.jpg"
    render_clean_portrait_replaced_passport(p11)
    out_paths["11_passport_portrait_replaced.jpg"] = p11

    p13 = DEMO_DOCS_DIR / "13_tax_id_pan_consistent_aarav.png"
    render_realistic_pan_card(p13)
    out_paths["13_tax_id_pan_consistent_aarav.png"] = p13

    p14 = DEMO_DOCS_DIR / "14_passport_inconsistent_fields_elena.jpg"
    render_passport_inconsistent_fields(p14)
    out_paths["14_passport_inconsistent_fields_elena.jpg"] = p14

    # Copy comparison portraits
    portrait_map = {
        "06_aarav_selfie.jpg": DEMO_LIBRARY_DIR / "demo_06_face_match.jpg",
        "12_marcus_portrait.jpg": DEMO_LIBRARY_DIR / "specimen_12_face_mismatch_other.jpg",
        "aarav_studio.jpg": PORTRAITS_DIR / "aarav_studio.jpg",
        "elena_studio.jpg": PORTRAITS_DIR / "elena_studio.jpg",
        "meera_studio.jpg": PORTRAITS_DIR / "meera_studio.jpg",
    }
    for pname, psrc in portrait_map.items():
        if psrc.is_file():
            shutil.copyfile(psrc, portraits_out / pname)

    return out_paths


if __name__ == "__main__":
    paths = prepare_demo_test_documents()
    print(f"Prepared {len(paths)} upload-ready specimens in {DEMO_DOCS_DIR}")
