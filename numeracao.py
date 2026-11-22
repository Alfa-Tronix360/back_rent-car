from datetime import datetime

from sqlalchemy.orm import Session


def proximo_numero(db: Session, modelo, prefixo: str) -> str:
    """Número sequencial por ano: VD-2026/0001, PR-2026/0001…"""
    ano = datetime.now().year
    base = f"{prefixo}-{ano}/"
    existentes = [n for (n,) in db.query(modelo.numero).filter(modelo.numero.like(f"{base}%")).all() if n]
    ultimo = max((int(n.rsplit("/", 1)[1]) for n in existentes if n.rsplit("/", 1)[1].isdigit()), default=0)
    return f"{base}{ultimo + 1:04d}"
