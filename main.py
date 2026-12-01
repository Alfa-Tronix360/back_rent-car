from contextlib import asynccontextmanager

import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import database, models, permissoes  # noqa: F401  (permissoes regista a tabela permissoes_perfil)
from seed import seed
from migracoes import garantir_colunas
from routers import (
    auth_router, viaturas, clientes, conta, propostas, vendas, utilizadores, dashboard, matriz, publico, site,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Cria as tabelas que faltam e popula com dados iniciais (se estiverem vazias)
    models.Base.metadata.create_all(bind=database.engine)
    garantir_colunas()  # colunas novas em tabelas que já existiam (ex.: área do cliente)
    db = database.SessionLocal()
    try:
        seed(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="Stand Automóvel API",
    description="Compra, preparação, gestão e venda de viaturas (valores em Kwanza - AOA)",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    # Origens sem barra no fim (o navegador envia "https://dominio", sem "/").
    allow_origins=[
        o.strip().rstrip("/")
        for o in os.environ.get(
            "FRONTEND_ORIGINS",
            "https://front-rent-a-car-self.vercel.app,http://localhost:5173",
        ).split(",")
        if o.strip()
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router.router)
app.include_router(viaturas.router)
app.include_router(clientes.router)
app.include_router(conta.router)
app.include_router(propostas.router)
app.include_router(vendas.router)
app.include_router(utilizadores.router)
app.include_router(matriz.router)
app.include_router(dashboard.router)
app.include_router(publico.router)
app.include_router(site.router)


@app.get("/", tags=["root"])
def root():
    return {"mensagem": "Stand Automóvel API a funcionar", "docs": "/docs"}


@app.get("/health", tags=["root"])
def health():
    return {"status": "ok"}
