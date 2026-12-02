"""Aviso automático: quando uma vaga é aberta, candidatos compatíveis com currículo desatualizado
recebem um e-mail convidando a ver a vaga e atualizar o currículo."""
import logging
import threading
import time
from datetime import datetime, timedelta, timezone

from flask import current_app

from .db import agora, q, x

log = logging.getLogger("talentos.avisos")

PADRAO = {"aviso_ativo": "1", "aviso_meses": "6", "aviso_intervalo_dias": "30", "aviso_score_min": "50", "aviso_max_por_vaga": "300"}


def config():
    c = dict(PADRAO)
    for r in q("SELECT chave, valor FROM configuracoes WHERE chave LIKE 'aviso_%'"):
        c[r["chave"]] = r["valor"]
    return {"ativo": c["aviso_ativo"] == "1", "meses": int(c["aviso_meses"]), "intervalo_dias": int(c["aviso_intervalo_dias"]),
            "score_min": int(c["aviso_score_min"]), "max_por_vaga": int(c["aviso_max_por_vaga"])}


def salvar_config(d):
    valores = {
        "aviso_ativo": "1" if d.get("ativo") else "0",
        "aviso_meses": str(d.get("meses")) if str(d.get("meses")) in ("3", "6", "12") else "6",
        "aviso_intervalo_dias": str(max(7, min(180, int(d.get("intervalo_dias") or 30)))),
        "aviso_score_min": str(max(0, min(100, int(d.get("score_min") or 50)))),
    }
    for k, v in valores.items():
        x("INSERT INTO configuracoes (chave, valor) VALUES (?,?) ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor", (k, v))
    return config()


def _data(dias=0, meses=0):
    d = datetime.now(timezone.utc) - timedelta(days=dias + meses * 30)
    return d.strftime("%Y-%m-%dT%H:%M:%SZ")


def destinatarios(vaga_id, cfg=None):
    """Candidatos que devem receber o aviso desta vaga (com a nota de aderência)."""
    from .servicos import areas_do_candidato
    from .triagem import calcula
    cfg = cfg or config()
    vaga = q("SELECT v.*, a.nome AS area_nome FROM vagas v LEFT JOIN areas a ON a.id = v.area_id WHERE v.id = ?", (vaga_id,), one=True)
    from .servicos import formata_vaga
    if not vaga or not formata_vaga(vaga)["inscricoes_abertas"]:
        return vaga, []
    rows = q("""SELECT u.id, u.nome, u.email, cd.* FROM users u JOIN candidatos cd ON cd.user_id = u.id
                WHERE u.role = 'candidato' AND u.ativo = 1 AND u.email_verificado = 1 AND cd.origem = 'cadastro'
                  AND cd.no_banco = 1 AND cd.receber_avisos = 1 AND cd.updated_at < ?
                  AND u.id NOT IN (SELECT candidato_id FROM candidaturas WHERE vaga_id = ?)
                  AND u.id NOT IN (SELECT candidato_id FROM avisos_enviados WHERE created_at >= ?)""",
             (_data(meses=cfg["meses"]), vaga_id, _data(dias=cfg["intervalo_dias"])))
    from .triagem import analise_de
    out = []
    for r in rows:
        areas = areas_do_candidato(r["id"])
        # vaga com área definida: só avisa quem tem essa área (declarada ou identificada no currículo)
        if vaga["area_id"] and vaga["area_id"] not in areas and vaga["area_nome"] not in (analise_de(r).get("areas") or []):
            continue
        score, _ = calcula(r, areas, vaga)
        if score >= cfg["score_min"]:
            out.append((score, r))
    out.sort(key=lambda t: -t[0])
    return vaga, [r for _, r in out[:cfg["max_por_vaga"]]]


def _meses_desde(iso):
    try:
        d = datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        return max(1, round((datetime.now(timezone.utc) - d).days / 30))
    except (TypeError, ValueError):
        return None


def disparar(vaga_id, forcar=False):
    """Seleciona os destinatários, registra e envia em segundo plano. Devolve quantos serão avisados."""
    from . import mailer
    from .security import gera_token
    cfg = config()
    if not cfg["ativo"] and not forcar:
        return 0
    vaga, lista = destinatarios(vaga_id, cfg)
    if not lista:
        return 0
    url = current_app.config["PUBLIC_URL"]
    loja = "Shopping Carpina" if vaga["confidencial"] or not vaga["loja_id"] else \
        (q("SELECT nome FROM lojas WHERE id = ?", (vaga["loja_id"],), one=True) or {}).get("nome", "Shopping Carpina")
    mensagens = []
    for r in lista:
        token = gera_token({"typ": "aviso", "uid": r["id"]}, 60 * 24 * 60)
        mensagens.append(mailer.montar_aviso_vaga(r["email"], r["nome"], vaga, loja, _meses_desde(r["updated_at"]),
                                                  url, token))
        x("INSERT INTO avisos_enviados (candidato_id, vaga_id, created_at) VALUES (?,?,?)", (r["id"], vaga_id, agora()))
    cfg_app = dict(current_app.config)
    if cfg_app.get("TESTING"):
        current_app.extensions.setdefault("outbox", []).extend(
            {"para": m[0], "assunto": m[1], "texto": m[3]} for m in mensagens)
    else:
        threading.Thread(target=_enviar_lote, args=(cfg_app, mensagens), daemon=True, name=f"avisos-vaga-{vaga_id}").start()
    log.info("Vaga %s: %s aviso(s) de currículo desatualizado agendados", vaga_id, len(mensagens))
    return len(mensagens)


def _enviar_lote(cfg, mensagens):
    from .mailer import _enviar_sync
    for para, assunto, html, texto in mensagens:
        _enviar_sync(cfg, para, assunto, html, texto)
        time.sleep(2)  # ritmo gentil com o servidor SMTP


def desatualizados_total():
    cfg = config()
    return q("""SELECT COUNT(*) n FROM users u JOIN candidatos cd ON cd.user_id = u.id
                WHERE u.role = 'candidato' AND u.ativo = 1 AND u.email_verificado = 1 AND cd.origem = 'cadastro'
                  AND cd.receber_avisos = 1 AND cd.updated_at < ?""", (_data(meses=cfg["meses"]),), one=True)["n"]
