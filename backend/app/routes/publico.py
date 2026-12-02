from flask import Blueprint, jsonify, request

from ..db import agora, q, x
from ..security import erro, ip_cliente, le_token, usuario_atual
from ..servicos import SQL_VAGA, formata_vaga, opcoes

bp = Blueprint("publico", __name__, url_prefix="/api/publico")


@bp.get("/opcoes")
def get_opcoes():
    return jsonify(opcoes())


@bp.get("/vagas")
def vagas():
    sql = SQL_VAGA + " WHERE v.status = 'aberta'"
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
        "vagas_abertas": q("SELECT COUNT(*) n FROM vagas WHERE status = 'aberta'", one=True)["n"],
        "lojas_contratando": q("SELECT COUNT(DISTINCT loja_id) n FROM vagas WHERE status = 'aberta'", one=True)["n"],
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


ORIGENS = {"whatsapp", "instagram", "facebook", "linkedin", "telegram", "link", "google", "email", "site", "direto", "outro"}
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
