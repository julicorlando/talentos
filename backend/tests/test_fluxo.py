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
        "disponibilidade_imediata": True})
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

    # LGPD: exclusão da conta
    assert cand.post("/api/candidato/excluir-conta", headers=H, json={"senha": "outra456"}).status_code == 200
    assert adm.get("/api/recrutamento/banco").json["total"] == 0


def test_bloqueio_login(app):
    c = app.test_client()
    for _ in range(5):
        c.post("/api/auth/login", headers=H, json={"email": "admin@shoppingcarpina.com.br", "senha": "errada"})
    r = c.post("/api/auth/login", headers=H, json={"email": "admin@shoppingcarpina.com.br", "senha": "Admin12345"})
    assert r.status_code == 423
