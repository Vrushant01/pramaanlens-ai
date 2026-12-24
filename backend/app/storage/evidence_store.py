"""Private evidence & derived heatmap storage abstraction (local disk or Supabase Storage)."""
from __future__ import annotations

import threading
import urllib.parse
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Tuple

import httpx
from fastapi import HTTPException

from app.config import get_settings

SUPABASE_URI_PREFIX = "supabase://"
_HTTP_TLS = threading.local()


def is_supabase_uri(path_str: str | None) -> bool:
    return bool(path_str and path_str.startswith(SUPABASE_URI_PREFIX))


def parse_supabase_uri(uri: str) -> Tuple[str, str]:
    if not is_supabase_uri(uri):
        raise ValueError("Not a supabase:// storage URI")
    remainder = uri[len(SUPABASE_URI_PREFIX):]
    if "/" not in remainder:
        raise ValueError("Malformed supabase:// storage URI")
    bucket, obj_key = remainder.split("/", 1)
    if not bucket or not obj_key or ".." in obj_key.split("/"):
        raise ValueError("Invalid bucket or object key in supabase:// URI")
    return bucket, obj_key


class SupabaseObjectStorage:
    """Server-side-only client for private Supabase Storage buckets."""

    def __init__(self, supabase_url: str, service_role_key: str) -> None:
        if not supabase_url or not service_role_key:
            raise RuntimeError("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required for object storage.")
        self.base_url = supabase_url.rstrip("/")
        self._headers = {
            "Authorization": f"Bearer {service_role_key}",
            "apikey": service_role_key,
        }

    def _object_url(self, bucket: str, object_key: str) -> str:
        safe_bucket = urllib.parse.quote(bucket, safe="")
        safe_key = urllib.parse.quote(object_key, safe="/")
        return f"{self.base_url}/storage/v1/object/{safe_bucket}/{safe_key}"

    @contextmanager
    def _client_ctx(self) -> Iterator[httpx.Client]:
        """Reuse a thread-local keep-alive Client in production; support context-manager mocks in tests."""
        client_cls = httpx.Client
        if getattr(client_cls, "__module__", "").startswith("httpx"):
            cache: dict[tuple[str, str], httpx.Client] = getattr(_HTTP_TLS, "clients", {})
            _HTTP_TLS.clients = cache
            key = (self.base_url, self._headers["apikey"])
            client = cache.get(key)
            if client is None or client.is_closed:
                client = client_cls(timeout=30.0)
                cache[key] = client
            yield client
            return
        with client_cls(timeout=30.0) as client:
            yield client

    def upload_bytes(self, bucket: str, object_key: str, data: bytes, content_type: str) -> str:
        url = self._object_url(bucket, object_key)
        headers = {
            **self._headers,
            "Content-Type": content_type,
            "x-upsert": "true",
        }
        with self._client_ctx() as client:
            resp = client.post(url, content=data, headers=headers)
        if resp.status_code not in (200, 201):
            raise RuntimeError(f"Supabase private upload failed (HTTP {resp.status_code}).")
        return f"{SUPABASE_URI_PREFIX}{bucket}/{object_key}"

    def download_bytes(self, bucket: str, object_key: str) -> bytes:
        url = self._object_url(bucket, object_key)
        with self._client_ctx() as client:
            resp = client.get(url, headers=self._headers)
        if resp.status_code == 404:
            raise FileNotFoundError(f"Private storage object not found: {bucket}/{object_key}")
        if resp.status_code != 200:
            raise RuntimeError(f"Supabase private download failed (HTTP {resp.status_code}).")
        return resp.content

    def delete_object(self, bucket: str, object_key: str) -> None:
        url = self._object_url(bucket, object_key)
        with self._client_ctx() as client:
            resp = client.delete(url, headers=self._headers)
        if resp.status_code not in (200, 204, 404):
            raise RuntimeError(f"Supabase private delete failed (HTTP {resp.status_code}).")

    def list_buckets(self) -> list[dict]:
        url = f"{self.base_url}/storage/v1/bucket"
        with httpx.Client(timeout=20.0) as client:
            resp = client.get(url, headers=self._headers)
        if resp.status_code != 200:
            raise RuntimeError(f"Supabase bucket listing failed (HTTP {resp.status_code}).")
        return resp.json()

    def ensure_private_bucket(
        self,
        bucket: str,
        *,
        allowed_mime_types: list[str],
        file_size_limit: int = 10485760,
    ) -> dict:
        url = f"{self.base_url}/storage/v1/bucket/{urllib.parse.quote(bucket, safe='')}"
        with httpx.Client(timeout=20.0) as client:
            get_resp = client.get(url, headers=self._headers)
            if get_resp.status_code == 200:
                info = get_resp.json()
                if info.get("public") is not False:
                    upd = client.put(
                        url,
                        json={
                            "public": False,
                            "file_size_limit": file_size_limit,
                            "allowed_mime_types": allowed_mime_types,
                        },
                        headers=self._headers,
                    )
                    if upd.status_code not in (200, 201):
                        raise RuntimeError(f"Failed to enforce private bucket '{bucket}' (HTTP {upd.status_code}).")
                    return client.get(url, headers=self._headers).json()
                return info
            create_resp = client.post(
                f"{self.base_url}/storage/v1/bucket",
                json={
                    "id": bucket,
                    "name": bucket,
                    "public": False,
                    "file_size_limit": file_size_limit,
                    "allowed_mime_types": allowed_mime_types,
                },
                headers=self._headers,
            )
            if create_resp.status_code not in (200, 201):
                raise RuntimeError(f"Failed to create private bucket '{bucket}' (HTTP {create_resp.status_code}).")
            return client.get(url, headers=self._headers).json()


def _get_supabase_storage() -> SupabaseObjectStorage:
    s = get_settings()
    s.validate_supabase_config()
    return SupabaseObjectStorage(s.SUPABASE_URL, s.SUPABASE_SERVICE_ROLE_KEY)


def _assert_within_root(target: Path, root: Path, detail_msg: str) -> Path:
    resolved_target = target.resolve()
    resolved_root = root.resolve()
    if not resolved_target.is_relative_to(resolved_root):
        raise HTTPException(status_code=403, detail=detail_msg)
    return resolved_target


def save_evidence_bytes(session_id: str, sha256_hash: str, canonical_ext: str, raw_bytes: bytes) -> str:
    s = get_settings()
    filename = f"{session_id}_{sha256_hash[:12]}{canonical_ext}"
    if s.STORAGE_BACKEND == "supabase":
        content_type = "image/png" if canonical_ext == ".png" else "image/jpeg"
        return _get_supabase_storage().upload_bytes(
            s.SUPABASE_EVIDENCE_BUCKET,
            f"sessions/{filename}",
            raw_bytes,
            content_type,
        )
    s.EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    target = s.EVIDENCE_DIR / filename
    target.write_bytes(raw_bytes)
    return str(target)


def save_heatmap_bytes(session_id: str, title_kind: str, png_bytes: bytes) -> str:
    s = get_settings()
    filename = f"{session_id}_{title_kind}.png"
    if s.STORAGE_BACKEND == "supabase":
        return _get_supabase_storage().upload_bytes(
            s.SUPABASE_FORENSICS_BUCKET,
            f"heatmaps/{filename}",
            png_bytes,
            "image/png",
        )
    s.FORENSICS_DIR.mkdir(parents=True, exist_ok=True)
    target = s.FORENSICS_DIR / filename
    target.write_bytes(png_bytes)
    return str(target)


def read_evidence_bytes(evidence_path: str) -> tuple[bytes, str]:
    s = get_settings()
    if is_supabase_uri(evidence_path):
        bucket, key = parse_supabase_uri(evidence_path)
        if bucket != s.SUPABASE_EVIDENCE_BUCKET:
            raise HTTPException(status_code=403, detail="Access denied outside managed evidence bucket.")
        try:
            data = _get_supabase_storage().download_bytes(bucket, key)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail="Preserved evidence file is missing in private storage.") from exc
        media_type = "image/png" if key.lower().endswith(".png") else "image/jpeg"
        return data, media_type

    path = _assert_within_root(
        Path(evidence_path),
        s.EVIDENCE_DIR,
        "Access denied outside managed evidence directory.",
    )
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Preserved evidence file is missing on disk.")
    media_type = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    return path.read_bytes(), media_type


def read_heatmap_bytes(heatmap_path: str) -> bytes:
    s = get_settings()
    if is_supabase_uri(heatmap_path):
        bucket, key = parse_supabase_uri(heatmap_path)
        if bucket != s.SUPABASE_FORENSICS_BUCKET:
            raise HTTPException(status_code=403, detail="Access denied outside managed forensics bucket.")
        try:
            return _get_supabase_storage().download_bytes(bucket, key)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail="Forensic heatmap image is not available for this session.") from exc

    path = _assert_within_root(
        Path(heatmap_path),
        s.FORENSICS_DIR,
        "Access denied outside managed forensics directory.",
    )
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Forensic heatmap image is not available for this session.")
    return path.read_bytes()


def delete_stored_artifact(path_str: str | None, *, kind: str) -> bool:
    if not path_str:
        return False
    s = get_settings()
    if is_supabase_uri(path_str):
        bucket, key = parse_supabase_uri(path_str)
        expected_bucket = s.SUPABASE_EVIDENCE_BUCKET if kind == "evidence" else s.SUPABASE_FORENSICS_BUCKET
        if bucket != expected_bucket:
            raise HTTPException(status_code=403, detail="Refused deletion outside managed workspace storage.")
        _get_supabase_storage().delete_object(bucket, key)
        return True

    allowed_root = s.EVIDENCE_DIR if kind == "evidence" else s.FORENSICS_DIR
    path = _assert_within_root(
        Path(path_str),
        allowed_root,
        "Refused deletion outside managed workspace storage.",
    )
    if path.is_file():
        path.unlink(missing_ok=True)
        return True
    return False
