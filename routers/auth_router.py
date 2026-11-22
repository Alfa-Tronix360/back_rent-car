from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

import database
import models
import schemas
from auth import create_access_token, get_current_user, verify_password
from permissoes import do_utilizador

router = APIRouter(prefix="/auth", tags=["auth"])


def _com_permissoes(db: Session, user: models.Usuario) -> dict:
    """Dados do utilizador e as permissões que tem (o frontend usa-as para mostrar menus e colunas)."""
    return {**schemas.UsuarioOut.model_validate(user).model_dump(), "permissoes": sorted(do_utilizador(db, user))}


@router.post("/login", response_model=schemas.TokenOut)
def login(payload: schemas.LoginIn, db: Session = Depends(database.get_db)):
    user = db.query(models.Usuario).filter(models.Usuario.email == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Email ou palavra-passe incorretos.")
    if not user.ativo:
        raise HTTPException(status_code=403, detail="Conta desativada.")
    token = create_access_token({"sub": user.email})
    return {"access_token": token, "token_type": "bearer", "usuario": _com_permissoes(db, user)}


@router.get("/profile", response_model=schemas.UsuarioComPermissoes)
def profile(user: models.Usuario = Depends(get_current_user), db: Session = Depends(database.get_db)):
    return _com_permissoes(db, user)
