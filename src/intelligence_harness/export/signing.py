"""Checkpoint signing for run bundles (ADR-030 §5).

A signature covers ``canonical_json`` of ``bundle.json`` without its ``checkpoint_signature`` field. It means
only that someone holding the private key signed this checkpoint. Nothing here protects, rotates or revokes keys.
"""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

PREFIX = "ed25519"


class SignatureError(ValueError):
    pass


def checkpoint(manifest: dict[str, Any]) -> bytes:
    """What is signed: the whole of ``bundle.json`` except the signature (review B2). It holds event_log_head and
    the files list with every digest, so it binds the events, the ledger and the artifacts too."""
    body = {k: v for k, v in manifest.items() if k != "checkpoint_signature"}
    # canonical_json refuses floats, and the spend figures are floats: sorted keys and repr floats, which
    # round-trip exactly through any JSON parser, make the same bytes on both sides.
    return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()


def generate(path: Path) -> str:
    """Write a new private key (PKCS#8 PEM, mode 0600) and return its public key, base64."""
    key = Ed25519PrivateKey.generate()
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.write(pem)
    return public_b64(key.public_key())


def public_b64(key: Ed25519PublicKey) -> str:
    raw = key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.b64encode(raw).decode("ascii")


def load_private(path: Path) -> Ed25519PrivateKey:
    key = serialization.load_pem_private_key(path.read_bytes(), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise SignatureError(f"{path} is not an Ed25519 private key")
    return key


def sign(key: Ed25519PrivateKey, message: bytes) -> str:
    sig = base64.b64encode(key.sign(message)).decode("ascii")
    return f"{PREFIX}:{public_b64(key.public_key())}:{sig}"


def verify(signature: str, message: bytes) -> str:
    """Check ``signature`` over ``message``. Returns the signer's public key (base64); raises SignatureError."""
    try:
        prefix, pub, sig = signature.split(":")
        if prefix != PREFIX:
            raise ValueError(prefix)
        key = Ed25519PublicKey.from_public_bytes(base64.b64decode(pub, validate=True))
        key.verify(base64.b64decode(sig, validate=True), message)
    except (ValueError, InvalidSignature) as exc:
        raise SignatureError("the checkpoint signature does not verify") from exc
    return pub
