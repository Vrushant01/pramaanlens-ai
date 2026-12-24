"""Argon2id password hashing and complexity validation."""
from __future__ import annotations

import re
from argon2 import PasswordHasher, Type
from argon2.exceptions import VerifyMismatchError, VerificationError, InvalidHashError
from fastapi import HTTPException

_HASHER = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=2,
    hash_len=32,
    salt_len=16,
    type=Type.ID,
)


def validate_password_strength(password: str) -> None:
    if len(password or "") < 10:
        raise HTTPException(
            status_code=400,
            detail="Password must be at least 10 characters long.",
        )
    has_letter = bool(re.search(r"[A-Za-z]", password))
    has_digit_or_sym = bool(re.search(r"[\d!@#$%^&*()_+\-=\[\]{};':\"\\|,.<>/?]", password))
    if not (has_letter and has_digit_or_sym):
        raise HTTPException(
            status_code=400,
            detail="Password must include both letters and at least one digit or symbol.",
        )


def hash_password(password: str) -> str:
    return _HASHER.hash(password)


def verify_password(plain_password: str, stored_hash: str) -> bool:
    if not plain_password or not stored_hash:
        return False
    try:
        return _HASHER.verify(stored_hash, plain_password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False
