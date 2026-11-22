"""Dados iniciais do Stand Automóvel.

Corre no arranque da API e é idempotente:
- os utilizadores antigos com perfil «funcionario» (do rent-a-car) passam a «vendedor»;
- cria os utilizadores de demonstração (um por perfil) que ainda não existam;
- cria viaturas, clientes, propostas e vendas de demonstração só se ainda não houver viaturas.
"""
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

import models
from auth import hash_password
from numeracao import proximo_numero

UTILIZADORES = [
    ("Administrador", "admin@stand.ao", "admin123", models.ADMIN),
    ("Vendedor", "vendedor@stand.ao", "vendedor123", models.VENDEDOR),
    ("Gestor de Stock", "stock@stand.ao", "stock123", models.STOCK),
]


def _utilizadores(db: Session) -> dict[str, models.Usuario]:
    db.query(models.Usuario).filter(models.Usuario.perfil == "funcionario").update({"perfil": models.VENDEDOR})
    db.commit()
    por_perfil = {}
    for nome, email, senha, perfil in UTILIZADORES:
        u = db.query(models.Usuario).filter(models.Usuario.email == email).first()
        if u is None:
            u = models.Usuario(nome=nome, email=email, hashed_password=hash_password(senha), perfil=perfil)
            db.add(u)
            db.commit()
        por_perfil[perfil] = u
    return por_perfil


def seed(db: Session) -> None:
    u = _utilizadores(db)
    if db.query(models.Viatura).count() > 0:
        return

    hoje = datetime.now()
    dias = lambda n: hoje - timedelta(days=n)  # noqa: E731

    def viatura(marca, modelo, ano, matricula, chassis, cor, comb, trans, km, compra, venda, estado, entrada, custos):
        v = models.Viatura(marca=marca, modelo=modelo, ano=ano, matricula=matricula, chassis=chassis, cor=cor,
                           combustivel=comb, transmissao=trans, quilometragem=km, preco_compra=compra,
                           preco_venda=venda, estado=estado, data_entrada=dias(entrada), registado_por_id=u[models.STOCK].id)
        v.custos = [models.CustoViatura(tipo=t, descricao=d, valor=val, data=dias(entrada - 2 - i),
                                        registado_por_id=u[models.STOCK].id)
                    for i, (t, d, val) in enumerate(custos)]
        db.add(v)
        return v

    hilux = viatura("Toyota", "Hilux 2.4 D-4D", 2021, "LD-21-45-AB", "AHTFR22G106012345", "Branco", "Diesel", "Manual", 58000,
                    14_500_000, 21_900_000, "Disponível", 40,
                    [("Desalfandegamento", "Direitos e taxas aduaneiras", 2_350_000), ("Transporte", "Porto de Luanda → stand", 180_000),
                     ("Manutenção", "Revisão completa e pneus", 420_000)])
    corolla = viatura("Toyota", "Corolla 1.8", 2020, "LD-55-12-CD", "JTDBR32E720045678", "Cinzento", "Gasolina", "Automática", 72000,
                      8_200_000, 12_800_000, "Disponível", 30,
                      [("Desalfandegamento", "Direitos e taxas aduaneiras", 1_400_000), ("Reparação", "Para-choques e pintura", 350_000)])
    viatura("Hyundai", "Tucson 2.0", 2022, None, "KMHJ381ABNU123456", "Preto", "Gasolina", "Automática", 31000,
            13_900_000, None, "Em Preparação", 12,
            [("Desalfandegamento", "Direitos e taxas aduaneiras", 2_200_000), ("Documentação", "Matrícula e livrete", 95_000)])
    viatura("Kia", "Sportage 1.6", 2021, None, "U5YPG81ABML987654", "Vermelho", "Gasolina", "Automática", 45000,
            11_300_000, None, "Em Trânsito", 3, [])
    pajero = viatura("Mitsubishi", "Pajero Sport 2.5", 2019, "LD-08-77-EF", "MMBGRKH40KF001122", "Prata", "Diesel", "Automática", 98000,
                     10_600_000, 15_500_000, "Disponível", 75,
                     [("Desalfandegamento", "Direitos e taxas aduaneiras", 1_900_000), ("Reparação", "Embraiagem", 610_000)])
    rav4 = viatura("Toyota", "RAV4 2.0", 2020, "LD-33-90-GH", "JTMBFREV10D123987", "Azul", "Gasolina", "Automática", 64000,
                   12_100_000, 17_400_000, "Disponível", 60,
                   [("Desalfandegamento", "Direitos e taxas aduaneiras", 2_050_000), ("Manutenção", "Revisão", 260_000)])
    db.commit()

    clientes = [models.Cliente(nome=n, documento=d, telefone=t, email=e, endereco=a) for n, d, t, e, a in [
        ("João Manuel Fernandes", "004512398LA041", "923 456 789", "joao.fernandes@email.ao", "Talatona, Luanda"),
        ("Maria da Conceição Neto", "002345671LA032", "912 345 678", "maria.neto@email.ao", "Maianga, Luanda"),
        ("Construções Kianda, Lda", "5417893210", "222 334 455", "geral@kianda.ao", "Viana, Luanda"),
    ]]
    db.add_all(clientes)
    db.commit()

    vendedor = u[models.VENDEDOR]

    def proposta(v, c, valor, estado, dias_atras, forma="Transferência bancária"):
        p = models.Proposta(numero=proximo_numero(db, models.Proposta, "PR"), viatura_id=v.id, cliente_id=c.id,
                            vendedor_id=vendedor.id, valor_proposto=valor, forma_pagamento=forma, estado=estado,
                            data=dias(dias_atras))
        db.add(p)
        db.commit()
        return p

    def vender(v, c, preco, forma, dias_atras, p=None):
        db.add(models.Venda(numero=proximo_numero(db, models.Venda, "VD"), viatura_id=v.id, cliente_id=c.id,
                            vendedor_id=vendedor.id, proposta_id=p.id if p else None, preco_venda=preco,
                            forma_pagamento=forma, data=dias(dias_atras)))
        v.estado = "Vendido"
        if p:
            p.estado = "Convertida"
        db.commit()

    vender(pajero, clientes[2], 15_200_000, "Transferência bancária", 20,
           proposta(pajero, clientes[2], 15_200_000, "Aceite", 24))
    vender(rav4, clientes[1], 17_400_000, "Multicaixa / TPA", 5)
    proposta(hilux, clientes[0], 21_000_000, "Pendente", 2)
    proposta(corolla, clientes[1], 12_500_000, "Pendente", 1, "Numerário")
