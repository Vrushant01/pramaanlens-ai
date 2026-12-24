"""Reproducible Demonstration Sample Library & Isolated Demo Loader (Phase 5 & Phase 9C).

Preserves the 6 backwards-compatible core regression scenarios (`DEMO_SCENARIOS`)
while adding the extended Phase 9C high-resolution photographic specimen suite
(`EXTENDED_SPECIMENS`) across Passport, Visa, National ID, Driving Licence, and Permit.
"""
from __future__ import annotations

import shutil
import threading
from pathlib import Path
from typing import Any

from app.modules.demo.specimens import (
    PORTRAITS_DIR,
    render_realistic_driving_licence,
    render_realistic_entry_permit,
    render_realistic_national_id,
    render_realistic_passport,
    render_realistic_visa,
)

ROOT_DIR = Path(__file__).resolve().parents[4]
DEMO_LIBRARY_DIR = ROOT_DIR / "sample_data" / "demo_library"
SPECIMEN_VERSION = "9c-v7"
_DEMO_LIBRARY_LOCK = threading.Lock()

DEMO_SCENARIOS: list[dict[str, Any]] = [
    {
        "id": "demo_consistent_baseline",
        "title": "1. Consistent Baseline Passport",
        "category": "passport",
        "specimen_kind": "original",
        "suite": "core",
        "filename": "demo_01_consistent_passport.jpg",
        "expected_outcome": "Checks pass; Registry MATCH (SYN-REG-001)",
        "description": "High-resolution fictional passport for Aarav Sharma (Z9998887) with photographic portrait matching synthetic record SYN-REG-001.",
        "has_comparison_face": False,
    },
    {
        "id": "demo_inconsistent_fields",
        "title": "2. Inconsistent MRZ Check Digit",
        "category": "passport",
        "specimen_kind": "altered",
        "suite": "core",
        "filename": "demo_02_inconsistent_mrz.jpg",
        "expected_outcome": "ICAO 9303 MRZ check-digit FAIL; Review Required / High Priority",
        "description": "Altered MRZ primary check digit on Ananya Rao specimen triggering deterministic ICAO 9303 integrity alerts.",
        "has_comparison_face": False,
    },
    {
        "id": "demo_expired_document",
        "title": "3. Expired Synthetic Passport",
        "category": "passport",
        "specimen_kind": "altered",
        "suite": "core",
        "filename": "demo_03_expired_passport.jpg",
        "expected_outcome": "Expiry validation FAIL; Registry EXPIRED conflict (SYN-REG-002)",
        "description": "Meera Patel specimen expired in 2021 against synthetic registry record A1234567 (SYN-REG-002).",
        "has_comparison_face": False,
    },
    {
        "id": "demo_poor_quality",
        "title": "4. Poor-Quality Inconclusive Input",
        "category": "passport",
        "specimen_kind": "degraded",
        "suite": "core",
        "filename": "demo_04_poor_quality.jpg",
        "expected_outcome": "Forensics INCONCLUSIVE; Insufficient Evidence triage",
        "description": "Low-resolution blurred scan demonstrating safe INCONCLUSIVE gating instead of false forgery claims.",
        "has_comparison_face": False,
    },
    {
        "id": "demo_registry_conflict",
        "title": "5. Synthetic Registry Conflict",
        "category": "passport",
        "specimen_kind": "altered",
        "suite": "core",
        "filename": "demo_05_registry_conflict.jpg",
        "expected_outcome": "Valid format checks, but Registry CONFLICT (SYN-REG-003)",
        "description": "Syntactically valid passport bearing Vikram Rao over identifier R7776665 registered to Kabir Verma.",
        "has_comparison_face": False,
    },
    {
        "id": "demo_face_comparison",
        "title": "6. Matching Face Comparison Pair",
        "category": "passport",
        "specimen_kind": "original",
        "suite": "core",
        "filename": "demo_06_face_passport.jpg",
        "comparison_filename": "demo_06_face_match.jpg",
        "expected_outcome": "YuNet + SFace MATCH_CANDIDATE; full 6-signal screening",
        "description": "Aarav Sharma studio passport paired with his warm-lit indoor selfie for 1:1 SFace verification.",
        "has_comparison_face": True,
    },
]

EXTENDED_SPECIMENS: list[dict[str, Any]] = [
    {
        "id": "specimen_aadhaar_valid",
        "title": "7. National ID Card + QR Consistency",
        "category": "aadhaar",
        "specimen_kind": "original",
        "suite": "extended",
        "filename": "specimen_07_national_id_aarav.png",
        "expected_outcome": "Verhoeff PASS, QR MATCH, Registry MATCH (SYN-REG-004)",
        "description": "National ID (Aadhaar) specimen for Aarav Sharma with matching QR payload and consistent identity for Cross-Doc check.",
        "has_comparison_face": False,
    },
    {
        "id": "specimen_visa_valid",
        "title": "8. Consistent Entry Visa Specimen",
        "category": "visa",
        "specimen_kind": "original",
        "suite": "extended",
        "filename": "specimen_08_visa_aarav.jpg",
        "expected_outcome": "Visa field validation PASS; Registry MATCH (SYN-REG-007)",
        "description": "Multiple-entry business visa specimen issued to Aarav Sharma (V9988776) with guilloche backdrop.",
        "has_comparison_face": False,
    },
    {
        "id": "specimen_dl_text_altered",
        "title": "9. Driving Licence — Text Alteration",
        "category": "driving_license",
        "specimen_kind": "altered",
        "suite": "extended",
        "filename": "specimen_09_dl_text_altered.jpg",
        "expected_outcome": "ELA / GIMP metadata anomaly flagged; altered Name/DOB patch",
        "description": "Low-Q45 Driving Licence (GJ06 20200012345) with spliced high-Q text replacement and GIMP EXIF trace.",
        "has_comparison_face": False,
    },
    {
        "id": "specimen_permit_stamp_anomaly",
        "title": "10. Entry Permit — Stamp & Cross-Doc Conflict",
        "category": "permit",
        "specimen_kind": "altered",
        "suite": "extended",
        "filename": "specimen_10_permit_stamp_anomaly.png",
        "expected_outcome": "PRELIMINARY_REGION_FOUND stamp ink + SYN-REG-008 conflict",
        "description": "Border Entry Permit under Meera Patel over PRM-2026-0042 with crimson overprinted seal; triggers stamp signal & cross-doc mismatch.",
        "has_comparison_face": False,
    },
    {
        "id": "specimen_passport_portrait_replaced",
        "title": "11. Suspected Portrait Replacement",
        "category": "passport",
        "specimen_kind": "altered",
        "suite": "extended",
        "filename": "specimen_11_portrait_replaced.jpg",
        "expected_outcome": "ELA hotspot / Photoshop EXIF / Portrait divergence alerts",
        "description": "Aarav Sharma Q48 passport with Marcus portrait spliced at Q98 into the portrait frame to evaluate local forensics.",
        "has_comparison_face": False,
    },
    {
        "id": "specimen_face_mismatch",
        "title": "12. Mismatched Face Comparison Pair",
        "category": "passport",
        "specimen_kind": "altered",
        "suite": "extended",
        "filename": "specimen_12_face_mismatch_passport.jpg",
        "comparison_filename": "specimen_12_face_mismatch_other.jpg",
        "expected_outcome": "YuNet + SFace MISMATCH_CANDIDATE; High Review Priority",
        "description": "Meera Patel passport compared against distinct fictional individual Marcus portrait to demonstrate mismatch escalation.",
        "has_comparison_face": True,
    },
]

ALL_SCENARIOS: list[dict[str, Any]] = [*DEMO_SCENARIOS, *EXTENDED_SPECIMENS]

APPROVED_DEMO_TEST_FILENAMES: tuple[str, ...] = (
    "01_passport_consistent_aarav.jpg",
    "02_passport_mrz_inconsistency_ananya.jpg",
    "03_passport_expired_vikram.jpg",
    "04_passport_poor_quality_scan.jpg",
    "05_passport_synthetic_registry_conflict.jpg",
    "06_passport_face_match_aarav.jpg",
    "07_national_id_aadhaar_qr_aarav.png",
    "08_national_id_aadhaar_expired_doc.png",
    "09_driving_licence_altered_text.jpg",
    "10_border_permit_stamp_crossdoc_conflict.png",
    "11_visa_inconsistent_fields.png",
    "12_passport_face_mismatch_meera.jpg",
    "13_tax_id_pan_consistent_aarav.png",
    "14_passport_inconsistent_fields_elena.jpg",
)

APPROVED_DEMO_FILENAMES: frozenset[str] = frozenset(
    {
        *(item["filename"] for item in ALL_SCENARIOS),
        *APPROVED_DEMO_TEST_FILENAMES,
    }
)


def ensure_demo_library(target_dir: Path | None = None) -> Path:
    """Create reproducible realistic demonstration assets and refresh legacy versions automatically."""
    with _DEMO_LIBRARY_LOCK:
        return _ensure_demo_library_locked(target_dir)


def _ensure_demo_library_locked(target_dir: Path | None = None) -> Path:
    out = target_dir or DEMO_LIBRARY_DIR
    out.mkdir(parents=True, exist_ok=True)
    version_file = out / ".specimen_version"
    current_version = version_file.read_text(encoding="utf-8").strip() if version_file.is_file() else ""
    force_refresh = current_version != SPECIMEN_VERSION
    wrote_any = False

    def _need(p: Path) -> bool:
        nonlocal wrote_any
        needed = force_refresh or (not p.is_file())
        if needed:
            wrote_any = True
        return needed

    f1 = out / "demo_01_consistent_passport.jpg"
    if _need(f1):
        render_realistic_passport(
            f1,
            doc_no="Z9998887",
            surname="SHARMA",
            given="AARAV",
            dob_display="14/05/1992",
            dob_mrz="920514",
            exp_display="14/05/2032",
            exp_mrz="320514",
            portrait_key="aarav_studio",
        )

    f2 = out / "demo_02_inconsistent_mrz.jpg"
    if _need(f2):
        render_realistic_passport(
            f2,
            doc_no="E1122334",
            surname="RAO",
            given="ANANYA",
            dob_display="10/03/1994",
            dob_mrz="940310",
            exp_display="10/03/2031",
            exp_mrz="310310",
            portrait_key="meera_studio",
            sex="F",
            corrupt_mrz_check=True,
        )

    f3 = out / "demo_03_expired_passport.jpg"
    if _need(f3):
        render_realistic_passport(
            f3,
            doc_no="A1234567",
            surname="PATEL",
            given="MEERA",
            dob_display="20/08/1995",
            dob_mrz="950820",
            exp_display="15/01/2021",
            exp_mrz="210115",
            portrait_key="meera_studio",
            sex="F",
        )

    f4 = out / "demo_04_poor_quality.jpg"
    if _need(f4):
        render_realistic_passport(
            f4,
            doc_no="Z9998887",
            surname="SHARMA",
            given="AARAV",
            dob_display="14/05/1992",
            dob_mrz="920514",
            exp_display="14/05/2032",
            exp_mrz="320514",
            portrait_key="aarav_studio",
            blur_low_res=True,
        )

    f5 = out / "demo_05_registry_conflict.jpg"
    if _need(f5):
        render_realistic_passport(
            f5,
            doc_no="R7776665",
            surname="RAO",
            given="VIKRAM",
            dob_display="01/01/1988",
            dob_mrz="880101",
            exp_display="03/11/2031",
            exp_mrz="311103",
            portrait_key="vikram_studio",
        )

    f6 = out / "demo_06_face_passport.jpg"
    if _need(f6):
        render_realistic_passport(
            f6,
            doc_no="Z9998887",
            surname="SHARMA",
            given="AARAV",
            dob_display="14/05/1992",
            dob_mrz="920514",
            exp_display="14/05/2032",
            exp_mrz="320514",
            portrait_key="aarav_studio",
        )

    f6_comp = out / "demo_06_face_match.jpg"
    if _need(f6_comp):
        src_selfie = PORTRAITS_DIR / "aarav_selfie.jpg"
        if src_selfie.is_file():
            shutil.copyfile(src_selfie, f6_comp)
        else:
            from PIL import Image
            Image.new("RGB", (320, 420), color=(215, 220, 226)).save(f6_comp, format="JPEG", quality=92)

    # Extended Phase 9C Specimens
    f7 = out / "specimen_07_national_id_aarav.png"
    if _need(f7):
        render_realistic_national_id(f7, name="AARAV SHARMA", dob="14/05/1992", gender="Male", portrait_key="aarav_studio")

    f8 = out / "specimen_08_visa_aarav.jpg"
    if _need(f8):
        render_realistic_visa(f8, visa_no="V9988776", name="AARAV SHARMA", dob="14/05/1992", portrait_key="aarav_studio")

    f9 = out / "specimen_09_dl_text_altered.jpg"
    if _need(f9):
        render_realistic_driving_licence(
            f9,
            dl_no="GJ06 20200012345",
            name="KABIR VERMA",
            dob="11/09/1990",
            portrait_key="aarav_studio",
            tamper_text_region=True,
        )

    f10 = out / "specimen_10_permit_stamp_anomaly.png"
    if _need(f10):
        render_realistic_entry_permit(
            f10,
            permit_no="PRM-2026-0042",
            name="MEERA PATEL",
            dob="20/08/1995",
            portrait_key="meera_studio",
            stamp_anomaly=True,
        )

    f11 = out / "specimen_11_portrait_replaced.jpg"
    if _need(f11):
        render_realistic_passport(
            f11,
            doc_no="Z9998887",
            surname="SHARMA",
            given="AARAV",
            dob_display="14/05/1992",
            dob_mrz="920514",
            exp_display="14/05/2032",
            exp_mrz="320514",
            portrait_key="aarav_studio",
            replace_portrait_key="marcus_studio",
        )

    f12 = out / "specimen_12_face_mismatch_passport.jpg"
    if _need(f12):
        render_realistic_passport(
            f12,
            doc_no="M4455667",
            surname="PATEL",
            given="MEERA",
            dob_display="20/08/1995",
            dob_mrz="950820",
            exp_display="14/05/2032",
            exp_mrz="320514",
            portrait_key="meera_studio",
            sex="F",
        )

    f12_comp = out / "specimen_12_face_mismatch_other.jpg"
    if _need(f12_comp):
        src_other = PORTRAITS_DIR / "marcus_studio.jpg"
        if src_other.is_file():
            shutil.copyfile(src_other, f12_comp)
        else:
            from PIL import Image
            Image.new("RGB", (320, 420), color=(200, 195, 190)).save(f12_comp, format="JPEG", quality=92)

    if force_refresh or wrote_any or not version_file.is_file():
        version_file.write_text(SPECIMEN_VERSION, encoding="utf-8")
    return out


def list_demo_samples(*, include_extended: bool = False) -> list[dict[str, Any]]:
    ensure_demo_library()
    specs = ALL_SCENARIOS if include_extended else DEMO_SCENARIOS
    items: list[dict[str, Any]] = []
    for spec in specs:
        items.append(
            {
                "id": spec["id"],
                "title": spec["title"],
                "category": spec["category"],
                "specimen_kind": spec.get("specimen_kind", "original"),
                "suite": spec.get("suite", "core"),
                "filename": spec["filename"],
                "expected_outcome": spec["expected_outcome"],
                "description": spec["description"],
                "has_comparison_face": spec["has_comparison_face"],
                "image_url": f"/api/demo/samples/{spec['id']}/image",
                "comparison_image_url": (
                    f"/api/demo/samples/{spec['id']}/image?asset=comparison"
                    if spec["has_comparison_face"]
                    else None
                ),
            }
        )
    return items


def get_demo_sample_spec(sample_id: str) -> dict[str, Any] | None:
    ensure_demo_library()
    for spec in ALL_SCENARIOS:
        if spec["id"] == sample_id:
            return spec
    return None
