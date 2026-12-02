"""LGPD: aviso aos titulares importados pelo RH e retenção (exclusão de perfis inativos)."""
import logging
import os
from datetime import datetime, timedelta, timezone

from flask import current_app

from .db import agora, q, x

log = logging.getLogger("talentos.lgpd")

PADRAO = {"lgpd_aviso_auto": "1", "lgpd_retencao_meses": "24", "resumo_ativo": "1"}
TOKEN_DIAS = 120
AVISO_ANTES_DIAS = 30
MAX_POR_RODADA = 200


def ajustes():
    c = dict(PADRAO)
    for r in q("SELECT chave, valor FROM configuracoes WHERE chave IN (?,?,?)", tuple(PADRAO)):
        c[r["chave"]] = r["valor"]
    return {"aviso_auto": c["lgpd_aviso_auto"] == "1", "retencao_meses": int(c["lgpd_retencao_meses"]),
            "resumo_ativo": c["resumo_ativo"] == "1"}


def salvar_ajustes(d):
    atual = ajustes()
    valores = {}
    if "aviso_auto" in d:
        valores["lgpd_aviso_auto"] = "1" if d["aviso_auto"] else "0"
    if "retencao_meses" in d:
        m = int(d["retencao_meses"] or 0)
        valores["lgpd_retencao_meses"] = str(m if m in (0, 12, 18, 24, 36, 48, 60) else atual["retencao_meses"])
    if "resumo_ativo" in d:
        valores["resumo_ativo"] = "1" if d["resumo_ativo"] else "0"
    for k, v in valores.items():
        x("INSERT INTO configuracoes (chave, valor) VALUES (?,?) ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor", (k, v))
    return ajustes()


def _iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _dt(s):
    try:
        return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def token_titular(uid):
    from .security import gera_token
    return gera_token({"typ": "lgpd", "uid": uid}, TOKEN_DIAS * 24 * 60)


def mascara_email(email):
    if not email or email.endswith(".invalid"):
        return "sem e-mail"
    usuario, _, dominio = email.partition("@")
    return f"{usuario[:2]}{'*' * max(3, len(usuario) - 2)}@{dominio}"


def identifica_titular(u):
    """Registro mínimo da decisão do titular (comprovação LGPD): nome e e-mail mascarado."""
    return f"{u['nome']} · {mascara_email(u['email'])}"


def excluir_candidato(uid):
    from .servicos import caminho_cv
    c = q("SELECT cv_arquivo FROM candidatos WHERE user_id = ?", (uid,), one=True)
    if c and c["cv_arquivo"]:
        try:
            os.remove(caminho_cv(c["cv_arquivo"]))
        except OSError:
            pass
    x("DELETE FROM users WHERE id = ? AND role = 'candidato'", (uid,))


# ---------------------------------------------------------------- aviso aos importados
SQL_PENDENTES = """SELECT u.id, u.nome, u.email FROM users u JOIN candidatos cd ON cd.user_id = u.id
                   WHERE u.role = 'candidato' AND u.ativo = 1 AND cd.origem = 'importado' AND cd.lgpd_aviso_em IS NULL
                     AND cd.consentimento_em IS NULL AND u.email NOT LIKE '%.invalid'"""


def importados_pendentes(somente_novos=False):
    if somente_novos:
        desde = q("SELECT valor FROM configuracoes WHERE chave = 'lgpd_auto_desde'", one=True)
        return q(SQL_PENDENTES + " AND u.created_at >= ? ORDER BY u.id", (desde["valor"] if desde else agora(),))
    return q(SQL_PENDENTES + " ORDER BY u.id")


def avisar_importados(limite=MAX_POR_RODADA, somente_novos=False):
    """somente_novos=True (rotina diária): só quem foi importado depois que o recurso entrou no ar.
    Os importados antes disso recebem quando o admin clicar em "Enviar agora"."""
    from . import mailer
    lista = importados_pendentes(somente_novos)[:limite]
    msgs = []
    for r in lista:
        msgs.append(mailer.montar_lgpd_importado(r["email"], r["nome"], token_titular(r["id"])))
        x("UPDATE candidatos SET lgpd_aviso_em = ? WHERE user_id = ?", (agora(), r["id"]))
    mailer.enviar_lote(msgs)
    if msgs:
        log.info("LGPD: %s aviso(s) enviados a perfis importados", len(msgs))
    return len(msgs)


# ---------------------------------------------------------------- retenção
def _perfis_retencao():
    return q("""SELECT u.id, u.nome, u.email, u.ultimo_login, u.created_at, cd.updated_at, cd.consentimento_em,
                       cd.retencao_aviso_em, cd.origem,
                       (SELECT MAX(c.updated_at) FROM candidaturas c WHERE c.candidato_id = u.id) AS ult_cand,
                       (SELECT COUNT(*) FROM candidaturas c JOIN vagas v ON v.id = c.vaga_id WHERE c.candidato_id = u.id
                          AND c.status IN ('recebida','em_analise','entrevista','proposta') AND v.status != 'encerrada') AS ativas
                FROM users u JOIN candidatos cd ON cd.user_id = u.id WHERE u.role = 'candidato'""")


def ultima_atividade(r):
    datas = [_dt(r.get(k)) for k in ("ultimo_login", "updated_at", "consentimento_em", "ult_cand", "created_at")]
    datas = [d for d in datas if d]
    return max(datas) if datas else None


def situacao_retencao(meses=None):
    """Classifica os perfis: a avisar (vencem em até 30 dias), a excluir (venceram e já foram avisados ou não têm e-mail)."""
    meses = ajustes()["retencao_meses"] if meses is None else meses
    if not meses:
        return {"avisar": [], "excluir": []}
    agora_dt = datetime.now(timezone.utc)
    limite = timedelta(days=meses * 30)
    avisar, excluir = [], []
    for r in _perfis_retencao():
        if r["ativas"]:
            continue
        ult = ultima_atividade(r)
        if not ult:
            continue
        vence = ult + limite
        aviso = _dt(r["retencao_aviso_em"])
        if aviso and aviso < ult:
            aviso = None  # houve atividade depois do aviso: o prazo recomeçou
        tem_email = not r["email"].endswith(".invalid")
        if vence <= agora_dt and (not tem_email or (aviso and aviso <= agora_dt - timedelta(days=AVISO_ANTES_DIAS - 1))):
            excluir.append({**r, "vence": _iso(vence)})
        elif tem_email and not aviso and vence - timedelta(days=AVISO_ANTES_DIAS) <= agora_dt:
            avisar.append({**r, "vence": _iso(max(vence, agora_dt + timedelta(days=AVISO_ANTES_DIAS)))})
    return {"avisar": avisar, "excluir": excluir}


def aplicar_retencao():
    from . import mailer
    from .security import auditar
    s = situacao_retencao()
    msgs = []
    for r in s["avisar"][:MAX_POR_RODADA]:
        data = _dt(r["vence"]).astimezone(timezone(timedelta(hours=-3))).strftime("%d/%m/%Y")
        msgs.append(mailer.montar_retencao(r["email"], r["nome"], token_titular(r["id"]), data))
        x("UPDATE candidatos SET retencao_aviso_em = ? WHERE user_id = ?", (agora(), r["id"]))
    mailer.enviar_lote(msgs)
    for r in s["excluir"]:
        auditar("retencao_excluiu", f"candidato:{r['id']}", identifica_titular(r))
        excluir_candidato(r["id"])
    if msgs or s["excluir"]:
        log.info("Retenção LGPD: %s aviso(s), %s exclusão(ões)", len(msgs), len(s["excluir"]))
    return {"avisados": len(msgs), "excluidos": len(s["excluir"])}


def painel():
    s = situacao_retencao()
    return {
        "ajustes": ajustes(),
        "importados_pendentes": len(importados_pendentes()),
        "importados_pendentes_antigos": len(importados_pendentes()) - len(importados_pendentes(True)),
        "importados_sem_email": q("""SELECT COUNT(*) n FROM users u JOIN candidatos cd ON cd.user_id = u.id
                                     WHERE cd.origem = 'importado' AND u.email LIKE '%.invalid'""", one=True)["n"],
        "importados_avisados": q("SELECT COUNT(*) n FROM candidatos WHERE origem = 'importado' AND lgpd_aviso_em IS NOT NULL",
                                 one=True)["n"],
        "importados_confirmaram": q("SELECT COUNT(*) n FROM candidatos WHERE origem = 'importado' AND consentimento_em IS NOT NULL",
                                    one=True)["n"],
        "retencao_avisar": len(s["avisar"]), "retencao_excluir": len(s["excluir"]),
        "decisoes": [{"acao": r["acao"], "quem": r["detalhe"], "quando": r["created_at"]} for r in q(
            """SELECT acao, detalhe, created_at FROM auditoria
               WHERE acao IN ('titular_excluiu_dados','titular_manteve_dados','retencao_excluiu')
               ORDER BY id DESC LIMIT 300""")],
        "proximos": [{"id": r["id"], "nome": r["nome"], "vence": r["vence"]} for r in (s["excluir"] + s["avisar"])[:20]],
    }
