"""Generate clearly watermarked synthetic test documents for Phase 1 & Phase 2 verification."""
from __future__ import annotations

from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "sample_data"


def _load_font(size: int) -> ImageFont.ImageFont:
    for candidate in (
        r"C:\Windows\Fonts\consola.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\cour.ttf",
    ):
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


def _verhoeff_digit(partial_11: str) -> str:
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
    inv_tbl = (0,4,3,2,1,5,6,7,8,9)
    c = 0
    for i, ch in enumerate(reversed(partial_11)):
        c = d_tbl[c][p_tbl[(i + 1) % 8][int(ch)]]
    return str(inv_tbl[c])


def build_valid_td3_mrz(doc_no: str = "Z9998887", dob_yymmdd: str = "920514", exp_yymmdd: str = "320514") -> tuple[str, str]:
    l1 = ("P<INDSHARMA<<AARAV" + "<" * 44)[:44]
    doc_padded = (doc_no + "<" * 9)[:9]
    c_doc = _icao_check(doc_padded)
    c_dob = _icao_check(dob_yymmdd)
    c_exp = _icao_check(exp_yymmdd)
    opt = "<" * 14
    c_opt = "0"
    l2_body = f"{doc_padded}{c_doc}IND{dob_yymmdd}{c_dob}M{exp_yymmdd}{c_exp}{opt}{c_opt}"
    c_comp = _icao_check(l2_body[0:10] + l2_body[13:20] + l2_body[21:43])
    return l1, l2_body + c_comp


def make_synthetic_passport(
    path: Path,
    *,
    doc_no: str = "Z9998887",
    dob_display: str = "14/05/1992",
    dob_mrz: str = "920514",
    exp_display: str = "14/05/2032",
    exp_mrz: str = "320514",
    corrupt_mrz_check: bool = False,
    splice_patch: bool = False,
    editor_exif: str = "VeriDoc-Synthetic-Generator-1.0",
) -> None:
    img = Image.new("RGB", (1100, 740), color=(244, 247, 252))
    draw = ImageDraw.Draw(img)
    font_lg = _load_font(30)
    font_md = _load_font(22)
    font_mrz = _load_font(26)

    draw.rectangle([(20, 20), (1080, 720)], outline=(30, 58, 138), width=4)
    draw.rectangle([(20, 20), (1080, 88)], fill=(30, 58, 138))
    draw.text((40, 38), "SYNTHETIC SPECIMEN PASSPORT - NOT A REAL DOCUMENT", fill=(255, 255, 255), font=font_lg)

    draw.rectangle([(45, 125), (275, 420)], outline=(100, 116, 139), width=2, fill=(226, 232, 240))
    draw.text((70, 255), "SYNTHETIC\nPHOTO BOX", fill=(71, 85, 105), font=font_md)

    lines = [
        f"Passport No: {doc_no}",
        "Surname: SHARMA",
        "Given Names: AARAV",
        "Nationality: IND",
        f"Date of Birth: {dob_display}",
        "Gender: Male",
        "Date of Issue: 15/05/2022",
        f"Date of Expiry: {exp_display}",
        "Place of Issue: VADODARA",
    ]
    y = 125
    for line in lines:
        draw.text((315, y), line, fill=(15, 23, 42), font=font_md)
        y += 38

    l1, l2 = build_valid_td3_mrz(doc_no=doc_no, dob_yymmdd=dob_mrz, exp_yymmdd=exp_mrz)
    if corrupt_mrz_check:
        flipped = "9" if l2[9] != "9" else "1"
        l2 = l2[:9] + flipped + l2[10:]

    draw.rectangle([(40, 560), (1060, 690)], fill=(235, 240, 248), outline=(148, 163, 184), width=2)
    draw.text((60, 582), l1, fill=(15, 23, 42), font=font_mrz)
    draw.text((60, 628), l2, fill=(15, 23, 42), font=font_mrz)

    if splice_patch:
        # Save once at low quality, then paste a crisp high-contrast uncompressed patch to trigger ELA hotspot
        import io
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=55)
        buf.seek(0)
        img = Image.open(buf).convert("RGB")
        draw2 = ImageDraw.Draw(img)
        draw2.rectangle([(60, 140), (260, 405)], fill=(255, 248, 220), outline=(220, 38, 38), width=3)
        draw2.text((85, 250), "SPLICED PATCH", fill=(185, 28, 28), font=font_md)

    exif = img.getexif()
    exif[0x0131] = editor_exif
    img.save(path, format="JPEG", quality=95, exif=exif)


def make_synthetic_national_id(path: Path, *, with_qr: bool = True, qr_payload: str | None = None) -> None:
    img = Image.new("RGB", (980, 600), color=(250, 250, 248))
    draw = ImageDraw.Draw(img)
    font_lg = _load_font(28)
    font_md = _load_font(22)

    valid_uid = "98765432109" + _verhoeff_digit("98765432109")
    uid_spaced = f"{valid_uid[:4]} {valid_uid[4:8]} {valid_uid[8:]}"

    draw.rectangle([(18, 18), (962, 582)], outline=(15, 118, 110), width=4)
    draw.rectangle([(18, 18), (962, 82)], fill=(15, 118, 110))
    draw.text((36, 35), "SYNTHETIC AADHAAR SPECIMEN - TEST DATA ONLY", fill=(255, 255, 255), font=font_lg)

    draw.rectangle([(45, 120), (245, 365)], outline=(100, 116, 139), width=2, fill=(226, 232, 240))
    draw.text((65, 225), "SPECIMEN\nPORTRAIT", fill=(71, 85, 105), font=font_md)

    fields = [
        "Name: PRIYA NAIR",
        "Date of Birth: 20/08/1995",
        "Gender: Female",
        f"Aadhaar No: {uid_spaced}",
        "Tax Code: ABCDE1234F",
        "Address: Vadodara Gujarat 390002",
    ]
    y = 125
    for f in fields:
        draw.text((285, y), f, fill=(15, 23, 42), font=font_md)
        y += 48

    if with_qr:
        payload = qr_payload or f'{{"name":"PRIYA NAIR","uid":"{valid_uid}"}}'
        enc = cv2.QRCodeEncoder.create()
        qr_mat = enc.encode(payload)
        qr_big = cv2.resize(qr_mat, (165, 165), interpolation=cv2.INTER_NEAREST)
        qr_pil = Image.fromarray(qr_big).convert("RGB")
        img.paste(qr_pil, (775, 385))

    img.save(path, format="PNG")


def make_synthetic_visa(path: Path) -> None:
    img = Image.new("RGB", (980, 620), color=(252, 249, 242))
    draw = ImageDraw.Draw(img)
    font_lg = _load_font(28)
    font_md = _load_font(22)

    draw.rectangle([(18, 18), (962, 602)], outline=(146, 64, 14), width=4)
    draw.rectangle([(18, 18), (962, 82)], fill=(146, 64, 14))
    draw.text((36, 35), "SYNTHETIC SPECIMEN VISA - NOT A REAL DOCUMENT", fill=(255, 255, 255), font=font_lg)

    lines = [
        "Visa Number: VSA8844221",
        "Visa Type: Tourist",
        "No. of Entries: MULTIPLE",
        "Duration of Stay: 90 DAYS",
        "Name: ROHAN PATEL",
        "Date of Issue: 01/06/2025",
        "Date of Expiry: 01/06/2028",
    ]
    y = 120
    for line in lines:
        draw.text((48, y), line, fill=(15, 23, 42), font=font_md)
        y += 48

    # Synthetic colored circular stamp region
    draw.ellipse([(680, 320), (880, 520)], outline=(190, 18, 60), width=5)
    draw.text((718, 405), "SYNTHETIC\nSTAMP", fill=(190, 18, 60), font=font_md)

    img.save(path, format="PNG")


def make_synthetic_dl(path: Path) -> None:
    img = Image.new("RGB", (980, 580), color=(246, 250, 247))
    draw = ImageDraw.Draw(img)
    font_lg = _load_font(28)
    font_md = _load_font(22)
    draw.rectangle([(18, 18), (962, 562)], outline=(22, 101, 52), width=4)
    draw.rectangle([(18, 18), (962, 82)], fill=(22, 101, 52))
    draw.text((36, 35), "SYNTHETIC DRIVING LICENCE - TEST DATA ONLY", fill=(255, 255, 255), font=font_lg)
    for idx, line in enumerate([
        "DL No: GJ06 20200012345",
        "Name: KAVITA JOSHI",
        "Date of Birth: 10/03/1994",
        "Date of Issue: 01/02/2020",
        "Valid Till: 01/02/2040",
        "Vehicle Class: LMV MCWG",
    ]):
        draw.text((48, 120 + idx * 52), line, fill=(15, 23, 42), font=font_md)
    img.save(path, format="PNG")


def make_synthetic_permit(path: Path) -> None:
    img = Image.new("RGB", (980, 580), color=(245, 245, 252))
    draw = ImageDraw.Draw(img)
    font_lg = _load_font(28)
    font_md = _load_font(22)
    draw.rectangle([(18, 18), (962, 562)], outline=(67, 56, 202), width=4)
    draw.rectangle([(18, 18), (962, 82)], fill=(67, 56, 202))
    draw.text((36, 35), "SYNTHETIC BORDER PERMIT - TEST DATA ONLY", fill=(255, 255, 255), font=font_lg)
    for idx, line in enumerate([
        "Permit No: PRM-2026-991",
        "Permit Type: Transit Pass",
        "Issued To: MEERA THAPA",
        "Valid From: 01/01/2026",
        "Valid Till: 31/12/2028",
    ]):
        draw.text((48, 125 + idx * 54), line, fill=(15, 23, 42), font=font_md)
    img.save(path, format="PNG")


def make_blank_unknown(path: Path) -> None:
    img = Image.new("RGB", (640, 420), color=(240, 242, 245))
    img.save(path, format="PNG")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    make_synthetic_passport(OUT_DIR / "synthetic_passport_specimen.jpg")
    make_synthetic_national_id(OUT_DIR / "synthetic_id_specimen.png")
    make_synthetic_visa(OUT_DIR / "synthetic_visa_specimen.png")
    make_synthetic_dl(OUT_DIR / "synthetic_dl_specimen.png")
    make_synthetic_permit(OUT_DIR / "synthetic_permit_specimen.png")
    make_blank_unknown(OUT_DIR / "synthetic_blank_unknown.png")
    (OUT_DIR / "corrupt_image.jpg").write_bytes(b"\xff\xd8\xff\xe0CORRUPT_NOT_A_VALID_JPEG")
    (OUT_DIR / "unsupported_document.txt").write_text("Synthetic plain text file\n", encoding="utf-8")
    print(f"Generated synthetic test samples in {OUT_DIR}")


if __name__ == "__main__":
    main()
