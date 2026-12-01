from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

import database
import models
import schemas
from auth import hash_password
from permissoes import Acesso, requer

router = APIRouter(prefix="/clientes", tags=["clientes"])

# Para ver a lista basta trabalhar com propostas ou vendas; para registar é preciso «clientes.gerir».
ver_clientes = requer("clientes.gerir", "propostas.registar", "vendas.registar")
gerir = requer("clientes.gerir")


@router.get("", response_model=list[schemas.ClienteOut])
def listar(q: Optional[str] = None, db: Session = Depends(database.get_db), _a: Acesso = Depends(ver_clientes)):
    query = db.query(models.Cliente)
    if q:
        termo = f"%{q}%"
        query = query.filter(or_(models.Cliente.nome.ilike(termo), models.Cliente.documento.ilike(termo),
                                 models.Cliente.email.ilike(termo), models.Cliente.telefone.ilike(termo)))
    return query.order_by(models.Cliente.nome).all()


@router.get("/{id}", response_model=schemas.ClienteOut)
def obter(id: str, db: Session = Depends(database.get_db), _a: Acesso = Depends(ver_clientes)):
    cliente = db.query(models.Cliente).filter(models.Cliente.id == id).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente não encontrado.")
    return cliente


@router.post("", response_model=schemas.ClienteOut, status_code=201)
def criar(payload: schemas.ClienteCreate, db: Session = Depends(database.get_db), _a: Acesso = Depends(gerir)):
    cliente = models.Cliente(**payload.model_dump())
    db.add(cliente)
    db.commit()
    db.refresh(cliente)
    return cliente


@router.put("/{id}", response_model=schemas.ClienteOut)
def atualizar(id: str, payload: schemas.ClienteUpdate, db: Session = Depends(database.get_db),
              _a: Acesso = Depends(gerir)):
    cliente = db.query(models.Cliente).filter(models.Cliente.id == id).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente não encontrado.")
    for k, v in payload.model_dump().items():
        setattr(cliente, k, v)
    db.commit()
    db.refresh(cliente)
    return cliente


@router.delete("/{id}")
def eliminar(id: str, db: Session = Depends(database.get_db), _a: Acesso = Depends(requer("clientes.eliminar"))):
    cliente = db.query(models.Cliente).filter(models.Cliente.id == id).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente não encontrado.")
    ligados = (db.query(models.Proposta).filter(models.Proposta.cliente_id == id).count()
               + db.query(models.Venda).filter(models.Venda.cliente_id == id).count())
    if ligados:
        raise HTTPException(status_code=400, detail="Não é possível eliminar: o cliente tem propostas ou compras registadas.")
    db.delete(cliente)
    db.commit()
    return {"ok": True, "id": id}


# ---------- Acesso à área do cliente (dado pelo stand) ----------

@router.put("/{id}/acesso", response_model=schemas.ClienteOut, summary="Dar ou repor o acesso do cliente ao site")
def dar_acesso(id: str, payload: schemas.ClienteAcesso, db: Session = Depends(database.get_db),
               _a: Acesso = Depends(gerir)):
    cliente = db.query(models.Cliente).filter(models.Cliente.id == id).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente não encontrado.")
    if not (cliente.email or "").strip():
        raise HTTPException(status_code=422, detail="Indique primeiro o e-mail do cliente: é com ele que entra no site.")
    outro = (db.query(models.Cliente)
             .filter(func.lower(models.Cliente.email) == cliente.email.strip().lower(), models.Cliente.id != cliente.id,
                     models.Cliente.hashed_password.isnot(None)).first())
    if outro:
        raise HTTPException(status_code=409, detail=f"O e-mail {cliente.email} já tem conta noutro cliente ({outro.nome}).")
    cliente.email = cliente.email.strip().lower()
    cliente.hashed_password = hash_password(payload.password)
    cliente.conta_ativa = True
    db.commit()
    db.refresh(cliente)
    return cliente


@router.delete("/{id}/acesso", response_model=schemas.ClienteOut, summary="Retirar o acesso do cliente ao site")
def retirar_acesso(id: str, db: Session = Depends(database.get_db), _a: Acesso = Depends(gerir)):
    cliente = db.query(models.Cliente).filter(models.Cliente.id == id).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente não encontrado.")
    cliente.conta_ativa = False
    db.commit()
    db.refresh(cliente)
    return cliente
