"""Modelos do Stand Automóvel: compra, preparação e venda de viaturas.

As tabelas novas (viaturas, custos_viatura, propostas, vendas) são criadas no arranque com create_all; as
tabelas antigas do aluguer (veiculos, alugueres, pagamentos) ficam na base de dados mas deixam de ser usadas.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import relationship

from database import Base


def generate_uuid():
    return str(uuid.uuid4())


def agora():
    return datetime.now(timezone.utc)


# Perfis de acesso
ADMIN, VENDEDOR, STOCK = "admin", "vendedor", "stock"
PERFIS = (ADMIN, VENDEDOR, STOCK)

# Ciclo de vida de uma viatura no stand
ESTADOS_VIATURA = ("Em Trânsito", "Em Preparação", "Disponível", "Reservado", "Vendido")
# Estados que o Operacional/Gestor de Stock pode atribuir (Reservado e Vendido vêm das propostas e vendas)
ESTADOS_STOCK = ("Em Trânsito", "Em Preparação", "Disponível")

TIPOS_CUSTO = ("Desalfandegamento", "Transporte", "Reparação", "Manutenção", "Documentação", "Outro")
FORMAS_PAGAMENTO = ("Numerário", "Transferência bancária", "Multicaixa / TPA", "Cheque", "Financiamento")
ESTADOS_PROPOSTA = ("Pendente", "Aceite", "Recusada", "Convertida")

Dinheiro = Numeric(14, 2)


class Usuario(Base):
    __tablename__ = "usuarios"

    id = Column(String, primary_key=True, default=generate_uuid)
    nome = Column(String, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    perfil = Column(String, nullable=False, default=VENDEDOR)  # admin | vendedor | stock
    ativo = Column(Boolean, default=True)
    data_criacao = Column(DateTime, default=agora)


class Viatura(Base):
    __tablename__ = "viaturas"

    id = Column(String, primary_key=True, default=generate_uuid)
    marca = Column(String, nullable=False)
    modelo = Column(String, nullable=False)
    ano = Column(Integer, nullable=True)
    matricula = Column(String, nullable=True, index=True)   # pode ainda não ter (viatura em trânsito)
    chassis = Column(String, nullable=True, index=True)     # VIN
    cor = Column(String, nullable=True)
    combustivel = Column(String, nullable=True)
    transmissao = Column(String, nullable=True)
    quilometragem = Column(Integer, nullable=True)
    preco_compra = Column(Dinheiro, nullable=False, default=0)
    preco_venda = Column(Dinheiro, nullable=True)            # definido pelo administrador
    estado = Column(String, nullable=False, default="Em Trânsito")
    data_entrada = Column(DateTime, default=agora)
    observacoes = Column(String, nullable=True)
    registado_por_id = Column(String, ForeignKey("usuarios.id"), nullable=True)
    data_criacao = Column(DateTime, default=agora)

    custos = relationship("CustoViatura", back_populates="viatura", cascade="all, delete-orphan",
                          order_by="CustoViatura.data")
    propostas = relationship("Proposta", back_populates="viatura")
    venda = relationship("Venda", back_populates="viatura", uselist=False)
    fotos = relationship("FotoViatura", cascade="all, delete-orphan", order_by="FotoViatura.ordem",
                         passive_deletes=True)

    @property
    def custos_extras(self) -> float:
        return float(sum((c.valor or 0) for c in self.custos))

    @property
    def custo_total(self) -> float:
        return float(self.preco_compra or 0) + self.custos_extras

    @property
    def margem(self) -> float | None:
        """Preço de Venda − (Preço de Compra + Custos Extras). Sem preço de venda ainda não há margem."""
        if self.preco_venda is None:
            return None
        return float(self.preco_venda) - self.custo_total


class CustoViatura(Base):
    __tablename__ = "custos_viatura"

    id = Column(String, primary_key=True, default=generate_uuid)
    viatura_id = Column(String, ForeignKey("viaturas.id"), nullable=False, index=True)
    tipo = Column(String, nullable=False, default="Outro")
    descricao = Column(String, nullable=True)
    valor = Column(Dinheiro, nullable=False, default=0)
    data = Column(DateTime, default=agora)
    registado_por_id = Column(String, ForeignKey("usuarios.id"), nullable=True)
    data_criacao = Column(DateTime, default=agora)

    viatura = relationship("Viatura", back_populates="custos")


class Cliente(Base):
    """Comprador. As colunas da carta de condução vêm do rent-a-car e já não são usadas."""
    __tablename__ = "clientes"

    id = Column(String, primary_key=True, default=generate_uuid)
    nome = Column(String, nullable=False)
    documento = Column(String, nullable=True)  # BI / NIF
    email = Column(String, nullable=True)
    telefone = Column(String, nullable=True)
    endereco = Column(String, nullable=True)
    carta_conducao = Column(String, nullable=True)
    validade_carta = Column(String, nullable=True)
    data_criacao = Column(DateTime, default=agora)
    # Área do cliente: acesso com e-mail e senha (criado pelo próprio no site ou dado pelo stand)
    hashed_password = Column(String, nullable=True)
    conta_ativa = Column(Boolean, default=True)
    registo_online = Column(Boolean, default=False)   # True = registou-se sozinho no site
    ultimo_acesso = Column(DateTime, nullable=True)

    @property
    def tem_conta(self) -> bool:
        """Pode entrar na área do cliente (tem senha e o acesso não foi retirado)."""
        return bool(self.hashed_password) and self.conta_ativa is not False


class Proposta(Base):
    """Proposta de compra feita por um cliente, registada pelo vendedor."""
    __tablename__ = "propostas"

    id = Column(String, primary_key=True, default=generate_uuid)
    numero = Column(String, nullable=True)
    viatura_id = Column(String, ForeignKey("viaturas.id"), nullable=False, index=True)
    cliente_id = Column(String, ForeignKey("clientes.id"), nullable=False, index=True)
    vendedor_id = Column(String, ForeignKey("usuarios.id"), nullable=True)
    valor_proposto = Column(Dinheiro, nullable=False, default=0)
    forma_pagamento = Column(String, nullable=True)
    estado = Column(String, nullable=False, default="Pendente")
    observacoes = Column(String, nullable=True)
    data = Column(DateTime, default=agora)

    viatura = relationship("Viatura", back_populates="propostas")
    cliente = relationship("Cliente")
    vendedor = relationship("Usuario")


class Venda(Base):
    __tablename__ = "vendas"

    id = Column(String, primary_key=True, default=generate_uuid)
    numero = Column(String, nullable=True, unique=True)
    viatura_id = Column(String, ForeignKey("viaturas.id"), nullable=False, unique=True)
    cliente_id = Column(String, ForeignKey("clientes.id"), nullable=False, index=True)
    vendedor_id = Column(String, ForeignKey("usuarios.id"), nullable=True)
    proposta_id = Column(String, ForeignKey("propostas.id"), nullable=True)
    preco_venda = Column(Dinheiro, nullable=False)
    forma_pagamento = Column(String, nullable=False)
    observacoes = Column(String, nullable=True)
    data = Column(DateTime, default=agora)

    viatura = relationship("Viatura", back_populates="venda")
    cliente = relationship("Cliente")
    vendedor = relationship("Usuario")


# ---------- Site público ----------

SECOES_IMAGEM = ("hero", "marcas", "empresa", "intermediacao", "compramos", "contactos")


class ConfigSite(Base):
    """Textos e contactos do site público (nome do stand, telefone, WhatsApp, textos das páginas…)."""
    __tablename__ = "site_config"

    chave = Column(String, primary_key=True)
    valor = Column(String, nullable=True)


class ImagemSite(Base):
    """Imagem de uma secção do site público (banner da página inicial, logótipos das marcas, páginas…),
    guardada no Cloudinary (ou num endereço externo)."""
    __tablename__ = "site_imagens"

    id = Column(String, primary_key=True, default=generate_uuid)
    secao = Column(String, nullable=False, index=True)
    titulo = Column(String, nullable=True)
    url = Column(String, nullable=False)
    public_id = Column(String, nullable=True)   # id no Cloudinary (para apagar)
    ligacao = Column(String, nullable=True)     # ex.: logótipo de marca → pesquisa dessa marca
    ordem = Column(Integer, default=0)
    ativo = Column(Boolean, default=True)
    data_criacao = Column(DateTime, default=agora)


class FotoViatura(Base):
    __tablename__ = "fotos_viatura"

    id = Column(String, primary_key=True, default=generate_uuid)
    viatura_id = Column(String, ForeignKey("viaturas.id", ondelete="CASCADE"), nullable=False, index=True)
    url = Column(String, nullable=False)
    public_id = Column(String, nullable=True)
    ordem = Column(Integer, default=0)
    data_criacao = Column(DateTime, default=agora)


class PedidoContacto(Base):
    """Mensagem enviada pelo site: contacto geral, interesse numa viatura, «compramos o seu carro» ou intermediação."""
    __tablename__ = "pedidos_contacto"

    id = Column(String, primary_key=True, default=generate_uuid)
    tipo = Column(String, nullable=False, default="contacto")   # contacto | viatura | compramos | intermediacao
    nome = Column(String, nullable=False)
    telefone = Column(String, nullable=True)
    email = Column(String, nullable=True)
    mensagem = Column(String, nullable=True)
    viatura_id = Column(String, ForeignKey("viaturas.id", ondelete="SET NULL"), nullable=True)
    dados_viatura = Column(String, nullable=True)   # «compramos»: marca, modelo, ano, km do carro do cliente
    cliente_id = Column(String, ForeignKey("clientes.id", ondelete="SET NULL"), nullable=True)  # se enviado com sessão
    tratado = Column(Boolean, default=False)
    data = Column(DateTime, default=agora)

    viatura = relationship("Viatura")
