"""Popula o banco com dados FICTÍCIOS para demonstração local.
NÃO rode em produção.  Uso:  cd backend && DATA_DIR=./data-demo python -m scripts.dados_demo
"""
import random

from app import create_app
from app.db import agora, connect
from app.security import hash_senha
from app.triagem import calcula

LOJAS = [("Moda Viva", "Moda"), ("Sabor da Mata", "Alimentação"), ("TecCell", "Eletrônicos"),
         ("Passo Certo Calçados", "Calçados"), ("Bella Estética", "Beleza")]
VAGAS = [
    ("Vendedor(a)", 0, "Vendas / Atendimento", "tarde", "medio", "vendas, atendimento, metas", "clt"),
    ("Operador(a) de caixa", 1, "Caixa / Operador(a)", "noite", "medio", "caixa, troco, atendimento", "clt"),
    ("Auxiliar de cozinha", 1, "Alimentação / Cozinha", "integral", "fundamental", "cozinha, higiene, preparo", "temporario"),
    ("Técnico(a) de celulares", 2, "Tecnologia", "manha", "tecnico", "manutenção, celular, eletrônica", "clt"),
    ("Jovem Aprendiz — Estoque", 3, "Estoque / Logística", "manha", "medio_incompleto", "organização, estoque", "aprendiz"),
    ("Recepcionista", 4, "Recepção", "tarde", "medio", "agenda, atendimento, whatsapp", "clt"),
]
NOMES = ["Ana Beatriz Souza", "João Pedro Lima", "Mariana Alves", "Carlos Eduardo Santos", "Juliana Ferreira",
         "Rafael Oliveira", "Larissa Costa", "Bruno Henrique Silva", "Camila Rocha", "Diego Nascimento",
         "Fernanda Gomes", "Lucas Martins"]
CIDADES = ["Carpina", "Carpina", "Carpina", "Paudalho", "Lagoa de Itaenga", "Nazaré da Mata", "Recife"]
HAB = ["atendimento ao cliente", "vendas", "caixa", "Excel", "organização", "cozinha", "manutenção de celular",
       "metas", "estoque", "whatsapp business", "inglês básico", "higiene"]


def main():
    app = create_app()
    db = connect(app.config["DATABASE_PATH"])
    areas = {r[1]: r[0] for r in db.execute("SELECT id, nome FROM areas")}
    now = agora()
    loja_ids = [db.execute("INSERT INTO lojas (nome, segmento, created_at) VALUES (?,?,?)", (n, s, now)).lastrowid for n, s in LOJAS]
    vaga_rows = []
    for t, li, area, turno, esc, kw, tipo in VAGAS:
        vid = db.execute("""INSERT INTO vagas (titulo, loja_id, area_id, descricao, requisitos, tipo_contrato, turno, escolaridade_min,
                            palavras_chave, status, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,'aberta',?,?)""",
                         (t, loja_ids[li], areas[area], f"Buscamos {t.lower()} para compor a equipe da loja.",
                          "Boa comunicação e vontade de aprender.", tipo, turno, esc, kw, now, now)).lastrowid
        vaga_rows.append(dict(db.execute("SELECT * FROM vagas WHERE id = ?", (vid,)).fetchone()))
    db.execute("""INSERT INTO users (email, nome, senha_hash, role, loja_id, ver_banco, pode_publicar, email_verificado, created_at)
                  VALUES ('lojista@demo.com', 'Lojista Demo', ?, 'lojista', ?, 1, 1, 1, ?)""", (hash_senha("demo12345"), loja_ids[0], now))
    random.seed(4)
    for i, nome in enumerate(NOMES):
        uid = db.execute("INSERT INTO users (email, nome, senha_hash, role, email_verificado, created_at) VALUES (?,?,?, 'candidato', 1, ?)",
                         (f"cand{i}@demo.com", nome, hash_senha("demo12345"), now)).lastrowid
        cand = dict(telefone="8199999" + str(1000 + i), cidade=random.choice(CIDADES), bairro="Centro",
                    escolaridade=random.choice(["fundamental", "medio_incompleto", "medio", "medio", "tecnico", "superior_incompleto"]),
                    resumo="Profissional dedicado(a), com facilidade de comunicação.",
                    experiencias="Atendente — Loja X (2022–2024)", habilidades=", ".join(random.sample(HAB, 4)),
                    turnos=",".join(random.sample(["manha", "tarde", "noite", "integral"], 2)),
                    disponibilidade_imediata=random.choice([0, 1]))
        db.execute(f"INSERT INTO candidatos (user_id, {', '.join(cand)}, consentimento_em, updated_at) VALUES (?, {', '.join('?' * len(cand))}, ?, ?)",
                   (uid, *cand.values(), now, now))
        minhas = random.sample(list(areas.values()), 2)
        for a in minhas:
            db.execute("INSERT INTO candidato_areas VALUES (?,?)", (uid, a))
        for v in random.sample(vaga_rows, 2):
            score, _ = calcula(cand, minhas, v)
            db.execute("INSERT INTO candidaturas (vaga_id, candidato_id, score, status, created_at, updated_at) VALUES (?,?,?,?,?,?)",
                       (v["id"], uid, score, random.choice(["recebida", "recebida", "em_analise", "entrevista"]), now, now))
    db.commit()
    print("Dados de demonstração criados. Lojista: lojista@demo.com / demo12345 · Candidatos: cand0@demo.com … / demo12345")


if __name__ == "__main__":
    with create_app().app_context():
        main()
