"""Gestão do site público na área reservada: textos, imagens (Cloudinary), fotos das viaturas e pedidos de contacto."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

import cloudinary_util
import database
import models
import schemas
from permissoes import Acesso, requer
from site_config import PADRAO, ROTULOS, config_site

router = APIRouter(prefix="/site", tags=["site (gestão)"])

gerir_site = requer("site.gerir")


def _imagem(i: models.ImagemSite) -> dict:
    return {"id": i.id, "secao": i.secao, "titulo": i.titulo, "url": i.url, "public_id": i.public_id,
            "ligacao": i.ligacao, "ordem": i.ordem, "ativo": i.ativo}


# ---------- Cloudinary ----------

@router.get("/cloudinary", summary="O Cloudinary está configurado?")
def estado_cloudinary(_a: Acesso = Depends(requer("site.gerir", "fotos.gerir"))):
    c = cloudinary_util.config()
    return {"configurado": c is not None, "cloud_name": c["cloud_name"] if c else None}


@router.post("/assinatura", summary="Assina um envio directo de imagem do navegador para o Cloudinary")
def assinatura(pasta: str = "site", _a: Acesso = Depends(requer("site.gerir", "fotos.gerir"))):
    if pasta not in ("site", "viaturas"):
        raise HTTPException(status_code=422, detail="Pasta inválida.")
    try:
        return cloudinary_util.assinatura(pasta)
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))


# ---------- Textos e contactos ----------

@router.get("/config")
def ver_config(db: Session = Depends(database.get_db), _a: Acesso = Depends(gerir_site)):
    return {"valores": config_site(db), "rotulos": ROTULOS}


@router.put("/config")
def guardar_config(payload: schemas.ConfigSiteIn, db: Session = Depends(database.get_db), _a: Acesso = Depends(gerir_site)):
    for chave, valor in payload.valores.items():
        if chave not in PADRAO:
            continue
        linha = db.get(models.ConfigSite, chave)
        if linha is None:
            db.add(models.ConfigSite(chave=chave, valor=(valor or "").strip()))
        else:
            linha.valor = (valor or "").strip()
    db.commit()
    return {"valores": config_site(db), "rotulos": ROTULOS}


# ---------- Imagens das páginas ----------

@router.get("/imagens")
def listar_imagens(db: Session = Depends(database.get_db), _a: Acesso = Depends(gerir_site)):
    return [_imagem(i) for i in db.query(models.ImagemSite).order_by(models.ImagemSite.secao, models.ImagemSite.ordem,
                                                                      models.ImagemSite.data_criacao).all()]


@router.post("/imagens", status_code=201)
def adicionar_imagem(payload: schemas.ImagemIn, db: Session = Depends(database.get_db), _a: Acesso = Depends(gerir_site)):
    i = models.ImagemSite(**payload.model_dump())
    db.add(i)
    db.commit()
    return _imagem(i)


@router.put("/imagens/{id}")
def actualizar_imagem(id: str, payload: schemas.ImagemUpdate, db: Session = Depends(database.get_db),
                      _a: Acesso = Depends(gerir_site)):
    i = db.get(models.ImagemSite, id)
    if not i:
        raise HTTPException(status_code=404, detail="Imagem não encontrada.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(i, k, v)
    db.commit()
    return _imagem(i)


@router.delete("/imagens/{id}")
def apagar_imagem(id: str, db: Session = Depends(database.get_db), _a: Acesso = Depends(gerir_site)):
    i = db.get(models.ImagemSite, id)
    if not i:
        raise HTTPException(status_code=404, detail="Imagem não encontrada.")
    removida = cloudinary_util.apagar(i.public_id)
    db.delete(i)
    db.commit()
    return {"ok": True, "removida_do_cloudinary": removida}


# ---------- Fotos das viaturas ----------

def _viatura(db: Session, id: str) -> models.Viatura:
    v = db.get(models.Viatura, id)
    if not v:
        raise HTTPException(status_code=404, detail="Viatura não encontrada.")
    return v


@router.post("/viaturas/{id}/fotos", status_code=201)
def adicionar_foto(id: str, payload: schemas.FotoIn, db: Session = Depends(database.get_db),
                   _a: Acesso = Depends(requer("fotos.gerir"))):
    v = _viatura(db, id)
    f = models.FotoViatura(viatura_id=v.id, url=payload.url, public_id=payload.public_id, ordem=len(v.fotos))
    db.add(f)
    db.commit()
    return {"id": f.id, "url": f.url}


@router.delete("/viaturas/{id}/fotos/{foto_id}")
def apagar_foto(id: str, foto_id: str, db: Session = Depends(database.get_db), _a: Acesso = Depends(requer("fotos.gerir"))):
    f = db.query(models.FotoViatura).filter(models.FotoViatura.id == foto_id, models.FotoViatura.viatura_id == id).first()
    if not f:
        raise HTTPException(status_code=404, detail="Foto não encontrada.")
    cloudinary_util.apagar(f.public_id)
    db.delete(f)
    db.commit()
    return {"ok": True}


@router.post("/viaturas/{id}/fotos/{foto_id}/capa", summary="Põe a foto em primeiro lugar (capa no site)")
def foto_capa(id: str, foto_id: str, db: Session = Depends(database.get_db), _a: Acesso = Depends(requer("fotos.gerir"))):
    v = _viatura(db, id)
    fotos = sorted(v.fotos, key=lambda f: (f.id != foto_id, f.ordem))
    for n, f in enumerate(fotos):
        f.ordem = n
    db.commit()
    return {"ok": True}


# ---------- Pedidos de contacto ----------

@router.get("/pedidos")
def listar_pedidos(db: Session = Depends(database.get_db), _a: Acesso = Depends(requer("pedidos.ver"))):
    pedidos = db.query(models.PedidoContacto).order_by(models.PedidoContacto.tratado, models.PedidoContacto.data.desc()).all()
    return [{"id": p.id, "tipo": p.tipo, "nome": p.nome, "telefone": p.telefone, "email": p.email, "mensagem": p.mensagem,
             "dados_viatura": p.dados_viatura, "tratado": p.tratado, "data": p.data.isoformat() if p.data else None,
             "viatura": f"{p.viatura.marca} {p.viatura.modelo}" if p.viatura else None} for p in pedidos]


@router.put("/pedidos/{id}")
def tratar_pedido(id: str, tratado: bool = True, db: Session = Depends(database.get_db),
                  _a: Acesso = Depends(requer("pedidos.ver"))):
    p = db.get(models.PedidoContacto, id)
    if not p:
        raise HTTPException(status_code=404, detail="Pedido não encontrado.")
    p.tratado = tratado
    db.commit()
    return {"ok": True}
