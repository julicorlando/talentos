import re
from datetime import datetime, timedelta, timezone

from flask import Blueprint, current_app, jsonify, request

from .. import mailer
from ..db import agora, parse_dt, q, x
from ..security import (abre_sessao, auditar, confere_otp, confere_senha, cria_otp, erro, fecha_sessao, g,
                        gera_token, hash_falso, hash_senha, le_token, limitar, requer, ultimo_otp,
                        usuario_atual, usuario_publico, valida_forca_senha)

bp = Blueprint("auth", __name__, url_prefix="/api/auth")

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _desafio(user, finalidade):
    """Gera código, envia por e-mail e devolve o token de desafio (MFA)."""
    cfg = current_app.config
    codigo = cria_otp(user["id"], finalidade)
    mailer.enviar_codigo(user["email"], user["nome"], finalidade, codigo, cfg["OTP_TTL_MIN"])
    token = gera_token({"typ": "desafio", "uid": user["id"], "fin": finalidade}, cfg["OTP_TTL_MIN"] + 5)
    return {"desafio": token, "finalidade": finalidade, "email_mascarado": mascara(user["email"])}


def _desafio_falso(finalidade):
    token = gera_token({"typ": "desafio", "uid": 0, "fin": finalidade}, current_app.config["OTP_TTL_MIN"] + 5)
    return {"desafio": token, "finalidade": finalidade, "email_mascarado": "seu e-mail"}


def mascara(email):
    nome, _, dom = email.partition("@")
    vis = nome[:2] if len(nome) > 2 else nome[:1]
    return f"{vis}{'•' * max(2, len(nome) - len(vis))}@{dom}"


@bp.post("/cadastro")
@limitar("cadastro", 10, 3600)
def cadastro():
    d = request.get_json(silent=True) or {}
    nome = (d.get("nome") or "").strip()
    email = (d.get("email") or "").strip().lower()
    senha = d.get("senha") or ""
    if len(nome) < 3:
        return erro("Informe seu nome completo.")
    if not EMAIL_RE.match(email):
        return erro("E-mail inválido.")
    msg = valida_forca_senha(senha)
    if msg:
        return erro(msg)
    if not d.get("consentimento"):
        return erro("É necessário aceitar a política de privacidade (LGPD).")
    existente = q("SELECT * FROM users WHERE email = ?", (email,), one=True)
    if existente:
        if existente["role"] == "candidato" and not existente["email_verificado"]:
            # Cadastro anterior não confirmado: atualiza a senha e reenvia código
            # (inclui perfis importados pelo RH a partir de PDFs: o candidato "assume" o perfil)
            x("UPDATE users SET nome = ?, senha_hash = ? WHERE id = ?", (nome, hash_senha(senha), existente["id"]))
            x("UPDATE candidatos SET consentimento_em = ? WHERE user_id = ?", (agora(), existente["id"]))
            existente = q("SELECT * FROM users WHERE id = ?", (existente["id"],), one=True)
            return jsonify(_desafio(existente, "verificar"))
        return erro("Este e-mail já está cadastrado. Faça login ou recupere sua senha.", 409)
    now = agora()
    uid = x("INSERT INTO users (email, nome, senha_hash, role, created_at) VALUES (?,?,?,?,?)",
            (email, nome, hash_senha(senha), "candidato", now))
    x("INSERT INTO candidatos (user_id, consentimento_em, updated_at, no_banco) VALUES (?,?,?,?)",
      (uid, now, now, 0 if d.get("banco_talentos") is False else 1))
    user = q("SELECT * FROM users WHERE id = ?", (uid,), one=True)
    return jsonify(_desafio(user, "verificar"))


@bp.post("/login")
@limitar("login", 20, 900)
def login():
    d = request.get_json(silent=True) or {}
    email = (d.get("email") or "").strip().lower()
    senha = d.get("senha") or ""
    user = q("SELECT * FROM users WHERE email = ?", (email,), one=True)
    if not user:
        confere_senha(senha, hash_falso())
        return erro("E-mail ou senha incorretos.", 401)
    bloq = parse_dt(user["bloqueado_ate"])
    if bloq and bloq > datetime.now(timezone.utc):
        return erro("Conta temporariamente bloqueada por excesso de tentativas. Tente novamente mais tarde.", 423)
    if not confere_senha(senha, user["senha_hash"]):
        falhas = user["falhas_login"] + 1
        bloqueio = None
        if falhas >= current_app.config["LOGIN_MAX_FALHAS"]:
            bloqueio = (datetime.now(timezone.utc) + timedelta(minutes=current_app.config["LOGIN_BLOQUEIO_MIN"])) \
                .strftime("%Y-%m-%dT%H:%M:%SZ")
            falhas = 0
        x("UPDATE users SET falhas_login = ?, bloqueado_ate = ? WHERE id = ?", (falhas, bloqueio, user["id"]))
        return erro("E-mail ou senha incorretos.", 401)
    if not user["ativo"]:
        cad = q("SELECT status FROM cadastros_loja WHERE user_id = ? ORDER BY id DESC LIMIT 1", (user["id"],), one=True)
        if cad and cad["status"] == "pendente":
            return erro("Seu cadastro está em análise pela administração do shopping. Você recebe um e-mail quando for aprovado.", 403)
        if cad and cad["status"] == "aguardando_email":
            return erro("Confirme seu e-mail pelo link de cadastro da loja para concluir o cadastro.", 403)
        return erro("Usuário desativado. Procure a administração do shopping.", 403)
    x("UPDATE users SET falhas_login = 0, bloqueado_ate = NULL WHERE id = ?", (user["id"],))
    if user["role"] != "candidato":
        # Equipe (admin, lojistas e setores internos): acesso direto com e-mail e senha.
        # O MFA por e-mail é exigido apenas dos candidatos.
        x("UPDATE users SET email_verificado = 1, ultimo_login = ? WHERE id = ?", (agora(), user["id"]))
        user = q("SELECT * FROM users WHERE id = ?", (user["id"],), one=True)
        g.user = user
        auditar("login", f"user:{user['id']}", user["role"])
        return abre_sessao(jsonify({"usuario": usuario_publico(user)}), user)
    finalidade = "login" if user["email_verificado"] else "verificar"
    return jsonify(_desafio(user, finalidade))


@bp.post("/verificar")
@limitar("verificar", 30, 900)
def verificar():
    d = request.get_json(silent=True) or {}
    data = le_token(d.get("desafio") or "", "desafio")
    if not data or data.get("fin") not in ("login", "verificar"):
        return erro("Sessão de verificação expirada. Faça login novamente.", 401)
    user = q("SELECT * FROM users WHERE id = ?", (data["uid"],), one=True)
    if not user or not user["ativo"]:
        return erro("Código incorreto.", 400)
    ok, msg = confere_otp(user["id"], data["fin"], d.get("codigo"))
    if not ok:
        return erro(msg, 400)
    x("UPDATE users SET email_verificado = 1, ultimo_login = ? WHERE id = ?", (agora(), user["id"]))
    x("UPDATE candidatos SET origem = 'cadastro' WHERE user_id = ? AND origem = 'importado'", (user["id"],))
    user = q("SELECT * FROM users WHERE id = ?", (user["id"],), one=True)
    g.user = user
    auditar("login", f"user:{user['id']}", user["role"])
    resp = jsonify({"usuario": usuario_publico(user)})
    return abre_sessao(resp, user)


@bp.post("/reenviar")
@limitar("reenviar", 6, 900)
def reenviar():
    d = request.get_json(silent=True) or {}
    data = le_token(d.get("desafio") or "", "desafio")
    if not data:
        return erro("Sessão de verificação expirada. Comece novamente.", 401)
    if not data["uid"]:
        return jsonify(_desafio_falso(data["fin"]))
    user = q("SELECT * FROM users WHERE id = ?", (data["uid"],), one=True)
    if not user or not user["ativo"]:
        return jsonify(_desafio_falso(data["fin"]))
    ult = ultimo_otp(user["id"], data["fin"])
    if ult:
        delta = (datetime.now(timezone.utc) - parse_dt(ult["created_at"])).total_seconds()
        espera = current_app.config["OTP_REENVIO_SEG"] - delta
        if espera > 0:
            return erro(f"Aguarde {int(espera) + 1}s para pedir um novo código.", 429)
    return jsonify(_desafio(user, data["fin"]))


@bp.post("/esqueci")
@limitar("esqueci", 6, 900)
def esqueci():
    d = request.get_json(silent=True) or {}
    email = (d.get("email") or "").strip().lower()
    user = q("SELECT * FROM users WHERE email = ? AND ativo = 1", (email,), one=True)
    # Resposta idêntica exista ou não o e-mail (evita enumeração de contas)
    if not user:
        return jsonify(_desafio_falso("reset"))
    return jsonify(_desafio(user, "reset"))


@bp.post("/redefinir")
@limitar("redefinir", 20, 900)
def redefinir():
    d = request.get_json(silent=True) or {}
    data = le_token(d.get("desafio") or "", "desafio")
    if not data or data.get("fin") != "reset":
        return erro("Sessão expirada. Solicite a recuperação novamente.", 401)
    msg = valida_forca_senha(d.get("nova_senha") or "")
    if msg:
        return erro(msg)
    if not data["uid"]:
        return erro("Código incorreto.")
    ok, msg = confere_otp(data["uid"], "reset", d.get("codigo"))
    if not ok:
        return erro(msg)
    x("UPDATE users SET senha_hash = ?, token_version = token_version + 1, email_verificado = 1, "
      "trocar_senha = 0, falhas_login = 0, bloqueado_ate = NULL WHERE id = ?",
      (hash_senha(d["nova_senha"]), data["uid"]))
    return jsonify({"ok": True})


@bp.get("/eu")
def eu():
    return jsonify({"usuario": usuario_publico(usuario_atual())})


@bp.post("/sair")
def sair():
    return fecha_sessao(jsonify({"ok": True}))


@bp.post("/sair-de-todos")
@requer()
def sair_todos():
    x("UPDATE users SET token_version = token_version + 1 WHERE id = ?", (g.user["id"],))
    return fecha_sessao(jsonify({"ok": True}))


@bp.put("/preferencias")
@requer("admin", "lojista", "interno")
def preferencias():
    d = request.get_json(silent=True) or {}
    if "receber_resumo" in d:
        x("UPDATE users SET receber_resumo = ? WHERE id = ?", (1 if d["receber_resumo"] else 0, g.user["id"]))
    return jsonify(usuario_publico(q("SELECT * FROM users WHERE id = ?", (g.user["id"],), one=True)))


@bp.post("/trocar-senha")
@requer()
def trocar_senha():
    d = request.get_json(silent=True) or {}
    if not confere_senha(d.get("senha_atual") or "", g.user["senha_hash"]):
        return erro("Senha atual incorreta.")
    msg = valida_forca_senha(d.get("nova_senha") or "")
    if msg:
        return erro(msg)
    if d["nova_senha"] == d.get("senha_atual"):
        return erro("A nova senha deve ser diferente da atual.")
    x("UPDATE users SET senha_hash = ?, trocar_senha = 0, token_version = token_version + 1 WHERE id = ?",
      (hash_senha(d["nova_senha"]), g.user["id"]))
    user = q("SELECT * FROM users WHERE id = ?", (g.user["id"],), one=True)
    auditar("trocou_senha", f"user:{user['id']}")
    return abre_sessao(jsonify({"usuario": usuario_publico(user)}), user)
