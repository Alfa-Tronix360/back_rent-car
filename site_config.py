"""Textos e contactos do site público, com valores por omissão (o administrador altera-os em Site → Textos)."""
from sqlalchemy.orm import Session

import models

PADRAO = {
    "nome": "AV Stand Automóvel",
    "slogan": "Seu sonho, nossa missão. Solução completa e confiável para a compra da sua viatura.",
    "telefone": "943 195 177",
    "whatsapp": "244943195177",
    "email": "",
    "morada": "Bairro Soba Kapassa, Rotunda do Camama, Luanda",
    "horario": "Abre às 08:00",
    "facebook": "",
    "instagram": "",
    "texto_empresa": ("Somos um stand automóvel em Luanda dedicado à importação, preparação e venda de viaturas. "
                      "Cada viatura é revista antes de chegar ao cliente, com documentação tratada e preço transparente."),
    "texto_intermediacao": ("Quer vender a sua viatura sem complicações? Tratamos de tudo por si: avaliação, fotografias, "
                            "divulgação e negociação com os compradores, até à entrega."),
    "texto_compramos": ("Compramos a sua viatura com pagamento rápido. Envie-nos os dados do carro e fazemos uma "
                        "proposta sem compromisso."),
}

ROTULOS = {
    "nome": "Nome do stand", "slogan": "Frase de apresentação", "telefone": "Telefone",
    "whatsapp": "WhatsApp (com indicativo, só números, ex.: 244923000000)", "email": "Email", "morada": "Morada",
    "horario": "Horário", "facebook": "Página do Facebook (endereço)", "instagram": "Instagram (endereço)",
    "texto_empresa": "Texto da página Empresa", "texto_intermediacao": "Texto da página Intermediação",
    "texto_compramos": "Texto da página Compramos",
}


def config_site(db: Session) -> dict:
    valores = dict(PADRAO)
    for linha in db.query(models.ConfigSite).all():
        if linha.chave in valores:
            valores[linha.chave] = linha.valor or ""
    return valores
