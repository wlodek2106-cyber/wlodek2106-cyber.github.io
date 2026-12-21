"""Authenticated encryption for TOTP secrets; key must live outside PostgreSQL."""
import os
import re
from cryptography.fernet import Fernet, InvalidToken

PREFIX = "fernet-v1:"
LEGACY = re.compile(r"[A-Z2-7]{32}")

def _cipher():
    key = os.environ.get("ACADEMY_MFA_ENCRYPTION_KEY")
    if not key:
        raise RuntimeError("MFA encryption key not configured")
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, UnicodeError) as error:
        raise RuntimeError("MFA encryption key invalid") from error

def encrypt_secret(secret):
    if not isinstance(secret, str) or not LEGACY.fullmatch(secret):
        raise ValueError("Invalid TOTP secret")
    return PREFIX + _cipher().encrypt(secret.encode("ascii")).decode("ascii")

def decrypt_secret(value):
    if not isinstance(value, str):
        raise ValueError("Invalid TOTP secret")
    if LEGACY.fullmatch(value):
        return value
    if not value.startswith(PREFIX):
        raise ValueError("Unknown TOTP secret format")
    try:
        secret = _cipher().decrypt(value[len(PREFIX):].encode("ascii")).decode("ascii")
    except (InvalidToken, UnicodeError) as error:
        raise RuntimeError("MFA secret could not be decrypted") from error
    if not LEGACY.fullmatch(secret):
        raise RuntimeError("MFA secret could not be decrypted")
    return secret
