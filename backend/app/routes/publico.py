from flask import Blueprint, jsonify, request

from ..db import agora, q, x
from ..security import erro, ip_cliente, le_token, usuario_atual
from ..rotinas import inscricoes_abertas_sql
from ..servicos import SQL_VAGA, formata_vaga, opcoes

bp = Blueprint("publico", __name__, url_prefix="/api/publico")


@bp.get("/opcoes")
def get_opcoes():
    return jsonify(opcoes())


@bp.get("/vagas")
def vagas():
    sql = SQL_VAGA + " WHERE " + inscricoes_abertas_sql("v")
    params = []
    area = request.args.get("area", type=int)
    if area:
        sql += " AND v.area_id = ?"
        params.append(area)
    if request.args.get("pcd") == "1":
        sql += " AND v.pcd = 1"
    busca = (request.args.get("q") or "").strip()
    if busca:
        sql += " AND (v.titulo LIKE ? OR v.descricao LIKE ? OR (l.nome LIKE ? AND v.confidencial = 0))"
        params += [f"%{busca}%"] * 3
    sql += " ORDER BY v.created_at DESC"
    return jsonify([formata_vaga(v, publico=True) for v in q(sql, params)])


@bp.get("/vagas/<int:vid>")
def vaga(vid):
    v = q(SQL_VAGA + " WHERE v.id = ? AND v.status != 'encerrada'", (vid,), one=True)
    if not v:
        return erro("Vaga não encontrada ou encerrada.", 404)
    return jsonify(formata_vaga(v, publico=True))


@bp.get("/resumo")
def resumo():
    return jsonify({
        "vagas_abertas": q("SELECT COUNT(*) n FROM vagas v WHERE " + inscricoes_abertas_sql("v"), one=True)["n"],
        "lojas_contratando": q("SELECT COUNT(DISTINCT loja_id) n FROM vagas v WHERE " + inscricoes_abertas_sql("v"), one=True)["n"],
    })


@bp.post("/aviso")
def aviso():
    """Links do e-mail de aviso: confirmar que o currículo continua atual ou parar de receber avisos."""
    d = request.get_json(silent=True) or {}
    data = le_token(d.get("t") or "", "aviso")
    if not data:
        return erro("Link inválido ou expirado. Entre na sua conta para atualizar o currículo.", 400)
    if d.get("acao") == "confirmar":
        x("UPDATE candidatos SET updated_at = ? WHERE user_id = ?", (agora(), data["uid"]))
        return jsonify({"ok": True, "mensagem": "Obrigado! Seu currículo foi marcado como atualizado."})
    if d.get("acao") == "sair":
        x("UPDATE candidatos SET receber_avisos = 0 WHERE user_id = ?", (data["uid"],))
        return jsonify({"ok": True, "mensagem": "Pronto. Você não vai mais receber avisos de novas vagas por e-mail."})
    return erro("Ação inválida.")


@bp.post("/aviso-resumo")
def sair_resumo():
    data = le_token((request.get_json(silent=True) or {}).get("t") or "", "resumo")
    if not data:
        return erro("Link inválido ou expirado. Ajuste em Minha conta.", 400)
    x("UPDATE users SET receber_resumo = 0 WHERE id = ?", (data["uid"],))
    return jsonify({"ok": True, "mensagem": "Pronto. Você não vai mais receber o resumo diário por e-mail."})


@bp.post("/dados")
def dados_titular():
    """LGPD: o titular (importado ou avisado por inatividade) escolhe continuar no banco ou excluir os dados."""
    from ..lgpd import excluir_candidato, identifica_titular
    from ..security import auditar
    d = request.get_json(silent=True) or {}
    data = le_token(d.get("t") or "", "lgpd")
    if not data:
        return erro("Link inválido ou expirado. Se tiver conta, entre no seu perfil; se não, fale com o shopping.", 400)
    u = q("""SELECT u.id, u.nome, u.email, u.senha_hash, cd.origem FROM users u JOIN candidatos cd ON cd.user_id = u.id
             WHERE u.id = ? AND u.role = 'candidato'""", (data["uid"],), one=True)
    if not u:
        return jsonify({"ok": True, "excluido": True, "mensagem": "Seus dados já foram excluídos do Banco de Talentos."})
    acao = d.get("acao")
    if acao == "ver":
        return jsonify({"ok": True, "nome": u["nome"].split(" ")[0], "tem_conta": u["senha_hash"] != "!",
                        "email": u["email"]})
    if acao == "manter":
        x("UPDATE candidatos SET consentimento_em = ?, retencao_aviso_em = NULL WHERE user_id = ?", (agora(), u["id"]))
        auditar("titular_manteve_dados", f"candidato:{u['id']}", identifica_titular(u))
        return jsonify({"ok": True, "mensagem": "Obrigado! Seu currículo continua no Banco de Talentos do Shopping Carpina."})
    if acao == "excluir":
        auditar("titular_excluiu_dados", f"candidato:{u['id']}", identifica_titular(u))
        excluir_candidato(u["id"])
        return jsonify({"ok": True, "excluido": True, "mensagem": "Pronto. Seus dados e seu currículo foram excluídos."})
    return erro("Ação inválida.")


ORIGENS = {"whatsapp", "instagram", "facebook", "linkedin", "telegram", "link", "google", "email", "site", "direto", "outro",
           "aviso", "agregador", "rss"}
ROBOS = ("bot", "crawler", "spider", "preview", "facebookexternalhit", "whatsapp/", "telegrambot", "slurp", "headless")


@bp.post("/vagas/<int:vid>/ver")
def registrar_visualizacao(vid):
    """Conta quem abriu a vaga: 1 por visitante por dia; ignora equipe logada e robôs. Não guarda dados pessoais."""
    import hashlib
    from flask import current_app
    ua = (request.headers.get("User-Agent") or "").lower()
    if not ua or any(r in ua for r in ROBOS):
        return jsonify({"ok": True})
    u = usuario_atual()
    if u and u["role"] != "candidato":
        return jsonify({"ok": True, "equipe": True})
    if not q("SELECT 1 FROM vagas WHERE id = ?", (vid,), one=True):
        return erro("Vaga não encontrada.", 404)
    d = request.get_json(silent=True) or {}
    base = str(d.get("visitante") or "")[:64] or f"{ip_cliente()}|{ua}"
    visitante = hashlib.sha256((current_app.config["SECRET_KEY"] + base).encode()).hexdigest()[:24]
    origem = d.get("origem") if d.get("origem") in ORIGENS else "direto"
    x("INSERT OR IGNORE INTO vaga_visualizacoes (vaga_id, visitante, dia, origem, created_at) VALUES (?,?,?,?,?)",
      (vid, visitante, agora()[:10], origem, agora()))
    return jsonify({"ok": True})
