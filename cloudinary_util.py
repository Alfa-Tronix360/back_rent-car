"""Cloudinary sem dependências extra: assinatura dos envios directos do navegador e remoção de imagens.

Configuração (variáveis de ambiente, ex.: no Render):
    CLOUDINARY_URL=cloudinary://<api_key>:<api_secret>@<cloud_name>
ou  CLOUDINARY_CLOUD_NAME, CLOUDINARY_API_KEY, CLOUDINARY_API_SECRET
Opcional: CLOUDINARY_FOLDER (pasta onde ficam as imagens; por omissão «stand»).

O ficheiro vai do navegador directamente para o Cloudinary (não passa pelo servidor); o servidor só assina o pedido,
para que o segredo da API nunca chegue ao navegador.
"""
import hashlib
import json
import os
import time
import urllib.parse
import urllib.request
from typing import Optional


def config() -> Optional[dict]:
    url = os.environ.get("CLOUDINARY_URL", "")
    if url.startswith("cloudinary://"):
        p = urllib.parse.urlparse(url)
        cloud, key, secret = p.hostname, urllib.parse.unquote(p.username or ""), urllib.parse.unquote(p.password or "")
    else:
        cloud = os.environ.get("CLOUDINARY_CLOUD_NAME")
        key = os.environ.get("CLOUDINARY_API_KEY")
        secret = os.environ.get("CLOUDINARY_API_SECRET")
    if not (cloud and key and secret):
        return None
    return {"cloud_name": cloud, "api_key": key, "api_secret": secret,
            "folder": os.environ.get("CLOUDINARY_FOLDER", "stand")}


def _assinar(params: dict, secret: str) -> str:
    texto = "&".join(f"{k}={params[k]}" for k in sorted(params) if params[k] not in (None, ""))
    return hashlib.sha1((texto + secret).encode("utf-8")).hexdigest()


def assinatura(subpasta: str) -> dict:
    """Parâmetros para o navegador enviar uma imagem para <folder>/<subpasta>."""
    c = config()
    if c is None:
        raise RuntimeError("O Cloudinary não está configurado (CLOUDINARY_URL).")
    params = {"timestamp": int(time.time()), "folder": f"{c['folder']}/{subpasta}".strip("/")}
    return {**params, "signature": _assinar(params, c["api_secret"]), "api_key": c["api_key"],
            "cloud_name": c["cloud_name"],
            "upload_url": f"https://api.cloudinary.com/v1_1/{c['cloud_name']}/image/upload"}


def apagar(public_id: Optional[str]) -> bool:
    """Apaga a imagem no Cloudinary (se estiver configurado). Falhas não impedem apagar o registo."""
    c = config()
    if c is None or not public_id:
        return False
    params = {"public_id": public_id, "timestamp": int(time.time())}
    corpo = urllib.parse.urlencode({**params, "signature": _assinar(params, c["api_secret"]), "api_key": c["api_key"]}).encode()
    try:
        with urllib.request.urlopen(f"https://api.cloudinary.com/v1_1/{c['cloud_name']}/image/destroy", corpo, timeout=15) as r:
            return json.loads(r.read().decode()).get("result") == "ok"
    except Exception:
        return False


def url_do_cloudinary(url: str) -> bool:
    c = config()
    return bool(c) and url.startswith(f"https://res.cloudinary.com/{c['cloud_name']}/")
