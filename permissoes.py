"""Matriz de permissões por perfil.

O administrador tem sempre todas as permissões (e é o único que gere utilizadores e a própria matriz).
Para os perfis «vendedor» e «stock», cada permissão tem um valor por omissão (abaixo) que o administrador pode
mudar no ecrã Utilizadores → Permissões; as alterações ficam na tabela `permissoes_perfil`.
"""
from fastapi import Depends, HTTPException
from sqlalchemy import Boolean, Column, String
from sqlalchemy.orm import Session

import database
import models
from auth import get_current_user
from database import Base

PERFIS_CONFIGURAVEIS = (models.VENDEDOR, models.STOCK)

# chave, grupo, rótulo, vendedor, stock
CATALOGO = [
    ("viaturas.ver_todas", "Viaturas", "Ver viaturas em todos os estados (não só as disponíveis)", False, True),
    ("viaturas.registar", "Viaturas", "Registar a entrada e editar viaturas", False, True),
    ("viaturas.eliminar", "Viaturas", "Eliminar viaturas", False, False),
    ("viaturas.ver_compra", "Valores", "Ver preço de compra e custos extras", False, True),
    ("custos.registar", "Valores", "Registar e remover custos extras", False, True),
    ("viaturas.ver_venda", "Valores", "Ver preço de venda", True, False),
    ("viaturas.definir_venda", "Valores", "Definir o preço de venda", False, False),
    ("viaturas.ver_margem", "Valores", "Ver margem, lucro e painel financeiro", False, False),
    ("clientes.gerir", "Comercial", "Registar e editar clientes", True, False),
    ("clientes.eliminar", "Comercial", "Eliminar clientes", False, False),
    ("propostas.registar", "Comercial", "Registar propostas", True, False),
    ("propostas.ver_todas", "Comercial", "Ver as propostas de todos os vendedores", False, False),
    ("propostas.decidir", "Comercial", "Aceitar ou recusar propostas (reservar viaturas)", False, False),
    ("vendas.registar", "Comercial", "Registar vendas", False, False),
    ("vendas.ver_todas", "Comercial", "Ver as vendas de todos os vendedores", False, False),
    ("vendas.anular", "Comercial", "Anular vendas", False, False),
    ("fotos.gerir", "Site público", "Carregar e remover fotos das viaturas", False, True),
    ("pedidos.ver", "Site público", "Ver e tratar os pedidos de contacto do site", True, False),
    ("site.gerir", "Site público", "Gerir imagens, textos e contactos do site", False, False),
]
CHAVES = [c[0] for c in CATALOGO]
PADRAO = {models.VENDEDOR: {c[0]: c[3] for c in CATALOGO}, models.STOCK: {c[0]: c[4] for c in CATALOGO}}


class PermissaoPerfil(Base):
    """Alteração feita pelo administrador a uma permissão por omissão."""
    __tablename__ = "permissoes_perfil"

    perfil = Column(String, primary_key=True)
    chave = Column(String, primary_key=True)
    permitido = Column(Boolean, nullable=False)


def matriz(db: Session) -> dict[str, dict[str, bool]]:
    m = {p: dict(PADRAO[p]) for p in PERFIS_CONFIGURAVEIS}
    for linha in db.query(PermissaoPerfil).all():
        if linha.perfil in m and linha.chave in m[linha.perfil]:
            m[linha.perfil][linha.chave] = linha.permitido
    return m


def do_utilizador(db: Session, user: models.Usuario) -> set[str]:
    if user.perfil == models.ADMIN:
        return set(CHAVES)
    return {k for k, v in matriz(db).get(user.perfil, {}).items() if v}


class Acesso:
    """Utilizador autenticado e as suas permissões (resolvidas uma vez por pedido)."""

    def __init__(self, user: models.Usuario, perms: set[str]):
        self.user, self.perms = user, perms

    @property
    def admin(self) -> bool:
        return self.user.perfil == models.ADMIN

    def tem(self, *chaves: str) -> bool:
        """Verdadeiro se tiver pelo menos uma das permissões."""
        return any(c in self.perms for c in chaves)


def acesso(user: models.Usuario = Depends(get_current_user), db: Session = Depends(database.get_db)) -> Acesso:
    return Acesso(user, do_utilizador(db, user))


def requer(*chaves: str):
    """Dependência: exige pelo menos uma das permissões indicadas."""

    def verificar(a: Acesso = Depends(acesso)) -> Acesso:
        if not a.tem(*chaves):
            raise HTTPException(status_code=403, detail="Não tem permissão para esta operação.")
        return a

    return verificar
