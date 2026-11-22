from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

import database
import models
import schemas
from auth import exige, hash_password

router = APIRouter(prefix="/utilizadores", tags=["utilizadores"])

so_admin = exige(models.ADMIN)


def _carregar(db: Session, id: str) -> models.Usuario:
    u = db.query(models.Usuario).filter(models.Usuario.id == id).first()
    if not u:
        raise HTTPException(status_code=404, detail="Utilizador não encontrado.")
    return u


def _outros_admins(db: Session, id: str) -> int:
    return db.query(models.Usuario).filter(models.Usuario.perfil == models.ADMIN, models.Usuario.ativo.is_(True),
                                           models.Usuario.id != id).count()


@router.get("", response_model=list[schemas.UsuarioOut])
def listar(db: Session = Depends(database.get_db), _user: models.Usuario = Depends(so_admin)):
    return db.query(models.Usuario).order_by(models.Usuario.nome).all()


@router.post("", response_model=schemas.UsuarioOut, status_code=201)
def criar(payload: schemas.UsuarioCreate, db: Session = Depends(database.get_db), _user: models.Usuario = Depends(so_admin)):
    email = payload.email.lower()
    if db.query(models.Usuario).filter(models.Usuario.email == email).first():
        raise HTTPException(status_code=400, detail="Já existe um utilizador com este email.")
    u = models.Usuario(nome=payload.nome.strip(), email=email, hashed_password=hash_password(payload.password),
                       perfil=payload.perfil, ativo=payload.ativo)
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


@router.put("/{id}", response_model=schemas.UsuarioOut)
def atualizar(id: str, payload: schemas.UsuarioUpdate, db: Session = Depends(database.get_db),
              user: models.Usuario = Depends(so_admin)):
    u = _carregar(db, id)
    dados = payload.model_dump(exclude_unset=True)
    deixa_de_ser_admin = (dados.get("perfil", u.perfil) != models.ADMIN) or dados.get("ativo") is False
    if u.perfil == models.ADMIN and deixa_de_ser_admin and not _outros_admins(db, u.id):
        raise HTTPException(status_code=409, detail="Tem de ficar pelo menos um administrador activo.")
    if u.id == user.id and dados.get("ativo") is False:
        raise HTTPException(status_code=409, detail="Não pode desactivar a sua própria conta.")
    if "email" in dados and dados["email"]:
        email = dados["email"].lower()
        if db.query(models.Usuario).filter(models.Usuario.email == email, models.Usuario.id != id).first():
            raise HTTPException(status_code=400, detail="Já existe um utilizador com este email.")
        u.email = email
    if dados.get("password"):
        u.hashed_password = hash_password(dados["password"])
    for campo in ("nome", "perfil", "ativo"):
        if dados.get(campo) is not None:
            setattr(u, campo, dados[campo])
    db.commit()
    db.refresh(u)
    return u


@router.delete("/{id}")
def eliminar(id: str, db: Session = Depends(database.get_db), user: models.Usuario = Depends(so_admin)):
    u = _carregar(db, id)
    if u.id == user.id:
        raise HTTPException(status_code=409, detail="Não pode eliminar a sua própria conta.")
    if u.perfil == models.ADMIN and not _outros_admins(db, u.id):
        raise HTTPException(status_code=409, detail="Tem de ficar pelo menos um administrador activo.")
    ligado = (db.query(models.Venda).filter(models.Venda.vendedor_id == id).count()
              + db.query(models.Proposta).filter(models.Proposta.vendedor_id == id).count())
    if ligado:
        raise HTTPException(status_code=409, detail="Este utilizador tem propostas ou vendas: desactive a conta em vez de a eliminar.")
    db.delete(u)
    db.commit()
    return {"ok": True, "id": id}
