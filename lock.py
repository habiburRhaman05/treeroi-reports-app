"""Password lock for parts of a report. AES-256-GCM, key from the password via PBKDF2. The page's own script unlocks it in the browser
(report.html.j2); the builder server unlocks it with REPORT_PASSWORD. Nothing readable is left in the file."""
import base64
import os

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

ITER = 200_000


def _key(password: str, salt: bytes) -> bytes:
    return PBKDF2HMAC(hashes.SHA256(), 32, salt, ITER).derive(password.encode())


def encrypt(text: str, password: str) -> str:
    salt, iv = os.urandom(16), os.urandom(12)
    return base64.b64encode(salt + iv + AESGCM(_key(password, salt)).encrypt(iv, text.encode(), None)).decode()


def decrypt(blob: str, password: str) -> str:
    raw = base64.b64decode(blob)
    return AESGCM(_key(password, raw[:16])).decrypt(raw[16:28], raw[28:], None).decode()


if __name__ == "__main__":
    b = encrypt("héllo", "pw")
    assert decrypt(b, "pw") == "héllo"
    try:
        decrypt(b, "no")
        raise SystemExit("wrong password was accepted")
    except Exception as e:  # noqa: BLE001
        assert "accepted" not in str(e)
    print("ok")
