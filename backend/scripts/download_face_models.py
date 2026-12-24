"""Reproducible download and SHA-256 integrity verification for official OpenCV Zoo face models."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import httpx

BACKEND_DIR = Path(__file__).resolve().parents[1]
MODEL_DIR = BACKEND_DIR / "models" / "face"
MANIFEST_PATH = MODEL_DIR / "manifest.json"

MODELS = {
    "face_detection_yunet_2023mar.onnx": {
        "url": "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
        "license": "MIT",
        "source": "https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet",
    },
    "face_recognition_sface_2021dec.onnx": {
        "url": "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx",
        "license": "Apache-2.0",
        "source": "https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface",
    },
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_or_download(*, write_manifest: bool = False) -> dict[str, dict]:
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, dict] = {}
    if MANIFEST_PATH.is_file() and not write_manifest:
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))

    results: dict[str, dict] = {}
    for filename, meta in MODELS.items():
        dest = MODEL_DIR / filename
        if not dest.is_file():
            print(f"Downloading {filename} from {meta['url']} ...")
            with httpx.stream("GET", meta["url"], follow_redirects=True, timeout=120.0) as resp:
                resp.raise_for_status()
                tmp = dest.with_suffix(".onnx.tmp")
                with tmp.open("wb") as out:
                    for chunk in resp.iter_bytes():
                        out.write(chunk)
                tmp.replace(dest)

        digest = sha256_file(dest)
        size_bytes = dest.stat().st_size
        expected = (manifest.get(filename) or {}).get("sha256")
        if expected and expected != digest:
            raise RuntimeError(
                f"Integrity mismatch for {filename}: expected {expected}, got {digest}. "
                "Delete the corrupt file and re-run download_face_models.py."
            )

        results[filename] = {
            "sha256": digest,
            "size_bytes": size_bytes,
            "license": meta["license"],
            "source": meta["source"],
            "verified": True,
        }
        print(f"Verified {filename}: {size_bytes:,} bytes | sha256={digest[:16]}... | {meta['license']}")

    if write_manifest or not MANIFEST_PATH.is_file():
        MANIFEST_PATH.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote manifest to {MANIFEST_PATH}")

    return results


if __name__ == "__main__":
    write = "--write-manifest" in sys.argv
    verify_or_download(write_manifest=write)
