from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

import database
import models
import schemas
from auth import exige
from permissoes import CATALOGO, PADRAO, PERFIS_CONFIGURAVEIS, PermissaoPerfil, matriz

router = APIRouter(prefix="/permissoes", tags=["permissoes"])

so_admin = exige(models.ADMIN)


def _resposta(db: Session) -> dict:
    return {
        "catalogo": [{"chave": c, "grupo": g, "rotulo": r} for c, g, r, _, _ in CATALOGO],
        "perfis": matriz(db),
        "padrao": PADRAO,
    }


@router.get("", summary="Matriz de permissões: o que cada perfil pode ver e fazer")
def ver(db: Session = Depends(database.get_db), _u: models.Usuario = Depends(so_admin)):
    return _resposta(db)


@router.put("", summary="Liga ou desliga uma permissão de um perfil")
def mudar(payload: schemas.PermissaoIn, db: Session = Depends(database.get_db), _u: models.Usuario = Depends(so_admin)):
    if payload.perfil not in PERFIS_CONFIGURAVEIS or payload.chave not in PADRAO[payload.perfil]:
        raise HTTPException(status_code=422, detail="Permissão desconhecida.")
    linha = db.get(PermissaoPerfil, (payload.perfil, payload.chave))
    if payload.permitido == PADRAO[payload.perfil][payload.chave]:
        if linha:   # voltou ao valor por omissão: não é preciso guardar
            db.delete(linha)
    elif linha:
        linha.permitido = payload.permitido
    else:
        db.add(PermissaoPerfil(perfil=payload.perfil, chave=payload.chave, permitido=payload.permitido))
    db.commit()
    return _resposta(db)


@router.post("/repor", summary="Repõe a matriz por omissão")
def repor(db: Session = Depends(database.get_db), _u: models.Usuario = Depends(so_admin)):
    db.query(PermissaoPerfil).delete()
    db.commit()
    return _resposta(db)
