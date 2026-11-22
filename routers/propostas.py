from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

import database
import models
import schemas
import visibilidade as vis
from numeracao import proximo_numero
from permissoes import Acesso, requer

router = APIRouter(prefix="/propostas", tags=["propostas"])

ver_propostas = requer("propostas.registar", "propostas.ver_todas", "propostas.decidir")


def _ve_todas(a: Acesso) -> bool:
    return a.tem("propostas.ver_todas", "propostas.decidir")


def _carregar(db: Session, id: str, a: Acesso) -> models.Proposta:
    p = db.query(models.Proposta).filter(models.Proposta.id == id).first()
    if not p or (not _ve_todas(a) and p.vendedor_id != a.user.id):
        raise HTTPException(status_code=404, detail="Proposta não encontrada.")
    return p


@router.get("")
def listar(estado: Optional[str] = None, db: Session = Depends(database.get_db), a: Acesso = Depends(ver_propostas)):
    query = db.query(models.Proposta)
    if not _ve_todas(a):
        query = query.filter(models.Proposta.vendedor_id == a.user.id)   # o vendedor vê as suas propostas
    if estado:
        query = query.filter(models.Proposta.estado == estado)
    return [vis.proposta(p) for p in query.order_by(models.Proposta.data.desc()).all()]


@router.post("", status_code=201)
def criar(payload: schemas.PropostaCreate, db: Session = Depends(database.get_db),
          a: Acesso = Depends(requer("propostas.registar"))):
    viatura = db.query(models.Viatura).filter(models.Viatura.id == payload.viatura_id).first()
    if not viatura or viatura.estado != "Disponível":
        raise HTTPException(status_code=422, detail="Só se fazem propostas para viaturas disponíveis.")
    if not db.query(models.Cliente).filter(models.Cliente.id == payload.cliente_id).first():
        raise HTTPException(status_code=422, detail="Cliente não encontrado.")
    p = models.Proposta(**payload.model_dump(), vendedor_id=a.user.id, numero=proximo_numero(db, models.Proposta, "PR"))
    db.add(p)
    db.commit()
    db.refresh(p)
    return vis.proposta(p)


@router.patch("/{id}/estado")
def mudar_estado(id: str, payload: schemas.PropostaEstado, db: Session = Depends(database.get_db),
                 a: Acesso = Depends(requer("propostas.decidir"))):
    """Aceitar (a viatura fica Reservada para o cliente) ou recusar a proposta."""
    p = _carregar(db, id, a)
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
def eliminar(id: str, db: Session = Depends(database.get_db), a: Acesso = Depends(ver_propostas)):
    p = _carregar(db, id, a)
    if p.vendedor_id != a.user.id and not a.tem("propostas.decidir"):
        raise HTTPException(status_code=403, detail="Só pode eliminar as suas propostas.")
    if p.estado in ("Aceite", "Convertida"):
        raise HTTPException(status_code=409, detail="Não se elimina uma proposta aceite ou convertida em venda.")
    db.delete(p)
    db.commit()
    return {"ok": True, "id": id}
