import os
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

HERE = os.path.dirname(os.path.abspath(__file__))


def seal(data: bytes) -> bytes:
    """공개 열쇠로 잠금. 열쇠 384바이트 + IV 12바이트 + 내용"""
    pub = serialization.load_pem_public_key(open(os.path.join(HERE, 'pub.pem'), 'rb').read())
    k, iv = os.urandom(32), os.urandom(12)
    h = hashes.SHA256()
    ek = pub.encrypt(k, padding.OAEP(padding.MGF1(h), h, None))
    return ek + iv + AESGCM(k).encrypt(iv, data, None)
