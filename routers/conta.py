"""Área do cliente no site: registo, entrada, dados pessoais, propostas, compras e pedidos enviados.

O cliente vê só o que é seu e só o que lhe diz respeito: nunca o preço de compra, os custos nem a margem.
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

import database
import models
import schemas
from auth import cliente_actual, hash_password, token_cliente, verify_password

router = APIRouter(prefix="/conta", tags=["área do cliente"])


def _iso(d):
    return d.isoformat() if d else None


def _num(v):
    return float(v) if v is not None else None


def _viatura(v: models.Viatura | None) -> dict | None:
    if v is None:
        return None
    return {"id": v.id, "marca": v.marca, "modelo": v.modelo, "ano": v.ano, "cor": v.cor,
            "foto": v.fotos[0].url if getattr(v, "fotos", None) else None}


def _sessao(cliente: models.Cliente) -> dict:
    return {"access_token": token_cliente(cliente), "token_type": "bearer",
            "cliente": schemas.ClientePerfil.model_validate(cliente)}


def _por_email(db: Session, email: str) -> models.Cliente | None:
    return db.query(models.Cliente).filter(func.lower(models.Cliente.email) == email.strip().lower()).first()


@router.post("/registar", response_model=schemas.ClienteSessao, status_code=201, summary="Criar conta de cliente")
def registar(payload: schemas.ClienteRegisto, db: Session = Depends(database.get_db)):
    email = payload.email.strip().lower()
    existente = _por_email(db, email)
    if existente is not None:
        if existente.hashed_password:
            raise HTTPException(status_code=409, detail="Já existe uma conta com este e-mail. Entre com a sua senha.")
        # Ficha criada pelo stand: não se liga sozinha (quem souber o e-mail não pode ficar com a ficha de outro)
        raise HTTPException(status_code=409, detail="Este e-mail já está registado no stand. Peça ao stand para activar "
                                                    "o seu acesso à área do cliente.")
    cliente = models.Cliente(nome=payload.nome.strip(), email=email, telefone=payload.telefone.strip(),
                             documento=(payload.documento or "").strip() or None,
                             hashed_password=hash_password(payload.password), conta_ativa=True,
                             registo_online=True, ultimo_acesso=datetime.now(timezone.utc))
    db.add(cliente)
    db.commit()
    db.refresh(cliente)
    return _sessao(cliente)


@router.post("/entrar", response_model=schemas.ClienteSessao, summary="Entrar na área do cliente")
def entrar(payload: schemas.ClienteEntrar, db: Session = Depends(database.get_db)):
    cliente = _por_email(db, payload.email)
    if cliente is None or not cliente.hashed_password or not verify_password(payload.password, cliente.hashed_password):
        raise HTTPException(status_code=401, detail="E-mail ou senha incorrectos.")
    if cliente.conta_ativa is False:
        raise HTTPException(status_code=403, detail="O acesso desta conta está desactivado. Contacte o stand.")
    cliente.ultimo_acesso = datetime.now(timezone.utc)
    db.commit()
    return _sessao(cliente)


@router.get("/eu", response_model=schemas.ClientePerfil, summary="Os meus dados")
def eu(cliente: models.Cliente = Depends(cliente_actual)):
    return cliente


@router.put("/eu", response_model=schemas.ClientePerfil, summary="Alterar os meus dados")
def alterar(payload: schemas.ClienteDados, cliente: models.Cliente = Depends(cliente_actual),
            db: Session = Depends(database.get_db)):
    for campo, valor in payload.model_dump().items():
        if isinstance(valor, str):
            valor = valor.strip() or None
        setattr(cliente, campo, valor)
    db.commit()
    db.refresh(cliente)
    return cliente


@router.put("/eu/senha", summary="Mudar a minha senha")
def mudar_senha(payload: schemas.ClienteSenha, cliente: models.Cliente = Depends(cliente_actual),
                db: Session = Depends(database.get_db)):
    if not verify_password(payload.senha_actual, cliente.hashed_password or ""):
        raise HTTPException(status_code=400, detail="A senha actual não está correcta.")
    cliente.hashed_password = hash_password(payload.nova_senha)
    db.commit()
    return {"ok": True, "mensagem": "Senha alterada."}


@router.get("/eu/propostas", summary="As minhas propostas")
def propostas(cliente: models.Cliente = Depends(cliente_actual), db: Session = Depends(database.get_db)):
    lista = (db.query(models.Proposta).filter(models.Proposta.cliente_id == cliente.id)
             .order_by(models.Proposta.data.desc()).all())
    return [{"id": p.id, "numero": p.numero, "estado": p.estado, "valor_proposto": _num(p.valor_proposto),
             "forma_pagamento": p.forma_pagamento, "data": _iso(p.data), "viatura": _viatura(p.viatura)} for p in lista]


@router.get("/eu/compras", summary="As minhas compras")
def compras(cliente: models.Cliente = Depends(cliente_actual), db: Session = Depends(database.get_db)):
    lista = (db.query(models.Venda).filter(models.Venda.cliente_id == cliente.id)
             .order_by(models.Venda.data.desc()).all())
    return [{"id": v.id, "numero": v.numero, "preco": _num(v.preco_venda), "forma_pagamento": v.forma_pagamento,
             "data": _iso(v.data), "viatura": _viatura(v.viatura)} for v in lista]


@router.get("/eu/pedidos", summary="Os pedidos que enviei pelo site")
def pedidos(cliente: models.Cliente = Depends(cliente_actual), db: Session = Depends(database.get_db)):
    lista = (db.query(models.PedidoContacto).filter(models.PedidoContacto.cliente_id == cliente.id)
             .order_by(models.PedidoContacto.data.desc()).all())
    return [{"id": p.id, "tipo": p.tipo, "mensagem": p.mensagem, "dados_viatura": p.dados_viatura,
             "respondido": bool(p.tratado), "data": _iso(p.data), "viatura": _viatura(p.viatura)} for p in lista]
