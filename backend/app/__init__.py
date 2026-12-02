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
                v = con.execute("""SELECT v.*, l.nome AS loja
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
            if v and v["status"] != "encerrada":
                out += _vaga_google(v, url, caminho)
            else:
                out += '<meta name="robots" content="noindex" />'
        return out

    def _vaga_google(v, url, caminho):
        """Dados estruturados JobPosting: a vaga aparece na busca de empregos do Google."""
        import json
        from html import escape
        from .db import hoje_local
        encerra = (v["encerra_em"] or "")[:10]
        if v["status"] != "aberta" or (encerra and encerra < hoje_local()):
            return '<meta name="robots" content="noindex" />'
        cfg = app.config
        loja = "Shopping Carpina" if v["confidencial"] or not v["loja"] else v["loja"]
        partes = [("", v["descricao"]), ("Requisitos", v["requisitos"]), ("Benefícios", v["beneficios"])]
        descricao = "".join(f"<p>{'<b>' + t + ':</b><br>' if t else ''}{escape((txt or '').strip())}</p>".replace("\n", "<br>")
                            for t, txt in partes if (txt or "").strip()) or f"<p>Vaga de {v['titulo']} no Shopping Carpina.</p>"
        tipos = {"clt": "FULL_TIME", "temporario": "TEMPORARY", "estagio": "INTERN", "aprendiz": "PART_TIME",
                 "pj": "CONTRACTOR", "freelancer": "CONTRACTOR"}
        endereco = {"@type": "PostalAddress", "addressLocality": cfg["ENDERECO_CIDADE"], "addressRegion": cfg["ENDERECO_UF"],
                    "addressCountry": "BR"}
        if cfg.get("ENDERECO_RUA"):
            endereco["streetAddress"] = cfg["ENDERECO_RUA"]
        if cfg.get("ENDERECO_CEP"):
            endereco["postalCode"] = cfg["ENDERECO_CEP"]
        dados = {
            "@context": "https://schema.org/", "@type": "JobPosting", "title": v["titulo"], "description": descricao,
            "datePosted": v["created_at"][:10], "employmentType": tipos.get(v["tipo_contrato"] or "", "OTHER"),
            "hiringOrganization": {"@type": "Organization", "name": loja, "sameAs": url, "logo": f"{url}/logo.png"},
            "jobLocation": {"@type": "Place", "address": endereco}, "directApply": True,
            "identifier": {"@type": "PropertyValue", "name": "Shopping Carpina", "value": str(v["id"])},
            "url": f"{url}/{caminho}",
        }
        if encerra:
            dados["validThrough"] = f"{encerra}T23:59:59-03:00"
        if v["quantidade"] and v["quantidade"] > 1:
            dados["totalJobOpenings"] = v["quantidade"]
        js = json.dumps(dados, ensure_ascii=False).replace("</", "<\\/")
        return f'<script type="application/ld+json">{js}</script>'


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
