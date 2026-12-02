import os
import secrets
import string

from flask import Blueprint, current_app, g, jsonify, request

from .. import avisos, mailer
from ..db import agora, q, x
from ..security import auditar, erro, hash_senha, requer
from ..servicos import caminho_cv
from .auth import EMAIL_RE

bp = Blueprint("admin", __name__, url_prefix="/api/admin")


@bp.get("/painel")
@requer("admin")
def painel():
    def n(sql, p=()):
        return q(sql, p, one=True)["n"]
    por_area = q("""SELECT a.nome, COUNT(ca.user_id) AS total FROM areas a
                    LEFT JOIN candidato_areas ca ON ca.area_id = a.id GROUP BY a.id ORDER BY total DESC LIMIT 8""")
    por_status = q("SELECT status, COUNT(*) AS total FROM candidaturas GROUP BY status")
    cadastros = q("""SELECT substr(created_at, 1, 10) AS dia, COUNT(*) AS total FROM users
                     WHERE role = 'candidato' AND created_at >= date('now', '-30 day') GROUP BY dia ORDER BY dia""")
    return jsonify({
        "candidatos": n("SELECT COUNT(*) n FROM users WHERE role = 'candidato' AND email_verificado = 1"),
        "candidatos_30d": n("SELECT COUNT(*) n FROM users WHERE role = 'candidato' AND created_at >= date('now','-30 day')"),
        "com_cv": n("SELECT COUNT(*) n FROM candidatos WHERE cv_arquivo IS NOT NULL"),
        "vagas_abertas": n("SELECT COUNT(*) n FROM vagas WHERE status = 'aberta'"),
        "candidaturas": n("SELECT COUNT(*) n FROM candidaturas"),
        "candidaturas_7d": n("SELECT COUNT(*) n FROM candidaturas WHERE created_at >= date('now','-7 day')"),
        "lojas": n("SELECT COUNT(*) n FROM lojas WHERE ativo = 1"),
        "lojistas": n("SELECT COUNT(*) n FROM users WHERE role IN ('lojista','interno') AND ativo = 1"),
        "por_area": por_area, "por_status": por_status, "cadastros_30d": cadastros,
    })


# ------------------------------------------------------------------ lojas
@bp.get("/lojas")
@requer("admin", "lojista", "interno")
def lojas():
    rows = q("""SELECT l.*, (SELECT COUNT(*) FROM vagas v WHERE v.loja_id = l.id AND v.status = 'aberta') AS vagas_abertas,
                (SELECT COUNT(*) FROM users u WHERE u.loja_id = l.id AND u.role IN ('lojista','interno')) AS usuarios
                FROM lojas l ORDER BY l.tipo DESC, l.nome""")
    if g.user["role"] != "admin":
        rows = [r for r in rows if r["id"] == g.user["loja_id"]]
    for r in rows:
        r["tipo"] = r.get("tipo") or "loja"
    return jsonify(rows)


@bp.post("/lojas")
@requer("admin")
def criar_loja():
    d = request.get_json(silent=True) or {}
    nome = (d.get("nome") or "").strip()
    if len(nome) < 2:
        return erro("Informe o nome da loja.")
    tipo = "setor" if d.get("tipo") == "setor" else "loja"
    lid = x("INSERT INTO lojas (nome, segmento, luc, contato, tipo, created_at) VALUES (?,?,?,?,?,?)",
            (nome, d.get("segmento", ""), d.get("luc", ""), d.get("contato", ""), tipo, agora()))
    auditar("loja_criada", f"loja:{lid}", nome)
    return jsonify(q("SELECT * FROM lojas WHERE id = ?", (lid,), one=True))


@bp.put("/lojas/<int:lid>")
@requer("admin")
def editar_loja(lid):
    d = request.get_json(silent=True) or {}
    atual = q("SELECT * FROM lojas WHERE id = ?", (lid,), one=True)
    if not atual:
        return erro("Loja não encontrada.", 404)
    for k in ("nome", "segmento", "luc", "contato"):
        if k in d:
            atual[k] = str(d[k] or "").strip()
    if "ativo" in d:
        atual["ativo"] = 1 if d["ativo"] else 0
    if d.get("tipo") in ("loja", "setor"):
        atual["tipo"] = d["tipo"]
    x("UPDATE lojas SET nome = ?, segmento = ?, luc = ?, contato = ?, ativo = ?, tipo = ? WHERE id = ?",
      (atual["nome"], atual["segmento"], atual["luc"], atual["contato"], atual["ativo"], atual["tipo"], lid))
    auditar("loja_editada", f"loja:{lid}", atual["nome"])
    return jsonify(atual)


@bp.delete("/lojas/<int:lid>")
@requer("admin")
def excluir_loja(lid):
    x("DELETE FROM lojas WHERE id = ?", (lid,))
    auditar("loja_excluida", f"loja:{lid}")
    return jsonify({"ok": True})


# ------------------------------------------------------------------ áreas
@bp.get("/areas")
@requer("admin")
def areas():
    return jsonify(q("""SELECT a.*, (SELECT COUNT(*) FROM candidato_areas ca WHERE ca.area_id = a.id) AS candidatos
                        FROM areas a ORDER BY a.nome"""))


@bp.post("/areas")
@requer("admin")
def criar_area():
    nome = ((request.get_json(silent=True) or {}).get("nome") or "").strip()
    if len(nome) < 2:
        return erro("Informe o nome da área.")
    if q("SELECT id FROM areas WHERE nome = ?", (nome,), one=True):
        return erro("Essa área já existe.")
    aid = x("INSERT INTO areas (nome) VALUES (?)", (nome,))
    return jsonify({"id": aid, "nome": nome, "ativo": 1})


@bp.put("/areas/<int:aid>")
@requer("admin")
def editar_area(aid):
    d = request.get_json(silent=True) or {}
    a = q("SELECT * FROM areas WHERE id = ?", (aid,), one=True)
    if not a:
        return erro("Área não encontrada.", 404)
    nome = (d.get("nome") or a["nome"]).strip()
    ativo = (1 if d["ativo"] else 0) if "ativo" in d else a["ativo"]
    x("UPDATE areas SET nome = ?, ativo = ? WHERE id = ?", (nome, ativo, aid))
    return jsonify({"id": aid, "nome": nome, "ativo": ativo})


# ------------------------------------------------------------------ usuários da equipe (admin / lojista)
PERFIL_NOME = {"admin": "Administrador", "lojista": "Lojista", "interno": "Setor interno"}


def _senha_provisoria():
    alfa = string.ascii_letters + string.digits
    while True:
        s = "".join(secrets.choice(alfa) for _ in range(12))
        if any(c.isdigit() for c in s) and any(c.isalpha() for c in s):
            return s


def _usuario_equipe(u):
    out = {k: u[k] for k in ("id", "nome", "email", "role", "ativo", "loja_id", "ver_banco", "pode_publicar",
                             "ultimo_login", "created_at", "email_verificado")}
    for b in ("ativo", "ver_banco", "pode_publicar", "email_verificado"):
        out[b] = bool(out[b])
    out["area_ids"] = [r["area_id"] for r in q("SELECT area_id FROM lojista_areas WHERE user_id = ?", (u["id"],))]
    loja = q("SELECT nome, tipo FROM lojas WHERE id = ?", (u["loja_id"],), one=True) if u["loja_id"] else None
    out["loja_nome"] = loja["nome"] if loja else None
    out["loja_tipo"] = loja["tipo"] if loja else None
    return out


@bp.get("/usuarios")
@requer("admin")
def usuarios():
    rows = q("SELECT * FROM users WHERE role IN ('admin','lojista','interno') ORDER BY role, nome")
    return jsonify([_usuario_equipe(u) for u in rows])


def _salva_areas(uid, area_ids):
    x("DELETE FROM lojista_areas WHERE user_id = ?", (uid,))
    validas = {a["id"] for a in q("SELECT id FROM areas")}
    for a in area_ids or []:
        if int(a) in validas:
            x("INSERT OR IGNORE INTO lojista_areas (user_id, area_id) VALUES (?,?)", (uid, int(a)))


@bp.post("/usuarios")
@requer("admin")
def criar_usuario():
    d = request.get_json(silent=True) or {}
    nome = (d.get("nome") or "").strip()
    email = (d.get("email") or "").strip().lower()
    role = d.get("role")
    if role not in ("admin", "lojista", "interno"):
        return erro("Perfil inválido.")
    if len(nome) < 3 or not EMAIL_RE.match(email):
        return erro("Informe nome e e-mail válidos.")
    if q("SELECT id FROM users WHERE email = ?", (email,), one=True):
        return erro("Já existe um usuário com este e-mail.")
    loja_id = int(d["loja_id"]) if d.get("loja_id") else None
    if role in ("lojista", "interno") and not loja_id:
        return erro("Selecione a loja ou o setor do usuário.")
    senha = _senha_provisoria()
    uid = x("""INSERT INTO users (email, nome, senha_hash, role, loja_id, ver_banco, pode_publicar, trocar_senha, created_at)
               VALUES (?,?,?,?,?,?,?,1,?)""",
            (email, nome, hash_senha(senha), role, loja_id if role != "admin" else None,
             1 if d.get("ver_banco") else 0, 1 if d.get("pode_publicar") else 0, agora()))
    if role != "admin":
        _salva_areas(uid, d.get("area_ids"))
    mailer.enviar_boas_vindas_equipe(email, nome, senha, PERFIL_NOME[role])
    auditar("usuario_criado", f"user:{uid}", f"{role} {email}")
    out = _usuario_equipe(q("SELECT * FROM users WHERE id = ?", (uid,), one=True))
    out["senha_provisoria"] = senha
    return jsonify(out)


@bp.put("/usuarios/<int:uid>")
@requer("admin")
def editar_usuario(uid):
    u = q("SELECT * FROM users WHERE id = ? AND role IN ('admin','lojista','interno')", (uid,), one=True)
    if not u:
        return erro("Usuário não encontrado.", 404)
    d = request.get_json(silent=True) or {}
    if uid == g.user["id"] and (d.get("ativo") is False or d.get("role", "admin") != "admin"):
        return erro("Você não pode desativar ou rebaixar o próprio usuário.")
    nome = (d.get("nome") or u["nome"]).strip()
    role = d.get("role", u["role"])
    if role not in ("admin", "lojista", "interno"):
        return erro("Perfil inválido.")
    loja_id = (int(d["loja_id"]) if d.get("loja_id") else None) if "loja_id" in d else u["loja_id"]
    if role in ("lojista", "interno") and not loja_id:
        return erro("Selecione a loja ou o setor do usuário.")
    ativo = (1 if d["ativo"] else 0) if "ativo" in d else u["ativo"]
    tv = u["token_version"] + (1 if not ativo or role != u["role"] else 0)
    x("""UPDATE users SET nome = ?, role = ?, loja_id = ?, ativo = ?, ver_banco = ?, pode_publicar = ?, token_version = ?
         WHERE id = ?""",
      (nome, role, loja_id if role != "admin" else None, ativo,
       (1 if d["ver_banco"] else 0) if "ver_banco" in d else u["ver_banco"],
       (1 if d["pode_publicar"] else 0) if "pode_publicar" in d else u["pode_publicar"], tv, uid))
    if "area_ids" in d:
        _salva_areas(uid, d["area_ids"])
    auditar("usuario_editado", f"user:{uid}", u["email"])
    return jsonify(_usuario_equipe(q("SELECT * FROM users WHERE id = ?", (uid,), one=True)))


@bp.post("/usuarios/<int:uid>/nova-senha")
@requer("admin")
def nova_senha(uid):
    u = q("SELECT * FROM users WHERE id = ? AND role IN ('admin','lojista','interno')", (uid,), one=True)
    if not u:
        return erro("Usuário não encontrado.", 404)
    senha = _senha_provisoria()
    x("UPDATE users SET senha_hash = ?, trocar_senha = 1, token_version = token_version + 1, falhas_login = 0, "
      "bloqueado_ate = NULL WHERE id = ?", (hash_senha(senha), uid))
    mailer.enviar_boas_vindas_equipe(u["email"], u["nome"], senha, PERFIL_NOME[u["role"]])
    auditar("senha_resetada", f"user:{uid}", u["email"])
    return jsonify({"senha_provisoria": senha})


@bp.delete("/usuarios/<int:uid>")
@requer("admin")
def excluir_usuario(uid):
    if uid == g.user["id"]:
        return erro("Você não pode excluir o próprio usuário.")
    x("DELETE FROM users WHERE id = ? AND role IN ('admin','lojista','interno')", (uid,))
    auditar("usuario_excluido", f"user:{uid}")
    return jsonify({"ok": True})


# ------------------------------------------------------------------ candidatos (gestão)
@bp.put("/candidatos/<int:uid>")
@requer("admin")
def editar_candidato(uid):
    d = request.get_json(silent=True) or {}
    if "ativo" in d:
        x("UPDATE users SET ativo = ?, token_version = token_version + 1 WHERE id = ? AND role = 'candidato'",
          (1 if d["ativo"] else 0, uid))
    auditar("candidato_editado", f"candidato:{uid}", str(d))
    return jsonify({"ok": True})


@bp.delete("/candidatos/<int:uid>")
@requer("admin")
def excluir_candidato(uid):
    c = q("SELECT cv_arquivo FROM candidatos WHERE user_id = ?", (uid,), one=True)
    if c and c["cv_arquivo"]:
        try:
            os.remove(caminho_cv(c["cv_arquivo"]))
        except OSError:
            pass
    x("DELETE FROM users WHERE id = ? AND role = 'candidato'", (uid,))
    auditar("candidato_excluido", f"candidato:{uid}")
    return jsonify({"ok": True})


# ------------------------------------------------------------------ auditoria
@bp.get("/auditoria")
@requer("admin")
def auditoria():
    pagina = max(1, request.args.get("pagina", 1, type=int))
    sql, params = "SELECT * FROM auditoria WHERE 1=1", []
    if request.args.get("acao"):
        sql += " AND acao = ?"
        params.append(request.args["acao"])
    if request.args.get("q"):
        sql += " AND (user_nome LIKE ? OR alvo LIKE ? OR detalhe LIKE ?)"
        params += [f"%{request.args['q']}%"] * 3
    total = q(sql.replace("SELECT *", "SELECT COUNT(*) AS n"), params, one=True)["n"]
    itens = q(sql + " ORDER BY id DESC LIMIT 50 OFFSET ?", (*params, (pagina - 1) * 50))
    return jsonify({"total": total, "pagina": pagina, "itens": itens})


# ------------------------------------------------------------------ e-mail (SMTP)
@bp.get("/email")
@requer("admin")
def config_email():
    c = current_app.config
    return jsonify({"host": c["SMTP_HOST"], "porta": c["SMTP_PORT"], "seguranca": c["SMTP_SECURITY"],
                    "usuario": c["SMTP_USER"], "remetente": c["MAIL_FROM"], "senha_definida": bool(c["SMTP_PASSWORD"]),
                    "somente_log": bool(c["MAIL_LOG_ONLY"]), "destino": g.user["email"]})


@bp.post("/email/testar")
@requer("admin")
def testar_email():
    d = request.get_json(silent=True) or {}
    seguranca = d.get("seguranca") if d.get("seguranca") in ("ssl", "starttls", "none") else None
    porta = d.get("porta") if str(d.get("porta") or "").isdigit() else None
    ok, etapas = mailer.testar_smtp(current_app.config, g.user["email"], (d.get("host") or "").strip() or None,
                                    porta, seguranca)
    auditar("teste_smtp", "email", f"{'ok' if ok else 'falhou'}: {d.get('host') or current_app.config['SMTP_HOST']}")
    return jsonify({"ok": ok, "etapas": etapas, "destino": g.user["email"]})



# ------------------------------------------------------------------ avisos de currículo desatualizado
@bp.get("/avisos")
@requer("admin")
def get_avisos():
    ultimos = q("""SELECT v.id, v.titulo, COUNT(a.id) AS total, MAX(a.created_at) AS ultimo FROM avisos_enviados a
                   JOIN vagas v ON v.id = a.vaga_id GROUP BY v.id ORDER BY ultimo DESC LIMIT 10""")
    return jsonify({"config": avisos.config(), "desatualizados": avisos.desatualizados_total(), "ultimos": ultimos,
                    "ia_ativa": bool(current_app.config.get("ANTHROPIC_API_KEY")) and current_app.config.get("ANALISE_IA")})


@bp.put("/avisos")
@requer("admin")
def put_avisos():
    cfg = avisos.salvar_config(request.get_json(silent=True) or {})
    auditar("config_avisos", "avisos", str(cfg))
    return jsonify({"config": cfg, "desatualizados": avisos.desatualizados_total()})
