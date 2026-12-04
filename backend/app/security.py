import hashlib
import secrets
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError

password_hasher = PasswordHasher()
DUMMY_HASH = password_hasher.hash(secrets.token_urlsafe(32))

def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()

def verify(encoded, password):
    try:
        return password_hasher.verify(encoded, password)
    except VerificationError:
        return False

def issue_token():
    return secrets.token_urlsafe(32)
