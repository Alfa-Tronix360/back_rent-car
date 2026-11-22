"""O que cada utilizador pode ver, conforme as suas permissões (matriz em `permissoes.py`).
As restrições aplicam-se aqui, na API — não basta esconder colunas no ecrã.

- viaturas.ver_compra → preço de compra, custos extras e custo total
- viaturas.ver_venda  → preço de venda
- viaturas.ver_margem → margem da viatura e lucro de cada venda
"""
import models
from permissoes import Acesso

_iso = lambda d: d.isoformat() if d else None  # noqa: E731
_num = lambda v: float(v) if v is not None else None  # noqa: E731


def custo(c: models.CustoViatura) -> dict:
    return {"id": c.id, "viatura_id": c.viatura_id, "tipo": c.tipo, "descricao": c.descricao,
            "valor": _num(c.valor), "data": _iso(c.data)}


def viatura(v: models.Viatura, a: Acesso, com_custos: bool = False) -> dict:
    d = {
        "id": v.id, "marca": v.marca, "modelo": v.modelo, "ano": v.ano, "matricula": v.matricula,
        "chassis": v.chassis, "cor": v.cor, "combustivel": v.combustivel, "transmissao": v.transmissao,
        "quilometragem": v.quilometragem, "estado": v.estado, "data_entrada": _iso(v.data_entrada),
        "observacoes": v.observacoes, "data_criacao": _iso(v.data_criacao),
        "fotos": [{"id": f.id, "url": f.url} for f in v.fotos],
    }
    if a.tem("viaturas.ver_compra"):
        d.update(preco_compra=_num(v.preco_compra), custos_extras=v.custos_extras, custo_total=v.custo_total)
        if com_custos:
            d["custos"] = [custo(c) for c in v.custos]
    if a.tem("viaturas.ver_venda", "viaturas.definir_venda"):
        d["preco_venda"] = _num(v.preco_venda)
    if a.tem("viaturas.ver_margem"):
        d["margem"] = v.margem
    return d


def _resumo_viatura(v: models.Viatura | None) -> dict | None:
    if v is None:
        return None
    return {"id": v.id, "marca": v.marca, "modelo": v.modelo, "ano": v.ano, "matricula": v.matricula,
            "chassis": v.chassis, "cor": v.cor}


def _resumo_cliente(c: models.Cliente | None) -> dict | None:
    if c is None:
        return None
    return {"id": c.id, "nome": c.nome, "documento": c.documento, "telefone": c.telefone, "email": c.email,
            "endereco": c.endereco}


def proposta(p: models.Proposta) -> dict:
    return {"id": p.id, "numero": p.numero, "viatura_id": p.viatura_id, "cliente_id": p.cliente_id,
            "vendedor_id": p.vendedor_id, "vendedor": p.vendedor.nome if p.vendedor else None,
            "valor_proposto": _num(p.valor_proposto), "forma_pagamento": p.forma_pagamento, "estado": p.estado,
            "observacoes": p.observacoes, "data": _iso(p.data),
            "viatura": _resumo_viatura(p.viatura), "cliente": _resumo_cliente(p.cliente)}


def venda(vd: models.Venda, a: Acesso) -> dict:
    d = {"id": vd.id, "numero": vd.numero, "viatura_id": vd.viatura_id, "cliente_id": vd.cliente_id,
         "vendedor_id": vd.vendedor_id, "vendedor": vd.vendedor.nome if vd.vendedor else None,
         "proposta_id": vd.proposta_id, "preco_venda": _num(vd.preco_venda), "forma_pagamento": vd.forma_pagamento,
         "observacoes": vd.observacoes, "data": _iso(vd.data),
         "viatura": _resumo_viatura(vd.viatura), "cliente": _resumo_cliente(vd.cliente)}
    if a.tem("viaturas.ver_margem") and vd.viatura is not None:
        # Lucro real da venda: o preço por que foi vendida menos o que a viatura custou.
        d["custo_total"] = vd.viatura.custo_total
        d["lucro"] = float(vd.preco_venda) - vd.viatura.custo_total
    return d


def viatura_publica(v: models.Viatura) -> dict:
    """O que o site público mostra: nunca a matrícula, o chassis, o preço de compra, os custos nem a margem."""
    return {"id": v.id, "marca": v.marca, "modelo": v.modelo, "ano": v.ano, "cor": v.cor, "combustivel": v.combustivel,
            "transmissao": v.transmissao, "quilometragem": v.quilometragem, "estado": v.estado,
            "preco_venda": _num(v.preco_venda), "fotos": [f.url for f in v.fotos]}
