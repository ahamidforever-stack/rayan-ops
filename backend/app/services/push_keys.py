"""Make the key pair a push service needs: python -m app.services.push_keys

Prints two lines for the .env file. Keep the private key secret; never put it in the repository."""

import base64

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def make() -> tuple[str, str]:
    key = ec.generate_private_key(ec.SECP256R1())
    pub = key.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    priv = key.private_numbers().private_value.to_bytes(32, "big")
    return _b64(pub), _b64(priv)


if __name__ == "__main__":
    pub, priv = make()
    print(f"VAPID_PUBLIC_KEY={pub}")
    print(f"VAPID_PRIVATE_KEY={priv}")
