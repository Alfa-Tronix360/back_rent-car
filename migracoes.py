"""Colunas acrescentadas a tabelas que já existem.

O ``create_all`` cria tabelas novas mas não altera as existentes; estas colunas são acrescentadas no
arranque (SQLite local e PostgreSQL no Render). Só se acrescenta o que falta, por isso pode correr sempre.
"""
import logging

from sqlalchemy import inspect, text

import database

log = logging.getLogger("stand.migracoes")

COLUNAS_NOVAS: dict[str, dict[str, str]] = {
    # área do cliente
    "clientes": {
        "hashed_password": "VARCHAR",
        "conta_ativa": "BOOLEAN DEFAULT TRUE",
        "registo_online": "BOOLEAN DEFAULT FALSE",
        "ultimo_acesso": "TIMESTAMP",
    },
    "pedidos_contacto": {
        "cliente_id": "VARCHAR REFERENCES clientes(id) ON DELETE SET NULL",
    },
}


def garantir_colunas() -> None:
    inspector = inspect(database.engine)
    tabelas = set(inspector.get_table_names())
    with database.engine.begin() as ligacao:
        for tabela, colunas in COLUNAS_NOVAS.items():
            if tabela not in tabelas:
                continue
            existentes = {c["name"] for c in inspector.get_columns(tabela)}
            for coluna, tipo in colunas.items():
                if coluna not in existentes:
                    ligacao.execute(text(f"ALTER TABLE {tabela} ADD COLUMN {coluna} {tipo}"))
                    log.warning("Coluna acrescentada: %s.%s", tabela, coluna)
