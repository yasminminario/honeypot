import os

from fastapi import APIRouter, Depends, HTTPException, Response

from ..auth import check_credentials, operator, require_origin, signer
from ..config import COOKIE, SESSION_LIFETIME
from ..schemas import Login

router = APIRouter(prefix="/auth")


@router.post("/login", dependencies=[Depends(require_origin)])
def login(credentials: Login, response: Response):
    if not check_credentials(credentials.username, credentials.password):
        raise HTTPException(401, "Invalid username or password")
    response.set_cookie(
        COOKIE, signer().dumps(credentials.username), httponly=True,
        samesite="strict", max_age=SESSION_LIFETIME,
        secure=os.getenv("COOKIE_SECURE") == "true",
    )
    return {"username": credentials.username}


@router.post("/logout", status_code=204, dependencies=[Depends(require_origin)])
def logout(response: Response):
    response.delete_cookie(COOKIE, httponly=True, samesite="strict")


@router.get("/me")
def me(username: str = Depends(operator)):
    return {"username": username}
