import logging
import os
import re

from flask import Flask, jsonify, request, send_from_directory

from .config import Config, ensure_secret
from .db import agora, close_db, connect, init_db
from .security import erro, hash_senha, usuario_atual

ROTAS_LIVRES_TROCA_SENHA = ("/api/auth/",)


def create_app(overrides=None):
    static_dir = os.environ.get("STATIC_DIR") or os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "static"))
    app = Flask(__name__, static_folder=None)
    app.config.from_object(Config)
    if overrides:
        app.config.update(overrides)
        if "DATA_DIR" in overrides:
            app.config["DATABASE_PATH"] = overrides.get("DATABASE_PATH") or os.path.join(overrides["DATA_DIR"], "talentos.db")
            app.config["UPLOAD_DIR"] = os.path.join(overrides["DATA_DIR"], "cvs")
    app.config["MAX_CONTENT_LENGTH"] = (max(app.config["MAX_CV_MB"], app.config["MAX_ZIP_MB"]) + 1) * 1024 * 1024
    ensure_secret(app.config)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    init_db(app)
    _bootstrap_admin(app)
    app.teardown_appcontext(close_db)

    from .routes import admin, auth, candidato, publico, recrutamento
    for m in (auth, publico, candidato, recrutamento, admin):
        app.register_blueprint(m.bp)

    @app.before_request
    def protecoes():
        if not request.path.startswith("/api/"):
            return None
        # CSRF: toda requisição que altera estado precisa do cabeçalho customizado
        # (navegadores não o enviam em formulários/links de outros sites)
        if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("X-Requested-With") != "talentos":
            return erro("Requisição inválida.", 400)
        u = usuario_atual()
        if u and u["trocar_senha"] and not request.path.startswith(ROTAS_LIVRES_TROCA_SENHA):
            return erro("Defina uma nova senha para continuar.", 403, codigo="trocar_senha")
        return None

    @app.after_request
    def cabecalhos(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        resp.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        resp.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; "
            "object-src 'self'; frame-src 'self'")
        if request.path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.errorhandler(413)
    def muito_grande(_e):
        return erro(f"Arquivo muito grande (PDF até {app.config['MAX_CV_MB']} MB, ZIP até {app.config['MAX_ZIP_MB']} MB).", 413)

    @app.errorhandler(404)
    def nao_encontrado(_e):
        if request.path.startswith("/api/"):
            return erro("Não encontrado.", 404)
        return _spa(request.path.strip("/"))

    @app.errorhandler(500)
    def erro_interno(_e):
        return erro("Erro interno. Tente novamente em instantes.", 500)

    @app.get("/api/saude")
    def saude():
        return jsonify({"ok": True, "hora": agora()})

    def _spa(caminho=""):
        index = os.path.join(static_dir, "index.html")
        if not os.path.exists(index):
            return "Frontend não compilado. Rode `npm run build` em /frontend.", 503
        with open(index, encoding="utf-8") as fh:
            html = fh.read()
        meta = _meta_compartilhamento(caminho)
        if "<title>" in meta:
            html = re.sub(r"<title>.*?</title>", "", html, count=1, flags=re.S)
        html = html.replace("</head>", meta + "</head>", 1)
        resp = app.response_class(html, mimetype="text/html")
        resp.headers["Cache-Control"] = "no-cache"
        return resp

    def _meta_compartilhamento(caminho):
        """Open Graph para o link da vaga aparecer com título e imagem no WhatsApp, Facebook, LinkedIn etc."""
        from html import escape
        from .db import connect
        url = app.config["PUBLIC_URL"]
        titulo = "Banco de Talentos · Shopping Carpina"
        descricao = "Vagas abertas nas lojas do Shopping Carpina. Cadastre seu currículo e candidate-se."
        m = re.fullmatch(r"vagas/(\d+)", caminho or "")
        if m:
            con = connect(app.config["DATABASE_PATH"])
            try:
                v = con.execute("""SELECT v.titulo, v.descricao, v.confidencial, v.status, v.pcd, l.nome AS loja
                                   FROM vagas v LEFT JOIN lojas l ON l.id = v.loja_id WHERE v.id = ?""",
                                (int(m.group(1)),)).fetchone()
            finally:
                con.close()
            if v and v["status"] != "encerrada":
                loja = "Shopping Carpina" if v["confidencial"] or not v["loja"] else v["loja"]
                titulo = f"Vaga{' PcD' if v['pcd'] else ''}: {v['titulo']} · {loja}"
                descricao = (" ".join((v["descricao"] or "").split())[:180] or
                             f"Candidate-se à vaga de {v['titulo']} no Shopping Carpina.")
        tags = {
            "og:type": "website", "og:site_name": "Banco de Talentos · Shopping Carpina", "og:title": titulo,
            "og:description": descricao, "og:url": f"{url}/{caminho}".rstrip("/"), "og:image": f"{url}/og-image.png",
            "og:image:width": "1200", "og:image:height": "630", "og:locale": "pt_BR",
        }
        out = "".join(f'<meta property="{k}" content="{escape(str(val))}" />' for k, val in tags.items())
        out += ('<meta name="twitter:card" content="summary_large_image" />'
                f'<meta name="description" content="{escape(descricao)}" />')
        if m:
            out = out + f"<title>{escape(titulo)}</title>"
        return out

    @app.get("/", defaults={"caminho": ""})
    @app.get("/<path:caminho>")
    def frontend(caminho):
        if caminho.startswith("api/"):
            return erro("Não encontrado.", 404)
        arquivo = os.path.join(static_dir, caminho)
        if caminho and os.path.isfile(arquivo) and os.path.realpath(arquivo).startswith(os.path.realpath(static_dir)):
            resp = send_from_directory(static_dir, caminho)
            if caminho.startswith("assets/"):
                resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
            return resp
        return _spa(caminho.strip("/"))

    return app


def _bootstrap_admin(app):
    email, senha = app.config.get("ADMIN_EMAIL"), app.config.get("ADMIN_PASSWORD")
    conn = connect(app.config["DATABASE_PATH"])
    try:
        existe = conn.execute("SELECT COUNT(*) FROM users WHERE role = 'admin'").fetchone()[0]
        if existe:
            return
        if not email or not senha:
            logging.getLogger("talentos").warning(
                "Nenhum administrador cadastrado. Defina ADMIN_EMAIL e ADMIN_PASSWORD para criar o primeiro acesso.")
            return
        conn.execute("""INSERT INTO users (email, nome, senha_hash, role, email_verificado, created_at)
                        VALUES (?,?,?,?,0,?)""",
                     (email.strip().lower(), app.config["ADMIN_NOME"], hash_senha(senha), "admin", agora()))
        conn.commit()
        logging.getLogger("talentos").info("Administrador inicial criado: %s", email)
    finally:
        conn.close()
