from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

import database
import models
import schemas
import visibilidade as vis
from auth import exige
from numeracao import proximo_numero

router = APIRouter(prefix="/vendas", tags=["vendas"])

comercial = exige(models.ADMIN, models.VENDEDOR)


def _carregar(db: Session, id: str, user: models.Usuario) -> models.Venda:
    vd = db.query(models.Venda).filter(models.Venda.id == id).first()
    if not vd or (user.perfil == models.VENDEDOR and vd.vendedor_id != user.id):
        raise HTTPException(status_code=404, detail="Venda não encontrada.")
    return vd


@router.get("")
def listar(db: Session = Depends(database.get_db), user: models.Usuario = Depends(comercial)):
    query = db.query(models.Venda)
    if user.perfil == models.VENDEDOR:
        query = query.filter(models.Venda.vendedor_id == user.id)
    return [vis.venda(vd, user.perfil) for vd in query.order_by(models.Venda.data.desc()).all()]


@router.get("/{id}")
def obter(id: str, db: Session = Depends(database.get_db), user: models.Usuario = Depends(comercial)):
    """Dados da venda para o recibo."""
    return vis.venda(_carregar(db, id, user), user.perfil)


@router.post("", status_code=201)
def criar(payload: schemas.VendaCreate, db: Session = Depends(database.get_db), user: models.Usuario = Depends(exige(models.ADMIN))):
    proposta = None
    if payload.proposta_id:
        proposta = db.query(models.Proposta).filter(models.Proposta.id == payload.proposta_id).first()
        if not proposta:
            raise HTTPException(status_code=404, detail="Proposta não encontrada.")
        if proposta.estado == "Convertida":
            raise HTTPException(status_code=409, detail="Esta proposta já deu origem a uma venda.")
        if proposta.estado == "Recusada":
            raise HTTPException(status_code=409, detail="A proposta foi recusada.")
    viatura_id = proposta.viatura_id if proposta else payload.viatura_id
    cliente_id = proposta.cliente_id if proposta else payload.cliente_id
    if not viatura_id or not cliente_id:
        raise HTTPException(status_code=422, detail="Indique a viatura e o cliente (ou uma proposta).")

    viatura = db.query(models.Viatura).filter(models.Viatura.id == viatura_id).first()
    if not viatura:
        raise HTTPException(status_code=404, detail="Viatura não encontrada.")
    if viatura.estado not in ("Disponível", "Reservado"):
        raise HTTPException(status_code=409, detail=f"A viatura está «{viatura.estado}»: só se vendem viaturas disponíveis ou reservadas.")
    reserva = db.query(models.Proposta).filter(models.Proposta.viatura_id == viatura.id, models.Proposta.estado == "Aceite").first()
    if reserva and reserva.cliente_id != cliente_id:
        raise HTTPException(status_code=409, detail="A viatura está reservada para outro cliente.")
    if not db.query(models.Cliente).filter(models.Cliente.id == cliente_id).first():
        raise HTTPException(status_code=404, detail="Cliente não encontrado.")

    preco = payload.preco_venda or (float(proposta.valor_proposto) if proposta else None) or (
        float(viatura.preco_venda) if viatura.preco_venda is not None else None)
    if not preco:
        raise HTTPException(status_code=422, detail="Indique o preço de venda.")

    proposta = proposta or reserva
    venda = models.Venda(
        numero=proximo_numero(db, models.Venda, "VD"), viatura_id=viatura.id, cliente_id=cliente_id,
        vendedor_id=proposta.vendedor_id if proposta and proposta.vendedor_id else user.id,
        proposta_id=proposta.id if proposta else None, preco_venda=preco, forma_pagamento=payload.forma_pagamento,
        observacoes=payload.observacoes, data=payload.data or datetime.now())
    viatura.estado = "Vendido"
    for p in viatura.propostas:   # as restantes propostas para esta viatura deixam de valer
        if proposta and p.id == proposta.id:
            p.estado = "Convertida"
        elif p.estado in ("Pendente", "Aceite"):
            p.estado = "Recusada"
    db.add(venda)
    db.commit()
    db.refresh(venda)
    return vis.venda(venda, user.perfil)


@router.delete("/{id}")
def anular(id: str, db: Session = Depends(database.get_db), user: models.Usuario = Depends(exige(models.ADMIN))):
    """Anula a venda: a viatura volta a ficar disponível e a proposta de origem volta a «Pendente»."""
    vd = _carregar(db, id, user)
    vd.viatura.estado = "Disponível"
    if vd.proposta_id:
        p = db.query(models.Proposta).filter(models.Proposta.id == vd.proposta_id).first()
        if p:
            p.estado = "Pendente"
    db.delete(vd)
    db.commit()
    return {"ok": True, "id": id}
