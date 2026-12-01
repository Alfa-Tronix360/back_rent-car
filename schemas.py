"""Esquemas de entrada (Pydantic). As respostas das viaturas e vendas são montadas por perfil em `visibilidade.py`,
para que o vendedor nunca receba o preço de compra nem o lucro, e o gestor de stock nunca receba o preço de venda."""
from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field

Perfil = Literal["admin", "vendedor", "stock"]
EstadoViatura = Literal["Em Trânsito", "Em Preparação", "Disponível", "Reservado", "Vendido"]
TipoCusto = Literal["Desalfandegamento", "Transporte", "Reparação", "Manutenção", "Documentação", "Outro"]
FormaPagamento = Literal["Numerário", "Transferência bancária", "Multicaixa / TPA", "Cheque", "Financiamento"]


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class UsuarioOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    nome: str
    email: EmailStr
    perfil: str
    ativo: bool


class UsuarioComPermissoes(UsuarioOut):
    permissoes: list[str] = []


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    usuario: UsuarioComPermissoes


class PermissaoIn(BaseModel):
    perfil: Literal["vendedor", "stock"]
    chave: str
    permitido: bool


# ---------- Utilizadores (só administrador) ----------

class UsuarioCreate(BaseModel):
    nome: str = Field(min_length=2)
    email: EmailStr
    password: str = Field(min_length=6)
    perfil: Perfil = "vendedor"
    ativo: bool = True


class UsuarioUpdate(BaseModel):
    nome: Optional[str] = Field(None, min_length=2)
    email: Optional[EmailStr] = None
    password: Optional[str] = Field(None, min_length=6, description="Em branco: mantém a palavra-passe")
    perfil: Optional[Perfil] = None
    ativo: Optional[bool] = None


# ---------- Viaturas ----------

class ViaturaBase(BaseModel):
    marca: str = Field(min_length=1)
    modelo: str = Field(min_length=1)
    ano: Optional[int] = Field(None, ge=1950, le=2100)
    matricula: Optional[str] = None
    chassis: Optional[str] = None
    cor: Optional[str] = None
    combustivel: Optional[str] = None
    transmissao: Optional[str] = None
    quilometragem: Optional[int] = Field(None, ge=0)
    observacoes: Optional[str] = None


class ViaturaCreate(ViaturaBase):
    preco_compra: float = Field(ge=0)
    preco_venda: Optional[float] = Field(None, ge=0, description="Só o administrador pode definir")
    estado: EstadoViatura = "Em Trânsito"
    data_entrada: Optional[datetime] = None


class ViaturaUpdate(BaseModel):
    marca: Optional[str] = Field(None, min_length=1)
    modelo: Optional[str] = Field(None, min_length=1)
    ano: Optional[int] = Field(None, ge=1950, le=2100)
    matricula: Optional[str] = None
    chassis: Optional[str] = None
    cor: Optional[str] = None
    combustivel: Optional[str] = None
    transmissao: Optional[str] = None
    quilometragem: Optional[int] = Field(None, ge=0)
    observacoes: Optional[str] = None
    preco_compra: Optional[float] = Field(None, ge=0)
    preco_venda: Optional[float] = Field(None, ge=0)
    estado: Optional[EstadoViatura] = None
    data_entrada: Optional[datetime] = None


class CustoCreate(BaseModel):
    tipo: TipoCusto = "Outro"
    descricao: Optional[str] = None
    valor: float = Field(gt=0)
    data: Optional[datetime] = None


# ---------- Clientes ----------

class ClienteBase(BaseModel):
    nome: str = Field(min_length=2)
    documento: Optional[str] = None
    email: Optional[str] = None
    telefone: Optional[str] = None
    endereco: Optional[str] = None


class ClienteCreate(ClienteBase):
    pass


class ClienteUpdate(ClienteBase):
    pass


class ClienteOut(ClienteBase):
    model_config = ConfigDict(from_attributes=True)
    id: str
    data_criacao: datetime
    tem_conta: bool = False          # tem acesso à área do cliente
    registo_online: Optional[bool] = False
    ultimo_acesso: Optional[datetime] = None


class ClienteAcesso(BaseModel):
    """O stand dá (ou repõe) o acesso de um cliente à área do cliente."""
    password: str = Field(min_length=8, max_length=128)


# ---------- Área do cliente (site) ----------

class ClienteRegisto(BaseModel):
    nome: str = Field(min_length=2, max_length=120)
    email: EmailStr
    telefone: str = Field(min_length=6, max_length=40)
    documento: Optional[str] = Field(None, max_length=40)
    password: str = Field(min_length=8, max_length=128)


class ClienteEntrar(BaseModel):
    email: EmailStr
    password: str


class ClienteDados(BaseModel):
    """O que o cliente pode alterar nos seus dados (o e-mail identifica a conta e não muda aqui)."""
    nome: str = Field(min_length=2, max_length=120)
    telefone: Optional[str] = Field(None, max_length=40)
    documento: Optional[str] = Field(None, max_length=40)
    endereco: Optional[str] = Field(None, max_length=200)


class ClienteSenha(BaseModel):
    senha_actual: str
    nova_senha: str = Field(min_length=8, max_length=128)


class ClientePerfil(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    nome: str
    email: Optional[str] = None
    telefone: Optional[str] = None
    documento: Optional[str] = None
    endereco: Optional[str] = None
    data_criacao: Optional[datetime] = None


class ClienteSessao(BaseModel):
    access_token: str
    token_type: str = "bearer"
    cliente: ClientePerfil


# ---------- Propostas e vendas ----------

class PropostaCreate(BaseModel):
    viatura_id: str
    cliente_id: str
    valor_proposto: float = Field(gt=0)
    forma_pagamento: Optional[FormaPagamento] = None
    observacoes: Optional[str] = None


class PropostaEstado(BaseModel):
    estado: Literal["Aceite", "Recusada", "Pendente"]


class VendaCreate(BaseModel):
    viatura_id: Optional[str] = None
    cliente_id: Optional[str] = None
    proposta_id: Optional[str] = Field(None, description="Converter uma proposta aceite: viatura, cliente e valor vêm dela")
    preco_venda: Optional[float] = Field(None, gt=0, description="Em branco: o preço de venda da viatura (ou o da proposta)")
    forma_pagamento: FormaPagamento
    observacoes: Optional[str] = None
    data: Optional[datetime] = None


# ---------- Site público ----------

class ConfigSiteIn(BaseModel):
    """Só as chaves enviadas são alteradas."""
    valores: dict[str, Optional[str]]


class ImagemIn(BaseModel):
    secao: Literal["hero", "marcas", "empresa", "intermediacao", "compramos", "contactos"]
    url: str = Field(min_length=8)
    public_id: Optional[str] = None
    titulo: Optional[str] = None
    ligacao: Optional[str] = None
    ordem: int = 0
    ativo: bool = True


class ImagemUpdate(BaseModel):
    titulo: Optional[str] = None
    ligacao: Optional[str] = None
    ordem: Optional[int] = None
    ativo: Optional[bool] = None


class FotoIn(BaseModel):
    url: str = Field(min_length=8)
    public_id: Optional[str] = None


class PedidoIn(BaseModel):
    tipo: Literal["contacto", "viatura", "compramos", "intermediacao"] = "contacto"
    nome: str = Field(min_length=2, max_length=120)
    telefone: Optional[str] = Field(None, max_length=40)
    email: Optional[EmailStr] = None
    mensagem: Optional[str] = Field(None, max_length=2000)
    viatura_id: Optional[str] = None
    dados_viatura: Optional[str] = Field(None, max_length=500)
