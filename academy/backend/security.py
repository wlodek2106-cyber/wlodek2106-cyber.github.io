import hashlib
import hmac
import secrets
import os

def security_writes_enabled():
    return os.environ.get("ACADEMY_SECURITY_WRITE_V2") == "true"

# OWASP low-memory scrypt profile. Keep legacy verification for existing accounts.
def _derive(password, salt, parallelism):
    return hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8,
                          p=parallelism, dklen=32, maxmem=32*1024*1024)

def hash_password(password):
    if not isinstance(password,str) or not 12 <= len(password) <= 256:
        raise ValueError("Password must contain 12 to 256 characters")
    salt=secrets.token_bytes(16)
    upgraded=security_writes_enabled()
    digest=_derive(password,salt,5 if upgraded else 1)
    prefix="scrypt-v2:" if upgraded else ""
    return prefix+salt.hex()+":"+digest.hex()

def needs_rehash(stored):
    return isinstance(stored,str) and not stored.startswith("scrypt-v2:")

def verify_password(password,stored):
    try:
        if not isinstance(password,str) or len(password)>256:
            return False
        parts=stored.split(":")
        if len(parts)==2:
            salt,digest=parts
            parallelism=1
        elif len(parts)==3 and parts[0]=="scrypt-v2":
            _,salt,digest=parts
            parallelism=5
        else:
            return False
        if len(salt)!=32 or len(digest)!=64:
            return False
        actual=_derive(password,bytes.fromhex(salt),parallelism)
        return hmac.compare_digest(actual,bytes.fromhex(digest))
    except (ValueError,TypeError,AttributeError):
        return False

def new_session():
    token=secrets.token_urlsafe(32)
    return token,session_digest(token)

def session_digest(token):
    return hashlib.sha256(token.encode()).hexdigest()
