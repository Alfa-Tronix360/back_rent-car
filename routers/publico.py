"""Rotas do site público (sem sessão): textos, imagens, catálogo de viaturas disponíveis e formulários de contacto."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, selectinload

import database
import models
import schemas
import visibilidade as vis
from auth import cliente_opcional
from site_config import config_site

router = APIRouter(prefix="/publico", tags=["site público"])


def _disponiveis(db: Session):
    return (db.query(models.Viatura).options(selectinload(models.Viatura.fotos))
            .filter(models.Viatura.estado == "Disponível"))


@router.get("/site", summary="Textos, contactos e imagens do site")
def site(db: Session = Depends(database.get_db)):
    imagens: dict[str, list] = {s: [] for s in models.SECOES_IMAGEM}
    for i in (db.query(models.ImagemSite).filter(models.ImagemSite.ativo.is_(True))
              .order_by(models.ImagemSite.ordem, models.ImagemSite.data_criacao).all()):
        imagens.setdefault(i.secao, []).append({"id": i.id, "url": i.url, "titulo": i.titulo, "ligacao": i.ligacao})
    return {"config": config_site(db), "imagens": imagens}


@router.get("/filtros", summary="Marcas, modelos e combustíveis das viaturas disponíveis (para a pesquisa)")
def filtros(db: Session = Depends(database.get_db)):
    viaturas = _disponiveis(db).all()
    modelos: dict[str, set] = {}
    for v in viaturas:
        modelos.setdefault(v.marca, set()).add(v.modelo)
    return {"marcas": sorted(modelos), "modelos": {m: sorted(x) for m, x in modelos.items()},
            "combustiveis": sorted({v.combustivel for v in viaturas if v.combustivel})}


@router.get("/viaturas", summary="Viaturas à venda")
def viaturas(marca: Optional[str] = None, modelo: Optional[str] = None, combustivel: Optional[str] = None,
             db: Session = Depends(database.get_db)):
    q = _disponiveis(db)
    if marca:
        q = q.filter(models.Viatura.marca == marca)
    if modelo:
        q = q.filter(models.Viatura.modelo == modelo)
    if combustivel:
        q = q.filter(models.Viatura.combustivel == combustivel)
    return [vis.viatura_publica(v) for v in q.order_by(models.Viatura.data_entrada.desc()).all()]


@router.get("/viaturas/{id}", summary="Ficha de uma viatura à venda")
def viatura(id: str, db: Session = Depends(database.get_db)):
    v = _disponiveis(db).filter(models.Viatura.id == id).first()
    if not v:
        raise HTTPException(status_code=404, detail="Esta viatura já não está disponível.")
    return vis.viatura_publica(v)


@router.post("/contacto", status_code=201, summary="Mensagem do site (contacto, viatura, compramos, intermediação)")
def contacto(payload: schemas.PedidoIn, db: Session = Depends(database.get_db),
             cliente: Optional[models.Cliente] = Depends(cliente_opcional)):
    # cliente com sessão: os contactos vêm da conta e o pedido fica na sua área
    if cliente is not None:
        payload.telefone = payload.telefone or cliente.telefone
        payload.email = payload.email or cliente.email
    if not (payload.telefone or payload.email):
        raise HTTPException(status_code=422, detail="Indique um telefone ou um email para o contactarmos.")
    if payload.viatura_id and not db.get(models.Viatura, payload.viatura_id):
        payload.viatura_id = None
    db.add(models.PedidoContacto(**payload.model_dump(), cliente_id=cliente.id if cliente else None))
    db.commit()
    return {"ok": True, "mensagem": "Recebemos o seu pedido. Entraremos em contacto brevemente."}
