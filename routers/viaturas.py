from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session, selectinload

import database
import models
import schemas
import visibilidade as vis
from permissoes import Acesso, acesso, requer

router = APIRouter(prefix="/viaturas", tags=["viaturas"])


def _carregar(db: Session, id: str) -> models.Viatura:
    v = db.query(models.Viatura).options(selectinload(models.Viatura.custos)).filter(models.Viatura.id == id).first()
    if not v:
        raise HTTPException(status_code=404, detail="Viatura não encontrada.")
    return v


def _limpo(texto: Optional[str], maiusculas: bool = False) -> Optional[str]:
    texto = (texto or "").strip()
    if not texto:
        return None
    return texto.upper() if maiusculas else texto


def _validar_identificacao(db: Session, matricula: Optional[str], chassis: Optional[str], id_actual: Optional[str] = None):
    if not matricula and not chassis:
        raise HTTPException(status_code=422, detail="Indique a matrícula ou o número de chassis.")
    for campo, valor, nome in ((models.Viatura.matricula, matricula, "matrícula"), (models.Viatura.chassis, chassis, "chassis")):
        if not valor:
            continue
        q = db.query(models.Viatura).filter(campo == valor)
        if id_actual:
            q = q.filter(models.Viatura.id != id_actual)
        if q.first():
            raise HTTPException(status_code=400, detail=f"Já existe uma viatura com este {nome}.")


def _validar_estado(a: Acesso, v: Optional[models.Viatura], novo: Optional[str]) -> None:
    if novo is None or (v is not None and novo == v.estado):
        return
    if novo == "Vendido":
        raise HTTPException(status_code=422, detail="Uma viatura passa a «Vendido» ao registar a venda (menu Vendas).")
    if v is not None and v.estado == "Vendido":
        raise HTTPException(status_code=409, detail="Esta viatura já foi vendida. Para a repor, anule a venda.")
    if novo not in models.ESTADOS_STOCK and not a.tem("propostas.decidir"):
        raise HTTPException(status_code=403, detail="Só pode pôr a viatura em Trânsito, Preparação ou Disponível.")


def _so_disponiveis(a: Acesso) -> bool:
    return not a.tem("viaturas.ver_todas")


@router.get("")
def listar(
    estado: Optional[str] = None,
    q: Optional[str] = None,
    db: Session = Depends(database.get_db),
    a: Acesso = Depends(acesso),
):
    query = db.query(models.Viatura).options(selectinload(models.Viatura.custos))
    if _so_disponiveis(a):
        query = query.filter(models.Viatura.estado == "Disponível")   # ex.: o vendedor só vê o que está à venda
    elif estado:
        query = query.filter(models.Viatura.estado == estado)
    if q:
        termo = f"%{q}%"
        query = query.filter(or_(models.Viatura.matricula.ilike(termo), models.Viatura.chassis.ilike(termo),
                                 models.Viatura.marca.ilike(termo), models.Viatura.modelo.ilike(termo)))
    viaturas = query.order_by(models.Viatura.data_entrada.desc()).all()
    return [vis.viatura(v, a) for v in viaturas]


@router.get("/{id}")
def obter(id: str, db: Session = Depends(database.get_db), a: Acesso = Depends(acesso)):
    v = _carregar(db, id)
    if _so_disponiveis(a) and v.estado != "Disponível":
        raise HTTPException(status_code=404, detail="Viatura não encontrada.")
    return vis.viatura(v, a, com_custos=True)


@router.post("", status_code=201)
def criar(payload: schemas.ViaturaCreate, db: Session = Depends(database.get_db),
          a: Acesso = Depends(requer("viaturas.registar"))):
    if payload.preco_venda is not None and not a.tem("viaturas.definir_venda"):
        raise HTTPException(status_code=403, detail="Não tem permissão para definir o preço de venda.")
    _validar_estado(a, None, payload.estado)
    dados = payload.model_dump()
    dados["matricula"] = _limpo(dados.get("matricula"), True)
    dados["chassis"] = _limpo(dados.get("chassis"), True)
    _validar_identificacao(db, dados["matricula"], dados["chassis"])
    if not dados.get("data_entrada"):
        dados.pop("data_entrada", None)
    v = models.Viatura(**dados, registado_por_id=a.user.id)
    db.add(v)
    db.commit()
    return vis.viatura(_carregar(db, v.id), a, com_custos=True)


@router.put("/{id}")
def atualizar(id: str, payload: schemas.ViaturaUpdate, db: Session = Depends(database.get_db),
              a: Acesso = Depends(requer("viaturas.registar", "viaturas.definir_venda"))):
    v = _carregar(db, id)
    mudancas = payload.model_dump(exclude_unset=True)
    if "preco_venda" in mudancas and not a.tem("viaturas.definir_venda"):
        raise HTTPException(status_code=403, detail="Não tem permissão para definir o preço de venda.")
    if not a.tem("viaturas.registar") and set(mudancas) - {"preco_venda"}:
        raise HTTPException(status_code=403, detail="Só pode alterar o preço de venda.")
    if "preco_compra" in mudancas and not a.tem("viaturas.ver_compra"):
        mudancas.pop("preco_compra")   # quem não vê o preço de compra também não o altera
    _validar_estado(a, v, mudancas.get("estado"))
    for campo in ("matricula", "chassis"):
        if campo in mudancas:
            mudancas[campo] = _limpo(mudancas[campo], True)
    _validar_identificacao(db, mudancas.get("matricula", v.matricula), mudancas.get("chassis", v.chassis), v.id)
    for campo in ("marca", "modelo", "preco_compra", "data_entrada"):   # obrigatórios: não se apagam
        if campo in mudancas and mudancas[campo] is None:
            mudancas.pop(campo)
    for k, valor in mudancas.items():
        setattr(v, k, valor)
    db.commit()
    return vis.viatura(_carregar(db, v.id), a, com_custos=True)


@router.delete("/{id}")
def eliminar(id: str, db: Session = Depends(database.get_db), _a: Acesso = Depends(requer("viaturas.eliminar"))):
    v = _carregar(db, id)
    if v.venda is not None:
        raise HTTPException(status_code=400, detail="Não é possível eliminar uma viatura vendida.")
    if v.propostas:
        raise HTTPException(status_code=400, detail=f"Não é possível eliminar: há {len(v.propostas)} proposta(s) para esta viatura.")
    db.delete(v)
    db.commit()
    return {"ok": True, "id": id}


# ---------- Custos extras (desalfandegamento, reparações, manutenção…) ----------

@router.post("/{id}/custos", status_code=201)
def adicionar_custo(id: str, payload: schemas.CustoCreate, db: Session = Depends(database.get_db),
                    a: Acesso = Depends(requer("custos.registar"))):
    v = _carregar(db, id)
    if v.estado == "Vendido":
        raise HTTPException(status_code=409, detail="A viatura já foi vendida: não se acrescentam custos.")
    dados = payload.model_dump()
    dados["data"] = dados.get("data") or datetime.now()
    db.add(models.CustoViatura(viatura_id=v.id, registado_por_id=a.user.id, **dados))
    db.commit()
    return vis.viatura(_carregar(db, v.id), a, com_custos=True)


@router.delete("/{id}/custos/{custo_id}")
def eliminar_custo(id: str, custo_id: str, db: Session = Depends(database.get_db),
                   a: Acesso = Depends(requer("custos.registar"))):
    v = _carregar(db, id)
    if v.estado == "Vendido":
        raise HTTPException(status_code=409, detail="A viatura já foi vendida: os custos ficam como estão.")
    c = db.query(models.CustoViatura).filter(models.CustoViatura.id == custo_id, models.CustoViatura.viatura_id == id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Custo não encontrado.")
    db.delete(c)
    db.commit()
    return vis.viatura(_carregar(db, v.id), a, com_custos=True)
