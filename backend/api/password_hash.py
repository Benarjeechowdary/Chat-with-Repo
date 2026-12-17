from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import HTTPException,status

ph = PasswordHasher()

def hash_password(password):
    return ph.hash(password)

def verify_password(hashed_pass, password):
    try:
        return ph.verify(hashed_pass, password)
    except VerifyMismatchError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,detail="invalid email or password")