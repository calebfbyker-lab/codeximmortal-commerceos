from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives import serialization
from .core import canonical, digest

def public_hex(secret_hex):
    key=Ed25519PrivateKey.from_private_bytes(bytes.fromhex(secret_hex))
    return key.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw).hex()

def sign(payload,secret_hex):
    key=Ed25519PrivateKey.from_private_bytes(bytes.fromhex(secret_hex))
    return {'payload':payload,'signature_hex':key.sign(canonical(payload)).hex(),'algorithm':'Ed25519'}

def verify(envelope,result,trusted_public_hex):
    if envelope.get('algorithm')!='Ed25519':raise ValueError('unsupported algorithm')
    key=Ed25519PublicKey.from_public_bytes(bytes.fromhex(trusted_public_hex))
    key.verify(bytes.fromhex(envelope['signature_hex']),canonical(envelope['payload']))
    if digest(result)!=envelope['payload']['output_sha256']:raise ValueError('artifact hash mismatch')
    return True
