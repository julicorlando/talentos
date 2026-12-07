import json

from flask import Blueprint, current_app, g, jsonify, request

from ..db import agora, q, x
from ..security import erro, ip_cliente, le_token, limitar, usuario_atual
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
           "aviso", "agregador", "rss", "convite"}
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


# ------------------------------------------------------------------ autocadastro de lojas (link de convite)
@bp.get("/convite-loja/<token>")
def convite_loja(token):
    from .. import lojas_cadastro as lc
    if not lc.convite_valido(token):
        return erro("Este link de cadastro expirou ou foi desativado. Peça um novo à administração do shopping.", 404)
    return jsonify({"ok": True, "segmentos": lc.SEGMENTOS})


@bp.get("/convite-loja/<token>/cnpj/<path:cnpj>")
@limitar("cnpj", 20, 600)
def convite_loja_cnpj(token, cnpj):
    from .. import lojas_cadastro as lc
    if not lc.convite_valido(token):
        return erro("Link expirado.", 404)
    if not lc.cnpj_valido(cnpj):
        return erro("CNPJ inválido. Confira os números.")
    r = lc.consultar_receita(cnpj)
    if r is None:
        return jsonify({"consultado": False})
    if not r["encontrado"]:
        return erro("CNPJ não encontrado na Receita Federal.")
    return jsonify({"consultado": True, "razao_social": r["razao_social"], "nome_fantasia": r["nome_fantasia"],
                    "situacao": r["situacao"], "municipio": r["municipio"], "uf": r["uf"],
                    "ja_cadastrada": bool(q("SELECT 1 FROM lojas WHERE cnpj = ?", (lc.so_digitos(cnpj),), one=True))})


@bp.post("/lojas/cadastro")
@limitar("cadastro_loja", 8, 3600)
def cadastrar_loja():
    from .. import lojas_cadastro as lc
    from .. import mailer
    from ..security import cria_otp, gera_token, hash_senha, valida_forca_senha
    from .auth import EMAIL_RE
    d = request.get_json(silent=True) or {}
    if not lc.convite_valido(d.get("convite")):
        return erro("Este link de cadastro expirou ou foi desativado. Peça um novo à administração do shopping.", 403)
    lj, rp = d.get("loja") or {}, d.get("responsavel") or {}
    loja = {"nome": " ".join(str(lj.get("nome") or "").split())[:120], "cnpj": lc.so_digitos(lj.get("cnpj")),
            "luc": str(lj.get("luc") or "").strip()[:30], "segmento": str(lj.get("segmento") or "").strip()[:60],
            "telefone": str(lj.get("telefone") or "").strip()[:30]}
    resp = {"nome": " ".join(str(rp.get("nome") or "").split())[:120], "email": str(rp.get("email") or "").strip().lower(),
            "celular": str(rp.get("celular") or "").strip()[:30], "cargo": str(rp.get("cargo") or "").strip()[:60]}
    if len(loja["nome"]) < 2:
        return erro("Informe o nome da loja.")
    if not lc.cnpj_valido(loja["cnpj"]):
        return erro("CNPJ inválido. Confira os números.")
    if len(resp["nome"].split()) < 2:
        return erro("Informe o nome completo do responsável.")
    if not EMAIL_RE.match(resp["email"]):
        return erro("E-mail do responsável inválido.")
    msg = valida_forca_senha(rp.get("senha") or "")
    if msg:
        return erro(msg)
    if not d.get("consentimento"):
        return erro("É preciso aceitar os termos de uso e a política de privacidade.")
    antigo = q("SELECT * FROM users WHERE email = ?", (resp["email"],), one=True)
    if antigo:
        pendente = q("SELECT * FROM cadastros_loja WHERE user_id = ? AND status = 'aguardando_email'", (antigo["id"],), one=True)
        if not pendente:
            return erro("Este e-mail já tem acesso ao sistema. Entre com ele ou use outro e-mail.", 409)
        # recomeço de um cadastro não confirmado
        if pendente["nova_loja"]:
            x("DELETE FROM lojas WHERE id = ?", (pendente["loja_id"],))
        x("DELETE FROM users WHERE id = ?", (antigo["id"],))
    now = agora()
    existente = q("SELECT id FROM lojas WHERE cnpj = ?", (loja["cnpj"],), one=True)
    if existente:
        lid, nova = existente["id"], 0
    else:
        lid = x("""INSERT INTO lojas (nome, segmento, luc, contato, tipo, ativo, cnpj, telefone, email, origem, created_at)
                   VALUES (?,?,?,?,'loja',0,?,?,?,'autocadastro',?)""",
                (loja["nome"], loja["segmento"], loja["luc"], resp["nome"], loja["cnpj"], loja["telefone"], resp["email"], now))
        nova = 1
    uid = x("""INSERT INTO users (email, nome, senha_hash, role, loja_id, ver_banco, pode_publicar, gestor_equipe, ativo, created_at)
               VALUES (?,?,?,'lojista',?,0,1,?,0,?)""", (resp["email"], resp["nome"], hash_senha(rp["senha"]), lid, nova, now))
    sid = x("INSERT INTO cadastros_loja (loja_id, user_id, nova_loja, dados, created_at) VALUES (?,?,?,?,?)",
            (lid, uid, nova, json.dumps({"loja": loja, "responsavel": resp}, ensure_ascii=False), now))
    codigo = cria_otp(uid, "verificar")
    mailer.enviar_codigo(resp["email"], resp["nome"], "verificar", codigo, current_app.config["OTP_TTL_MIN"])
    return jsonify({"desafio": gera_token({"typ": "cadastro_loja", "sid": sid}, 30), "email": resp["email"]})


@bp.post("/lojas/reenviar")
@limitar("reenviar_loja", 6, 900)
def reenviar_codigo_loja():
    from .. import mailer
    from ..security import cria_otp
    data = le_token((request.get_json(silent=True) or {}).get("desafio") or "", "cadastro_loja")
    c = q("SELECT * FROM cadastros_loja WHERE id = ? AND status = 'aguardando_email'", (data["sid"],), one=True) if data else None
    if not c:
        return erro("Cadastro expirado. Preencha de novo.", 401)
    u = q("SELECT * FROM users WHERE id = ?", (c["user_id"],), one=True)
    mailer.enviar_codigo(u["email"], u["nome"], "verificar", cria_otp(u["id"], "verificar"), current_app.config["OTP_TTL_MIN"])
    return jsonify({"ok": True})


@bp.post("/lojas/confirmar")
@limitar("confirmar_loja", 20, 900)
def confirmar_loja():
    """Confere o código do e-mail, analisa os dados e ativa (ou deixa em análise)."""
    from .. import lojas_cadastro as lc
    from .. import mailer
    from ..security import abre_sessao, auditar, confere_otp, usuario_publico
    d = request.get_json(silent=True) or {}
    data = le_token(d.get("desafio") or "", "cadastro_loja")
    c = q("SELECT * FROM cadastros_loja WHERE id = ? AND status = 'aguardando_email'", (data["sid"],), one=True) if data else None
    if not c:
        return erro("Cadastro expirado. Preencha de novo.", 401)
    ok, msg = confere_otp(c["user_id"], "verificar", d.get("codigo"))
    if not ok:
        return erro(msg)
    dados = json.loads(c["dados"])
    x("UPDATE users SET email_verificado = 1 WHERE id = ?", (c["user_id"],))
    analise = lc.analisar(dados["loja"], ignorar_loja_id=c["loja_id"] if c["nova_loja"] else None)
    aprovado = analise["aprovado"] and c["nova_loja"]
    x("UPDATE cadastros_loja SET analise = ?, status = ? WHERE id = ?",
      (json.dumps(analise, ensure_ascii=False), "aprovado_auto" if aprovado else "pendente", c["id"]))
    rec = analise.get("receita") or {}
    if c["nova_loja"] and rec.get("encontrado"):
        x("UPDATE lojas SET razao_social = ? WHERE id = ?", (rec.get("razao_social", ""), c["loja_id"]))
    url = current_app.config["PUBLIC_URL"]
    admins = q("SELECT email FROM users WHERE role = 'admin' AND ativo = 1")
    mailer.enviar_lote([mailer.montar_loja_admin(a["email"], dados["loja"]["nome"], f"{dados['responsavel']['nome']} ({dados['responsavel']['email']})",
                                                 aprovado, analise["itens"], f"{url}/admin/lojas") for a in admins])
    g.user = q("SELECT * FROM users WHERE id = ?", (c["user_id"],), one=True)
    auditar("autocadastro_loja", f"loja:{c['loja_id']}", "aprovado automaticamente" if aprovado else "aguardando análise")
    if not aprovado:
        return jsonify({"pendente": True, "mensagem": "Recebemos seu cadastro. A administração do shopping vai conferir os dados "
                        "e você recebe um e-mail assim que for aprovado."})
    x("UPDATE lojas SET ativo = 1 WHERE id = ?", (c["loja_id"],))
    x("UPDATE users SET ativo = 1, ultimo_login = ? WHERE id = ?", (agora(), c["user_id"]))
    user = q("SELECT * FROM users WHERE id = ?", (c["user_id"],), one=True)
    return abre_sessao(jsonify({"pendente": False, "usuario": usuario_publico(user)}), user)
