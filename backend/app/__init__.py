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

    @app.get("/robots.txt")
    def robots():
        url = app.config["PUBLIC_URL"]
        txt = ("User-agent: *\nAllow: /$\nAllow: /vagas\nAllow: /privacidade\n"
               "Disallow: /api/\nDisallow: /admin\nDisallow: /painel\nDisallow: /interno\nDisallow: /candidato\n"
               "Disallow: /dados\nDisallow: /aviso\n"
               f"Sitemap: {url}/sitemap.xml\n")
        return app.response_class(txt, mimetype="text/plain")

    @app.get("/sitemap.xml")
    def sitemap():
        from html import escape
        from .db import connect
        from .rotinas import inscricoes_abertas_sql
        url = app.config["PUBLIC_URL"]
        con = connect(app.config["DATABASE_PATH"])
        try:
            vagas = con.execute(f"SELECT id, updated_at FROM vagas v WHERE {inscricoes_abertas_sql('v')} ORDER BY id DESC").fetchall()
        finally:
            con.close()
        linhas = [f"<url><loc>{url}/</loc><changefreq>daily</changefreq></url>",
                  f"<url><loc>{url}/vagas</loc><changefreq>daily</changefreq></url>"]
        linhas += [f"<url><loc>{escape(f'{url}/vagas/{v[0]}')}</loc><lastmod>{v[1][:10]}</lastmod></url>" for v in vagas]
        xml = ('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
               + "".join(linhas) + "</urlset>")
        resp = app.response_class(xml, mimetype="application/xml")
        resp.headers["Cache-Control"] = "public, max-age=3600"
        return resp

    @app.get("/vagas.xml")
    def feed_vagas():
        from . import seo
        resp = app.response_class(seo.feed_xml(), mimetype="application/xml")
        resp.headers["Cache-Control"] = "public, max-age=900"
        return resp

    @app.get("/vagas.rss")
    def rss_vagas():
        from . import seo
        resp = app.response_class(seo.feed_rss(), mimetype="application/rss+xml")
        resp.headers["Cache-Control"] = "public, max-age=900"
        return resp

    @app.get("/<string:arquivo>.txt")
    def chave_indexnow(arquivo):
        """Arquivo de verificação do IndexNow (Bing e outros buscadores)."""
        from . import seo
        from .db import connect
        con = connect(app.config["DATABASE_PATH"])
        try:
            chave = seo.chave_indexnow(con)
        finally:
            con.close()
        if arquivo != chave:
            return "Não encontrado", 404
        return app.response_class(chave, mimetype="text/plain")

    @app.get("/api/saude")
    def saude():
        return jsonify({"ok": True, "hora": agora()})

    def _spa(caminho=""):
        index = os.path.join(static_dir, "index.html")
        if not os.path.exists(index):
            return "Frontend não compilado. Rode `npm run build` em /frontend.", 503
        with open(index, encoding="utf-8") as fh:
            html = fh.read()
        from . import seo
        html = re.sub(r"<title>.*?</title>", "", html, count=1, flags=re.S)
        html = re.sub(r'<meta name="description"[^>]*>', "", html, count=1)
        html = html.replace("</head>", seo.meta_pagina(caminho) + "</head>", 1)
        resp = app.response_class(html, mimetype="text/html")
        resp.headers["Cache-Control"] = "no-cache"
        return resp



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

    from . import rotinas
    rotinas.iniciar(app)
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
