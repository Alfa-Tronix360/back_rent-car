from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

import database
import models
import schemas
import visibilidade as vis
from auth import exige
from numeracao import proximo_numero

router = APIRouter(prefix="/propostas", tags=["propostas"])

comercial = exige(models.ADMIN, models.VENDEDOR)


def _carregar(db: Session, id: str, user: models.Usuario) -> models.Proposta:
    p = db.query(models.Proposta).filter(models.Proposta.id == id).first()
    if not p or (user.perfil == models.VENDEDOR and p.vendedor_id != user.id):
        raise HTTPException(status_code=404, detail="Proposta não encontrada.")
    return p


@router.get("")
def listar(estado: Optional[str] = None, db: Session = Depends(database.get_db), user: models.Usuario = Depends(comercial)):
    query = db.query(models.Proposta)
    if user.perfil == models.VENDEDOR:
        query = query.filter(models.Proposta.vendedor_id == user.id)   # o vendedor vê as suas propostas
    if estado:
        query = query.filter(models.Proposta.estado == estado)
    return [vis.proposta(p) for p in query.order_by(models.Proposta.data.desc()).all()]


@router.post("", status_code=201)
def criar(payload: schemas.PropostaCreate, db: Session = Depends(database.get_db), user: models.Usuario = Depends(comercial)):
    viatura = db.query(models.Viatura).filter(models.Viatura.id == payload.viatura_id).first()
    if not viatura or viatura.estado != "Disponível":
        raise HTTPException(status_code=422, detail="Só se fazem propostas para viaturas disponíveis.")
    if not db.query(models.Cliente).filter(models.Cliente.id == payload.cliente_id).first():
        raise HTTPException(status_code=422, detail="Cliente não encontrado.")
    p = models.Proposta(**payload.model_dump(), vendedor_id=user.id, numero=proximo_numero(db, models.Proposta, "PR"))
    db.add(p)
    db.commit()
    db.refresh(p)
    return vis.proposta(p)


@router.patch("/{id}/estado")
def mudar_estado(id: str, payload: schemas.PropostaEstado, db: Session = Depends(database.get_db),
                 user: models.Usuario = Depends(exige(models.ADMIN))):
    """O administrador aceita (a viatura fica Reservada para o cliente) ou recusa a proposta."""
    p = _carregar(db, id, user)
    if p.estado == "Convertida":
        raise HTTPException(status_code=409, detail="Esta proposta já deu origem a uma venda.")
    v = p.viatura
    if payload.estado == "Aceite":
        outra = db.query(models.Proposta).filter(models.Proposta.viatura_id == v.id, models.Proposta.estado == "Aceite",
                                                 models.Proposta.id != p.id).first()
        if outra or v.estado not in ("Disponível", "Reservado"):
            raise HTTPException(status_code=409, detail="A viatura já está reservada ou vendida.")
        v.estado = "Reservado"
    elif p.estado == "Aceite" and v.estado == "Reservado":
        v.estado = "Disponível"   # deixou de haver reserva
    p.estado = payload.estado
    db.commit()
    db.refresh(p)
    return vis.proposta(p)


@router.delete("/{id}")
def eliminar(id: str, db: Session = Depends(database.get_db), user: models.Usuario = Depends(comercial)):
    p = _carregar(db, id, user)
    if p.estado in ("Aceite", "Convertida"):
        raise HTTPException(status_code=409, detail="Não se elimina uma proposta aceite ou convertida em venda.")
    db.delete(p)
    db.commit()
    return {"ok": True, "id": id}
