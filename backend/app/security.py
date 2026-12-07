import base64
import hashlib
import hmac
import secrets
import time
from datetime import datetime, timedelta, timezone
from functools import wraps

import jwt
from flask import current_app, g, jsonify, request

from .db import agora, get_db, q, x

# ---------------------------------------------------------------- senhas
_N, _R, _P = 2 ** 14, 8, 1


def hash_senha(senha: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(senha.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    return "scrypt${}${}${}${}${}".format(_N, _R, _P, base64.b64encode(salt).decode(), base64.b64encode(dk).decode())


def confere_senha(senha: str, armazenado: str) -> bool:
    try:
        _, n, r, p, salt, dk = armazenado.split("$")
        calc = hashlib.scrypt(senha.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p), dklen=32)
        return hmac.compare_digest(calc, base64.b64decode(dk))
    except Exception:
        return False


_HASH_FALSO = None


def hash_falso():
    """Hash fixo usado para gastar o mesmo tempo quando o e-mail não existe."""
    global _HASH_FALSO
    if _HASH_FALSO is None:
        _HASH_FALSO = hash_senha(secrets.token_hex(8))
    return _HASH_FALSO


def valida_forca_senha(senha: str):
    if not senha or len(senha) < 8:
        return "A senha deve ter pelo menos 8 caracteres."
    if senha.isdigit() or senha.isalpha():
        return "Use letras e números na senha."
    if len(senha) > 128:
        return "Senha muito longa."
    return None


# ---------------------------------------------------------------- tokens
def _key():
    return current_app.config["SECRET_KEY"]


def gera_token(payload: dict, minutos: int) -> str:
    data = dict(payload)
    data["exp"] = datetime.now(timezone.utc) + timedelta(minutes=minutos)
    data["iat"] = datetime.now(timezone.utc)
    return jwt.encode(data, _key(), algorithm="HS256")


def le_token(token: str, tipo: str):
    try:
        data = jwt.decode(token, _key(), algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    if data.get("typ") != tipo:
        return None
    return data


# ---------------------------------------------------------------- OTP (MFA por e-mail)
def _hash_codigo(codigo: str) -> str:
    return hmac.new(_key().encode(), codigo.encode(), hashlib.sha256).hexdigest()


def cria_otp(user_id: int, finalidade: str) -> str:
    codigo = f"{secrets.randbelow(1_000_000):06d}"
    expira = (datetime.now(timezone.utc) + timedelta(minutes=current_app.config["OTP_TTL_MIN"])).strftime("%Y-%m-%dT%H:%M:%SZ")
    x("UPDATE otp_codes SET usado = 1 WHERE user_id = ? AND finalidade = ? AND usado = 0", (user_id, finalidade))
    x("INSERT INTO otp_codes (user_id, finalidade, code_hash, expira_em, created_at) VALUES (?,?,?,?,?)",
      (user_id, finalidade, _hash_codigo(codigo), expira, agora()))
    return codigo


def ultimo_otp(user_id: int, finalidade: str):
    return q("SELECT * FROM otp_codes WHERE user_id = ? AND finalidade = ? ORDER BY id DESC LIMIT 1",
             (user_id, finalidade), one=True)


def confere_otp(user_id: int, finalidade: str, codigo: str):
    """Retorna (ok, mensagem_erro)."""
    otp = q("SELECT * FROM otp_codes WHERE user_id = ? AND finalidade = ? AND usado = 0 ORDER BY id DESC LIMIT 1",
            (user_id, finalidade), one=True)
    if not otp:
        return False, "Código inválido ou expirado. Solicite um novo."
    if otp["expira_em"] < agora():
        return False, "Código expirado. Solicite um novo."
    if otp["tentativas"] >= current_app.config["OTP_MAX_TENTATIVAS"]:
        x("UPDATE otp_codes SET usado = 1 WHERE id = ?", (otp["id"],))
        return False, "Muitas tentativas. Solicite um novo código."
    codigo = "".join(ch for ch in (codigo or "") if ch.isdigit())
    if not hmac.compare_digest(_hash_codigo(codigo), otp["code_hash"]):
        x("UPDATE otp_codes SET tentativas = tentativas + 1 WHERE id = ?", (otp["id"],))
        return False, "Código incorreto."
    x("UPDATE otp_codes SET usado = 1 WHERE id = ?", (otp["id"],))
    return True, None


# ---------------------------------------------------------------- limite de tentativas (no banco)
# Guardado no SQLite: vale para todos os processos do servidor (antes era por processo, em memória).
def rate_limit(chave: str, limite: int, janela_seg: int) -> bool:
    """True = permitido."""
    agora_ts = time.time()
    db = get_db()
    n = db.execute("SELECT COUNT(*) FROM rate_limits WHERE chave = ? AND ts > ?", (chave, agora_ts - janela_seg)).fetchone()[0]
    if n >= limite:
        return False
    db.execute("INSERT INTO rate_limits (chave, ts) VALUES (?, ?)", (chave, agora_ts))
    db.commit()
    return True


def limpar_rate_limits(conn=None):
    (conn or get_db()).execute("DELETE FROM rate_limits WHERE ts < ?", (time.time() - 86400,))
    (conn or get_db()).commit()


def limitar(nome: str, limite: int, janela_seg: int):
    def deco(fn):
        @wraps(fn)
        def inner(*a, **kw):
            if not current_app.config.get("TESTING") and not rate_limit(f"{nome}:{ip_cliente()}", limite, janela_seg):
                return erro("Muitas tentativas. Aguarde alguns minutos e tente novamente.", 429)
            return fn(*a, **kw)
        return inner
    return deco


# ---------------------------------------------------------------- helpers HTTP
def erro(msg, status=400, **extra):
    body = {"erro": msg}
    body.update(extra)
    return jsonify(body), status


def ip_cliente():
    from flask import has_request_context
    if not has_request_context():
        return ""
    fwd = request.headers.get("X-Forwarded-For", "")
    return (fwd.split(",")[0].strip() if fwd else request.remote_addr) or ""


def auditar(acao, alvo="", detalhe=""):
    u = getattr(g, "user", None)
    x("INSERT INTO auditoria (user_id, user_nome, acao, alvo, detalhe, ip, created_at) VALUES (?,?,?,?,?,?,?)",
      (u["id"] if u else None, u["nome"] if u else None, acao, str(alvo), str(detalhe)[:500], ip_cliente(), agora()))


# ---------------------------------------------------------------- sessão
def abre_sessao(resp, user):
    cfg = current_app.config
    token = gera_token({"typ": "sessao", "uid": user["id"], "tv": user["token_version"]}, cfg["SESSION_HOURS"] * 60)
    resp.set_cookie(cfg["COOKIE_NAME"], token, max_age=cfg["SESSION_HOURS"] * 3600, httponly=True,
                    secure=cfg["COOKIE_SECURE"], samesite="Lax", path="/")
    return resp


def fecha_sessao(resp):
    resp.delete_cookie(current_app.config["COOKIE_NAME"], path="/")
    return resp


def usuario_atual():
    if "user" in g:
        return g.user
    g.user = None
    token = request.cookies.get(current_app.config["COOKIE_NAME"])
    if not token:
        return None
    data = le_token(token, "sessao")
    if not data:
        return None
    u = q("SELECT * FROM users WHERE id = ?", (data["uid"],), one=True)
    if not u or not u["ativo"] or u["token_version"] != data.get("tv"):
        return None
    g.user = u
    return u


def requer(*roles):
    def deco(fn):
        @wraps(fn)
        def inner(*a, **kw):
            u = usuario_atual()
            if not u:
                return erro("Faça login para continuar.", 401)
            if roles and u["role"] not in roles:
                return erro("Acesso não permitido para este perfil.", 403)
            return fn(*a, **kw)
        return inner
    return deco


def usuario_publico(u):
    if not u:
        return None
    out = {k: u[k] for k in ("id", "email", "nome", "role", "loja_id", "ver_banco", "pode_publicar", "trocar_senha")}
    out["ver_banco"] = bool(out["ver_banco"])
    out["pode_publicar"] = bool(out["pode_publicar"])
    out["trocar_senha"] = bool(out["trocar_senha"])
    out["receber_resumo"] = bool(u.get("receber_resumo", 1))
    out["gestor_equipe"] = bool(u.get("gestor_equipe", 0)) and u["role"] == "lojista"
    if u["role"] in ("lojista", "interno"):
        out["indicados_novos"] = q("SELECT COUNT(*) n FROM indicacoes WHERE para_user_id = ? AND visto_em IS NULL",
                                   (u["id"],), one=True)["n"]
    if u.get("loja_id"):
        loja = q("SELECT nome, tipo FROM lojas WHERE id = ?", (u["loja_id"],), one=True)
        out["loja_nome"] = loja["nome"] if loja else None
        out["loja_tipo"] = loja["tipo"] if loja else None
    return out
