"""Rotinas automáticas: backup diário, LGPD (avisos e retenção), prazo das vagas e resumo diário.

Cada processo do servidor (Gunicorn) roda este agendador, mas cada rotina só executa uma vez
por período: o processo que "reivindica" a rodada no banco (UPDATE atômico) é quem executa.
"""
import logging
import threading
import time

from flask import current_app

from .db import agora, agora_local, get_db, hoje_local, q, x

log = logging.getLogger("talentos.rotinas")
INTERVALO_SEG = 300


def reivindicar(nome, periodo):
    """True se este processo ganhou a execução de `nome` no `periodo` (ex.: '2026-12-02')."""
    db = get_db()
    chave = f"rotina:{nome}"
    db.execute("INSERT OR IGNORE INTO configuracoes (chave, valor) VALUES (?, '')", (chave,))
    cur = db.execute("UPDATE configuracoes SET valor = ? WHERE chave = ? AND valor < ?", (periodo, chave, periodo))
    db.commit()
    return cur.rowcount == 1


def ultima_execucao(nome):
    r = q("SELECT valor FROM configuracoes WHERE chave = ?", (f"rotina:{nome}",), one=True)
    return r["valor"] if r else ""


# ---------------------------------------------------------------- prazo das vagas
def inscricoes_abertas_sql(alias="v"):
    """Trecho SQL: vaga aceitando inscrições (aberta e dentro do prazo)."""
    return (f"{alias}.status = 'aberta' AND ({alias}.encerra_em IS NULL OR {alias}.encerra_em = '' "
            f"OR substr({alias}.encerra_em, 1, 10) >= '{hoje_local()}')")


def avisar_prazos():
    """Vagas cujo prazo de inscrição terminou: avisa quem publicou (uma vez)."""
    from . import mailer
    url = current_app.config["PUBLIC_URL"]
    vagas = q(f"""SELECT v.id, v.titulo, v.criado_por, v.loja_id,
                         (SELECT COUNT(*) FROM candidaturas c WHERE c.vaga_id = v.id) AS total
                  FROM vagas v WHERE v.status = 'aberta' AND v.encerra_em IS NOT NULL AND v.encerra_em != ''
                    AND substr(v.encerra_em, 1, 10) < '{hoje_local()}' AND v.prazo_avisado_em IS NULL""")
    msgs = []
    for v in vagas:
        dest = q("SELECT id, nome, email, role FROM users WHERE id = ? AND ativo = 1", (v["criado_por"],), one=True) \
            if v["criado_por"] else None
        if not dest:
            dest = q("SELECT id, nome, email, role FROM users WHERE role = 'admin' AND ativo = 1 ORDER BY id", one=True)
        if dest:
            base = {"admin": "/admin", "lojista": "/painel", "interno": "/interno"}.get(dest["role"], "/admin")
            msgs.append(mailer.montar_prazo_encerrado(dest["email"], dest["nome"], v["titulo"], v["total"],
                                                      f"{url}{base}/vagas/{v['id']}"))
        x("UPDATE vagas SET prazo_avisado_em = ? WHERE id = ?", (agora(), v["id"]))
        from . import seo
        seo.notificar(v["id"], removida=True)  # tira a vaga do Google/Bing
    mailer.enviar_lote(msgs)
    return len(vagas)


# ---------------------------------------------------------------- resumo diário
def resumo_diario():
    from . import mailer
    from .lgpd import ajustes
    from .security import gera_token
    if not ajustes()["resumo_ativo"]:
        return 0
    url = current_app.config["PUBLIC_URL"]
    desde = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 86400))
    enviados = []
    for u in q("""SELECT u.*, l.nome AS loja_nome FROM users u LEFT JOIN lojas l ON l.id = u.loja_id
                  WHERE u.role IN ('admin','lojista','interno') AND u.ativo = 1 AND u.receber_resumo = 1"""):
        admin = u["role"] == "admin"
        filtro, params = ("", []) if admin else (" AND v.loja_id = ?", [u["loja_id"] or -1])
        novas = q(f"""SELECT u2.nome, v.titulo, v.id AS vaga_id FROM candidaturas c JOIN vagas v ON v.id = c.vaga_id
                      JOIN users u2 ON u2.id = c.candidato_id WHERE c.created_at >= ?{filtro} ORDER BY v.titulo""",
                  (desde, *params))
        respostas = q(f"""SELECT u2.nome, v.titulo, e.status, e.inicio FROM entrevistas e JOIN candidaturas c ON c.id = e.candidatura_id
                          JOIN vagas v ON v.id = c.vaga_id JOIN users u2 ON u2.id = c.candidato_id
                          WHERE e.updated_at >= ? AND e.status IN ('confirmada','remarcar'){filtro}""", (desde, *params))
        indicados = q("""SELECT u2.nome FROM indicacoes i JOIN users u2 ON u2.id = i.candidato_id
                         WHERE i.para_user_id = ? AND i.created_at >= ?""", (u["id"], desde))
        blocos = []
        if novas:
            blocos.append((f"{len(novas)} nova(s) candidatura(s)", [f"<b>{n['nome']}</b> — {n['titulo']}" for n in novas]))
        if respostas:
            blocos.append(("Respostas a entrevistas", [
                f"<b>{r['nome']}</b> {'confirmou' if r['status'] == 'confirmada' else 'pediu outro horário'} — {r['titulo']}"
                for r in respostas]))
        if indicados:
            blocos.append(("Currículos indicados para você", [f"<b>{i['nome']}</b>" for i in indicados]))
        if admin:
            novos = q("""SELECT u2.nome, cd.origem FROM users u2 JOIN candidatos cd ON cd.user_id = u2.id
                         WHERE u2.role = 'candidato' AND u2.created_at >= ? AND (u2.email_verificado = 1 OR cd.origem = 'importado')""",
                      (desde,))
            if novos:
                blocos.append((f"{len(novos)} novo(s) perfil(is) no banco de talentos",
                               [f"{n['nome']}{' (importado)' if n['origem'] == 'importado' else ''}" for n in novos]))
        if not blocos:
            continue
        base = {"admin": "/admin", "lojista": "/painel", "interno": "/interno"}[u["role"]]
        sair = f"{url}/aviso?acao=sair_resumo&t={gera_token({'typ': 'resumo', 'uid': u['id']}, 60 * 24 * 90)}"
        enviados.append(mailer.montar_resumo(u["email"], u["nome"], blocos, f"{url}{base}", sair))
    mailer.enviar_lote(enviados)
    return len(enviados)


# ---------------------------------------------------------------- agendador
def executar_pendentes(forcar_hora=None):
    """Roda o que estiver no horário. Usado pelo agendador (e pelos testes)."""
    from . import backup, lgpd
    from .security import limpar_rate_limits
    cfg = current_app.config
    agora_l = agora_local()
    hora = forcar_hora if forcar_hora is not None else agora_l.hour
    hoje = hoje_local()
    feito = {}
    if reivindicar("prazos", agora_l.strftime("%Y-%m-%dT%H")):
        feito["prazos"] = avisar_prazos()
        limpar_rate_limits()
    if hora >= cfg.get("BACKUP_HORA", 3) and reivindicar("backup", hoje):
        feito["backup"] = backup.criar(cfg)["nome"]
    if hora >= 4 and reivindicar("retencao", hoje):
        feito["retencao"] = lgpd.aplicar_retencao()
    if hora >= 8 and reivindicar("resumo", hoje):
        feito["resumo"] = resumo_diario()
    if hora >= 10 and lgpd.ajustes()["aviso_auto"] and reivindicar("lgpd_importados", hoje):
        feito["lgpd_importados"] = lgpd.avisar_importados(somente_novos=True)
    return feito


def iniciar(app):
    if app.config.get("TESTING") or not app.config.get("ROTINAS", True):
        return

    def laco():
        time.sleep(45)
        while True:
            try:
                with app.app_context():
                    feito = executar_pendentes()
                    if feito:
                        log.info("Rotinas executadas: %s", feito)
            except Exception:  # noqa: BLE001
                log.exception("Falha nas rotinas automáticas")
            time.sleep(INTERVALO_SEG)

    threading.Thread(target=laco, daemon=True, name="rotinas").start()
