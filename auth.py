import os
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session

import database
import models

SECRET_KEY = os.environ.get("SECRET_KEY", "rentacar_secret_key_change_me_in_production")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24  # 1 dia

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login", auto_error=False)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(database.get_db),
) -> models.Usuario:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Sessão inválida ou expirada. Inicie sessão novamente.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if not token:
        raise credentials_exception
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email: str = payload.get("sub")
        if email is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    user = db.query(models.Usuario).filter(models.Usuario.email == email).first()
    if user is None or not user.ativo:
        raise credentials_exception
    return user


# ---------- Área do cliente ----------
# Os clientes têm sessão própria: o token leva "sub" = "cliente:<id>" e "tipo" = "cliente". Não serve nas
# rotas da equipa (get_current_user procura um utilizador por e-mail) e o token da equipa não serve aqui.
PREFIXO_CLIENTE = "cliente:"


def token_cliente(cliente: models.Cliente) -> str:
    return create_access_token({"sub": f"{PREFIXO_CLIENTE}{cliente.id}", "tipo": "cliente"})


def _cliente_do_token(token: Optional[str], db: Session) -> Optional[models.Cliente]:
    if not token:
        return None
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        return None
    sub = payload.get("sub") or ""
    if payload.get("tipo") != "cliente" or not sub.startswith(PREFIXO_CLIENTE):
        return None
    cliente = db.get(models.Cliente, sub[len(PREFIXO_CLIENTE):])
    if cliente is None or not cliente.hashed_password or cliente.conta_ativa is False:
        return None
    return cliente


def cliente_actual(token: str = Depends(oauth2_scheme), db: Session = Depends(database.get_db)) -> models.Cliente:
    cliente = _cliente_do_token(token, db)
    if cliente is None:
        raise HTTPException(status_code=401, detail="Sessão inválida ou expirada. Entre novamente na sua conta.",
                            headers={"WWW-Authenticate": "Bearer"})
    return cliente


def cliente_opcional(token: str = Depends(oauth2_scheme),
                     db: Session = Depends(database.get_db)) -> Optional[models.Cliente]:
    """Cliente com sessão, se houver (ex.: pedido de contacto enviado por um cliente registado)."""
    return _cliente_do_token(token, db)


def exige(*perfis: str):
    """Dependência: só deixa passar os perfis indicados (ex.: exige("admin", "stock"))."""

    def verificar(user: models.Usuario = Depends(get_current_user)) -> models.Usuario:
        if user.perfil not in perfis:
            raise HTTPException(status_code=403, detail="Não tem permissão para esta operação.")
        return user

    return verificar
