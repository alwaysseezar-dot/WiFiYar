"""Secret references. DB rows hold only a reference or Fernet ciphertext; plaintext lives in env/file/memory only."""
import os
from cryptography.fernet import Fernet, InvalidToken

class SecretError(Exception):
    pass

def encrypt(master_key, plaintext):
    """Encrypt a string with the master key (Fernet); the result is prefixed 'enc:'."""
    return "enc:" + Fernet(master_key.encode()).encrypt(plaintext.encode()).decode()

def resolve(master_key, ref):
    """Turn a stored secret reference into its value: 'env:NAME' reads an environment variable, 'file:PATH'
    reads a file, 'enc:' decrypts with the master key; SecretError otherwise."""
    if ref.startswith("env:"):
        v = os.environ.get(ref[4:])
        if v is None:
            raise SecretError(f"environment variable {ref[4:]} is not set")
        return v
    if ref.startswith("file:"):
        try:
            return open(ref[5:], encoding="utf-8").read().strip()
        except OSError as e:
            raise SecretError(f"cannot read secret file: {e.strerror}")
    if ref.startswith("enc:"):
        try:
            return Fernet(master_key.encode()).decrypt(ref[4:].encode()).decode()
        except (InvalidToken, ValueError):
            raise SecretError("cannot decrypt secret (wrong MASTER_KEY?)")
    raise SecretError("unsupported secret reference")
