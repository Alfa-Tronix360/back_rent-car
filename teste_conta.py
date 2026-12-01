"""Teste da área do cliente (registo, entrada, dados, propostas, pedidos, acesso dado pelo stand).
Corre com uma base SQLite temporária:
    venv\\Scripts\\python.exe teste_conta.py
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
    def entrar_equipa(email, senha):
        r = c.post("/auth/login", json={"email": email, "password": senha})
        assert r.status_code == 200, r.text
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    adm, ven, stk = (entrar_equipa("admin@stand.ao", "admin123"), entrar_equipa("vendedor@stand.ao", "vendedor123"),
                     entrar_equipa("stock@stand.ao", "stock123"))

    # ---- registo no site
    dados = {"nome": "Maria Cliente", "email": "Maria@Exemplo.ao", "telefone": "923111222", "password": "segredo123"}
    r = c.post("/conta/registar", json={**dados, "password": "curta"})
    ok(r.status_code == 422, "senha curta recusada")
    r = c.post("/conta/registar", json=dados)
    ok(r.status_code == 201 and r.json()["cliente"]["email"] == "maria@exemplo.ao", "cliente regista-se no site (e-mail normalizado)")
    cli = {"Authorization": f"Bearer {r.json()['access_token']}"}
    maria_id = r.json()["cliente"]["id"]
    ok(c.post("/conta/registar", json=dados).status_code == 409, "e-mail repetido recusado")

    # ---- entrar
    ok(c.post("/conta/entrar", json={"email": "maria@exemplo.ao", "password": "errada123"}).status_code == 401, "senha errada recusada")
    r = c.post("/conta/entrar", json={"email": "MARIA@exemplo.ao", "password": "segredo123"})
    ok(r.status_code == 200, "cliente entra com o e-mail em qualquer caixa")
    ok(c.get("/conta/eu", headers=cli).json()["nome"] == "Maria Cliente", "cliente vê os seus dados")

    # ---- isolamento entre equipa e clientes
    ok(c.get("/clientes", headers=cli).status_code == 401, "token de cliente não abre rotas da equipa")
    ok(c.get("/conta/eu", headers=adm).status_code == 401, "token da equipa não abre a área do cliente")
    ok(c.get("/conta/eu").status_code == 401, "área do cliente exige sessão")

    # ---- o cliente registado aparece na lista da equipa
    lista = c.get("/clientes", headers=adm).json()
    maria = next(x for x in lista if x["id"] == maria_id)
    ok(maria["tem_conta"] and maria["registo_online"], "equipa vê o cliente com conta e registo online")

    # ---- alterar dados e senha
    r = c.put("/conta/eu", headers=cli, json={"nome": "Maria Silva", "telefone": "923999000", "documento": "00123LA", "endereco": "Talatona"})
    ok(r.status_code == 200 and r.json()["nome"] == "Maria Silva", "cliente altera os seus dados")
    ok(c.put("/conta/eu/senha", headers=cli, json={"senha_actual": "errada", "nova_senha": "novasenha1"}).status_code == 400,
       "senha actual errada recusada")
    ok(c.put("/conta/eu/senha", headers=cli, json={"senha_actual": "segredo123", "nova_senha": "novasenha1"}).status_code == 200,
       "cliente muda a senha")
    ok(c.post("/conta/entrar", json={"email": "maria@exemplo.ao", "password": "novasenha1"}).status_code == 200, "entra com a nova senha")

    # ---- pedido pelo site com sessão fica na área do cliente
    r = c.post("/publico/contacto", headers=cli, json={"tipo": "contacto", "nome": "Maria Silva", "mensagem": "Quero um SUV"})
    ok(r.status_code == 201, "pedido com sessão aceite sem repetir telefone/e-mail")
    pedidos = c.get("/conta/eu/pedidos", headers=cli).json()
    ok(len(pedidos) == 1 and pedidos[0]["mensagem"] == "Quero um SUV", "pedido aparece na área do cliente")

    # ---- propostas: o cliente vê as suas, sem dados internos
    v = c.post("/viaturas", headers=stk, json={"marca": "Toyota", "modelo": "Fortuner", "ano": 2023, "chassis": "vinx1",
                                                "preco_compra": 20_000_000, "estado": "Em Trânsito"}).json()["id"]
    c.put(f"/viaturas/{v}", headers=adm, json={"preco_venda": 30_000_000, "estado": "Disponível"})
    p = c.post("/propostas", headers=ven, json={"viatura_id": v, "cliente_id": maria_id, "valor_proposto": 28_000_000})
    ok(p.status_code == 201, "vendedor regista proposta para a cliente")
    props = c.get("/conta/eu/propostas", headers=cli).json()
    ok(len(props) == 1 and props[0]["viatura"]["modelo"] == "Fortuner", "cliente vê a sua proposta")
    texto = str(props)
    ok("preco_compra" not in texto and "custo" not in texto and "vendedor" not in texto, "proposta sem preço de compra, custos nem vendedor")
    ok(c.get("/conta/eu/compras", headers=cli).json() == [], "sem compras ainda")

    # ---- cliente criado pelo stand: não se liga sozinho; o stand dá o acesso
    joao = c.post("/clientes", headers=ven, json={"nome": "João Balcão", "email": "joao@exemplo.ao", "telefone": "924000000"}).json()
    r = c.post("/conta/registar", json={"nome": "Outro", "email": "joao@exemplo.ao", "telefone": "9", "password": "qualquer123"})
    ok(r.status_code == 422 or (r.status_code == 409 and "activar" in r.json()["detail"]), "e-mail de ficha do stand não se apropria")
    r = c.post("/conta/registar", json={"nome": "Outro", "email": "joao@exemplo.ao", "telefone": "924000001", "password": "qualquer123"})
    ok(r.status_code == 409 and "Peça ao stand" in r.json()["detail"], "registo com e-mail do stand pede activação ao stand")
    ok(c.put(f"/clientes/{joao['id']}/acesso", headers=stk, json={"password": "inicial123"}).status_code == 403,
       "stock não dá acessos a clientes")
    r = c.put(f"/clientes/{joao['id']}/acesso", headers=adm, json={"password": "inicial123"})
    ok(r.status_code == 200 and r.json()["tem_conta"], "admin dá acesso ao cliente do balcão")
    r = c.post("/conta/entrar", json={"email": "joao@exemplo.ao", "password": "inicial123"})
    ok(r.status_code == 200, "cliente do balcão entra com a senha dada pelo stand")
    joao_h = {"Authorization": f"Bearer {r.json()['access_token']}"}

    # ---- retirar o acesso
    r = c.delete(f"/clientes/{joao['id']}/acesso", headers=adm)
    ok(r.status_code == 200 and not r.json()["tem_conta"], "admin retira o acesso")
    ok(c.get("/conta/eu", headers=joao_h).status_code == 401, "sessão antiga deixa de valer")
    ok(c.post("/conta/entrar", json={"email": "joao@exemplo.ao", "password": "inicial123"}).status_code == 403,
       "entrada recusada com acesso retirado")

print()
print("TODOS OS TESTES PASSARAM" if not falhas else f"{len(falhas)} FALHA(S): {falhas}")
sys.exit(1 if falhas else 0)
