"""Autocadastro de lojas pelo link de convite.

O admin gera um link (válido por N dias). A loja preenche os próprios dados e o do responsável;
o sistema confere o e-mail (código), valida o CNPJ, consulta a Receita (BrasilAPI) e decide:

- tudo certo (CNPJ ativo, em Carpina, nome confere, sem duplicidade) → loja e usuário ativos na hora;
- qualquer dúvida → cadastro fica "em análise" até o admin aprovar.

O admin sempre pode editar, aprovar, inativar ou reprovar depois.
"""
import json
import logging
import re
import secrets
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

from flask import current_app

from .db import agora, q, x

log = logging.getLogger("talentos.lojas")

SEGMENTOS = ["Moda e acessórios", "Calçados", "Alimentação", "Beleza e estética", "Saúde e farmácia", "Eletrônicos e celulares",
             "Óticas e relógios", "Casa e decoração", "Esporte", "Infantil e brinquedos", "Serviços", "Outro"]


# ---------------------------------------------------------------- convite
def convite_atual():
    r = {k: (q("SELECT valor FROM configuracoes WHERE chave = ?", (k,), one=True) or {}).get("valor")
         for k in ("convite_loja_token", "convite_loja_expira")}
    if not r["convite_loja_token"]:
        return None
    return {"token": r["convite_loja_token"], "expira_em": r["convite_loja_expira"],
            "valido": bool(r["convite_loja_expira"]) and r["convite_loja_expira"] > agora()}


def gerar_convite(dias=30):
    token = secrets.token_urlsafe(18)
    expira = (datetime.now(timezone.utc) + timedelta(days=dias)).strftime("%Y-%m-%dT%H:%M:%SZ")
    for k, v in (("convite_loja_token", token), ("convite_loja_expira", expira)):
        x("INSERT INTO configuracoes (chave, valor) VALUES (?,?) ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor", (k, v))
    return convite_atual()


def desativar_convite():
    x("DELETE FROM configuracoes WHERE chave IN ('convite_loja_token', 'convite_loja_expira')")


def convite_valido(token):
    c = convite_atual()
    return bool(c and c["valido"] and token and secrets.compare_digest(c["token"], str(token)))


# ---------------------------------------------------------------- CNPJ
def so_digitos(t):
    return re.sub(r"\D", "", t or "")


def cnpj_valido(cnpj):
    c = so_digitos(cnpj)
    if len(c) != 14 or c == c[0] * 14:
        return False

    def dv(base, pesos):
        s = sum(int(a) * b for a, b in zip(base, pesos)) % 11
        return "0" if s < 2 else str(11 - s)
    d1 = dv(c[:12], [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
    d2 = dv(c[:12] + d1, [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
    return c[12:] == d1 + d2


def formata_cnpj(c):
    c = so_digitos(c)
    return f"{c[:2]}.{c[2:5]}.{c[5:8]}/{c[8:12]}-{c[12:]}" if len(c) == 14 else c


def consultar_receita(cnpj):
    """Dados públicos do CNPJ (BrasilAPI). Devolve dict ou None se não foi possível consultar."""
    cfg = current_app.config
    if cfg.get("TESTING"):
        falso = cfg.get("RECEITA_FALSA")
        return falso(so_digitos(cnpj)) if callable(falso) else None
    url = f"https://brasilapi.com.br/api/cnpj/v1/{so_digitos(cnpj)}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "BancoTalentos-ShoppingCarpina/1.0"})
        with urllib.request.urlopen(req, timeout=8) as r:
            d = json.loads(r.read())
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return {"encontrado": False}
        log.warning("BrasilAPI respondeu %s para o CNPJ", e.code)
        return None
    except Exception as e:  # noqa: BLE001
        log.warning("Falha ao consultar CNPJ: %s", e)
        return None
    return {"encontrado": True, "razao_social": d.get("razao_social") or "", "nome_fantasia": d.get("nome_fantasia") or "",
            "situacao": (d.get("descricao_situacao_cadastral") or "").upper(), "municipio": (d.get("municipio") or "").upper(),
            "uf": (d.get("uf") or "").upper(), "atividade": d.get("cnae_fiscal_descricao") or ""}


# ---------------------------------------------------------------- análise
def _norm(t):
    t = "".join(ch for ch in unicodedata.normalize("NFD", (t or "").lower()) if unicodedata.category(ch) != "Mn")
    return re.sub(r"[^a-z0-9 ]", " ", t)


PALAVRAS_GENERICAS = {"ltda", "me", "epp", "eireli", "sa", "s", "a", "comercio", "de", "da", "do", "das", "dos", "e",
                      "loja", "lojas", "servicos", "industria", "varejista", "cia", "mei", "carpina", "shopping"}


def nome_confere(informado, receita):
    """O nome informado aparece na razão social ou no nome fantasia?"""
    a = {p for p in _norm(informado).split() if p not in PALAVRAS_GENERICAS and len(p) > 1}
    b = {p for p in _norm(receita.get("razao_social", "") + " " + receita.get("nome_fantasia", "")).split()
         if p not in PALAVRAS_GENERICAS and len(p) > 1}
    if not a or not b:
        return False
    return len(a & b) / len(a) >= 0.5


def analisar(loja, email=None, ignorar_loja_id=None):
    """Devolve {'aprovado': bool, 'itens': [{'ok': bool|None, 'texto': ...}], 'receita': {...}, 'loja_existente': id|None}."""
    cfg = current_app.config
    itens = []

    def item(ok, texto):
        itens.append({"ok": ok, "texto": texto})
    cnpj = so_digitos(loja["cnpj"])
    existente = q("SELECT id, nome, ativo FROM lojas WHERE cnpj = ? AND id != ?", (cnpj, ignorar_loja_id or -1), one=True)
    if existente:
        item(None, f"CNPJ já cadastrado na loja “{existente['nome']}”: o usuário será vinculado a ela após aprovação do admin.")
    parecida = None
    if not existente:
        alvo = _norm(loja["nome"]).strip()
        for l_ in q("SELECT id, nome FROM lojas WHERE id != ?", (ignorar_loja_id or -1,)):
            if alvo and _norm(l_["nome"]).strip() == alvo:
                parecida = l_
                break
        if parecida:
            item(False, f"Já existe uma loja com o nome “{parecida['nome']}” (sem este CNPJ).")
    receita = consultar_receita(cnpj)
    if receita is None:
        item(None, "Não foi possível consultar a Receita agora.")
    elif not receita["encontrado"]:
        item(False, "CNPJ não encontrado na Receita Federal.")
    else:
        item(receita["situacao"] == "ATIVA", f"Situação na Receita: {receita['situacao'].title() or 'desconhecida'}.")
        cidade = cfg.get("ENDERECO_CIDADE", "Carpina")
        na_cidade = _norm(receita["municipio"]).strip() == _norm(cidade).strip()
        item(na_cidade, f"Endereço do CNPJ: {receita['municipio'].title()} - {receita['uf']}"
             + ("." if na_cidade else f" (fora de {cidade}: pode ser filial ou franquia)."))
        item(nome_confere(loja["nome"], receita),
             f"Nome informado x Receita: “{loja['nome']}” / “{receita['nome_fantasia'] or receita['razao_social']}”.")
    if email and q("SELECT 1 FROM users WHERE email = ?", (email,), one=True):
        item(False, "Já existe um usuário com este e-mail.")
    aprovado = not existente and not parecida and receita is not None and receita.get("encontrado") and \
        all(i["ok"] is not False for i in itens) and all(i["ok"] is not None for i in itens)
    return {"aprovado": bool(aprovado), "itens": itens, "receita": receita,
            "loja_existente": existente["id"] if existente else None, "analisado_em": agora()}
