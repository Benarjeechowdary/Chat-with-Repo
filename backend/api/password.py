from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

ph = PasswordHasher()

def hash_password(password):
    hashed_password=ph.hash(password)
    return hashed_password

def verify_password(password,hashed_password):
    try:
        result=ph.verify(hashed_password,password)
        return result
    except VerifyMismatchError:
        return False


