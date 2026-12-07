import re
import tempfile

import pytest

from app import create_app

H = {"X-Requested-With": "talentos"}


@pytest.fixture()
def app():
    return create_app({"DATA_DIR": tempfile.mkdtemp(), "TESTING": True, "COOKIE_SECURE": False,
                       "ADMIN_EMAIL": "admin@shoppingcarpina.com.br", "ADMIN_PASSWORD": "Admin12345"})


def ultimo_codigo(app, email):
    msgs = [m for m in app.extensions.get("outbox", []) if m["para"] == email]
    return re.search(r"Código: (\d{6})", msgs[-1]["texto"]).group(1)


def senha_prov(app, email):
    msgs = [m for m in app.extensions.get("outbox", []) if m["para"] == email and "provisória" in m["texto"]]
    return re.search(r"Senha provisória: (\S+)", msgs[-1]["texto"]).group(1)


def entrar(app, client, email, senha):
    r = client.post("/api/auth/login", json={"email": email, "senha": senha}, headers=H)
    assert r.status_code == 200, r.json
    if "usuario" in r.json:  # equipe: sem MFA
        return r.json["usuario"]
    r = client.post("/api/auth/verificar", json={"desafio": r.json["desafio"], "codigo": ultimo_codigo(app, email)},
                    headers=H)
    assert r.status_code == 200, r.json
    return r.json["usuario"]


def test_csrf(app):
    c = app.test_client()
    assert c.post("/api/auth/login", json={}).status_code == 400


def test_fluxo_completo(app):
    adm = app.test_client()
    u = entrar(app, adm, "admin@shoppingcarpina.com.br", "Admin12345")
    assert u["role"] == "admin"
    areas = adm.get("/api/publico/opcoes").json["areas"]
    vendas = next(a for a in areas if a["nome"].startswith("Vendas"))
    caixa = next(a for a in areas if a["nome"].startswith("Caixa"))

    loja = adm.post("/api/admin/lojas", json={"nome": "Loja Exemplo", "segmento": "Moda"}, headers=H).json
    loja2 = adm.post("/api/admin/lojas", json={"nome": "Outra Loja"}, headers=H).json
    vaga = adm.post("/api/recrutamento/vagas", headers=H, json={
        "titulo": "Vendedor(a)", "loja_id": loja["id"], "area_id": vendas["id"], "turno": "tarde",
        "escolaridade_min": "medio", "palavras_chave": "vendas, atendimento, excel"}).json
    vaga2 = adm.post("/api/recrutamento/vagas", headers=H, json={
        "titulo": "Caixa", "loja_id": loja2["id"], "area_id": caixa["id"]}).json

    # Lojista
    r = adm.post("/api/admin/usuarios", headers=H, json={"nome": "Lojista Um", "email": "loja@ex.com",
                                                         "role": "lojista", "loja_id": loja["id"],
                                                         "ver_banco": True, "area_ids": [vendas["id"]]})
    assert r.status_code == 200, r.json

    # Candidato: cadastro + verificação de e-mail
    cand = app.test_client()
    r = cand.post("/api/auth/cadastro", headers=H, json={"nome": "Maria Silva", "email": "maria@ex.com",
                                                         "senha": "senha123", "consentimento": True})
    assert r.status_code == 200, r.json
    assert cand.post("/api/auth/verificar", headers=H,
                     json={"desafio": r.json["desafio"], "codigo": "000000"}).status_code == 400
    r = cand.post("/api/auth/verificar", headers=H,
                  json={"desafio": r.json["desafio"], "codigo": ultimo_codigo(app, "maria@ex.com")})
    assert r.status_code == 200

    # Perfil incompleto bloqueia candidatura
    r = cand.post(f"/api/candidato/vagas/{vaga['id']}/candidatar", headers=H)
    assert r.status_code == 400 and r.json["codigo"] == "perfil_incompleto"

    r = cand.put("/api/candidato/perfil", headers=H, json={
        "telefone": "81999990000", "cidade": "Carpina", "escolaridade": "superior", "turnos": ["tarde", "manha"],
        "habilidades": "Atendimento ao cliente, Excel, vendas consultivas", "area_ids": [vendas["id"]],
        "disponibilidade_imediata": True, "pcd": True})
    assert r.status_code == 200 and r.json["completude"] > 50

    # CV: rejeita não-PDF, aceita PDF
    import io
    r = cand.post("/api/candidato/cv", headers=H, data={"arquivo": (io.BytesIO(b"oi"), "cv.txt")},
                  content_type="multipart/form-data")
    assert r.status_code == 400
    r = cand.post("/api/candidato/cv", headers=H, data={"arquivo": (io.BytesIO(b"%PDF-1.4 teste"), "cv.pdf")},
                  content_type="multipart/form-data")
    assert r.status_code == 200 and r.json["tem_cv"]

    r = cand.post(f"/api/candidato/vagas/{vaga['id']}/candidatar", headers=H)
    assert r.status_code == 200, r.json
    assert cand.get("/api/candidato/candidaturas").json[0]["status"] == "recebida"
    # candidato não acessa área do lojista
    assert cand.get("/api/recrutamento/banco").status_code == 403

    # Lojista: primeiro acesso exige troca de senha
    loj = app.test_client()
    u = entrar(app, loj, "loja@ex.com", senha_prov(app, "loja@ex.com"))
    assert u["trocar_senha"]
    assert loj.get("/api/recrutamento/vagas").status_code == 403
    r = loj.post("/api/auth/trocar-senha", headers=H,
                 json={"senha_atual": senha_prov(app, "loja@ex.com"), "nova_senha": "NovaSenha9"})
    assert r.status_code == 200, r.json

    vagas = loj.get("/api/recrutamento/vagas").json
    assert [v["id"] for v in vagas] == [vaga["id"]]          # só da própria loja
    assert loj.get(f"/api/recrutamento/vagas/{vaga2['id']}/candidatos").status_code == 404
    lista = loj.get(f"/api/recrutamento/vagas/{vaga['id']}/candidatos").json["candidatos"]
    assert lista[0]["nome"] == "Maria Silva" and lista[0]["score"] == 100, lista[0]

    banco = loj.get("/api/recrutamento/banco?q=excel").json
    assert banco["total"] == 1
    assert loj.get(f"/api/recrutamento/banco?area={caixa['id']}").json["total"] == 0  # área não permitida
    cid = lista[0]["id"]
    assert loj.get(f"/api/recrutamento/candidatos/{cid}/cv").status_code == 200
    r = loj.put(f"/api/recrutamento/candidaturas/{lista[0]['candidatura_id']}", headers=H,
                json={"status": "entrevista", "notificar": True})
    assert r.status_code == 200
    assert cand.get("/api/candidato/candidaturas").json[0]["status"] == "entrevista"

    # lojista sem permissão de publicar
    assert loj.post("/api/recrutamento/vagas", headers=H, json={"titulo": "X"}).status_code == 403

    # Auditoria registra acessos ao CV
    aud = adm.get("/api/admin/auditoria").json["itens"]
    assert any(a["acao"] == "baixou_cv" for a in aud)
    assert adm.get("/api/admin/painel").json["candidaturas"] == 1

    # Recuperação de senha
    anon = app.test_client()
    r = anon.post("/api/auth/esqueci", headers=H, json={"email": "maria@ex.com"})
    r = anon.post("/api/auth/redefinir", headers=H, json={"desafio": r.json["desafio"],
                                                          "codigo": ultimo_codigo(app, "maria@ex.com"),
                                                          "nova_senha": "outra456"})
    assert r.status_code == 200
    # sessão antiga invalidada
    assert cand.get("/api/candidato/perfil").status_code == 401
    entrar(app, cand, "maria@ex.com", "outra456")

    # e-mail inexistente não revela nada
    r = anon.post("/api/auth/esqueci", headers=H, json={"email": "naoexiste@ex.com"})
    assert r.status_code == 200 and "desafio" in r.json

    # setores internos já vêm cadastrados
    setores = [l["nome"] for l in adm.get("/api/admin/lojas").json if l["tipo"] == "setor"]
    assert setores == sorted(["Administrativo", "Comercial", "Estacionamento", "Marketing"]) or set(setores) == {"Administrativo", "Comercial", "Estacionamento", "Marketing"}

    # vaga PcD: filtro público e bônus na triagem
    vp = adm.post("/api/recrutamento/vagas", headers=H, json={"titulo": "Auxiliar PcD", "pcd": True}).json
    assert vp["pcd"] is True
    assert [v["id"] for v in adm.get("/api/publico/vagas?pcd=1").json] == [vp["id"]]

    # LGPD: exclusão da conta
    assert cand.post("/api/candidato/excluir-conta", headers=H, json={"senha": "outra456"}).status_code == 200
    assert adm.get("/api/recrutamento/banco").json["total"] == 0


def test_bloqueio_login(app):
    c = app.test_client()
    for _ in range(5):
        c.post("/api/auth/login", headers=H, json={"email": "admin@shoppingcarpina.com.br", "senha": "errada"})
    r = c.post("/api/auth/login", headers=H, json={"email": "admin@shoppingcarpina.com.br", "senha": "Admin12345"})
    assert r.status_code == 423


def pdf_cv(texto):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    import io
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    y = 800
    for linha in texto.strip().splitlines():
        c.drawString(50, y, linha.strip())
        y -= 16
    c.save()
    return buf.getvalue()


CV = """
JOSE CARLOS DA SILVA
Rua das Flores, 10 - Centro - Carpina/PE
Telefone: (81) 99876-5432  E-mail: jose.carlos@email.com
Escolaridade: Ensino Medio Completo (2015)
Experiencia profissional
Loja Bom Preco - Operador de caixa - 2016 a 2019
Atendimento ao cliente, fechamento de caixa, sangria, troco e PDV.
Mercadinho Central - Repositor de estoque - 2019 - 2023
Controle de estoque, inventario, recebimento de mercadorias.
Cursos: Pacote Office, Excel basico. CNH categoria B.
"""


def test_analise_e_importacao(app):
    from app.analise_cv import analisar, extrair_texto
    pdf = pdf_cv(CV)
    a = analisar(extrair_texto(pdf))
    assert a["tem_texto"] and a["email"] == "jose.carlos@email.com"
    assert a["nome"] == "Jose Carlos da Silva", a["nome"]
    assert a["cidade"] == "Carpina" and a["escolaridade"] == "medio"
    assert "Caixa / Operador(a)" in a["areas"] and "Estoque / Logística" in a["areas"]
    assert "excel" in a["habilidades"] and a["anos_experiencia"] >= 6

    adm = app.test_client()
    entrar(app, adm, "admin@shoppingcarpina.com.br", "Admin12345")
    areas = {x["nome"]: x["id"] for x in adm.get("/api/publico/opcoes").json["areas"]}
    setor = next(l for l in adm.get("/api/admin/lojas").json if l["nome"] == "Marketing")
    vaga = adm.post("/api/recrutamento/vagas", headers=H, json={
        "titulo": "Operador(a) de caixa", "loja_id": setor["id"], "area_id": areas["Caixa / Operador(a)"], "escolaridade_min": "medio",
        "palavras_chave": "caixa, sangria, pdv"}).json

    # usuário de setor interno (sem MFA, acesso ao banco)
    adm.post("/api/admin/usuarios", headers=H, json={"nome": "Ana Marketing", "email": "mkt@ex.com", "role": "interno",
                                                     "loja_id": setor["id"], "ver_banco": True})
    mkt = app.test_client()
    import re as _re
    senha = _re.search(r"Senha provisória: (\S+)", [m for m in app.extensions["outbox"] if m["para"] == "mkt@ex.com"][-1]["texto"]).group(1)
    u = entrar(app, mkt, "mkt@ex.com", senha)
    assert u["role"] == "interno" and u["loja_tipo"] == "setor"
    mkt.post("/api/auth/trocar-senha", headers=H, json={"senha_atual": senha, "nova_senha": "Marketing123"})

    import io
    r = mkt.post("/api/recrutamento/importar", headers=H, content_type="multipart/form-data",
                 data={"arquivo": (io.BytesIO(pdf), "Curriculo_Jose.pdf")})
    assert r.status_code == 200, r.json
    assert r.json["status"] == "criado" and r.json["nome"] == "Jose Carlos da Silva"
    assert r.json["cidade"] == "Carpina" and "Caixa / Operador(a)" in r.json["areas"]
    # reimportar o mesmo e-mail atualiza
    r = mkt.post("/api/recrutamento/importar", headers=H, content_type="multipart/form-data",
                 data={"arquivo": (io.BytesIO(pdf), "cv.pdf")})
    assert r.json["status"] == "atualizado"
    # aparece no banco e a triagem usa o PDF
    b = mkt.get(f"/api/recrutamento/banco?vaga_id={vaga['id']}").json
    assert b["total"] == 1 and b["itens"][0]["importado"]
    assert b["itens"][0]["score"] >= 70, b["itens"][0]
    assert mkt.get("/api/recrutamento/banco?q=sangria").json["total"] == 1   # busca no texto do PDF
    # lojista não importa
    assert app.test_client().post("/api/recrutamento/importar", headers=H).status_code == 401

    # o candidato pode assumir o perfil importado ao se cadastrar
    c = app.test_client()
    r = c.post("/api/auth/cadastro", headers=H, json={"nome": "José Carlos da Silva", "email": "jose.carlos@email.com",
                                                      "senha": "senha123", "consentimento": True})
    assert r.status_code == 200
    r = c.post("/api/auth/verificar", headers=H, json={"desafio": r.json["desafio"],
                                                       "codigo": ultimo_codigo(app, "jose.carlos@email.com")})
    perfil = c.get("/api/candidato/perfil").json
    assert perfil["tem_cv"] and perfil["cidade"] == "Carpina" and not perfil["importado"]


def test_pdf_escaneado():
    from app.analise_cv import analisar
    assert analisar("")["tem_texto"] is False


def test_migracao_banco_antigo(tmp_path):
    import sqlite3
    from app import create_app
    from app.db import SCHEMA
    antigo = SCHEMA.replace("'admin','lojista','interno','candidato'", "'admin','lojista','candidato'") \
        .replace("    tipo TEXT NOT NULL DEFAULT 'loja',\n", "") \
        .replace("    cv_texto TEXT,\n    cv_analise TEXT,\n    origem TEXT NOT NULL DEFAULT 'cadastro',\n    importado_por INTEGER,\n", "")
    con = sqlite3.connect(tmp_path / "talentos.db")
    con.executescript(antigo)
    con.execute("INSERT INTO users (email, nome, senha_hash, role, created_at) VALUES ('a@b.c','A','x','candidato','2026-01-01T00:00:00Z')")
    con.commit(); con.close()
    app = create_app({"DATA_DIR": str(tmp_path), "TESTING": True})
    con = sqlite3.connect(tmp_path / "talentos.db")
    assert "'interno'" in con.execute("SELECT sql FROM sqlite_master WHERE name='users'").fetchone()[0]
    assert con.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1
    assert "origem" in {r[1] for r in con.execute("PRAGMA table_info(candidatos)")}


def test_zip_e_compartilhamento(app, tmp_path):
    import io, zipfile
    adm = app.test_client()
    entrar(app, adm, "admin@shoppingcarpina.com.br", "Admin12345")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("curriculos/jose.pdf", pdf_cv(CV))
        z.writestr("curriculos/maria.pdf", pdf_cv("MARIA SOUZA LIMA\nPaudalho | maria.souza@ex.com | (81) 98888-1111\n"
                                                  "Ensino medio completo. Experiencia em vendas e atendimento ao cliente 2020 - 2023.\n"
                                                  "Instagram, Canva e redes sociais para lojas de roupas e calcados."))
        z.writestr("curriculos/foto.jpg", b"xx")
        z.writestr("__MACOSX/._jose.pdf", b"xx")
        z.writestr("falso.pdf", b"nao e pdf")
    r = adm.post("/api/recrutamento/importar-zip", headers=H, content_type="multipart/form-data",
                 data={"arquivo": (io.BytesIO(buf.getvalue()), "lote.zip")})
    assert r.status_code == 200, r.json
    assert r.json["resumo"] == {"criado": 2, "atualizado": 0, "ja_cadastrado": 0, "ignorado": 1, "erro": 1}, r.json["resumo"]
    # perfil importado não consegue logar (sem senha)
    assert app.test_client().post("/api/auth/login", headers=H, json={"email": "maria.souza@ex.com", "senha": "!"}).status_code == 401
    # zip inválido
    r = adm.post("/api/recrutamento/importar-zip", headers=H, content_type="multipart/form-data",
                 data={"arquivo": (io.BytesIO(b"nada"), "x.zip")})
    assert r.status_code == 400

    # Open Graph da vaga
    import os
    static = tmp_path / "static"; static.mkdir()
    (static / "index.html").write_text("<html><head><title>X</title></head><body></body></html>")
    app2 = create_app({"DATA_DIR": app.config["DATA_DIR"], "TESTING": True})
    os.environ.pop("STATIC_DIR", None)
    v = adm.post("/api/recrutamento/vagas", headers=H, json={"titulo": "Vendedor(a)", "descricao": "Atendimento & vendas"}).json
    os.environ["STATIC_DIR"] = str(static)
    app3 = create_app({"DATA_DIR": app.config["DATA_DIR"], "TESTING": True})
    os.environ.pop("STATIC_DIR")
    html = app3.test_client().get(f"/vagas/{v['id']}").get_data(as_text=True)
    assert 'og:title" content="Vaga de Vendedor(a) em Carpina - PE · Shopping Carpina"' in html and "<title>X</title>" not in html
    assert "Atendimento &amp; vendas" in html


def test_teste_smtp(app):
    adm = app.test_client()
    entrar(app, adm, "admin@shoppingcarpina.com.br", "Admin12345")
    assert adm.get("/api/admin/email").json["destino"] == "admin@shoppingcarpina.com.br"
    r = adm.post("/api/admin/email/testar", headers=H, json={"host": "host-que-nao-existe.invalid", "porta": "465", "seguranca": "ssl"})
    assert r.json["ok"] is False and r.json["etapas"][0]["etapa"] == "DNS"


def test_disponibilizar_cv(app):
    import io
    adm = app.test_client()
    entrar(app, adm, "admin@shoppingcarpina.com.br", "Admin12345")
    r = adm.post("/api/recrutamento/importar", headers=H, content_type="multipart/form-data",
                 data={"arquivo": (io.BytesIO(pdf_cv(CV)), "jose.pdf")})
    cid = r.json["candidato_id"]
    loja = adm.post("/api/admin/lojas", headers=H, json={"nome": "Loja X"}).json
    u = adm.post("/api/admin/usuarios", headers=H, json={"nome": "Lojista X", "email": "lx@ex.com", "role": "lojista",
                                                         "loja_id": loja["id"]}).json  # sem acesso ao banco
    loj = app.test_client()
    entrar(app, loj, "lx@ex.com", u["senha_provisoria"])
    loj.post("/api/auth/trocar-senha", headers=H, json={"senha_atual": u["senha_provisoria"], "nova_senha": "Lojista123"})
    assert loj.get(f"/api/recrutamento/candidatos/{cid}").status_code == 404
    r = adm.post(f"/api/recrutamento/candidatos/{cid}/indicacoes", headers=H, json={"user_ids": [u["id"]], "mensagem": "Ótimo perfil para caixa"})
    assert r.status_code == 200
    assert any("disponibilizou" in m["texto"] for m in app.extensions["outbox"] if m["para"] == "lx@ex.com")
    assert loj.get("/api/auth/eu").json["usuario"]["indicados_novos"] == 1
    ind = loj.get("/api/recrutamento/indicados").json
    assert ind[0]["id"] == cid and ind[0]["mensagem"] == "Ótimo perfil para caixa"
    assert loj.get(f"/api/recrutamento/candidatos/{cid}").status_code == 200
    assert loj.get(f"/api/recrutamento/candidatos/{cid}/cv").status_code == 200
    assert loj.get("/api/auth/eu").json["usuario"]["indicados_novos"] == 0
    lst = adm.get(f"/api/recrutamento/candidatos/{cid}/indicacoes").json
    assert lst[0]["visto_em"]
    adm.delete(f"/api/recrutamento/indicacoes/{lst[0]['id']}", headers=H)
    assert loj.get(f"/api/recrutamento/candidatos/{cid}").status_code == 404


def _candidato(app, email, nome, areas, cidade="Carpina"):
    c = app.test_client()
    r = c.post("/api/auth/cadastro", headers=H, json={"nome": nome, "email": email, "senha": "senha123", "consentimento": True})
    c.post("/api/auth/verificar", headers=H, json={"desafio": r.json["desafio"], "codigo": ultimo_codigo(app, email)})
    c.put("/api/candidato/perfil", headers=H, json={"telefone": "81999990000", "cidade": cidade, "escolaridade": "medio",
                                                    "area_ids": areas, "habilidades": "caixa, atendimento"})
    return c


def test_aviso_curriculo_desatualizado(app):
    from app.db import connect
    adm = app.test_client()
    entrar(app, adm, "admin@shoppingcarpina.com.br", "Admin12345")
    areas = {x["nome"]: x["id"] for x in adm.get("/api/publico/opcoes").json["areas"]}
    caixa = areas["Caixa / Operador(a)"]
    velho = _candidato(app, "velho@ex.com", "Carlos Antigo", [caixa])
    _candidato(app, "novo@ex.com", "Bia Recente", [caixa])
    _candidato(app, "outro@ex.com", "Outra Área", [areas["Tecnologia"]])
    sair = _candidato(app, "sair@ex.com", "Sem Aviso", [caixa])
    con = connect(app.config["DATABASE_PATH"])
    con.execute("UPDATE candidatos SET updated_at = '2025-01-01T00:00:00Z' WHERE user_id IN "
                "(SELECT id FROM users WHERE email IN ('velho@ex.com','outro@ex.com','sair@ex.com'))")
    con.commit(); con.close()
    sair.put("/api/candidato/perfil", headers=H, json={"receber_avisos": False})
    con = connect(app.config["DATABASE_PATH"])
    con.execute("UPDATE candidatos SET updated_at = '2025-01-01T00:00:00Z' WHERE user_id = (SELECT id FROM users WHERE email='sair@ex.com')")
    con.commit(); con.close()

    cfg = adm.put("/api/admin/avisos", headers=H, json={"ativo": True, "meses": 6, "intervalo_dias": 30, "score_min": 50}).json
    assert cfg["desatualizados"] == 2  # velho e outro (sair pediu para não receber)
    v = adm.post("/api/recrutamento/vagas", headers=H, json={"titulo": "Operador de caixa", "area_id": caixa}).json
    assert v["avisos_enviados"] == 1
    avisos = [m for m in app.extensions["outbox"] if m["assunto"].startswith("Nova vaga")]
    assert [m["para"] for m in avisos] == ["velho@ex.com"]
    # não repete dentro do intervalo
    v2 = adm.post("/api/recrutamento/vagas", headers=H, json={"titulo": "Caixa 2", "area_id": caixa}).json
    assert v2["avisos_enviados"] == 0
    # link "meu currículo continua atual" e descadastro
    import re as _re
    token = _re.search(r"t=([\w\-.]+)", avisos[0]["texto"]).group(1)
    anon = app.test_client()
    assert anon.post("/api/publico/aviso", headers=H, json={"acao": "confirmar", "t": token}).json["ok"]
    assert anon.post("/api/publico/aviso", headers=H, json={"acao": "sair", "t": token}).json["ok"]
    assert anon.post("/api/publico/aviso", headers=H, json={"acao": "sair", "t": "x"}).status_code == 400
    assert adm.get("/api/admin/avisos").json["desatualizados"] == 1


def test_analise_ia_mock(app, monkeypatch):
    import io
    from app import analise_ia
    app.config["ANTHROPIC_API_KEY"] = "teste"
    adm = app.test_client()
    entrar(app, adm, "admin@shoppingcarpina.com.br", "Admin12345")
    r = adm.post("/api/recrutamento/importar", headers=H, content_type="multipart/form-data",
                 data={"arquivo": (io.BytesIO(pdf_cv(CV)), "x.pdf")})
    uid = r.json["candidato_id"]
    monkeypatch.setattr(analise_ia, "_chamar", lambda cfg, prompt: {
        "nome": "José Carlos da Silva", "areas": ["Caixa / Operador(a)", "Área Inventada"], "setores_sugeridos": ["Estacionamento"],
        "escolaridade": "medio", "resumo_ia": "Operador de caixa experiente.", "pontos_fortes": ["Pontualidade"],
        "anos_experiencia": 7, "habilidades": ["caixa", "pdv"]})
    with app.app_context():
        analise_ia.processar(app, uid)
    c = adm.get(f"/api/recrutamento/candidatos/{uid}").json
    assert c["nome"] == "José Carlos da Silva" and c["cv_analise"]["metodo"] == "ia"
    assert c["cv_analise"]["areas"] == ["Caixa / Operador(a)"] and c["cv_analise"]["setores_sugeridos"] == ["Estacionamento"]
    assert adm.get("/api/recrutamento/banco?setor=Estacionamento").json["total"] == 1


def test_revisar_curriculos(app):
    import io
    from app.db import connect
    adm = app.test_client()
    entrar(app, adm, "admin@shoppingcarpina.com.br", "Admin12345")
    r = adm.post("/api/recrutamento/importar", headers=H, content_type="multipart/form-data",
                 data={"arquivo": (io.BytesIO(pdf_cv(CV)), "cv.pdf")})
    uid = r.json["candidato_id"]
    # simula dados antigos/errados vindos de uma análise anterior
    tec = next(a["id"] for a in adm.get("/api/publico/opcoes").json["areas"] if a["nome"] == "Tecnologia")
    con = connect(app.config["DATABASE_PATH"])
    con.execute("UPDATE users SET nome = 'Curriculo Jose' WHERE id = ?", (uid,))
    con.execute("UPDATE candidatos SET cidade = '', escolaridade = '' WHERE user_id = ?", (uid,))
    con.execute("DELETE FROM candidato_areas WHERE user_id = ?", (uid,))
    con.execute("INSERT INTO candidato_areas VALUES (?, ?)", (uid, tec))
    con.commit(); con.close()
    cand = _candidato(app, "proprio@ex.com", "Pessoa Cadastrada", [tec])
    cand.post("/api/candidato/cv", headers=H, content_type="multipart/form-data",
              data={"arquivo": (io.BytesIO(pdf_cv(CV.replace("jose.carlos@email.com", "proprio@ex.com"))), "meu.pdf")})

    r = adm.post("/api/recrutamento/revisar", headers=H, json={"escopo": "importados"}).json
    assert r["resumo"]["total"] == 1 and r["resumo"]["atualizado"] == 1 and r["resumo"]["nomes_corrigidos"] == 1
    m = r["itens"][0]["mudancas"]
    assert m["nome"]["depois"] == "Jose Carlos da Silva" and "Caixa / Operador(a)" in m["areas"]["depois"]
    assert "Tecnologia" not in m["areas"]["depois"]
    c = adm.get(f"/api/recrutamento/candidatos/{uid}").json
    assert c["cidade"] == "Carpina" and c["escolaridade"] == "medio"
    # perfil do próprio candidato não é sobrescrito
    r = adm.post("/api/recrutamento/revisar", headers=H, json={"escopo": "todos"}).json
    assert r["resumo"]["total"] == 2
    assert cand.get("/api/candidato/perfil").json["nome"] == "Pessoa Cadastrada"
    assert cand.get("/api/candidato/perfil").json["areas"] == ["Tecnologia"]



def test_visualizacoes_vaga(app):
    adm = app.test_client()
    entrar(app, adm, "admin@shoppingcarpina.com.br", "Admin12345")
    v = adm.post("/api/recrutamento/vagas", headers=H, json={"titulo": "Vendedor(a)"}).json
    nav = {"User-Agent": "Mozilla/5.0 Chrome/150", **H}
    anon = app.test_client()
    anon.post(f"/api/publico/vagas/{v['id']}/ver", headers=nav, json={"visitante": "a1", "origem": "whatsapp"})
    anon.post(f"/api/publico/vagas/{v['id']}/ver", headers=nav, json={"visitante": "a1", "origem": "whatsapp"})  # mesmo dia: conta 1
    anon.post(f"/api/publico/vagas/{v['id']}/ver", headers=nav, json={"visitante": "b2", "origem": "instagram"})
    anon.post(f"/api/publico/vagas/{v['id']}/ver", headers={"User-Agent": "WhatsApp/2.23", **H}, json={"visitante": "c3"})  # robô
    adm.post(f"/api/publico/vagas/{v['id']}/ver", headers=nav, json={"visitante": "adm"})  # equipe não conta
    st = adm.get(f"/api/recrutamento/vagas/{v['id']}/visualizacoes").json
    assert st["pessoas"] == 2 and st["visitas"] == 2
    assert {o["origem"]: o["pessoas"] for o in st["por_origem"]} == {"whatsapp": 1, "instagram": 1}
    lista = adm.get("/api/recrutamento/vagas").json
    assert next(x for x in lista if x["id"] == v["id"])["pessoas_viram"] == 2
    assert "pessoas_viram" not in anon.get(f"/api/publico/vagas/{v['id']}").json


def _espera_tarefa(adm, tid):
    import time
    for _ in range(100):
        t = adm.get(f"/api/admin/tarefas/{tid}").json
        if t["status"] != "executando":
            return t
        time.sleep(0.1)
    raise AssertionError("tarefa não terminou")


def test_compactacao(app):
    import io, os
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    from PIL import Image
    import numpy as np
    arr = (np.random.rand(1100, 900, 3) * 60 + 100).astype("uint8")
    Image.fromarray(arr).save("/tmp/_f.png")
    buf = io.BytesIO(); c = canvas.Canvas(buf, pagesize=A4)
    for i, l in enumerate(CV.strip().splitlines()):
        c.drawString(50, 800 - i * 16, l)
    c.drawImage("/tmp/_f.png", 50, 50, width=300, height=380); c.save()
    pdf = buf.getvalue()
    adm = app.test_client()
    entrar(app, adm, "admin@shoppingcarpina.com.br", "Admin12345")
    r = adm.post("/api/recrutamento/importar", headers=H, content_type="multipart/form-data",
                 data={"arquivo": (io.BytesIO(pdf), "foto.pdf")})
    assert r.status_code == 200, r.json
    pasta = app.config["UPLOAD_DIR"]
    salvo = [f for f in os.listdir(pasta) if f.endswith(".pdf")]
    assert os.path.getsize(os.path.join(pasta, salvo[0])) < len(pdf) / 3  # foi reduzido no upload
    # arquivo "antigo" grande sem compactar
    with open(os.path.join(pasta, "antigo.pdf"), "wb") as fh:
        fh.write(pdf)
    t = adm.post("/api/admin/armazenamento/compactar", headers=H).json
    t = _espera_tarefa(adm, t["tarefa"])
    assert t["status"] == "concluida" and t["resultado"]["reduzidos"] >= 1, t
    assert os.path.getsize(os.path.join(pasta, "antigo.pdf")) < len(pdf) / 3
    assert adm.get("/api/admin/armazenamento").json["pdfs"] == 2


def test_importar_email_imap(app, monkeypatch):
    """Simula uma caixa IMAP com 3 mensagens (PDF, ZIP e Word)."""
    import io, zipfile
    from email.message import EmailMessage
    from app import importar_email
    def msg(anexos):
        m = EmailMessage(); m["From"] = "Fulano <f@ex.com>"; m["Subject"] = "Currículo"; m.set_content("segue")
        for nome, dados, tipo in anexos:
            mt, st = tipo.split("/")
            m.add_attachment(dados, maintype=mt, subtype=st, filename=nome)
        return m.as_bytes()
    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w") as z:
        z.writestr("maria.pdf", pdf_cv("MARIA SOUZA LIMA\\nPaudalho | maria.souza@ex.com\\nEnsino medio completo. Vendas e atendimento ao cliente 2020 - 2023."))
    jose = pdf_cv(CV)
    caixa = {b"1": msg([("Curriculo Jose.pdf", jose, "application/pdf")]),
             b"2": msg([("cvs.zip", zbuf.getvalue(), "application/zip")]),
             b"3": msg([("cv.docx", b"PK..", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")]),
             b"4": msg([("Curriculo Jose (1).pdf", jose, "application/pdf")])}  # anexo repetido

    class FakeIMAP:
        def __init__(self, *a, **k): pass
        def login(self, u, s):
            if s != "certa":
                raise importar_email.imaplib.IMAP4.error("auth")
        def select(self, pasta, readonly=False): assert readonly; return "OK", [b"4"]
        def search(self, *a): return "OK", [b"1 2 3 4"]
        def fetch(self, mid, q): assert "PEEK" in q; return "OK", [(b"x", caixa[mid])]
        def list(self): return "OK", [b'(\\\\HasNoChildren) "/" "INBOX"', b'(\\\\HasNoChildren) "/" "Curriculos"']
        def logout(self): pass
    monkeypatch.setattr(importar_email.imaplib, "IMAP4_SSL", FakeIMAP)
    adm = app.test_client()
    entrar(app, adm, "admin@shoppingcarpina.com.br", "Admin12345")
    base = {"host": "mail.ex.com", "porta": 993, "usuario": "rh@ex.com"}
    assert adm.post("/api/admin/email-importar", headers=H, json={**base, "senha": "errada"}).status_code == 400
    assert "Curriculos" in adm.post("/api/admin/email-importar/pastas", headers=H, json={**base, "senha": "certa"}).json["pastas"]
    r = adm.post("/api/admin/email-importar", headers=H, json={**base, "senha": "certa", "pasta": "INBOX"}).json
    t = _espera_tarefa(adm, r["tarefa"])
    res = t["resultado"]
    assert t["status"] == "concluida", t
    assert res["criado"] == 2 and res["repetido"] == 1 and res["word"] == 1, res
    assert "certa" not in str(adm.get(f"/api/admin/tarefas/{r['tarefa']}").json)  # senha não é guardada
    assert adm.get("/api/recrutamento/banco?somente_banco=0").json["total"] == 2



def test_progressao_etapas(app):
    adm = app.test_client()
    entrar(app, adm, "admin@shoppingcarpina.com.br", "Admin12345")
    areas = {x["nome"]: x["id"] for x in adm.get("/api/publico/opcoes").json["areas"]}
    v = adm.post("/api/recrutamento/vagas", headers=H, json={"titulo": "Caixa", "area_id": areas["Caixa / Operador(a)"]}).json
    a = _candidato(app, "ana@ex.com", "Ana Avança", [areas["Caixa / Operador(a)"]])
    b = _candidato(app, "bia@ex.com", "Bia Fica", [areas["Caixa / Operador(a)"]])
    c = _candidato(app, "caio@ex.com", "Caio Encerrado", [areas["Caixa / Operador(a)"]])
    for cli in (a, b, c):
        assert cli.post(f"/api/candidato/vagas/{v['id']}/candidatar", headers=H).status_code == 200
    lista = {x["nome"]: x["candidatura_id"] for x in adm.get(f"/api/recrutamento/vagas/{v['id']}/candidatos").json["candidatos"]}
    app.extensions["outbox"].clear()
    r = adm.put(f"/api/recrutamento/candidaturas/{lista['Ana Avança']}", headers=H, json={"status": "entrevista"}).json
    assert r["avisado"] and r["etapa_alcancada"] == "entrevista"
    assert any("entrevista" in m["assunto"].lower() for m in app.extensions["outbox"] if m["para"] == "ana@ex.com")
    adm.put(f"/api/recrutamento/candidaturas/{lista['Bia Fica']}", headers=H, json={"status": "em_analise"})
    adm.put(f"/api/recrutamento/candidaturas/{lista['Bia Fica']}", headers=H, json={"status": "reprovada"})
    email_bia = [m for m in app.extensions["outbox"] if m["para"] == "bia@ex.com"][-1]
    assert email_bia["assunto"].startswith("Processo seletivo")
    cb = b.get("/api/candidato/candidaturas").json[0]
    assert cb["status"] == "reprovada" and cb["etapa_alcancada"] == "em_analise" and "em_analise" in cb["historico"]
    # encerrar vaga encerra o processo de quem ainda está em andamento (Ana e Caio)
    adm.put(f"/api/recrutamento/vagas/{v['id']}", headers=H, json={"status": "encerrada", "encerrar_candidatos": True})
    assert c.get("/api/candidato/candidaturas").json[0]["status"] == "reprovada"
    assert a.get("/api/candidato/candidaturas").json[0]["status"] == "reprovada"
    assert any(m["para"] == "caio@ex.com" and m["assunto"].startswith("Processo seletivo") for m in app.extensions["outbox"])
    # cadastro pode optar por não entrar no banco
    cli = app.test_client()
    r = cli.post("/api/auth/cadastro", headers=H, json={"nome": "Sem Banco", "email": "sb@ex.com", "senha": "senha123",
                                                         "consentimento": True, "banco_talentos": False})
    cli.post("/api/auth/verificar", headers=H, json={"desafio": r.json["desafio"], "codigo": ultimo_codigo(app, "sb@ex.com")})
    assert cli.get("/api/candidato/perfil").json["no_banco"] is False


def test_limpeza_nao_curriculos(app):
    import io
    adm = app.test_client()
    entrar(app, adm, "admin@shoppingcarpina.com.br", "Admin12345")
    imp = lambda pdf, nome: adm.post("/api/recrutamento/importar", headers=H, content_type="multipart/form-data",
                                     data={"arquivo": (io.BytesIO(pdf), nome)}).json
    cv = imp(pdf_cv(CV), "cv.pdf")
    boleto = imp(pdf_cv("""BANCO DO BRASIL - BOLETO DE PAGAMENTO
Beneficiario: Loja Exemplo LTDA CNPJ 12.345.678/0001-90
Vencimento: 10/12/2026 Valor do documento: R$ 350,00
Linha digitavel: 00190.00009 01234.567890 12345.678901 1 99990000035000
Pagador: Fulano de Tal - Rua A, 10 - Carpina/PE
Instrucoes: nao receber apos o vencimento. Codigo de barras abaixo."""), "boleto.pdf")
    nota = imp(pdf_cv("""DANFE - Documento Auxiliar da Nota Fiscal Eletronica
Chave de acesso 2612 1234 5678 9000 0190 5500 1000 0012 3410 0001 2345
Nota fiscal numero 12345 serie 1 - Natureza da operacao: venda de mercadoria
Destinatario: Shopping Carpina CNPJ 00.000.000/0001-00 Valor total R$ 1.200,00
Produtos: lampada led 20 unidades, cabo eletrico 100 metros, disjuntor 10 unidades"""), "nf.pdf")
    proprio = _candidato(app, "dono@ex.com", "Conta Própria", [])
    r = adm.post("/api/recrutamento/limpeza/avaliar", headers=H).json
    suspeitos = {i["id"]: i for i in r["itens"]}
    assert r["curriculos_ok"] == 1 and cv["candidato_id"] not in suspeitos
    assert suspeitos[boleto["candidato_id"]]["classe"] == "nao_curriculo"
    assert suspeitos[nota["candidato_id"]]["classe"] == "nao_curriculo"
    eu = proprio.get("/api/candidato/perfil").json["id"]
    r = adm.post("/api/recrutamento/limpeza/apagar", headers=H,
                 json={"ids": [boleto["candidato_id"], nota["candidato_id"], eu]}).json
    assert r["apagados"] == 2  # a conta do candidato nunca é apagada por aqui
    assert proprio.get("/api/candidato/perfil").status_code == 200
    assert adm.get("/api/recrutamento/banco?somente_banco=0").json["total"] == 2


def test_tarefa_interrompida_nao_bloqueia(app):
    from app.db import connect
    adm = app.test_client()
    entrar(app, adm, "admin@shoppingcarpina.com.br", "Admin12345")
    con = connect(app.config["DATABASE_PATH"])
    con.execute("INSERT INTO tarefas (tipo, status, created_at, updated_at) VALUES ('compactar','executando','2026-01-01T00:00:00Z','2026-01-01T00:00:00Z')")
    con.commit(); con.close()
    assert adm.get("/api/admin/armazenamento").json["ultima"]["status"] == "interrompida"
    r = adm.post("/api/admin/armazenamento/compactar", headers=H)
    assert r.status_code == 200 and not r.json.get("ja_em_andamento")
    _espera_tarefa(adm, r.json["tarefa"])


def _docx(linhas, tabela=None):
    docx = pytest.importorskip("docx")
    import io
    d = docx.Document()
    d.add_heading(linhas[0], 0)
    for ln in linhas[1:]:
        if ln.startswith("- "):
            d.add_paragraph(ln[2:], style="List Bullet")
        elif ln.isupper():
            d.add_heading(ln.title(), 1)
        else:
            d.add_paragraph(ln)
    if tabela:
        t = d.add_table(rows=len(tabela), cols=len(tabela[0]))
        for i, r in enumerate(tabela):
            for j, c in enumerate(r):
                t.cell(i, j).text = c
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


CV_WORD = ["Fernanda Albuquerque Ramos", "Carpina - PE | fernanda.ramos@ex.com | (81) 97777-2222", "FORMAÇÃO",
           "Ensino médio completo", "EXPERIÊNCIA", "Operadora de caixa — Supermercado Bom Preço (2019 - 2024)",
           "- Fechamento de caixa, sangria e PDV", "- Atendimento ao cliente", "HABILIDADES", "Excel, atendimento, vendas"]


@pytest.mark.parametrize("sem_libreoffice", [False, True])
def test_converter_word_para_pdf(monkeypatch, sem_libreoffice):
    from app import converter
    from app.analise_cv import analisar, extrair_texto
    if sem_libreoffice:
        monkeypatch.setattr(converter, "libreoffice", lambda: None)
    elif not converter.libreoffice():
        pytest.skip("LibreOffice não instalado")
    dados = _docx(CV_WORD, tabela=[["Curso", "Ano"], ["Informática básica", "2018"]])
    assert converter.detectar(dados) == "docx"
    pdf, formato = converter.para_pdf(dados, "Curriculo Fernanda.docx")
    assert formato == "docx" and pdf.startswith(b"%PDF-")
    texto = extrair_texto(pdf)
    assert "Fernanda Albuquerque Ramos" in texto and "Informática básica" in texto and "sangria" in texto
    a = analisar(texto)
    assert a["email"] == "fernanda.ramos@ex.com" and a["nome"] == "Fernanda Albuquerque Ramos", a["nome"]
    assert a["escolaridade"] == "medio" and "Caixa / Operador(a)" in a["areas"]
    assert converter.nome_pdf("Curriculo Fernanda.docx") == "Curriculo Fernanda.pdf"
    # arquivo que não é currículo nem Word
    with pytest.raises(converter.ErroConversao):
        converter.para_pdf(b"GIF89a....", "foto.docx")
    # .doc antigo só com LibreOffice
    if sem_libreoffice:
        with pytest.raises(converter.ErroConversao):
            converter.para_pdf(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 600, "antigo.doc")


def test_word_no_candidato_e_na_importacao(app, monkeypatch):
    import io, zipfile
    from app import converter
    monkeypatch.setattr(converter, "libreoffice", lambda: None)  # caminho rápido (Python puro)
    # candidato envia .docx
    c = _candidato(app, "fernanda.ramos@ex.com", "Fernanda Albuquerque Ramos", [])
    r = c.post("/api/candidato/cv", headers=H, content_type="multipart/form-data",
               data={"arquivo": (io.BytesIO(_docx(CV_WORD)), "Meu currículo.docx")})
    assert r.status_code == 200, r.json
    assert r.json["tem_cv"] and r.json["cv_nome_original"] == "Meu currículo.pdf"
    baixado = c.get("/api/candidato/cv")
    assert baixado.status_code == 200 and baixado.data.startswith(b"%PDF-")
    # arquivo inválido
    r = c.post("/api/candidato/cv", headers=H, content_type="multipart/form-data",
               data={"arquivo": (io.BytesIO(b"texto qualquer"), "cv.txt")})
    assert r.status_code == 400 and "Word" in r.json["erro"]

    adm = app.test_client()
    entrar(app, adm, "admin@shoppingcarpina.com.br", "Admin12345")
    outro = ["Ricardo Menezes Farias", "Paudalho | ricardo.farias@ex.com | (81) 96666-3333",
             "Ensino médio completo", "Experiência como estoquista e repositor 2018 - 2023, recebimento de mercadorias"]
    r = adm.post("/api/recrutamento/importar", headers=H, content_type="multipart/form-data",
                 data={"arquivo": (io.BytesIO(_docx(outro)), "ricardo.docx")})
    assert r.status_code == 200, r.json
    assert r.json["status"] == "criado" and r.json["convertido_de"] == "docx" and r.json["nome"] == "Ricardo Menezes Farias"
    assert adm.get(f"/api/recrutamento/candidatos/{r.json['candidato_id']}/cv").data.startswith(b"%PDF-")
    # ZIP misturando PDF e Word
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("lote/joao.docx", _docx(["Joao Pedro Cavalcanti", "joao.cavalcanti@ex.com", "Vendedor de loja 2021 - 2024"]))
        z.writestr("lote/jose.pdf", pdf_cv(CV))
        z.writestr("lote/notas.txt", b"x")
    r = adm.post("/api/recrutamento/importar-zip", headers=H, content_type="multipart/form-data",
                 data={"arquivo": (io.BytesIO(buf.getvalue()), "lote.zip")})
    assert r.json["resumo"]["criado"] == 2 and r.json["resumo"]["ignorado"] == 1, r.json
    assert {i.get("convertido_de") for i in r.json["itens"] if i["status"] == "criado"} == {"docx", None}


# ====================================================================== auditoria: itens 1 a 11
def _admin(app):
    adm = app.test_client()
    entrar(app, adm, "admin@shoppingcarpina.com.br", "Admin12345")
    return adm


def _importa(adm, texto, nome="cv.pdf", vaga_id=None):
    import io
    data = {"arquivo": (io.BytesIO(pdf_cv(texto)), nome)}
    if vaga_id:
        data["vaga_id"] = str(vaga_id)
    r = adm.post("/api/recrutamento/importar", headers=H, content_type="multipart/form-data", data=data)
    assert r.status_code == 200, r.json
    return r.json


def test_backup(app):
    import zipfile
    adm = _admin(app)
    _importa(adm, CV)
    r = adm.post("/api/admin/backups", headers=H)
    assert r.status_code == 200, r.json
    nome = r.json["nome"]
    lista = adm.get("/api/admin/backups").json
    assert lista["itens"][0]["nome"] == nome and lista["manter"] == 14
    z = adm.get(f"/api/admin/backups/{nome}")
    assert z.status_code == 200
    import io
    with zipfile.ZipFile(io.BytesIO(z.data)) as zf:
        nomes = zf.namelist()
        assert "talentos.db" in nomes and "LEIA-ME.txt" in nomes and any(n.startswith("cvs/") for n in nomes)
        import sqlite3, tempfile, os
        tmp = os.path.join(tempfile.mkdtemp(), "t.db")
        open(tmp, "wb").write(zf.read("talentos.db"))
        assert sqlite3.connect(tmp).execute("SELECT COUNT(*) FROM users").fetchone()[0] >= 2
    assert adm.get("/api/admin/backups/..%2F..%2Fetc%2Fpasswd").status_code == 404
    # retenção de backups
    app.config["BACKUP_MANTER"] = 2
    import time
    for _ in range(3):
        time.sleep(1.05)
        adm.post("/api/admin/backups", headers=H)
    assert len(adm.get("/api/admin/backups").json["itens"]) == 2


def test_rotinas_agendadas(app):
    from app import rotinas
    with app.app_context():
        feito = rotinas.executar_pendentes(forcar_hora=11)
        assert "backup" in feito and "retencao" in feito and "resumo" in feito and "lgpd_importados" in feito
        # mesma rodada não executa de novo (outro processo do servidor)
        assert rotinas.executar_pendentes(forcar_hora=11) == {}


def test_lgpd_importados_e_retencao(app):
    adm = _admin(app)
    imp = _importa(adm, CV)
    sem_email = _importa(adm, "PEDRO ALVES NUNES\nCarpina\nEnsino medio completo. Repositor de mercadorias 2019 - 2022.\n" * 3)
    p = adm.get("/api/admin/lgpd").json
    assert p["importados_pendentes"] == 1 and p["ajustes"]["retencao_meses"] == 24
    # importado antes do recurso existir não recebe pela rotina automática, só pelo botão
    with app.app_context():
        from app.db import get_db
        from app import lgpd
        get_db().execute("UPDATE configuracoes SET valor = '2999-01-01T00:00:00Z' WHERE chave = 'lgpd_auto_desde'")
        get_db().commit()
        assert lgpd.avisar_importados(somente_novos=True) == 0
    assert adm.get("/api/admin/lgpd").json["importados_pendentes_antigos"] == 1
    r = adm.post("/api/admin/lgpd/avisar-importados", headers=H).json
    assert r["enviados"] == 1 and r["importados_pendentes"] == 0
    msg = [m for m in app.extensions["outbox"] if m["para"] == "jose.carlos@email.com"][-1]
    assert "Banco de Talentos" in msg["assunto"]
    token = re.search(r"/dados\?acao=manter&t=(\S+)", msg["texto"]).group(1)
    pub = app.test_client()
    assert pub.post("/api/publico/dados", headers=H, json={"t": token, "acao": "ver"}).json["nome"] == "Jose"
    assert pub.post("/api/publico/dados", headers=H, json={"t": token, "acao": "manter"}).json["ok"]
    assert adm.get("/api/admin/lgpd").json["importados_confirmaram"] == 1
    assert pub.post("/api/publico/dados", headers=H, json={"t": "x", "acao": "manter"}).status_code == 400
    # retenção: perfis "velhos"
    with app.app_context():
        from app.db import get_db
        db = get_db()
        velho = "2023-01-01T00:00:00Z"
        for uid in (imp["candidato_id"], sem_email["candidato_id"]):
            db.execute("UPDATE users SET created_at = ?, ultimo_login = NULL WHERE id = ?", (velho, uid))
            db.execute("UPDATE candidatos SET updated_at = ?, consentimento_em = NULL WHERE user_id = ?", (velho, uid))
        db.commit()
    r = adm.post("/api/admin/lgpd/retencao", headers=H).json
    assert r["excluidos"] == 1 and r["avisados"] == 1  # sem e-mail: exclui; com e-mail: avisa 30 dias antes
    assert adm.get(f"/api/recrutamento/candidatos/{sem_email['candidato_id']}").status_code == 404
    aviso = [m for m in app.extensions["outbox"] if m["para"] == "jose.carlos@email.com"][-1]
    assert "inatividade" in aviso["assunto"]
    # titular pede exclusão pelo link
    t2 = re.search(r"/dados\?acao=manter&t=(\S+)", aviso["texto"]).group(1)
    assert pub.post("/api/publico/dados", headers=H, json={"t": t2, "acao": "excluir"}).json["excluido"]
    assert adm.get(f"/api/recrutamento/candidatos/{imp['candidato_id']}").status_code == 404
    dec = adm.get("/api/admin/lgpd").json["decisoes"]
    acoes = [(d["acao"], d["quem"]) for d in dec]
    assert ("titular_excluiu_dados", "Jose Carlos da Silva · jo*********@email.com") in acoes
    assert ("titular_manteve_dados", "Jose Carlos da Silva · jo*********@email.com") in acoes
    assert any(a == "retencao_excluiu" and q.startswith("Pedro Alves Nunes") for a, q in acoes), acoes


def test_entrevistas_prazo_notas(app):
    adm = _admin(app)
    areas = {x["nome"]: x["id"] for x in adm.get("/api/publico/opcoes").json["areas"]}
    v = adm.post("/api/recrutamento/vagas", headers=H, json={"titulo": "Vendedor(a)", "area_id": areas["Vendas / Atendimento"],
                                                             "encerra_em": "2099-12-31"}).json
    assert v["inscricoes_abertas"]
    c = _candidato(app, "ana.lima@ex.com", "Ana Lima Souza", [areas["Vendas / Atendimento"]])
    r = c.post(f"/api/candidato/vagas/{v['id']}/candidatar", headers=H, json={"origem": "whatsapp"})
    assert r.status_code == 200, r.json
    cid = adm.get(f"/api/recrutamento/vagas/{v['id']}/candidatos").json["candidatos"][0]["candidatura_id"]
    # agendar entrevista: muda etapa e envia convite .ics
    r = adm.post(f"/api/recrutamento/candidaturas/{cid}/entrevistas", headers=H,
                 json={"inicio": "2099-01-10T14:30", "duracao_min": 40, "modalidade": "presencial", "local": "Sala RH, piso L2"})
    assert r.status_code == 200, r.json
    eid = r.json["entrevista"]["id"]
    assert r.json["avisado"] and r.json["status"] == "entrevista"
    convite = [m for m in app.extensions["outbox"] if m["para"] == "ana.lima@ex.com"][-1]
    assert convite["anexos"] == ["entrevista.ics"] and "14:30" in convite["texto"]
    with app.app_context():
        from app.entrevistas import gerar_ics
        ics = gerar_ics({"id": eid, "inicio": "2099-01-10T14:30", "duracao_min": 40, "modalidade": "presencial",
                         "local": "Sala; RH", "observacao": ""}, "Vendedor(a)", "Loja X", "ana.lima@ex.com").decode()
        assert "DTSTART:20990110T173000Z" in ics and "DTEND:20990110T181000Z" in ics and r"Sala\; RH" in ics
    # candidato vê e pede outro horário; recrutador é avisado
    minhas = c.get("/api/candidato/candidaturas").json
    assert minhas[0]["entrevistas"][0]["id"] == eid and minhas[0]["status"] == "entrevista"
    assert c.post(f"/api/candidato/entrevistas/{eid}/responder", headers=H, json={"resposta": "remarcar"}).status_code == 400
    r = c.post(f"/api/candidato/entrevistas/{eid}/responder", headers=H, json={"resposta": "remarcar", "mensagem": "Só à tarde"})
    assert r.json["status"] == "remarcar"
    assert any(m["para"] == "admin@shoppingcarpina.com.br" and "outro horário" in m["assunto"] for m in app.extensions["outbox"])
    r = adm.put(f"/api/recrutamento/entrevistas/{eid}", headers=H, json={"acao": "remarcar", "inicio": "2099-01-11T15:00"})
    assert r.json["entrevista"]["sequencia"] == 1 and r.json["entrevista"]["status"] == "agendada"
    assert c.post(f"/api/candidato/entrevistas/{eid}/responder", headers=H, json={"resposta": "confirmar"}).json["status"] == "confirmada"
    # outro candidato não mexe
    c2 = _candidato(app, "bia@ex.com", "Bia Costa", [])
    assert c2.post(f"/api/candidato/entrevistas/{eid}/responder", headers=H, json={"resposta": "confirmar"}).status_code == 404
    # anotações, marcadores e favoritos
    uid = minhas[0] and adm.get(f"/api/recrutamento/vagas/{v['id']}/candidatos").json["candidatos"][0]["id"]
    assert adm.post(f"/api/recrutamento/candidatos/{uid}/notas", headers=H, json={"texto": "Ótima entrevista"}).json[0]["minha"]
    assert adm.put(f"/api/recrutamento/candidatos/{uid}/marcadores", headers=H,
                   json={"marcadores": ["Bom atendimento", "bom atendimento", " Inglês "]}).json["marcadores"] == ["Bom atendimento", "Inglês"]
    assert adm.post(f"/api/recrutamento/candidatos/{uid}/favorito", headers=H).json["favorito"]
    perfil = adm.get(f"/api/recrutamento/candidatos/{uid}").json
    assert perfil["favorito"] and perfil["notas"][0]["texto"] == "Ótima entrevista" and "Inglês" in perfil["marcadores"]
    b = adm.get("/api/recrutamento/banco?marcador=Inglês&somente_banco=0").json
    assert b["total"] == 1 and b["itens"][0]["favorito"] and b["itens"][0]["marcadores"] == ["Bom atendimento", "Inglês"]
    assert adm.get("/api/recrutamento/banco?favoritos=1&somente_banco=0").json["total"] == 1
    assert adm.get("/api/recrutamento/marcadores").json[0]["total"] == 1
    # prazo: vence ontem -> some do site, bloqueia inscrição e avisa quem publicou (1 vez)
    with app.app_context():
        from app.db import get_db
        get_db().execute("UPDATE vagas SET encerra_em = '2020-01-01' WHERE id = ?", (v["id"],))
        get_db().commit()
    pub = app.test_client()
    assert all(x["id"] != v["id"] for x in pub.get("/api/publico/vagas").json)
    assert pub.get(f"/api/publico/vagas/{v['id']}").json["inscricoes_abertas"] is False
    assert c2.post(f"/api/candidato/vagas/{v['id']}/candidatar", headers=H, json={}).json["erro"].startswith("As inscrições")
    with app.app_context():
        from app import rotinas
        assert rotinas.avisar_prazos() == 1 and rotinas.avisar_prazos() == 0
    assert any("Inscrições encerradas" in m["assunto"] for m in app.extensions["outbox"])
    # relatório: funil e origem
    rel = adm.get("/api/admin/relatorios?dias=30").json
    assert rel["funil"]["total"] == 1 and rel["funil"]["entrevista"] == 1
    assert rel["origem_candidaturas"][0] == {"origem": "whatsapp", "total": 1}
    assert rel["entrevistas"]["agendadas"] == 1
    assert "Vendedor(a)" in adm.get("/api/admin/relatorios.csv?dias=30").data.decode("utf-8-sig")
    # resumo diário para quem tem candidaturas novas
    with app.app_context():
        from app import rotinas
        assert rotinas.resumo_diario() >= 1
    resumo = [m for m in app.extensions["outbox"] if "Resumo do dia" in m["assunto"]][-1]
    assert "Ana Lima Souza" in resumo["texto"]
    adm.put("/api/auth/preferencias", headers=H, json={"receber_resumo": False})
    with app.app_context():
        from app import rotinas
        assert rotinas.resumo_diario() == 0


def test_duplicados(app):
    adm = _admin(app)
    a = _importa(adm, "MARCOS VINICIUS ROCHA\nCarpina | (81) 99999-1234\nEnsino medio completo. Vendedor 2019 - 2023.\n" * 2)
    c = _candidato(app, "marcos.rocha@ex.com", "Marcos Vinicius Rocha", [])
    c.put("/api/candidato/perfil", headers=H, json={"telefone": "81 99999-1234", "cidade": "", "escolaridade": "medio"})
    grupos = adm.get("/api/admin/duplicados").json
    assert len(grupos) == 1 and len(grupos[0]["perfis"]) == 2
    principal = grupos[0]["perfis"][0]
    assert principal["tem_login"]  # conta com senha vem primeiro
    adm.post(f"/api/recrutamento/candidatos/{a['candidato_id']}/notas", headers=H, json={"texto": "Veio do e-mail"})
    assert adm.post("/api/admin/duplicados/mesclar", headers=H,
                    json={"principal": a["candidato_id"], "outro": principal["id"]}).status_code == 400
    r = adm.post("/api/admin/duplicados/mesclar", headers=H, json={"principal": principal["id"], "outro": a["candidato_id"]})
    assert r.status_code == 200, r.json
    assert r.json["tem_cv"] and r.json["cidade"] == "Carpina"
    assert adm.get(f"/api/recrutamento/candidatos/{principal['id']}").json["notas"][0]["texto"] == "Veio do e-mail"
    assert adm.get("/api/admin/duplicados").json == []


def test_google_vagas_e_rate_limit(monkeypatch, tmp_path):
    estatico = tmp_path / "static"
    estatico.mkdir()
    (estatico / "index.html").write_text("<html><head><title>Talentos</title></head><body></body></html>")
    monkeypatch.setenv("STATIC_DIR", str(estatico))
    app = create_app({"DATA_DIR": tempfile.mkdtemp(), "TESTING": True, "COOKIE_SECURE": False,
                      "ADMIN_EMAIL": "admin@shoppingcarpina.com.br", "ADMIN_PASSWORD": "Admin12345"})
    adm = _admin(app)
    v = adm.post("/api/recrutamento/vagas", headers=H, json={"titulo": "Caixa </script>", "descricao": "Atender <b>clientes</b>",
                                                             "tipo_contrato": "clt", "encerra_em": "2099-05-01"}).json
    pub = app.test_client()
    html = pub.get(f"/vagas/{v['id']}").data.decode()
    import json as _json
    bloco = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S).group(1)
    d = _json.loads(bloco)
    assert d["@type"] == "JobPosting" and d["validThrough"].startswith("2099-05-01") and d["employmentType"] == "FULL_TIME"
    assert "&lt;b&gt;" in d["description"] and "</script>" not in bloco
    assert f"/vagas/{v['id']}" in pub.get("/sitemap.xml").data.decode()
    assert "Sitemap:" in pub.get("/robots.txt").data.decode()
    assert 'name="robots" content="noindex"' in pub.get("/vagas/99999").data.decode()
    with app.test_request_context():
        from app.security import rate_limit
        assert all(rate_limit("teste:1.2.3.4", 3, 60) for _ in range(3))
        assert not rate_limit("teste:1.2.3.4", 3, 60)
        assert rate_limit("teste:5.6.7.8", 3, 60)


def test_completa_decisoes_antigas(tmp_path):
    import sqlite3
    d = str(tmp_path)
    create_app({"DATA_DIR": d, "TESTING": True})
    con = sqlite3.connect(f"{d}/talentos.db")
    con.execute("INSERT INTO auditoria (acao, alvo, detalhe, created_at) VALUES ('importou_cv','candidato:99','criado: Certidão Nasc Luiane.pdf','x')")
    con.execute("INSERT INTO auditoria (acao, alvo, detalhe, created_at) VALUES ('titular_excluiu_dados','candidato:99','pelo link do e-mail','x')")
    con.commit()
    con.close()
    create_app({"DATA_DIR": d, "TESTING": True})
    con = sqlite3.connect(f"{d}/talentos.db")
    assert con.execute("SELECT detalhe FROM auditoria WHERE acao = 'titular_excluiu_dados'").fetchone()[0] == \
        "Perfil importado do arquivo “Certidão Nasc Luiane.pdf”"


def test_buscas_de_emprego(monkeypatch, tmp_path):
    """Google (JobPosting + Indexing API), IndexNow, feed XML/RSS e textos voltados a Carpina e região."""
    import json as _json
    estatico = tmp_path / "static"
    estatico.mkdir()
    (estatico / "index.html").write_text('<html><head><meta name="description" content="x" /><title>T</title></head><body></body></html>')
    monkeypatch.setenv("STATIC_DIR", str(estatico))
    app = create_app({"DATA_DIR": tempfile.mkdtemp(), "TESTING": True, "COOKIE_SECURE": False,
                      "ADMIN_EMAIL": "admin@shoppingcarpina.com.br", "ADMIN_PASSWORD": "Admin12345",
                      "GOOGLE_SITE_VERIFICATION": "abc123"})
    adm = _admin(app)
    areas = {x["nome"]: x["id"] for x in adm.get("/api/publico/opcoes").json["areas"]}
    v = adm.post("/api/recrutamento/vagas", headers=H, json={
        "titulo": "Vendedor(a)", "area_id": areas["Vendas / Atendimento"], "descricao": "Atender clientes", "turno": "tarde",
        "salario": "R$ 1.518,00 + comissão", "escolaridade_min": "medio", "beneficios": "VT, VR", "encerra_em": "2099-01-31"}).json
    assert app.extensions["buscadores"][-1] == (f"http://localhost:5173/vagas/{v['id']}", False) or \
        app.extensions["buscadores"][-1][1] is False
    pub = app.test_client()
    html = pub.get(f"/vagas/{v['id']}").data.decode()
    assert html.count("<title>") == 1 and "Vaga de Vendedor(a) em Carpina - PE" in html
    assert html.count('name="description"') == 1 and 'google-site-verification" content="abc123"' in html
    d = _json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S).group(1))
    assert d["baseSalary"]["value"]["value"] == 1518.0 and d["baseSalary"]["currency"] == "BRL"
    assert d["jobLocation"]["address"]["postalCode"] == "55819-900" and d["workHours"] == "Tarde"
    assert d["educationRequirements"]["credentialCategory"] == "high school" and d["occupationalCategory"] == "Vendas / Atendimento"
    home = pub.get("/").data.decode()
    assert "Vagas de emprego em Carpina - PE e região" in home and "Paudalho" in home and '"ShoppingCenter"' in home
    assert 'name="robots" content="noindex"' in pub.get("/entrar").data.decode()
    # feeds para agregadores
    xml = pub.get("/vagas.xml").data.decode()
    assert f'<job id="{v["id"]}">' in xml and "<![CDATA[Carpina, PE]]>" in xml and "1.518,00" in xml
    from xml.dom import minidom
    xml_ok = minidom.parseString(xml.encode())
    assert xml_ok.getElementsByTagName("job")
    rss = pub.get("/vagas.rss").data.decode()
    assert "<rss" in rss and "Vendedor(a)" in rss
    # IndexNow: arquivo da chave
    with app.app_context():
        from app import seo
        chave = seo.chave_indexnow()
        assert seo.salario_numero("1.500 a 2.000") == (1500.0, 2000.0) and seo.salario_numero("a combinar") is None
    assert pub.get(f"/{chave}.txt").data.decode() == chave
    assert pub.get("/qualquer.txt").status_code == 404
    # vaga pausada sai do ar: aviso de remoção
    adm.put(f"/api/recrutamento/vagas/{v['id']}", headers=H, json={"status": "pausada"})
    assert app.extensions["buscadores"][-1][1] is True
    assert f"/vagas/{v['id']}" not in pub.get("/vagas.xml").data.decode()
    painel = adm.get("/api/admin/divulgacao").json
    assert painel["canais"] == {"indexnow": True, "google": False} and painel["verificacao"]["google"]


def test_google_indexing_token(app, monkeypatch):
    """Assinatura da conta de serviço do Google (RS256) e chamada à Indexing API, sem rede."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    import json as _json
    import jwt
    chave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = chave.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
    cred = {"client_email": "talentos@projeto.iam.gserviceaccount.com", "private_key": pem}
    import base64
    app.config["GOOGLE_INDEXING_JSON"] = base64.b64encode(_json.dumps(cred).encode()).decode()
    from app import seo
    capturado = {}

    class Resp:
        status = 200
        def __init__(self, corpo): self.corpo = corpo
        def read(self, *a): return self.corpo
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def falso_urlopen(req, timeout=0):
        corpo = urllib.parse.parse_qs(req.data.decode())
        capturado["jwt"] = jwt.decode(corpo["assertion"][0], chave.public_key(), algorithms=["RS256"],
                                      audience="https://oauth2.googleapis.com/token")
        return Resp(b'{"access_token": "tok", "expires_in": 3600}')
    import urllib.parse
    monkeypatch.setattr(seo.urllib.request, "urlopen", falso_urlopen)
    with app.app_context():
        assert seo.canais()["google"]
        seo._token.update(valor=None, expira=0)
        assert seo._token_google(seo._credenciais_google(app.config)) == "tok"
    assert capturado["jwt"]["scope"] == "https://www.googleapis.com/auth/indexing"
    assert capturado["jwt"]["iss"] == cred["client_email"]


def test_etapas_da_candidatura(app):
    """Perguntas eliminatórias, fit cultural, situacionais e teste: candidatura, correção e visão do recrutador."""
    adm = _admin(app)
    areas = {x["nome"]: x["id"] for x in adm.get("/api/publico/opcoes").json["areas"]}
    modelos = adm.get("/api/recrutamento/etapas/modelos").json
    caixa = next(m for m in modelos["testes"] if m["id"] == "caixa")
    assert len(modelos["eixos_fit"]) == 6 and len(caixa["questoes"]) == 7
    # pergunta proibida é barrada
    r = adm.post("/api/recrutamento/vagas", headers=H, json={"titulo": "Caixa", "perguntas": [{"texto": "Você tem filhos?"}]})
    assert r.status_code == 400 and "filhos" in r.json["erro"]
    fit_vaga = {"ritmo": 5, "rotina": 2, "equipe": 4, "publico": 5, "metas": 3, "horario": 5}
    corpo = {"titulo": "Operador(a) de caixa", "area_id": areas["Caixa / Operador(a)"],
             "perguntas": [{"texto": "Pode trabalhar aos domingos e feriados?", "tipo": "sim_nao", "obrigatoria": True},
                           {"texto": "Tem experiência com caixa?", "tipo": "sim_nao"},
                           {"texto": "Um cliente diz que recebeu o troco errado. O que você faz?", "tipo": "aberta"}],
             "fit_perfil": fit_vaga, "teste": {"titulo": caixa["titulo"], "tempo_min": 10, "questoes": caixa["questoes"]}}
    v = adm.post("/api/recrutamento/vagas", headers=H, json=corpo).json
    assert v["perguntas"][0]["obrigatoria"] and v["teste"]["questoes"][0]["correta"] == 0
    # o público não vê gabarito nem o perfil da vaga
    pub = app.test_client().get(f"/api/publico/vagas/{v['id']}").json
    assert pub["etapas"] == {"perguntas": 2, "situacionais": 1, "fit": True,
                             "teste": {"questoes": 7, "tempo_min": 10, "titulo": caixa["titulo"]}}
    assert "teste" not in pub and "fit_perfil" not in pub and "correta" not in str(pub)
    # candidato A: atende tudo, acerta o teste
    a = _candidato(app, "ana@ex.com", "Ana Souza", [areas["Caixa / Operador(a)"]])
    assert a.post(f"/api/candidato/vagas/{v['id']}/candidatar", headers=H, json={}).json["erro"].startswith("Responda")
    t = a.post(f"/api/candidato/vagas/{v['id']}/teste", headers=H).json
    assert len(t["questoes"]) == 7 and "correta" not in str(t) and 590 <= t["segundos_restantes"] <= 600
    p_ids = [p["id"] for p in v["perguntas"]]
    respostas = {p_ids[0]: "sim", p_ids[1]: "sim", p_ids[2]: "Peço desculpas, confiro o valor e corrijo o troco na hora."}
    certas = {q_["id"]: q_["correta"] for q_ in v["teste"]["questoes"]}
    r = a.post(f"/api/candidato/vagas/{v['id']}/candidatar", headers=H, json={"respostas": respostas, "teste_respostas": certas})
    assert r.json["erro"].startswith("Conte como você prefere")
    r = a.post(f"/api/candidato/vagas/{v['id']}/candidatar", headers=H,
               json={"respostas": respostas, "teste_respostas": certas, "fit": fit_vaga})
    assert r.status_code == 200, r.json
    assert a.get("/api/candidato/perfil").json["fit_perfil"] == fit_vaga  # o fit fica no perfil
    # candidato B: não trabalha aos domingos, erra metade, fit oposto
    b = _candidato(app, "bia@ex.com", "Bia Lima", [areas["Caixa / Operador(a)"]])
    b.post(f"/api/candidato/vagas/{v['id']}/teste", headers=H)
    erradas = {q_["id"]: (q_["correta"] + 1) % len(q_["opcoes"]) if i % 2 else q_["correta"] for i, q_ in enumerate(v["teste"]["questoes"])}
    oposto = {k: 6 - val for k, val in fit_vaga.items()}
    r = b.post(f"/api/candidato/vagas/{v['id']}/candidatar", headers=H,
               json={"respostas": {p_ids[0]: "nao", p_ids[1]: "nao", p_ids[2]: "Não sei bem."}, "teste_respostas": erradas, "fit": oposto})
    assert r.status_code == 200, r.json
    lista = adm.get(f"/api/recrutamento/vagas/{v['id']}/candidatos").json["candidatos"]
    assert [c["nome"] for c in lista] == ["Ana Souza", "Bia Lima"]
    ea, eb = lista[0]["etapas"], lista[1]["etapas"]
    assert ea["atende_obrigatorias"] is True and ea["teste_nota"] == 100 and ea["fit_pct"] == 100
    assert eb["atende_obrigatorias"] is False and eb["nao_atende"] == ["Pode trabalhar aos domingos e feriados?"]
    assert eb["teste_nota"] == 57 and eb["fit_pct"] < 50 and ea["nota_geral"] > eb["nota_geral"]
    # detalhe no perfil (recrutador)
    det = adm.get(f"/api/recrutamento/candidatos/{lista[1]['id']}").json["candidaturas"][0]["etapas"]
    assert det["perguntas"][2]["resposta"] == "Não sei bem." and det["teste_detalhe"]["acertos"] == 4
    assert len(det["fit_detalhes"]) == 6 and det["tem_teste"]
    assert any(not q_["ok"] for q_ in det["teste_detalhe"]["questoes"])
    # vaga sem etapas continua funcionando como antes
    v2 = adm.post("/api/recrutamento/vagas", headers=H, json={"titulo": "Repositor(a)"}).json
    assert a.post(f"/api/candidato/vagas/{v2['id']}/candidatar", headers=H, json={}).status_code == 200
    # editar: tirar o teste
    assert adm.put(f"/api/recrutamento/vagas/{v['id']}", headers=H, json={"teste": None}).json["teste"] is None


def test_ia_situacionais(app, monkeypatch):
    from app import etapas, analise_ia
    app.config["ANTHROPIC_API_KEY"] = "x"
    app.config["TESTING"] = False
    monkeypatch.setattr(analise_ia, "_chamar", lambda cfg, prompt: {
        "respostas": [{"id": "p1", "nota": 5, "comentario": "Resolve com calma."}], "resumo": "Boa postura.", "destaque": True})
    rodou = []
    import threading
    monkeypatch.setattr(threading, "Thread", lambda target, daemon=True: type("T", (), {"start": lambda self: (target(), rodou.append(1))})())
    with app.app_context():
        from app.db import get_db, agora
        db = get_db()
        db.execute("INSERT INTO users (nome, email, senha_hash, role, created_at) VALUES ('C','c@x.com','!','candidato',?)", (agora(),))
        uid = db.execute("SELECT id FROM users WHERE email='c@x.com'").fetchone()[0]
        db.execute("""INSERT INTO vagas (titulo, perguntas, created_at, updated_at) VALUES ('Vendedor', ?, ?, ?)""",
                   ('[{"id":"p1","tipo":"aberta","texto":"Cliente irritado?","obrigatoria":false}]', agora(), agora()))
        vid = db.execute("SELECT MAX(id) FROM vagas").fetchone()[0]
        db.execute("INSERT INTO candidaturas (vaga_id, candidato_id, respostas, created_at, updated_at) VALUES (?,?,?,?,?)",
                   (vid, uid, '{"p1":"Escuto e resolvo"}', agora(), agora()))
        cid = db.execute("SELECT MAX(id) FROM candidaturas").fetchone()[0]
        db.commit()
        assert etapas.agendar_ia_situacionais(app, cid)
        ia = etapas.carrega_json(db.execute("SELECT ia_respostas FROM candidaturas WHERE id = ?", (cid,)).fetchone()[0])
    assert ia["nota"] == 5 and ia["destaque"] and rodou
    app.config["TESTING"] = True


def test_painel_pendencias(app):
    adm = _admin(app)
    _importa(adm, CV)
    d = adm.get("/api/admin/painel").json
    assert d["pessoas_banco"] == 1 and d["importados"] == 1 and d["entrevistas_7d"] == 0
    assert any(p["tipo"] == "lgpd" and p["link"] == "/admin/lgpd" for p in d["pendencias"])


def test_autocadastro_loja(app):
    """Link de convite → cadastro → código do e-mail → análise (aprovado na hora ou em análise) → admin decide."""
    adm = _admin(app)
    receita = {"11222333000181": {"encontrado": True, "razao_social": "MODA VIVA COMERCIO LTDA", "nome_fantasia": "MODA VIVA",
                                  "situacao": "ATIVA", "municipio": "CARPINA", "uf": "PE", "atividade": "Vestuário"},
               "45723174000110": {"encontrado": True, "razao_social": "OUTRA EMPRESA LTDA", "nome_fantasia": "",
                                  "situacao": "BAIXADA", "municipio": "RECIFE", "uf": "PE", "atividade": ""}}
    app.config["RECEITA_FALSA"] = lambda c: receita.get(c, {"encontrado": False})
    pub = app.test_client()
    assert pub.get("/api/publico/convite-loja/qualquer").status_code == 404
    link = adm.post("/api/admin/convite-loja", headers=H, json={"dias": 30}).json
    token = link["url"].split("c=")[1]
    assert pub.get(f"/api/publico/convite-loja/{token}").json["ok"]
    assert pub.get(f"/api/publico/convite-loja/{token}/cnpj/11222333000182").status_code == 400  # dígito errado
    assert pub.get(f"/api/publico/convite-loja/{token}/cnpj/11.222.333/0001-81").json["nome_fantasia"] == "MODA VIVA"

    def cadastra(cliente, cnpj, nome_loja, email):
        r = cliente.post("/api/publico/lojas/cadastro", headers=H, json={
            "convite": token, "consentimento": True,
            "loja": {"nome": nome_loja, "cnpj": cnpj, "luc": "L1-23", "segmento": "Moda e acessórios", "telefone": "81 3621-0000"},
            "responsavel": {"nome": "Paula Gerente", "email": email, "celular": "81 99999-0000", "senha": "Senha!2026"}})
        assert r.status_code == 200, r.json
        cod = re.search(r"\b(\d{6})\b", [m for m in app.extensions["outbox"] if m["para"] == email][-1]["texto"]).group(1)
        return cliente.post("/api/publico/lojas/confirmar", headers=H, json={"desafio": r.json["desafio"], "codigo": cod})

    # 1) tudo confere: aprovado na hora e já entra logado
    lojista = app.test_client()
    r = cadastra(lojista, "11222333000181", "Moda Viva", "paula@modaviva.com")
    assert r.status_code == 200 and r.json["pendente"] is False and r.json["usuario"]["role"] == "lojista"
    assert any("Nova loja cadastrada" in m["assunto"] for m in app.extensions["outbox"])
    # 2) dados não conferem: fica em análise e não consegue entrar
    r = cadastra(app.test_client(), "45723174000110", "Loja Teste", "ze@teste.com")
    assert r.json["pendente"] is True
    r = app.test_client().post("/api/auth/login", headers=H, json={"email": "ze@teste.com", "senha": "Senha!2026"})
    assert r.status_code == 403 and "em análise" in r.json["erro"]
    cads = adm.get("/api/admin/cadastros-loja").json
    pend = next(c for c in cads if c["status"] == "pendente")
    assert any(i["ok"] is False for i in pend["analise"]["itens"])
    assert adm.post(f"/api/admin/cadastros-loja/{pend['id']}/aprovar", headers=H).json["status"] == "aprovado"
    assert any("Cadastro aprovado" in m["assunto"] and m["para"] == "ze@teste.com" for m in app.extensions["outbox"])
    assert app.test_client().post("/api/auth/login", headers=H, json={"email": "ze@teste.com", "senha": "Senha!2026"}).status_code == 200
    # 3) mesmo CNPJ de loja existente: vincula, mas sempre passa pelo admin
    r = cadastra(app.test_client(), "11222333000181", "Moda Viva", "caixa@modaviva.com")
    assert r.json["pendente"] is True
    # inativar a loja tira o acesso dos usuários e pausa as vagas
    lojas = {l["nome"]: l for l in adm.get("/api/admin/lojas").json}
    mv = lojas["Moda Viva"]
    assert mv["cnpj"] == "11222333000181" and mv["origem"] == "autocadastro" and mv["em_analise"] == 1
    v = lojista.post("/api/recrutamento/vagas", headers=H, json={"titulo": "Vendedor(a)"}).json
    assert v["status"] == "aberta"
    adm.put(f"/api/admin/lojas/{mv['id']}", headers=H, json={"ativo": False})
    assert lojista.get("/api/recrutamento/vagas").status_code == 401
    assert next(x for x in adm.get("/api/recrutamento/vagas").json if x["id"] == v["id"])["status"] == "pausada"
    # link desativado
    adm.delete("/api/admin/convite-loja", headers=H)
    assert pub.get(f"/api/publico/convite-loja/{token}").status_code == 404


def test_sugestoes_do_banco(app):
    adm = _admin(app)
    areas = {x["nome"]: x["id"] for x in adm.get("/api/publico/opcoes").json["areas"]}
    with app.app_context():
        from app.db import get_db, agora
        db = get_db()
        lid = db.execute("INSERT INTO lojas (nome, created_at) VALUES ('Sabor da Mata', ?)", (agora(),)).lastrowid
        db.commit()
    r = adm.post("/api/admin/usuarios", headers=H, json={"nome": "Lu Lojista", "email": "lu@sabor.com", "role": "lojista",
                                                         "loja_id": lid, "pode_publicar": True})
    with app.app_context():
        from app.db import get_db
        get_db().execute("UPDATE users SET trocar_senha = 0 WHERE email = 'lu@sabor.com'")
        get_db().commit()
    loj = app.test_client()
    entrar(app, loj, "lu@sabor.com", r.json["senha_provisoria"])
    # banco: caixa (área declarada), cozinha (área só no PDF) e alguém de outra área
    _candidato(app, "caixa@ex.com", "Carla Caixa", [areas["Caixa / Operador(a)"]])
    _candidato(app, "ti@ex.com", "Tiago Tech", [areas["Tecnologia"]])
    imp = _importa(adm, CV)  # o currículo de teste fala de caixa
    v = loj.post("/api/recrutamento/vagas", headers=H, json={"titulo": "Operador(a) de caixa", "area_id": areas["Caixa / Operador(a)"]}).json
    assert v["sugestoes"] >= 1
    s = loj.get(f"/api/recrutamento/vagas/{v['id']}/sugestoes").json
    nomes = [i["nome"] for i in s["itens"]]
    assert "Carla Caixa" in nomes and "Tiago Tech" not in nomes
    # lojista sem 'ver banco' abre o perfil sugerido, mas não o de outra área
    carla = next(i for i in s["itens"] if i["nome"] == "Carla Caixa")
    tiago_id = adm.get("/api/recrutamento/banco?q=Tiago&somente_banco=0").json["itens"][0]["id"]
    assert loj.get(f"/api/recrutamento/candidatos/{carla['id']}").status_code == 200
    assert loj.get(f"/api/recrutamento/candidatos/{tiago_id}").status_code == 404
    # convidar (e-mail) e adicionar à vaga
    assert loj.post(f"/api/recrutamento/vagas/{v['id']}/sugestoes/{carla['id']}/convidar", headers=H).json["ok"]
    assert any("Convite para a vaga" in m["assunto"] and m["para"] == "caixa@ex.com" for m in app.extensions["outbox"])
    assert loj.post(f"/api/recrutamento/vagas/{v['id']}/sugestoes/{carla['id']}/convidar", headers=H).status_code == 400
    assert loj.post(f"/api/recrutamento/vagas/{v['id']}/sugestoes/{carla['id']}/adicionar", headers=H).json["ok"]
    assert carla["id"] not in [i["id"] for i in loj.get(f"/api/recrutamento/vagas/{v['id']}/sugestoes").json["itens"]]
    assert loj.post(f"/api/recrutamento/vagas/{v['id']}/sugestoes/{tiago_id}/adicionar", headers=H).status_code == 404
    # vaga sem área: sem sugestões
    v2 = loj.post("/api/recrutamento/vagas", headers=H, json={"titulo": "Ajudante"}).json
    assert loj.get(f"/api/recrutamento/vagas/{v2['id']}/sugestoes").json == {"tem_area": False, "area": None, "itens": []}
    # apagar vaga: só o admin; candidaturas vão junto, o candidato continua no banco
    assert loj.delete(f"/api/recrutamento/vagas/{v['id']}", headers=H).status_code == 403
    assert adm.delete(f"/api/recrutamento/vagas/{v['id']}", headers=H).json["ok"]
    assert v["id"] not in [x["id"] for x in adm.get("/api/recrutamento/vagas").json]
    with app.app_context():
        from app.db import get_db
        assert get_db().execute("SELECT COUNT(*) FROM candidaturas WHERE vaga_id = ?", (v["id"],)).fetchone()[0] == 0
    assert loj.get(f"/api/recrutamento/candidatos/{carla['id']}").status_code in (200, 404)
    assert adm.get(f"/api/recrutamento/candidatos/{carla['id']}").status_code == 200


def test_equipe_da_loja(app):
    import re as _re
    adm = _admin(app)
    with app.app_context():
        from app.db import get_db, agora
        db = get_db()
        lid = db.execute("INSERT INTO lojas (nome, created_at) VALUES ('Casa Bela', ?)", (agora(),)).lastrowid
        outra = db.execute("INSERT INTO lojas (nome, created_at) VALUES ('Outra Loja', ?)", (agora(),)).lastrowid
        db.commit()
    r = adm.post("/api/admin/usuarios", headers=H, json={"nome": "Dona Bela", "email": "dona@bela.com", "role": "lojista",
                                                         "loja_id": lid, "pode_publicar": True, "gestor_equipe": True})
    assert r.json["gestor_equipe"] is True
    r2 = adm.post("/api/admin/usuarios", headers=H, json={"nome": "Zé Outro", "email": "ze@outra.com", "role": "lojista",
                                                          "loja_id": outra, "pode_publicar": True})
    with app.app_context():
        from app.db import get_db
        get_db().execute("UPDATE users SET trocar_senha = 0")
        get_db().commit()
    dona = app.test_client(); entrar(app, dona, "dona@bela.com", r.json["senha_provisoria"])
    eu = dona.get("/api/auth/eu").json
    assert (eu.get("usuario") or eu)["gestor_equipe"] is True
    # convida: recebe e-mail com senha provisória e o nome de quem convidou
    c = dona.post("/api/recrutamento/equipe", headers=H, json={"nome": "Ana Vendedora", "email": "ana@bela.com", "pode_publicar": True})
    assert c.status_code == 200 and c.json["pode_publicar"] and not c.json["ver_banco"] and c.json["senha_provisoria"]
    m = [x for x in app.extensions["outbox"] if x["para"] == "ana@bela.com"][-1]
    assert "Dona Bela" in m["texto"] and "Casa Bela" in m["assunto"]
    assert dona.post("/api/recrutamento/equipe", headers=H, json={"nome": "Repetida", "email": "ana@bela.com"}).status_code == 400
    nomes = [x["nome"] for x in dona.get("/api/recrutamento/equipe").json]
    assert nomes == ["Dona Bela", "Ana Vendedora"]
    # quem não gerencia não vê nem convida
    ana = app.test_client(); entrar(app, ana, "ana@bela.com", c.json["senha_provisoria"])
    with app.app_context():
        from app.db import get_db
        get_db().execute("UPDATE users SET trocar_senha = 0 WHERE email = 'ana@bela.com'")
        get_db().commit()
    assert ana.get("/api/recrutamento/equipe").status_code == 403
    assert ana.post("/api/recrutamento/equipe", headers=H, json={"nome": "Intrusa", "email": "x@x.com"}).status_code == 403
    # não mexe em gente de outra loja, nem em si mesma
    assert dona.put(f"/api/recrutamento/equipe/{r2.json['id']}", headers=H, json={"pode_publicar": False}).status_code == 404
    assert dona.delete(f"/api/recrutamento/equipe/{r2.json['id']}", headers=H).status_code == 404
    assert dona.delete(f"/api/recrutamento/equipe/{r.json['id']}", headers=H).status_code == 400
    # já entrou: reenviar convite não vale; tirar publicar derruba a sessão dela
    assert dona.post(f"/api/recrutamento/equipe/{c.json['id']}/reenviar", headers=H).status_code == 400
    e = dona.put(f"/api/recrutamento/equipe/{c.json['id']}", headers=H, json={"pode_publicar": False})
    assert e.json["pode_publicar"] is False
    assert ana.get("/api/recrutamento/vagas").status_code == 401
    # remover: perde o acesso
    assert dona.delete(f"/api/recrutamento/equipe/{c.json['id']}", headers=H).json["ok"]
    assert [x["nome"] for x in dona.get("/api/recrutamento/equipe").json] == ["Dona Bela"]
    assert app.test_client().post("/api/auth/login", headers=H, json={"email": "ana@bela.com", "senha": "qualquer1"}).status_code == 401
