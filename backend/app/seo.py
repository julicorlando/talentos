"""Divulgação das vagas nas buscas de emprego.

- Google (vagas de emprego / Google for Jobs): dados estruturados JobPosting em cada vaga + aviso
  imediato pela Indexing API do Google quando uma vaga abre, muda ou sai do ar (opcional: precisa de
  uma conta de serviço do Google Cloud ligada ao Search Console — GOOGLE_INDEXING_JSON).
- Bing, Yandex, Seznam, Naver (protocolo IndexNow): aviso imediato, sem cadastro.
- Agregadores (Jooble, Talent.com, Careerjet, Indeed ao rastrear o site...): feed XML em /vagas.xml.
- Páginas com título/descrição voltados a "vagas de emprego em Carpina - PE e região".
"""
import base64
import json
import logging
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from html import escape

from flask import current_app

from .db import agora, connect, hoje_local

log = logging.getLogger("talentos.seo")

TIPOS_GOOGLE = {"clt": "FULL_TIME", "temporario": "TEMPORARY", "estagio": "INTERN", "aprendiz": "PART_TIME",
                "pj": "CONTRACTOR", "freelancer": "CONTRACTOR"}
ESCOLARIDADE_GOOGLE = {"medio": "high school", "tecnico": "professional certificate", "superior_incompleto": "high school",
                       "superior": "bachelor degree", "pos": "postgraduate degree"}
SQL_VAGA_SEO = """SELECT v.*, l.nome AS loja, a.nome AS area FROM vagas v LEFT JOIN lojas l ON l.id = v.loja_id
                  LEFT JOIN areas a ON a.id = v.area_id"""


def _cfg():
    return current_app.config


def local(cfg=None):
    cfg = cfg or _cfg()
    return f"{cfg['ENDERECO_CIDADE']} - {cfg['ENDERECO_UF']}"


def inscricoes_abertas(v):
    encerra = (v["encerra_em"] or "")[:10]
    return v["status"] == "aberta" and (not encerra or encerra >= hoje_local())


def nome_empresa(v):
    return "Shopping Carpina" if v["confidencial"] or not v["loja"] else v["loja"]


def salario_numero(texto):
    """'R$ 1.518,00' -> 1518.0 ; 'a combinar' -> None. Faixa '1.500 a 2.000' -> (1500, 2000)."""
    nums = re.findall(r"\d{1,3}(?:\.\d{3})+(?:,\d{2})?|\d+(?:,\d{2})?", texto or "")
    vals = []
    for n in nums:
        try:
            vals.append(float(n.replace(".", "").replace(",", ".")))
        except ValueError:
            pass
    vals = [v for v in vals if v >= 100]  # ignora "6x1", "44h" etc.
    if not vals:
        return None
    return (min(vals), max(vals)) if len(vals) > 1 else vals[0]


# ---------------------------------------------------------------- páginas (título, descrição, dados estruturados)
def regiao_texto(cfg, n=6):
    cidades = [cfg["ENDERECO_CIDADE"]] + [c for c in cfg.get("CIDADES_PROXIMAS", []) if c != cfg["ENDERECO_CIDADE"]][:n]
    return ", ".join(cidades[:-1]) + " e " + cidades[-1] if len(cidades) > 1 else cidades[0]


def job_posting(v, cfg, url):
    partes = [("", v["descricao"]), ("Requisitos", v["requisitos"]), ("Benefícios", v["beneficios"])]
    descricao = "".join(f"<p>{'<b>' + t + ':</b><br>' if t else ''}{escape((txt or '').strip())}</p>".replace("\n", "<br>")
                        for t, txt in partes if (txt or "").strip()) or f"<p>Vaga de {escape(v['titulo'])} no Shopping Carpina.</p>"
    if v["pcd"]:
        descricao += "<p>Vaga exclusiva ou afirmativa para pessoas com deficiência (PcD).</p>"
    endereco = {"@type": "PostalAddress", "addressLocality": cfg["ENDERECO_CIDADE"], "addressRegion": cfg["ENDERECO_UF"],
                "addressCountry": "BR"}
    if cfg.get("ENDERECO_RUA"):
        endereco["streetAddress"] = cfg["ENDERECO_RUA"]
    if cfg.get("ENDERECO_CEP"):
        endereco["postalCode"] = cfg["ENDERECO_CEP"]
    d = {
        "@context": "https://schema.org/", "@type": "JobPosting", "title": v["titulo"], "description": descricao,
        "datePosted": v["created_at"][:10], "employmentType": TIPOS_GOOGLE.get(v["tipo_contrato"] or "", "OTHER"),
        "hiringOrganization": {"@type": "Organization", "name": nome_empresa(v), "sameAs": url, "logo": f"{url}/logo.png"},
        "jobLocation": {"@type": "Place", "name": "Shopping Carpina", "address": endereco}, "directApply": True,
        "identifier": {"@type": "PropertyValue", "name": "Shopping Carpina", "value": str(v["id"])},
        "url": f"{url}/vagas/{v['id']}", "industry": "Comércio varejista / Shopping center",
    }
    encerra = (v["encerra_em"] or "")[:10]
    if encerra:
        d["validThrough"] = f"{encerra}T23:59:59-03:00"
    if v["quantidade"] and v["quantidade"] > 1:
        d["totalJobOpenings"] = v["quantidade"]
    if v["area"]:
        d["occupationalCategory"] = v["area"]
    if v["turno"]:
        from .servicos import TURNO_LABEL
        d["workHours"] = TURNO_LABEL.get(v["turno"], v["turno"])
    if v["beneficios"]:
        d["jobBenefits"] = " ".join(v["beneficios"].split())
    if ESCOLARIDADE_GOOGLE.get(v["escolaridade_min"] or ""):
        d["educationRequirements"] = {"@type": "EducationalOccupationalCredential",
                                      "credentialCategory": ESCOLARIDADE_GOOGLE[v["escolaridade_min"]]}
    elif v["escolaridade_min"] in ("", None, "fundamental_incompleto"):
        d["educationRequirements"] = "no requirements"
    sal = salario_numero(v["salario"])
    if sal:
        valor = ({"@type": "QuantitativeValue", "minValue": sal[0], "maxValue": sal[1], "unitText": "MONTH"}
                 if isinstance(sal, tuple) else {"@type": "QuantitativeValue", "value": sal, "unitText": "MONTH"})
        d["baseSalary"] = {"@type": "MonetaryAmount", "currency": "BRL", "value": valor}
    return d


def _ld(dados):
    js = json.dumps(dados, ensure_ascii=False).replace("</", "<\\/")
    return '<script type="application/ld+json">' + js + "</script>"


def meta_pagina(caminho):
    """Título, descrição, Open Graph e dados estruturados de cada página pública (renderizado no servidor)."""
    cfg = _cfg()
    url = cfg["PUBLIC_URL"]
    caminho = (caminho or "").strip("/")
    regiao = regiao_texto(cfg)
    titulo = f"Vagas de emprego em {local(cfg)} e região · Shopping Carpina"
    descricao = (f"Vagas de emprego nas lojas do Shopping Carpina, em {local(cfg)}. Para quem mora em {regiao}. "
                 "Cadastre seu currículo grátis e candidate-se.")
    extra, robots = "", ""
    v = None
    m = re.fullmatch(r"vagas/(\d+)", caminho)
    if m:
        con = connect(cfg["DATABASE_PATH"])
        try:
            v = con.execute(SQL_VAGA_SEO + " WHERE v.id = ?", (int(m.group(1)),)).fetchone()
        finally:
            con.close()
        if v and v["status"] != "encerrada":
            empresa = nome_empresa(v)
            titulo = f"Vaga{' PcD' if v['pcd'] else ''} de {v['titulo']} em {local(cfg)} · {empresa}"
            resumo = " ".join((v["descricao"] or "").split())[:150]
            descricao = (f"{resumo + ' — ' if resumo else ''}Vaga de {v['titulo']} no Shopping Carpina, {local(cfg)}. "
                         "Candidate-se grátis pelo Banco de Talentos.")
            if inscricoes_abertas(v):
                extra = _ld(job_posting(v, cfg, url))
            else:
                robots = "noindex"
        else:
            robots = "noindex"
    elif caminho in ("", "vagas"):
        if caminho == "vagas":
            titulo = f"Vagas abertas em {local(cfg)} · Banco de Talentos Shopping Carpina"
        extra = _ld({
            "@context": "https://schema.org", "@graph": [
                {"@type": "WebSite", "name": "Banco de Talentos · Shopping Carpina", "url": url, "inLanguage": "pt-BR"},
                {"@type": "ShoppingCenter", "name": "Shopping Carpina", "url": url, "logo": f"{url}/logo.png",
                 "address": {k: val for k, val in {
                     "@type": "PostalAddress", "streetAddress": cfg.get("ENDERECO_RUA"), "postalCode": cfg.get("ENDERECO_CEP"),
                     "addressLocality": cfg["ENDERECO_CIDADE"], "addressRegion": cfg["ENDERECO_UF"], "addressCountry": "BR"}.items() if val}},
            ]})
    elif caminho == "privacidade":
        titulo = "Política de privacidade · Banco de Talentos Shopping Carpina"
    else:
        robots = "noindex"  # login, cadastro, painéis, links de e-mail
    tags = {"og:type": "website", "og:site_name": "Banco de Talentos · Shopping Carpina", "og:title": titulo,
            "og:description": descricao, "og:url": f"{url}/{caminho}".rstrip("/"), "og:image": f"{url}/og-image.png",
            "og:image:width": "1200", "og:image:height": "630", "og:locale": "pt_BR"}
    out = f"<title>{escape(titulo)}</title>"
    out += f'<meta name="description" content="{escape(descricao)}" />'
    out += "".join(f'<meta property="{k}" content="{escape(str(val))}" />' for k, val in tags.items())
    out += '<meta name="twitter:card" content="summary_large_image" />'
    if robots:
        out += f'<meta name="robots" content="{robots}" />'
    else:
        out += f'<link rel="canonical" href="{escape(tags["og:url"] or url)}" />'
    out += f'<link rel="alternate" type="application/rss+xml" title="Vagas abertas no Shopping Carpina" href="{url}/vagas.rss" />'
    for nome, chave in (("google-site-verification", "GOOGLE_SITE_VERIFICATION"), ("msvalidate.01", "BING_SITE_VERIFICATION")):
        if cfg.get(chave):
            out += f'<meta name="{nome}" content="{escape(cfg[chave])}" />'
    return out + extra


# ---------------------------------------------------------------- feeds para agregadores
def vagas_abertas():
    from .rotinas import inscricoes_abertas_sql
    con = connect(_cfg()["DATABASE_PATH"])
    try:
        return con.execute(SQL_VAGA_SEO + f" WHERE {inscricoes_abertas_sql('v')} ORDER BY v.id DESC").fetchall()
    finally:
        con.close()


def _cdata(t):
    return "<![CDATA[" + (t or "").replace("]]>", "]]]]><![CDATA[>") + "]]>"


def _texto_vaga(v):
    partes = [v["descricao"], ("Requisitos: " + v["requisitos"]) if v["requisitos"] else "",
              ("Benefícios: " + v["beneficios"]) if v["beneficios"] else ""]
    return "\n\n".join(p.strip() for p in partes if p and p.strip()) or f"Vaga de {v['titulo']} no Shopping Carpina."


def feed_xml():
    """Formato aceito pelo Jooble e pela maioria dos agregadores (Talent.com, Careerjet, Adzuna...)."""
    from .servicos import CONTRATO_LABEL, TURNO_LABEL
    cfg = _cfg()
    url = cfg["PUBLIC_URL"]
    itens = []
    for v in vagas_abertas():
        html = "".join(f"<p>{escape(p)}</p>".replace("\n", "<br>") for p in _texto_vaga(v).split("\n\n"))
        campos = {
            "link": f"{url}/vagas/{v['id']}?o=agregador", "name": v["titulo"] + (" (PcD)" if v["pcd"] else ""),
            "region": f"{cfg['ENDERECO_CIDADE']}, {cfg['ENDERECO_UF']}", "description": html,
            "pubdate": f"{v['created_at'][8:10]}.{v['created_at'][5:7]}.{v['created_at'][:4]}",
            "updated": f"{v['updated_at'][8:10]}.{v['updated_at'][5:7]}.{v['updated_at'][:4]}",
            "salary": v["salario"] or "", "company": nome_empresa(v),
            "expire": (f"{v['encerra_em'][8:10]}.{v['encerra_em'][5:7]}.{v['encerra_em'][:4]}" if v["encerra_em"] else ""),
            "jobtype": CONTRATO_LABEL.get(v["tipo_contrato"] or "", ""), "schedule": TURNO_LABEL.get(v["turno"] or "", ""),
            "category": v["area"] or "", "country": "Brasil", "state": cfg["ENDERECO_UF"], "city": cfg["ENDERECO_CIDADE"],
            "postalcode": cfg.get("ENDERECO_CEP") or "", "address": cfg.get("ENDERECO_RUA") or "",
        }
        corpo = "".join(f"<{k}>{_cdata(str(val))}</{k}>" for k, val in campos.items() if val)
        itens.append(f'<job id="{v["id"]}">{corpo}</job>')
    return '<?xml version="1.0" encoding="UTF-8"?>\n<jobs>' + "".join(itens) + "</jobs>"


def feed_rss():
    cfg = _cfg()
    url = cfg["PUBLIC_URL"]
    from email.utils import format_datetime
    from datetime import datetime, timezone
    itens = []
    for v in vagas_abertas():
        data = datetime.strptime(v["created_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        itens.append(f"<item><title>{escape(v['titulo'])} · {escape(nome_empresa(v))}</title>"
                     f"<link>{url}/vagas/{v['id']}?o=rss</link><guid isPermaLink=\"false\">vaga-{v['id']}</guid>"
                     f"<pubDate>{format_datetime(data)}</pubDate><description>{_cdata(_texto_vaga(v))}</description></item>")
    return ('<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>'
            f"<title>Vagas abertas · Shopping Carpina ({escape(local(cfg))})</title><link>{url}/vagas</link>"
            f"<description>Vagas de emprego nas lojas do Shopping Carpina, {escape(local(cfg))}.</description>"
            f"<language>pt-br</language>{''.join(itens)}</channel></rss>")


# ---------------------------------------------------------------- avisos imediatos aos buscadores
def chave_indexnow(conn=None):
    from .db import get_db
    db = conn or get_db()
    r = db.execute("SELECT valor FROM configuracoes WHERE chave = 'indexnow_key'").fetchone()
    if r and r[0]:
        return r[0]
    k = secrets.token_hex(16)
    db.execute("INSERT OR REPLACE INTO configuracoes (chave, valor) VALUES ('indexnow_key', ?)", (k,))
    db.commit()
    return k


def _registrar(canal, url_vaga, acao, ok, resposta):
    from .db import x
    x("INSERT INTO buscadores_log (canal, url, acao, ok, resposta, created_at) VALUES (?,?,?,?,?,?)",
      (canal, url_vaga, acao, 1 if ok else 0, (resposta or "")[:500], agora()))


def _http(url, dados, headers, timeout=15):
    req = urllib.request.Request(url, data=json.dumps(dados).encode(), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(2000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read(2000).decode("utf-8", "replace")
    except Exception as e:  # noqa: BLE001
        return 0, str(e)


def _credenciais_google(cfg):
    bruto = (cfg.get("GOOGLE_INDEXING_JSON") or "").strip()
    if not bruto:
        return None
    if not bruto.startswith("{"):
        try:
            bruto = base64.b64decode(bruto).decode()
        except Exception:  # noqa: BLE001
            return None
    try:
        c = json.loads(bruto)
        return c if c.get("private_key") and c.get("client_email") else None
    except ValueError:
        return None


_token = {"valor": None, "expira": 0}


def _token_google(cred):
    import jwt
    if _token["valor"] and _token["expira"] > time.time() + 60:
        return _token["valor"]
    agora_ts = int(time.time())
    assertion = jwt.encode({"iss": cred["client_email"], "scope": "https://www.googleapis.com/auth/indexing",
                            "aud": "https://oauth2.googleapis.com/token", "iat": agora_ts, "exp": agora_ts + 3600},
                           cred["private_key"], algorithm="RS256")
    corpo = urllib.parse.urlencode({"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": assertion}).encode()
    req = urllib.request.Request("https://oauth2.googleapis.com/token", data=corpo, method="POST",
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=15) as r:
        d = json.loads(r.read())
    _token.update(valor=d["access_token"], expira=agora_ts + int(d.get("expires_in", 3600)))
    return _token["valor"]


def canais(cfg=None):
    cfg = cfg or _cfg()
    return {"indexnow": bool(cfg.get("INDEXNOW", True)), "google": bool(_credenciais_google(cfg))}


def notificar(vaga_id, removida=False):
    """Avisa Google (se configurado) e IndexNow de que a página da vaga mudou ou saiu do ar. Em segundo plano."""
    app = current_app._get_current_object()
    cfg = app.config
    url_vaga = f"{cfg['PUBLIC_URL']}/vagas/{vaga_id}"
    if cfg.get("TESTING"):
        app.extensions.setdefault("buscadores", []).append((url_vaga, removida))
        return
    if not cfg["PUBLIC_URL"].startswith("https://"):
        return
    ativos = canais(cfg)

    def tarefa():
        with app.app_context():
            if ativos["indexnow"]:
                host = cfg["PUBLIC_URL"].split("//", 1)[1].split("/")[0]
                chave = chave_indexnow()
                st, resp = _http("https://api.indexnow.org/indexnow",
                                 {"host": host, "key": chave, "keyLocation": f"{cfg['PUBLIC_URL']}/{chave}.txt", "urlList": [url_vaga]},
                                 {"Content-Type": "application/json; charset=utf-8"})
                _registrar("indexnow", url_vaga, "removida" if removida else "atualizada", st in (200, 202), f"HTTP {st} {resp}")
            if ativos["google"]:
                try:
                    token = _token_google(_credenciais_google(cfg))
                    st, resp = _http("https://indexing.googleapis.com/v3/urlNotifications:publish",
                                     {"url": url_vaga, "type": "URL_DELETED" if removida else "URL_UPDATED"},
                                     {"Content-Type": "application/json", "Authorization": f"Bearer {token}"})
                    _registrar("google", url_vaga, "removida" if removida else "atualizada", st == 200, f"HTTP {st} {resp}")
                except Exception as e:  # noqa: BLE001
                    _registrar("google", url_vaga, "removida" if removida else "atualizada", False, str(e))
    threading.Thread(target=tarefa, daemon=True).start()


def notificar_estado(vaga_id):
    """Decide entre 'atualizada' e 'removida' pelo estado atual da vaga."""
    con = connect(_cfg()["DATABASE_PATH"])
    try:
        v = con.execute("SELECT status, encerra_em FROM vagas WHERE id = ?", (vaga_id,)).fetchone()
    finally:
        con.close()
    notificar(vaga_id, removida=not v or not inscricoes_abertas(v))


def painel():
    from .db import q
    cfg = _cfg()
    url = cfg["PUBLIC_URL"]
    ultimos = q("SELECT canal, url, acao, ok, resposta, created_at FROM buscadores_log ORDER BY id DESC LIMIT 30")
    return {
        "url": url, "canais": canais(cfg), "vagas_publicadas": len(vagas_abertas()),
        "feeds": {"sitemap": f"{url}/sitemap.xml", "xml": f"{url}/vagas.xml", "rss": f"{url}/vagas.rss"},
        "verificacao": {"google": bool(cfg.get("GOOGLE_SITE_VERIFICATION")), "bing": bool(cfg.get("BING_SITE_VERIFICATION"))},
        "endereco": {"rua": cfg.get("ENDERECO_RUA"), "cep": cfg.get("ENDERECO_CEP"), "cidade": cfg["ENDERECO_CIDADE"],
                     "uf": cfg["ENDERECO_UF"]},
        "regiao": regiao_texto(cfg, 20),
        "google_conta": (_credenciais_google(cfg) or {}).get("client_email"),
        "ultimos": ultimos,
    }
