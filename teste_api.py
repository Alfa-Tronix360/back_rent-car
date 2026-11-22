"""Teste da API do stand (perfis, margem, propostas, vendas). Corre com uma base SQLite temporária:
    venv\Scripts\python.exe teste_api.py
"""
import os
import sys
import tempfile

pasta = os.path.dirname(os.path.abspath(__file__))
db = os.path.join(tempfile.mkdtemp(), "stand.db")
os.environ["DATABASE_URL"] = f"sqlite:///{db}"
sys.path.insert(0, pasta)
os.chdir(pasta)

from fastapi.testclient import TestClient  # noqa: E402

import main  # noqa: E402

falhas = []


def ok(cond, msg):
    print(("OK   " if cond else "FALHA ") + msg)
    if not cond:
        falhas.append(msg)


with TestClient(main.app) as c:
    def entrar(email, senha):
        r = c.post("/auth/login", json={"email": email, "password": senha})
        assert r.status_code == 200, r.text
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    adm, ven, stk = entrar("admin@stand.ao", "admin123"), entrar("vendedor@stand.ao", "vendedor123"), entrar("stock@stand.ao", "stock123")

    # --- visibilidade das viaturas
    va = c.get("/viaturas", headers=adm).json()
    vv = c.get("/viaturas", headers=ven).json()
    vs = c.get("/viaturas", headers=stk).json()
    ok(len(va) == 6 and {v["estado"] for v in va} >= {"Vendido", "Em Trânsito"}, "admin vê todas as viaturas (6)")
    ok(all(v["estado"] == "Disponível" for v in vv) and len(vv) == 2, "vendedor só vê as disponíveis (2)")
    ok(all("preco_compra" not in v and "margem" not in v and "custos_extras" not in v for v in vv), "vendedor não recebe preço de compra, custos nem margem")
    ok(all("preco_venda" in v for v in vv), "vendedor recebe o preço de venda")
    ok(all("preco_venda" not in v and "margem" not in v for v in vs), "stock não recebe preço de venda nem margem")
    ok(all("preco_compra" in v for v in vs), "stock recebe o preço de compra")
    hilux = next(v for v in va if v["modelo"].startswith("Hilux"))
    ok(hilux["custos_extras"] == 2_950_000 and hilux["margem"] == 21_900_000 - 14_500_000 - 2_950_000, "margem = venda − (compra + custos)")

    # --- stock: regista entrada e custos, sem tocar no preço de venda
    r = c.post("/viaturas", headers=stk, json={"marca": "Nissan", "modelo": "Navara", "ano": 2022, "chassis": "vin123",
                                              "preco_compra": 9_000_000, "estado": "Em Trânsito"})
    ok(r.status_code == 201 and r.json()["chassis"] == "VIN123" and "preco_venda" not in r.json(), "stock regista entrada de viatura")
    nova = r.json()["id"]
    ok(c.post("/viaturas", headers=stk, json={"marca": "X", "modelo": "Y", "matricula": "LD-1", "preco_compra": 1,
                                              "preco_venda": 5}).status_code == 403, "stock não define preço de venda")
    ok(c.post("/viaturas", headers=stk, json={"marca": "X", "modelo": "Y", "preco_compra": 1}).status_code == 422, "exige matrícula ou chassis")
    ok(c.post("/viaturas", headers=stk, json={"marca": "X", "modelo": "Y", "chassis": "VIN123", "preco_compra": 1}).status_code == 400, "chassis repetido recusado")
    r = c.post(f"/viaturas/{nova}/custos", headers=stk, json={"tipo": "Desalfandegamento", "valor": 1_500_000})
    ok(r.status_code == 201 and r.json()["custos_extras"] == 1_500_000, "stock regista custo extra")
    ok(c.put(f"/viaturas/{nova}", headers=stk, json={"estado": "Reservado"}).status_code == 403, "stock não reserva")
    ok(c.put(f"/viaturas/{nova}", headers=stk, json={"estado": "Disponível"}).status_code == 200, "stock põe disponível")
    ok(c.put(f"/viaturas/{nova}", headers=adm, json={"preco_venda": 13_000_000}).json()["margem"] == 2_500_000, "admin define preço de venda e vê margem")
    ok(c.put(f"/viaturas/{nova}", headers=adm, json={"estado": "Vendido"}).status_code == 422, "Vendido só pela venda")
    ok(c.get("/vendas", headers=stk).status_code == 403 and c.get("/clientes", headers=stk).status_code == 403, "stock sem vendas nem clientes")
    ok(c.get("/utilizadores", headers=ven).status_code == 403 and c.get("/utilizadores", headers=stk).status_code == 403, "só o admin gere utilizadores")

    # --- vendedor: clientes e propostas
    cli = c.post("/clientes", headers=ven, json={"nome": "Ana Teste", "telefone": "923000000"})
    ok(cli.status_code == 201, "vendedor regista cliente")
    cli = cli.json()["id"]
    p = c.post("/propostas", headers=ven, json={"viatura_id": nova, "cliente_id": cli, "valor_proposto": 12_800_000})
    ok(p.status_code == 201 and p.json()["numero"].startswith("PR-"), "vendedor regista proposta")
    p = p.json()["id"]
    ok(c.post("/vendas", headers=ven, json={"proposta_id": p, "forma_pagamento": "Numerário"}).status_code == 403, "vendedor não fecha vendas")
    ok(c.patch(f"/propostas/{p}/estado", headers=ven, json={"estado": "Aceite"}).status_code == 403, "vendedor não aceita propostas")
    ok(c.patch(f"/propostas/{p}/estado", headers=adm, json={"estado": "Aceite"}).status_code == 200, "admin aceita proposta")
    ok(c.get(f"/viaturas/{nova}", headers=adm).json()["estado"] == "Reservado", "proposta aceite reserva a viatura")
    ok(all(v["id"] != nova for v in c.get("/viaturas", headers=ven).json()), "reservada sai da lista do vendedor")

    # --- venda e recibo
    vd = c.post("/vendas", headers=adm, json={"proposta_id": p, "forma_pagamento": "Transferência bancária"})
    ok(vd.status_code == 201, "admin regista venda a partir da proposta")
    vd = vd.json()
    ok(vd["preco_venda"] == 12_800_000 and vd["lucro"] == 12_800_000 - 10_500_000 and vd["numero"].startswith("VD-"), "venda com lucro real e número")
    ok(c.get(f"/viaturas/{nova}", headers=adm).json()["estado"] == "Vendido", "viatura fica vendida")
    rv = c.get(f"/vendas/{vd['id']}", headers=ven)
    ok(rv.status_code == 200 and "lucro" not in rv.json() and rv.json()["cliente"]["nome"] == "Ana Teste", "vendedor vê o recibo da sua venda sem lucro")
    ok(c.post("/vendas", headers=adm, json={"viatura_id": nova, "cliente_id": cli, "forma_pagamento": "Numerário"}).status_code == 409, "não se vende duas vezes")

    # --- painéis
    d = c.get("/dashboard/stats", headers=adm).json()
    ok(d["vendas_mes"]["quantidade"] >= 2 and "lucro" in d["vendas_mes"], "painel do admin com lucro")
    d = c.get("/dashboard/stats", headers=ven).json()
    ok("lucro" not in str(d) and "preco_compra" not in str(d), "painel do vendedor sem lucro nem compra")
    d = c.get("/dashboard/stats", headers=stk).json()
    ok("preco_venda" not in str(d) and "vendas" not in d, "painel do stock sem vendas")

    # --- anular venda
    ok(c.delete(f"/vendas/{vd['id']}", headers=adm).status_code == 200 and
       c.get(f"/viaturas/{nova}", headers=adm).json()["estado"] == "Disponível", "anular venda repõe a viatura")

    # --- utilizadores
    r = c.post("/utilizadores", headers=adm, json={"nome": "Novo Vendedor", "email": "novo@stand.ao", "password": "segredo1", "perfil": "vendedor"})
    ok(r.status_code == 201, "admin cria utilizador")
    eu = c.get("/auth/profile", headers=adm).json()["id"]
    ok(c.delete(f"/utilizadores/{eu}", headers=adm).status_code == 409, "admin não se elimina a si próprio")

print("\n%d falha(s)" % len(falhas))
sys.exit(1 if falhas else 0)
