from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session, selectinload

import database
import models
import visibilidade as vis
from permissoes import Acesso, acesso

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

MESES_PT = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]


def _ultimos_meses(n: int = 6) -> list[tuple[int, int]]:
    agora = datetime.now()
    ano, mes, lista = agora.year, agora.month, []
    for _ in range(n):
        lista.append((ano, mes))
        mes -= 1
        if mes == 0:
            ano, mes = ano - 1, 12
    return list(reversed(lista))


def _no_mes(d: datetime | None, ano: int, mes: int) -> bool:
    return bool(d) and d.year == ano and d.month == mes


@router.get("/stats")
def stats(db: Session = Depends(database.get_db), a: Acesso = Depends(acesso)):
    """Painel conforme as permissões: quem vê a margem tem o painel financeiro; quem regista propostas o painel
    comercial (as suas propostas e vendas); os restantes o estado das viaturas."""
    user = a.user
    viaturas = db.query(models.Viatura).options(selectinload(models.Viatura.custos)).all()
    por_estado = {e: sum(1 for v in viaturas if v.estado == e) for e in models.ESTADOS_VIATURA}
    agora = datetime.now()
    if a.tem("viaturas.ver_margem"):
        tipo = "financeiro"
    elif a.tem("propostas.registar"):
        tipo = "comercial"
    else:
        tipo = "stock"
    res: dict = {"tipo": tipo}

    if tipo == "stock":
        res["stock"] = por_estado
        res["em_preparacao"] = [vis.viatura(v, a) for v in sorted(
            (v for v in viaturas if v.estado in ("Em Trânsito", "Em Preparação")), key=lambda v: v.data_entrada or agora)][:8]
        if a.tem("viaturas.ver_compra"):
            res["custos_mes"] = sum(float(c.valor) for v in viaturas for c in v.custos if _no_mes(c.data, agora.year, agora.month))
        return res

    if tipo == "comercial":
        propostas = db.query(models.Proposta).filter(models.Proposta.vendedor_id == user.id).all()
        vendas = db.query(models.Venda).filter(models.Venda.vendedor_id == user.id).all()
        do_mes = [vd for vd in vendas if _no_mes(vd.data, agora.year, agora.month)]
        res["disponiveis"] = por_estado["Disponível"]
        res["propostas_pendentes"] = sum(1 for p in propostas if p.estado == "Pendente")
        res["propostas_aceites"] = sum(1 for p in propostas if p.estado == "Aceite")
        res["vendas_mes"] = {"quantidade": len(do_mes), "valor": sum(float(vd.preco_venda) for vd in do_mes)}
        res["ultimas_vendas"] = [vis.venda(vd, a) for vd in sorted(vendas, key=lambda x: x.data, reverse=True)[:6]]
        return res

    # Financeiro (administrador ou quem tenha «viaturas.ver_margem»)
    vendas = db.query(models.Venda).all()
    lucro = lambda vd: float(vd.preco_venda) - vd.viatura.custo_total  # noqa: E731
    do_mes = [vd for vd in vendas if _no_mes(vd.data, agora.year, agora.month)]
    em_stock = [v for v in viaturas if v.estado != "Vendido"]
    res["stock"] = por_estado
    res["valor_stock"] = {"custo": sum(v.custo_total for v in em_stock),
                          "venda": sum(float(v.preco_venda) for v in em_stock if v.preco_venda is not None),
                          "sem_preco": sum(1 for v in em_stock if v.preco_venda is None)}
    res["vendas_mes"] = {"quantidade": len(do_mes), "receita": sum(float(vd.preco_venda) for vd in do_mes),
                         "lucro": sum(lucro(vd) for vd in do_mes)}
    res["vendas_total"] = {"quantidade": len(vendas), "receita": sum(float(vd.preco_venda) for vd in vendas),
                           "lucro": sum(lucro(vd) for vd in vendas)}
    res["por_mes"] = [{
        "mes": f"{MESES_PT[m - 1]}/{str(ano)[2:]}",
        "receita": sum(float(vd.preco_venda) for vd in vendas if _no_mes(vd.data, ano, m)),
        "lucro": sum(lucro(vd) for vd in vendas if _no_mes(vd.data, ano, m)),
    } for ano, m in _ultimos_meses()]
    res["propostas_pendentes"] = db.query(models.Proposta).filter(models.Proposta.estado == "Pendente").count()
    res["ultimas_vendas"] = [vis.venda(vd, a) for vd in sorted(vendas, key=lambda x: x.data, reverse=True)[:6]]
    return res
