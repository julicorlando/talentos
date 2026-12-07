import os
import secrets
from datetime import timedelta
import string

from flask import Blueprint, current_app, g, jsonify, request

from .. import avisos, backup, lgpd, mailer
from .. import tarefas as tarefas_mod
from ..db import agora_local, agora, q, x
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
        "pessoas_banco": n("""SELECT COUNT(*) n FROM users u JOIN candidatos cd ON cd.user_id = u.id
                              WHERE u.role = 'candidato' AND (u.email_verificado = 1 OR cd.origem = 'importado')"""),
        "importados": n("SELECT COUNT(*) n FROM candidatos WHERE origem = 'importado'"),
        "entrevistas_7d": n("""SELECT COUNT(*) n FROM entrevistas WHERE status IN ('agendada','confirmada','remarcar')
                               AND inicio >= ? AND inicio < ?""", (agora_local().strftime("%Y-%m-%dT%H:%M"),
                                                                    (agora_local() + timedelta(days=7)).strftime("%Y-%m-%dT%H:%M"))),
        "pendencias": _pendencias(),
    })


def _pendencias():
    """O que precisa de atenção agora: candidaturas paradas, entrevistas, prazos, LGPD, duplicados e backup."""
    from ..rotinas import ultima_execucao
    agora_l = agora_local()
    itens = []
    paradas = q("""SELECT v.id, v.titulo, COUNT(*) AS n FROM candidaturas c JOIN vagas v ON v.id = c.vaga_id
                   WHERE c.status = 'recebida' AND v.status != 'encerrada' AND c.created_at < strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-3 day')
                   GROUP BY v.id ORDER BY n DESC""")
    for p in paradas:
        itens.append({"tipo": "aguardando", "texto": f"{p['n']} candidatura(s) esperando resposta há mais de 3 dias",
                      "detalhe": p["titulo"], "link": f"/admin/vagas/{p['id']}"})
    ents = q("""SELECT e.inicio, e.status, u.nome, v.titulo, v.id AS vaga_id FROM entrevistas e
                JOIN candidaturas c ON c.id = e.candidatura_id JOIN users u ON u.id = c.candidato_id JOIN vagas v ON v.id = c.vaga_id
                WHERE (e.status IN ('agendada','confirmada') AND e.inicio >= ? AND e.inicio < ?) OR e.status = 'remarcar'
                ORDER BY e.status = 'remarcar' DESC, e.inicio""",
             (agora_l.strftime("%Y-%m-%dT%H:%M"), (agora_l + timedelta(days=2)).strftime("%Y-%m-%dT23:59")))
    hoje = agora_l.strftime("%Y-%m-%d")
    amanha = (agora_l + timedelta(days=1)).strftime("%Y-%m-%d")
    for e in ents:
        if e["status"] == "remarcar":
            itens.append({"tipo": "remarcar", "texto": f"{e['nome']} pediu outro horário de entrevista", "detalhe": e["titulo"],
                          "link": f"/admin/vagas/{e['vaga_id']}"})
        else:
            dia = "hoje" if e["inicio"][:10] == hoje else "amanhã" if e["inicio"][:10] == amanha else f"em {e['inicio'][8:10]}/{e['inicio'][5:7]}"
            itens.append({"tipo": "entrevista", "texto": f"Entrevista com {e['nome']} {dia} às {e['inicio'][11:16]}",
                          "detalhe": e["titulo"] + (" · confirmada" if e["status"] == "confirmada" else " · sem confirmação"),
                          "link": f"/admin/vagas/{e['vaga_id']}"})
    for v in q("""SELECT id, titulo FROM vagas WHERE status = 'aberta' AND encerra_em IS NOT NULL AND encerra_em != ''
                  AND substr(encerra_em, 1, 10) < ?""", (hoje,)):
        itens.append({"tipo": "prazo", "texto": "Inscrições encerradas: falta concluir o processo e encerrar a vaga",
                      "detalhe": v["titulo"], "link": f"/admin/vagas/{v['id']}"})
    sem_aviso = len(lgpd.importados_pendentes())
    if sem_aviso:
        itens.append({"tipo": "lgpd", "texto": f"{sem_aviso} currículo(s) importado(s) ainda sem o aviso da LGPD",
                      "detalhe": "Privacidade (LGPD)", "link": "/admin/lgpd"})
    dup = q("""SELECT COUNT(*) n FROM (SELECT lower(trim(u.nome)) k FROM users u WHERE u.role = 'candidato'
               GROUP BY k HAVING COUNT(*) > 1)""", one=True)["n"]
    if dup:
        itens.append({"tipo": "duplicado", "texto": f"{dup} pessoa(s) aparecem mais de uma vez no banco",
                      "detalhe": "Perfis duplicados", "link": "/admin/duplicados"})
    ultimo = ultima_execucao("backup")
    if current_app.config.get("ROTINAS") and (not ultimo or ultimo < (agora_l - timedelta(days=2)).strftime("%Y-%m-%d")):
        itens.append({"tipo": "backup", "texto": "O backup automático não roda há mais de 2 dias", "detalhe": "Backups",
                      "link": "/admin/backups"})
    return itens


# ------------------------------------------------------------------ lojas
@bp.get("/lojas")
@requer("admin", "lojista", "interno")
def lojas():
    rows = q("""SELECT l.*, (SELECT COUNT(*) FROM vagas v WHERE v.loja_id = l.id AND v.status = 'aberta') AS vagas_abertas,
                (SELECT COUNT(*) FROM users u WHERE u.loja_id = l.id AND u.role IN ('lojista','interno')) AS usuarios,
                (SELECT COUNT(*) FROM cadastros_loja c WHERE c.loja_id = l.id AND c.status = 'pendente') AS em_analise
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
    from .. import lojas_cadastro as lc
    era_ativa = atual["ativo"]
    for k in ("nome", "segmento", "luc", "contato", "razao_social", "telefone", "email"):
        if k in d:
            atual[k] = str(d[k] or "").strip()
    if "cnpj" in d:
        cnpj = lc.so_digitos(d["cnpj"])
        if cnpj and not lc.cnpj_valido(cnpj):
            return erro("CNPJ inválido.")
        if cnpj and q("SELECT 1 FROM lojas WHERE cnpj = ? AND id != ?", (cnpj, lid), one=True):
            return erro("Outra loja já usa este CNPJ.")
        atual["cnpj"] = cnpj or None
    if "ativo" in d:
        atual["ativo"] = 1 if d["ativo"] else 0
    if d.get("tipo") in ("loja", "setor"):
        atual["tipo"] = d["tipo"]
    x("""UPDATE lojas SET nome = ?, segmento = ?, luc = ?, contato = ?, ativo = ?, tipo = ?, cnpj = ?, razao_social = ?,
         telefone = ?, email = ? WHERE id = ?""",
      (atual["nome"], atual["segmento"], atual["luc"], atual["contato"], atual["ativo"], atual["tipo"], atual.get("cnpj"),
       atual.get("razao_social") or "", atual.get("telefone") or "", atual.get("email") or "", lid))
    if era_ativa and not atual["ativo"]:
        # inativar a loja: usuários dela perdem o acesso e as vagas abertas saem do ar
        x("UPDATE users SET ativo = 0, token_version = token_version + 1 WHERE loja_id = ? AND role IN ('lojista','interno')", (lid,))
        x("UPDATE vagas SET status = 'pausada', updated_at = ? WHERE loja_id = ? AND status = 'aberta'", (agora(), lid))
    elif not era_ativa and atual["ativo"]:
        x("""UPDATE users SET ativo = 1 WHERE loja_id = ? AND role IN ('lojista','interno') AND email_verificado = 1
             AND id NOT IN (SELECT user_id FROM cadastros_loja WHERE status IN ('pendente','reprovado','aguardando_email'))""", (lid,))
    auditar("loja_editada", f"loja:{lid}", atual["nome"] + ("" if atual["ativo"] else " (inativa)"))
    return jsonify(atual)


@bp.delete("/lojas/<int:lid>")
@requer("admin")
def excluir_loja(lid):
    x("DELETE FROM lojas WHERE id = ?", (lid,))
    auditar("loja_excluida", f"loja:{lid}")
    return jsonify({"ok": True})


# ------------------------------------------------------------------ autocadastro de lojas
@bp.get("/convite-loja")
@requer("admin")
def ver_convite_loja():
    from .. import lojas_cadastro as lc
    c = lc.convite_atual()
    return jsonify({"convite": c, "url": f"{current_app.config['PUBLIC_URL']}/cadastro-loja?c={c['token']}" if c else None})


@bp.post("/convite-loja")
@requer("admin")
def gerar_convite_loja():
    from .. import lojas_cadastro as lc
    dias = (request.get_json(silent=True) or {}).get("dias", 30)
    dias = dias if dias in (7, 15, 30, 60, 90) else 30
    c = lc.gerar_convite(dias)
    auditar("gerou_link_lojas", "lojas", f"válido por {dias} dias")
    return jsonify({"convite": c, "url": f"{current_app.config['PUBLIC_URL']}/cadastro-loja?c={c['token']}"})


@bp.delete("/convite-loja")
@requer("admin")
def desativar_convite_loja():
    from .. import lojas_cadastro as lc
    lc.desativar_convite()
    auditar("desativou_link_lojas", "lojas")
    return jsonify({"convite": None, "url": None})


@bp.get("/cadastros-loja")
@requer("admin")
def cadastros_loja():
    import json
    rows = q("""SELECT c.*, l.nome AS loja_nome, u.nome AS user_nome, u.email AS user_email, d.nome AS decidido_nome
                FROM cadastros_loja c LEFT JOIN lojas l ON l.id = c.loja_id LEFT JOIN users u ON u.id = c.user_id
                LEFT JOIN users d ON d.id = c.decidido_por WHERE c.status != 'aguardando_email' ORDER BY c.id DESC LIMIT 100""")
    for r in rows:
        r["dados"] = json.loads(r["dados"])
        r["analise"] = json.loads(r["analise"]) if r["analise"] else None
    return jsonify(rows)


@bp.post("/cadastros-loja/<int:cid>/<acao>")
@requer("admin")
def decidir_cadastro_loja(cid, acao):
    c = q("SELECT * FROM cadastros_loja WHERE id = ?", (cid,), one=True)
    if not c or acao not in ("aprovar", "reprovar"):
        return erro("Cadastro não encontrado.", 404)
    if c["status"] not in ("pendente", "aprovado_auto", "aprovado"):
        return erro("Este cadastro já foi decidido.")
    u = q("SELECT * FROM users WHERE id = ?", (c["user_id"],), one=True)
    loja = q("SELECT * FROM lojas WHERE id = ?", (c["loja_id"],), one=True)
    motivo = str((request.get_json(silent=True) or {}).get("motivo") or "").strip()[:500]
    if acao == "aprovar":
        x("UPDATE lojas SET ativo = 1 WHERE id = ?", (c["loja_id"],))
        x("UPDATE users SET ativo = 1 WHERE id = ?", (c["user_id"],))
        status = "aprovado"
    else:
        x("UPDATE users SET ativo = 0, token_version = token_version + 1 WHERE id = ?", (c["user_id"],))
        outros = q("SELECT COUNT(*) n FROM users WHERE loja_id = ? AND id != ? AND ativo = 1", (c["loja_id"], c["user_id"]), one=True)["n"]
        if c["nova_loja"] and not outros:
            x("UPDATE lojas SET ativo = 0 WHERE id = ?", (c["loja_id"],))
            x("UPDATE vagas SET status = 'pausada' WHERE loja_id = ? AND status = 'aberta'", (c["loja_id"],))
        status = "reprovado"
    x("UPDATE cadastros_loja SET status = ?, motivo = ?, decidido_por = ?, decidido_em = ? WHERE id = ?",
      (status, motivo, g.user["id"], agora(), cid))
    if u and (c["status"] == "pendente" or acao == "reprovar"):
        mailer.enviar_lote([mailer.montar_loja_decisao(u["email"], u["nome"], loja["nome"] if loja else "", acao == "aprovar", motivo)])
    auditar(f"cadastro_loja_{status}", f"loja:{c['loja_id']}", motivo)
    return jsonify({"ok": True, "status": status})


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
                             "ultimo_login", "created_at", "email_verificado", "gestor_equipe")}
    for b in ("ativo", "ver_banco", "pode_publicar", "email_verificado", "gestor_equipe"):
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
    uid = x("""INSERT INTO users (email, nome, senha_hash, role, loja_id, ver_banco, pode_publicar, gestor_equipe, trocar_senha, created_at)
               VALUES (?,?,?,?,?,?,?,?,1,?)""",
            (email, nome, hash_senha(senha), role, loja_id if role != "admin" else None,
             1 if d.get("ver_banco") else 0, 1 if d.get("pode_publicar") else 0,
             1 if d.get("gestor_equipe") and role == "lojista" else 0, agora()))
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
    gestor = (1 if d["gestor_equipe"] else 0) if "gestor_equipe" in d else u["gestor_equipe"]
    x("""UPDATE users SET nome = ?, role = ?, loja_id = ?, ativo = ?, ver_banco = ?, pode_publicar = ?, gestor_equipe = ?,
         token_version = ? WHERE id = ?""",
      (nome, role, loja_id if role != "admin" else None, ativo,
       (1 if d["ver_banco"] else 0) if "ver_banco" in d else u["ver_banco"],
       (1 if d["pode_publicar"] else 0) if "pode_publicar" in d else u["pode_publicar"],
       gestor if role == "lojista" else 0, tv, uid))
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
    lgpd.excluir_candidato(uid)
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



# ------------------------------------------------------------------ tarefas em segundo plano
@bp.get("/tarefas/<int:tid>")
@requer("admin")
def ver_tarefa(tid):
    from .. import tarefas
    t = tarefas.obter(tid)
    return jsonify(t) if t else erro("Tarefa não encontrada.", 404)


# ------------------------------------------------------------------ busca de currículos numa caixa de e-mail (IMAP)
def _params_email(d):
    return {"host": (d.get("host") or "").strip(), "porta": int(d.get("porta") or 993),
            "usuario": (d.get("usuario") or "").strip(), "pasta": (d.get("pasta") or "INBOX").strip(),
            "desde": (d.get("desde") or "").strip()[:10] or None,
            "area_id": int(d["area_id"]) if str(d.get("area_id") or "").isdigit() else None,
            "vaga_id": int(d["vaga_id"]) if str(d.get("vaga_id") or "").isdigit() else None}


@bp.post("/email-importar/pastas")
@requer("admin")
def email_pastas():
    from ..importar_email import ErroEmail, conectar, listar_pastas
    d = request.get_json(silent=True) or {}
    p = _params_email(d)
    if not p["host"] or not p["usuario"] or not d.get("senha"):
        return erro("Informe servidor, e-mail e senha.")
    try:
        m = conectar(p["host"], p["porta"], p["usuario"], d["senha"])
        pastas = listar_pastas(m)
        m.logout()
    except ErroEmail as e:
        return erro(str(e))
    return jsonify({"pastas": pastas})


@bp.post("/email-importar")
@requer("admin")
def email_importar():
    from .. import tarefas
    from ..importar_email import ErroEmail, conectar, executar
    d = request.get_json(silent=True) or {}
    p = _params_email(d)
    if not p["host"] or not p["usuario"] or not d.get("senha"):
        return erro("Informe servidor, e-mail e senha.")
    if tarefas.em_execucao("email"):
        return erro("Já existe uma busca de e-mail em andamento. Aguarde terminar.")
    try:  # valida o acesso antes de iniciar (erro aparece na hora)
        conectar(p["host"], p["porta"], p["usuario"], d["senha"]).logout()
    except ErroEmail as e:
        return erro(str(e))
    tid = tarefas.criar("email", mensagem="Conectando à caixa de e-mail…")
    auditar("importar_email", "banco", f"{p['usuario']} / {p['pasta']} desde {p['desde'] or 'sempre'}")
    tarefas.iniciar(tid, executar, p, d["senha"])  # a senha não é salva em lugar nenhum
    return jsonify({"tarefa": tid})


# ------------------------------------------------------------------ armazenamento (compactação dos PDFs)
def _tamanho_pasta(pasta):
    total, n = 0, 0
    for nome in os.listdir(pasta):
        if nome.endswith(".pdf"):
            total += os.path.getsize(os.path.join(pasta, nome))
            n += 1
    return total, n


@bp.get("/armazenamento")
@requer("admin")
def armazenamento():
    total, n = _tamanho_pasta(current_app.config["UPLOAD_DIR"])
    banco = os.path.getsize(current_app.config["DATABASE_PATH"])
    ultima = q("SELECT * FROM tarefas WHERE tipo = 'compactar' ORDER BY id DESC LIMIT 1", one=True)
    if ultima and ultima["status"] == "executando" and not tarefas_mod.em_execucao("compactar"):
        x("UPDATE tarefas SET status = 'interrompida' WHERE id = ?", (ultima["id"],))
        ultima["status"] = "interrompida"
    return jsonify({"pdfs": n, "pdfs_bytes": total, "banco_bytes": banco, "ultima": ultima})


def _compactar_todos(tid):
    import json as _json
    from .. import tarefas
    from ..compactar import compactar_pdf
    pasta = current_app.config["UPLOAD_DIR"]
    nomes = sorted(n for n in os.listdir(pasta) if n.endswith(".pdf"))
    tarefas.atualizar(tid, total=len(nomes))
    antes = depois = reduzidos = 0
    for i, nome in enumerate(nomes, 1):
        caminho = os.path.join(pasta, nome)
        try:
            with open(caminho, "rb") as fh:
                dados = fh.read()
            novo, info = compactar_pdf(dados)
            antes += len(dados)
            depois += len(novo)
            if len(novo) < len(dados):
                tmp = caminho + ".tmp"
                with open(tmp, "wb") as fh:
                    fh.write(novo)
                os.replace(tmp, caminho)  # troca atômica
                reduzidos += 1
        except Exception:  # noqa: BLE001
            current_app.logger.exception("Falha ao compactar %s", nome)
        if True:  # sinal de vida a cada arquivo
            tarefas.atualizar(tid, progresso=i, resultado={"antes": antes, "depois": depois, "reduzidos": reduzidos},
                              mensagem=f"{i} de {len(nomes)} PDFs")
    from ..db import get_db
    db = get_db()
    db.execute("VACUUM")  # devolve ao disco o espaço livre do banco
    tarefas.atualizar(tid, status="concluida", resultado={"antes": antes, "depois": depois, "reduzidos": reduzidos},
                      mensagem=f"{reduzidos} de {len(nomes)} PDFs reduzidos")
    auditar("compactou_pdfs", "armazenamento", _json.dumps({"antes": antes, "depois": depois, "reduzidos": reduzidos}))


@bp.post("/armazenamento/compactar")
@requer("admin")
def compactar_existentes():
    from .. import tarefas
    viva = tarefas.em_execucao("compactar")
    if viva:
        return jsonify({"tarefa": viva["id"], "ja_em_andamento": True})  # só acompanha a que já está rodando
    tid = tarefas.criar("compactar", mensagem="Compactando os PDFs…")
    tarefas.iniciar(tid, _compactar_todos)
    return jsonify({"tarefa": tid})


# ------------------------------------------------------------------ divulgação nas buscas de emprego
@bp.get("/divulgacao")
@requer("admin")
def divulgacao():
    from .. import seo
    return jsonify(seo.painel())


@bp.post("/divulgacao/notificar")
@requer("admin")
def divulgacao_notificar():
    """Reenvia todas as vagas abertas ao Google/Bing (útil logo após configurar)."""
    from .. import seo
    vagas = seo.vagas_abertas()
    for v in vagas:
        seo.notificar(v["id"])
    auditar("divulgou_vagas", "buscadores", f"{len(vagas)} vaga(s)")
    return jsonify({"enviadas": len(vagas), "canais": seo.canais()})


# ------------------------------------------------------------------ backups
@bp.get("/backups")
@requer("admin")
def listar_backups():
    from ..rotinas import ultima_execucao
    cfg = current_app.config
    return jsonify({"itens": backup.listar(cfg), "manter": cfg["BACKUP_MANTER"], "hora": cfg["BACKUP_HORA"],
                    "pasta_externa": bool(cfg.get("BACKUP_DIR")), "ultimo_automatico": ultima_execucao("backup"),
                    "rotinas": bool(cfg.get("ROTINAS"))})


@bp.post("/backups")
@requer("admin")
def criar_backup():
    try:
        item = backup.criar(current_app.config)
    except Exception as e:  # noqa: BLE001
        current_app.logger.exception("Falha no backup")
        return erro(f"Não foi possível criar o backup: {e}", 500)
    auditar("backup_manual", "backup", item["nome"])
    return jsonify(item)


@bp.get("/backups/<nome>")
@requer("admin")
def baixar_backup(nome):
    from flask import send_file
    c = backup.caminho(current_app.config, nome)
    if not c:
        return erro("Backup não encontrado.", 404)
    auditar("baixou_backup", "backup", nome)
    return send_file(c, mimetype="application/zip", as_attachment=True, download_name=nome)


# ------------------------------------------------------------------ LGPD
@bp.get("/lgpd")
@requer("admin")
def painel_lgpd():
    return jsonify(lgpd.painel())


@bp.put("/lgpd")
@requer("admin")
def salvar_lgpd():
    r = lgpd.salvar_ajustes(request.get_json(silent=True) or {})
    auditar("config_lgpd", "lgpd", str(r))
    return jsonify(lgpd.painel())


@bp.post("/lgpd/avisar-importados")
@requer("admin")
def lgpd_avisar():
    n = lgpd.avisar_importados()
    auditar("lgpd_aviso_importados", "banco", f"{n} e-mail(s)")
    return jsonify({"enviados": n, **lgpd.painel()})


@bp.post("/lgpd/retencao")
@requer("admin")
def lgpd_retencao():
    r = lgpd.aplicar_retencao()
    return jsonify({**r, **lgpd.painel()})


# ------------------------------------------------------------------ duplicados
def _tel(t):
    import re
    d = re.sub(r"\D", "", t or "")
    return d[-8:] if len(d) >= 8 else ""


@bp.get("/duplicados")
@requer("admin")
def duplicados():
    from ..triagem import norm
    rows = q("""SELECT u.id, u.nome, u.email, u.senha_hash, u.created_at, cd.telefone, cd.cidade, cd.origem, cd.updated_at,
                       cd.cv_arquivo IS NOT NULL AS tem_cv,
                       (SELECT COUNT(*) FROM candidaturas c WHERE c.candidato_id = u.id) AS candidaturas
                FROM users u JOIN candidatos cd ON cd.user_id = u.id WHERE u.role = 'candidato'""")
    ignorados = {(r["a"], r["b"]) for r in q("SELECT a, b FROM duplicados_ignorados")}
    pai = {r["id"]: r["id"] for r in rows}

    def raiz(i):
        while pai[i] != i:
            pai[i] = pai[pai[i]]
            i = pai[i]
        return i
    motivo = {}
    chaves = {}
    for r in rows:
        nome = norm(r["nome"] or "")
        if len(nome.split()) >= 2:
            chaves.setdefault(("nome", nome), []).append(r["id"])
        t = _tel(r["telefone"])
        if t:
            chaves.setdefault(("tel", t), []).append(r["id"])
    for (tipo, _), ids in chaves.items():
        for outro in ids[1:]:
            a, b = sorted((ids[0], outro))
            if (a, b) in ignorados:
                continue
            ra, rb = raiz(a), raiz(b)
            if ra != rb:
                pai[rb] = ra
            motivo.setdefault(raiz(a), set()).add("mesmo nome" if tipo == "nome" else "mesmo telefone")
    grupos = {}
    for r in rows:
        grupos.setdefault(raiz(r["id"]), []).append(r)
    saida = []
    for k, membros in grupos.items():
        if len(membros) < 2:
            continue
        motivos = set()
        for m in membros:
            motivos |= motivo.get(raiz(m["id"]), set())
        saida.append({"motivos": sorted(motivos) or ["parecidos"], "perfis": [{
            "id": m["id"], "nome": m["nome"], "email": "" if m["email"].endswith(".invalid") else m["email"],
            "telefone": m["telefone"], "cidade": m["cidade"], "origem": m["origem"], "tem_cv": bool(m["tem_cv"]),
            "tem_login": m["senha_hash"] != "!", "candidaturas": m["candidaturas"], "updated_at": m["updated_at"],
        } for m in sorted(membros, key=lambda m: (m["senha_hash"] == "!", m["origem"] != "cadastro", m["id"]))]})
    return jsonify(sorted(saida, key=lambda g_: g_["perfis"][0]["nome"].lower()))


@bp.post("/duplicados/ignorar")
@requer("admin")
def ignorar_duplicado():
    ids = sorted(int(i) for i in (request.get_json(silent=True) or {}).get("ids", []) if str(i).isdigit())
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            x("INSERT OR IGNORE INTO duplicados_ignorados (a, b) VALUES (?,?)", (a, b))
    return jsonify({"ok": True})


@bp.post("/duplicados/mesclar")
@requer("admin")
def mesclar():
    """Junta o perfil `outro` no `principal` e apaga o `outro`."""
    from ..servicos import CAMPOS_PERFIL, carrega_candidato, recalcula_candidaturas
    d = request.get_json(silent=True) or {}
    pid, oid = int(d.get("principal") or 0), int(d.get("outro") or 0)
    if not pid or not oid or pid == oid:
        return erro("Escolha dois perfis diferentes.")
    p = q("SELECT u.*, cd.* FROM users u JOIN candidatos cd ON cd.user_id = u.id WHERE u.id = ? AND u.role = 'candidato'", (pid,), one=True)
    o = q("SELECT u.*, cd.* FROM users u JOIN candidatos cd ON cd.user_id = u.id WHERE u.id = ? AND u.role = 'candidato'", (oid,), one=True)
    if not p or not o:
        return erro("Perfil não encontrado.", 404)
    if o["senha_hash"] != "!" and p["senha_hash"] != "!":
        return erro("Os dois perfis têm conta com senha. Peça à pessoa para excluir a conta que não usa (em Conta e privacidade).")
    if o["senha_hash"] != "!":
        return erro("O perfil que será apagado tem conta com senha. Escolha esse como principal.")
    # campos vazios no principal recebem os do outro
    novos = {k: o[k] for k in CAMPOS_PERFIL if k in o and not p.get(k) and o.get(k) and k not in ("no_banco", "receber_avisos")}
    if novos:
        x(f"UPDATE candidatos SET {', '.join(k + ' = ?' for k in novos)} WHERE user_id = ?", (*novos.values(), pid))
    if not p["cv_arquivo"] and o["cv_arquivo"]:
        x("""UPDATE candidatos SET cv_arquivo = ?, cv_nome_original = ?, cv_enviado_em = ?, cv_texto = ?, cv_analise = ?
             WHERE user_id = ?""", (o["cv_arquivo"], o["cv_nome_original"], o["cv_enviado_em"], o["cv_texto"], o["cv_analise"], pid))
        x("UPDATE candidatos SET cv_arquivo = NULL WHERE user_id = ?", (oid,))
    if p["email"].endswith(".invalid") and not o["email"].endswith(".invalid"):
        x("UPDATE users SET email = ? WHERE id = ?", (f"mesclado-{oid}@importado.invalid", oid))
        x("UPDATE users SET email = ? WHERE id = ?", (o["email"], pid))
    for sql in (
        "UPDATE OR IGNORE candidaturas SET candidato_id = :p WHERE candidato_id = :o",
        "INSERT OR IGNORE INTO candidato_areas (user_id, area_id) SELECT :p, area_id FROM candidato_areas WHERE user_id = :o",
        "UPDATE OR IGNORE indicacoes SET candidato_id = :p WHERE candidato_id = :o",
        "UPDATE candidato_notas SET candidato_id = :p WHERE candidato_id = :o",
        "INSERT OR IGNORE INTO candidato_marcadores (candidato_id, marcador) SELECT :p, marcador FROM candidato_marcadores WHERE candidato_id = :o",
        "UPDATE OR IGNORE favoritos SET candidato_id = :p WHERE candidato_id = :o",
        "UPDATE OR IGNORE cv_hashes SET candidato_id = :p WHERE candidato_id = :o",
        "UPDATE avisos_enviados SET candidato_id = :p WHERE candidato_id = :o",
    ):
        x(sql, {"p": pid, "o": oid})
    lgpd.excluir_candidato(oid)
    recalcula_candidaturas(pid)
    auditar("mesclou_perfis", f"candidato:{pid}", f"perfil {oid} ({o['nome']}) juntado em {pid}")
    return jsonify(carrega_candidato(pid))


# ------------------------------------------------------------------ relatórios
def _relatorio(dias):
    from ..db import ETAPAS
    desde = f"-{dias} day"
    filtro = "c.created_at >= strftime('%Y-%m-%dT%H:%M:%SZ', 'now', ?)"
    idx = {e: i for i, e in enumerate(ETAPAS)}

    def funil(rows):
        f = {"total": len(rows), "em_analise": 0, "entrevista": 0, "proposta": 0, "aprovada": 0, "reprovada": 0, "desistiu": 0}
        for r in rows:
            n = idx.get(r["etapa_alcancada"] or "recebida", 0)
            for e in ("em_analise", "entrevista", "proposta", "aprovada"):
                if n >= idx[e]:
                    f[e] += 1
            if r["status"] in ("reprovada", "desistiu"):
                f[r["status"]] += 1
        return f
    cands = q(f"""SELECT c.id, c.vaga_id, c.status, c.etapa_alcancada, c.origem, c.created_at, v.titulo, v.status AS vaga_status,
                         l.nome AS loja FROM candidaturas c JOIN vagas v ON v.id = c.vaga_id LEFT JOIN lojas l ON l.id = v.loja_id
                  WHERE {filtro}""", (desde,))
    por_vaga = {}
    for c in cands:
        por_vaga.setdefault(c["vaga_id"], {"vaga_id": c["vaga_id"], "titulo": c["titulo"], "loja": c["loja"] or "Administração",
                                           "vaga_status": c["vaga_status"], "rows": []})["rows"].append(c)
    vagas = []
    for v in por_vaga.values():
        vagas.append({k: v[k] for k in ("vaga_id", "titulo", "loja", "vaga_status")} | funil(v["rows"]) | {
            "visualizacoes": q("SELECT COUNT(DISTINCT visitante) n FROM vaga_visualizacoes WHERE vaga_id = ?", (v["vaga_id"],), one=True)["n"]})
    vagas.sort(key=lambda v: -v["total"])
    tempo_contratacao = q(f"""SELECT AVG(julianday(replace(replace(h.created_at,'T',' '),'Z','')) - julianday(replace(replace(c.created_at,'T',' '),'Z',''))) AS dias,
                                     COUNT(*) AS n
                              FROM candidaturas c JOIN candidatura_historico h ON h.candidatura_id = c.id AND h.status = 'aprovada'
                              WHERE {filtro}""", (desde,), one=True)
    primeira_resposta = q(f"""SELECT AVG(d) AS dias, COUNT(*) AS n FROM (
                                SELECT julianday(replace(replace(MIN(h.created_at),'T',' '),'Z','')) - julianday(replace(replace(c.created_at,'T',' '),'Z','')) AS d
                                FROM candidaturas c JOIN candidatura_historico h ON h.candidatura_id = c.id AND h.status != 'recebida'
                                WHERE {filtro} GROUP BY c.id)""", (desde,), one=True)
    origens_cand = {}
    for c in cands:
        o = c["origem"] or "site"
        origens_cand[o] = origens_cand.get(o, 0) + 1
    perfis = q("""SELECT cd.origem, COUNT(*) AS total FROM users u JOIN candidatos cd ON cd.user_id = u.id
                  WHERE u.role = 'candidato' AND u.created_at >= strftime('%Y-%m-%dT%H:%M:%SZ', 'now', ?)
                    AND (u.email_verificado = 1 OR cd.origem = 'importado') GROUP BY cd.origem""", (desde,))
    visitas = q("""SELECT origem, COUNT(*) AS total FROM vaga_visualizacoes
                   WHERE created_at >= strftime('%Y-%m-%dT%H:%M:%SZ', 'now', ?) GROUP BY origem ORDER BY total DESC""", (desde,))
    por_loja = {}
    for v in vagas:
        l_ = por_loja.setdefault(v["loja"], {"loja": v["loja"], "vagas": 0, "candidaturas": 0, "entrevistas": 0, "contratados": 0})
        l_["vagas"] += 1
        l_["candidaturas"] += v["total"]
        l_["entrevistas"] += v["entrevista"]
        l_["contratados"] += v["aprovada"]
    return {
        "dias": dias, "funil": funil(cands), "vagas": vagas,
        "tempo_contratacao_dias": round(tempo_contratacao["dias"], 1) if tempo_contratacao["dias"] is not None else None,
        "contratacoes": tempo_contratacao["n"],
        "primeira_resposta_dias": round(primeira_resposta["dias"], 1) if primeira_resposta["dias"] is not None else None,
        "origem_candidaturas": sorted(({"origem": k, "total": v} for k, v in origens_cand.items()), key=lambda i: -i["total"]),
        "origem_perfis": perfis, "origem_visitas": visitas,
        "por_loja": sorted(por_loja.values(), key=lambda i: -i["candidaturas"]),
        "entrevistas": q(f"""SELECT COUNT(*) AS agendadas, SUM(e.status = 'confirmada') AS confirmadas,
                                    SUM(e.status = 'realizada') AS realizadas, SUM(e.status = 'remarcar') AS remarcar
                             FROM entrevistas e JOIN candidaturas c ON c.id = e.candidatura_id WHERE {filtro}""", (desde,), one=True),
    }


def _dias():
    d = request.args.get("dias", 90, type=int)
    return d if d in (7, 30, 90, 180, 365, 3650) else 90


@bp.get("/relatorios")
@requer("admin")
def relatorios():
    return jsonify(_relatorio(_dias()))


@bp.get("/relatorios.csv")
@requer("admin")
def relatorios_csv():
    import csv
    import io
    from flask import Response
    r = _relatorio(_dias())
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["Vaga", "Loja/setor", "Situação", "Visualizações", "Inscritos", "Em análise", "Entrevista", "Proposta",
                "Contratados", "Não selecionados", "Desistências"])
    for v in r["vagas"]:
        w.writerow([v["titulo"], v["loja"], v["vaga_status"], v["visualizacoes"], v["total"], v["em_analise"], v["entrevista"],
                    v["proposta"], v["aprovada"], v["reprovada"], v["desistiu"]])
    auditar("exportou_relatorio", "relatorios", f"{r['dias']} dias")
    return Response("\ufeff" + buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename=relatorio-{r['dias']}-dias.csv"})
