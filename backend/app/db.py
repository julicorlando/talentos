import sqlite3
from datetime import datetime, timedelta, timezone

from flask import current_app, g

ESCOLARIDADES = [
    ("fundamental_incompleto", "Fundamental incompleto"),
    ("fundamental", "Fundamental completo"),
    ("medio_incompleto", "Médio incompleto"),
    ("medio", "Médio completo"),
    ("tecnico", "Técnico"),
    ("superior_incompleto", "Superior incompleto"),
    ("superior", "Superior completo"),
    ("pos", "Pós-graduação"),
]
ESCOLARIDADE_NIVEL = {k: i for i, (k, _) in enumerate(ESCOLARIDADES)}

TURNOS = [("manha", "Manhã"), ("tarde", "Tarde"), ("noite", "Noite"), ("integral", "Integral"), ("flexivel", "Flexível")]
TIPOS_CONTRATO = [("clt", "CLT"), ("temporario", "Temporário"), ("estagio", "Estágio"),
                  ("aprendiz", "Jovem Aprendiz"), ("pj", "PJ"), ("freelancer", "Freelancer")]
STATUS_CANDIDATURA = [("recebida", "Inscrição recebida"), ("em_analise", "Análise do currículo"), ("entrevista", "Entrevista"),
                      ("proposta", "Proposta"), ("aprovada", "Contratado(a)"), ("reprovada", "Não selecionado(a)"),
                      ("desistiu", "Desistiu")]
# Etapas do processo seletivo, na ordem (barra de progresso do candidato)
ETAPAS = ["recebida", "em_analise", "entrevista", "proposta", "aprovada"]

AREAS_PADRAO = [
    "Vendas / Atendimento", "Caixa / Operador(a)", "Estoque / Logística", "Alimentação / Cozinha",
    "Garçom / Salão", "Gerência / Supervisão", "Administrativo / Financeiro", "Marketing / Mídias sociais",
    "Limpeza / Serviços gerais", "Segurança", "Manutenção", "Estética / Beleza", "Tecnologia", "Recepção",
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS lojas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL,
    segmento TEXT DEFAULT '',
    luc TEXT DEFAULT '',
    contato TEXT DEFAULT '',
    tipo TEXT NOT NULL DEFAULT 'loja',
    ativo INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    nome TEXT NOT NULL,
    senha_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('admin','lojista','interno','candidato')),
    ativo INTEGER NOT NULL DEFAULT 1,
    email_verificado INTEGER NOT NULL DEFAULT 0,
    loja_id INTEGER REFERENCES lojas(id) ON DELETE SET NULL,
    ver_banco INTEGER NOT NULL DEFAULT 0,
    pode_publicar INTEGER NOT NULL DEFAULT 0,
    trocar_senha INTEGER NOT NULL DEFAULT 0,
    token_version INTEGER NOT NULL DEFAULT 0,
    falhas_login INTEGER NOT NULL DEFAULT 0,
    bloqueado_ate TEXT,
    ultimo_login TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS areas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL UNIQUE,
    ativo INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS lojista_areas (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    area_id INTEGER NOT NULL REFERENCES areas(id) ON DELETE CASCADE,
    PRIMARY KEY (user_id, area_id)
);

CREATE TABLE IF NOT EXISTS candidatos (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    telefone TEXT DEFAULT '',
    whatsapp INTEGER NOT NULL DEFAULT 1,
    cidade TEXT DEFAULT '',
    bairro TEXT DEFAULT '',
    escolaridade TEXT DEFAULT '',
    curso TEXT DEFAULT '',
    resumo TEXT DEFAULT '',
    experiencias TEXT DEFAULT '',
    habilidades TEXT DEFAULT '',
    turnos TEXT DEFAULT '',
    pretensao_salarial TEXT DEFAULT '',
    disponibilidade_imediata INTEGER NOT NULL DEFAULT 0,
    primeiro_emprego INTEGER NOT NULL DEFAULT 0,
    pcd INTEGER NOT NULL DEFAULT 0,
    linkedin TEXT DEFAULT '',
    no_banco INTEGER NOT NULL DEFAULT 1,
    receber_avisos INTEGER NOT NULL DEFAULT 1,
    cv_arquivo TEXT,
    cv_nome_original TEXT,
    cv_enviado_em TEXT,
    cv_texto TEXT,
    cv_analise TEXT,
    origem TEXT NOT NULL DEFAULT 'cadastro',
    importado_por INTEGER,
    consentimento_em TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS candidato_areas (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    area_id INTEGER NOT NULL REFERENCES areas(id) ON DELETE CASCADE,
    PRIMARY KEY (user_id, area_id)
);

CREATE TABLE IF NOT EXISTS vagas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    titulo TEXT NOT NULL,
    loja_id INTEGER REFERENCES lojas(id) ON DELETE SET NULL,
    area_id INTEGER REFERENCES areas(id) ON DELETE SET NULL,
    descricao TEXT DEFAULT '',
    requisitos TEXT DEFAULT '',
    beneficios TEXT DEFAULT '',
    tipo_contrato TEXT DEFAULT 'clt',
    turno TEXT DEFAULT '',
    salario TEXT DEFAULT '',
    escolaridade_min TEXT DEFAULT '',
    palavras_chave TEXT DEFAULT '',
    quantidade INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'aberta' CHECK (status IN ('aberta','pausada','encerrada')),
    confidencial INTEGER NOT NULL DEFAULT 0,
    pcd INTEGER NOT NULL DEFAULT 0,
    criado_por INTEGER REFERENCES users(id) ON DELETE SET NULL,
    encerra_em TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS candidaturas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    vaga_id INTEGER NOT NULL REFERENCES vagas(id) ON DELETE CASCADE,
    candidato_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'recebida',
    score INTEGER NOT NULL DEFAULT 0,
    observacao TEXT DEFAULT '',
    etapa_alcancada TEXT NOT NULL DEFAULT 'recebida',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (vaga_id, candidato_id)
);

CREATE TABLE IF NOT EXISTS candidatura_historico (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    candidatura_id INTEGER NOT NULL REFERENCES candidaturas(id) ON DELETE CASCADE,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS otp_codes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    finalidade TEXT NOT NULL,
    code_hash TEXT NOT NULL,
    expira_em TEXT NOT NULL,
    tentativas INTEGER NOT NULL DEFAULT 0,
    usado INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS auditoria (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    user_nome TEXT,
    acao TEXT NOT NULL,
    alvo TEXT DEFAULT '',
    detalhe TEXT DEFAULT '',
    ip TEXT DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS indicacoes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    candidato_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    para_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    por_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    mensagem TEXT DEFAULT '',
    visto_em TEXT,
    created_at TEXT NOT NULL,
    UNIQUE (candidato_id, para_user_id)
);

CREATE TABLE IF NOT EXISTS configuracoes (
    chave TEXT PRIMARY KEY,
    valor TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS avisos_enviados (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    candidato_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    vaga_id INTEGER REFERENCES vagas(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_avisos_cand ON avisos_enviados(candidato_id, created_at);

CREATE TABLE IF NOT EXISTS vaga_visualizacoes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    vaga_id INTEGER NOT NULL REFERENCES vagas(id) ON DELETE CASCADE,
    visitante TEXT NOT NULL,
    dia TEXT NOT NULL,
    origem TEXT NOT NULL DEFAULT 'direto',
    created_at TEXT NOT NULL,
    UNIQUE (vaga_id, visitante, dia)
);
CREATE INDEX IF NOT EXISTS idx_visu_vaga ON vaga_visualizacoes(vaga_id, dia);

CREATE TABLE IF NOT EXISTS tarefas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tipo TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'executando',
    progresso INTEGER NOT NULL DEFAULT 0,
    total INTEGER NOT NULL DEFAULT 0,
    mensagem TEXT DEFAULT '',
    resultado TEXT DEFAULT '{}',
    criado_por INTEGER,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cv_hashes (
    hash TEXT PRIMARY KEY,
    candidato_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS entrevistas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    candidatura_id INTEGER NOT NULL REFERENCES candidaturas(id) ON DELETE CASCADE,
    inicio TEXT NOT NULL,              -- horário local de Carpina (UTC-3), 'YYYY-MM-DDTHH:MM'
    duracao_min INTEGER NOT NULL DEFAULT 30,
    modalidade TEXT NOT NULL DEFAULT 'presencial',
    local TEXT DEFAULT '',
    observacao TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'agendada',  -- agendada, confirmada, remarcar, cancelada, realizada
    resposta TEXT DEFAULT '',
    sequencia INTEGER NOT NULL DEFAULT 0,
    criado_por INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_entrev_cand ON entrevistas(candidatura_id);

CREATE TABLE IF NOT EXISTS candidato_notas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    candidato_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    autor_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    autor_nome TEXT DEFAULT '',
    autor_loja_id INTEGER,
    texto TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_notas_cand ON candidato_notas(candidato_id);

CREATE TABLE IF NOT EXISTS candidato_marcadores (
    candidato_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    marcador TEXT NOT NULL COLLATE NOCASE,
    PRIMARY KEY (candidato_id, marcador)
);

CREATE TABLE IF NOT EXISTS favoritos (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    candidato_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    PRIMARY KEY (user_id, candidato_id)
);

CREATE TABLE IF NOT EXISTS duplicados_ignorados (
    a INTEGER NOT NULL,
    b INTEGER NOT NULL,
    PRIMARY KEY (a, b)
);

CREATE TABLE IF NOT EXISTS buscadores_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    canal TEXT NOT NULL,
    url TEXT NOT NULL,
    acao TEXT NOT NULL,
    ok INTEGER NOT NULL DEFAULT 0,
    resposta TEXT DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS teste_sessoes (
    vaga_id INTEGER NOT NULL REFERENCES vagas(id) ON DELETE CASCADE,
    candidato_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    iniciado_em REAL NOT NULL,
    PRIMARY KEY (vaga_id, candidato_id)
);

CREATE TABLE IF NOT EXISTS cadastros_loja (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    loja_id INTEGER REFERENCES lojas(id) ON DELETE CASCADE,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    nova_loja INTEGER NOT NULL DEFAULT 1,
    dados TEXT NOT NULL,
    analise TEXT,
    status TEXT NOT NULL DEFAULT 'aguardando_email',  -- aguardando_email, aprovado_auto, pendente, aprovado, reprovado
    motivo TEXT DEFAULT '',
    decidido_por INTEGER REFERENCES users(id) ON DELETE SET NULL,
    decidido_em TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS convites_vaga (
    vaga_id INTEGER NOT NULL REFERENCES vagas(id) ON DELETE CASCADE,
    candidato_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    convidado_por INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (vaga_id, candidato_id)
);

CREATE TABLE IF NOT EXISTS rate_limits (
    chave TEXT NOT NULL,
    ts REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_rl ON rate_limits(chave, ts);

CREATE INDEX IF NOT EXISTS idx_indic_para ON indicacoes(para_user_id);
CREATE INDEX IF NOT EXISTS idx_vagas_status ON vagas(status);
CREATE INDEX IF NOT EXISTS idx_cand_vaga ON candidaturas(vaga_id);
CREATE INDEX IF NOT EXISTS idx_cand_user ON candidaturas(candidato_id);
CREATE INDEX IF NOT EXISTS idx_otp_user ON otp_codes(user_id, finalidade);
CREATE INDEX IF NOT EXISTS idx_audit_data ON auditoria(created_at);
"""


def agora():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


FUSO_LOCAL = timezone(timedelta(hours=-3))  # Carpina/PE: UTC-3, sem horário de verão


def agora_local():
    return datetime.now(FUSO_LOCAL)


def hoje_local():
    return agora_local().strftime("%Y-%m-%d")


def utc_iso(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_dt(s):
    if not s:
        return None
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def connect(path):
    conn = sqlite3.connect(path, timeout=15, detect_types=0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 15000")
    return conn


def get_db():
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE_PATH"])
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def q(sql, params=(), one=False):
    cur = get_db().execute(sql, params)
    rows = cur.fetchall()
    if one:
        return dict(rows[0]) if rows else None
    return [dict(r) for r in rows]


def x(sql, params=()):
    db = get_db()
    cur = db.execute(sql, params)
    db.commit()
    return cur.lastrowid


SETORES_PADRAO = ["Comercial", "Marketing", "Administrativo", "Estacionamento"]


def _colunas(conn, tabela):
    return {r[1] for r in conn.execute(f"PRAGMA table_info({tabela})")}


def _migrar(conn):
    """Migrações incrementais para bancos criados por versões anteriores."""
    # 1) papel 'interno' na CHECK da tabela users (SQLite exige recriar a tabela)
    sql_users = conn.execute("SELECT sql FROM sqlite_master WHERE name = 'users'").fetchone()[0]
    if "'interno'" not in sql_users:
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("BEGIN")
        conn.execute(sql_users.replace("CREATE TABLE users", "CREATE TABLE users_nova", 1)
                     .replace("'admin','lojista','candidato'", "'admin','lojista','interno','candidato'"))
        conn.execute("INSERT INTO users_nova SELECT * FROM users")
        conn.execute("DROP TABLE users")
        conn.execute("ALTER TABLE users_nova RENAME TO users")
        conn.execute("COMMIT")
        conn.execute("PRAGMA foreign_keys = ON")
    # 2) colunas novas
    novas = {
        "lojas": [("tipo", "TEXT NOT NULL DEFAULT 'loja'"), ("cnpj", "TEXT"), ("razao_social", "TEXT DEFAULT ''"),
                  ("telefone", "TEXT DEFAULT ''"), ("email", "TEXT DEFAULT ''"), ("origem", "TEXT NOT NULL DEFAULT 'admin'")],
        "users": [("receber_resumo", "INTEGER NOT NULL DEFAULT 1"), ("gestor_equipe", "INTEGER NOT NULL DEFAULT 0")],
        "vagas": [("pcd", "INTEGER NOT NULL DEFAULT 0"), ("prazo_avisado_em", "TEXT"),
                  ("perguntas", "TEXT"), ("fit_perfil", "TEXT"), ("teste", "TEXT")],
        "candidaturas": [("etapa_alcancada", "TEXT NOT NULL DEFAULT 'recebida'"), ("origem", "TEXT NOT NULL DEFAULT ''"),
                         ("respostas", "TEXT"), ("atende_obrigatorias", "INTEGER"), ("desejaveis_pct", "INTEGER"),
                         ("fit_pct", "INTEGER"), ("teste_nota", "INTEGER"), ("teste_detalhe", "TEXT"), ("ia_respostas", "TEXT")],
        "candidatos": [("cv_texto", "TEXT"), ("cv_analise", "TEXT"),
                       ("origem", "TEXT NOT NULL DEFAULT 'cadastro'"), ("importado_por", "INTEGER"),
                       ("receber_avisos", "INTEGER NOT NULL DEFAULT 1"),
                       ("lgpd_aviso_em", "TEXT"), ("retencao_aviso_em", "TEXT"), ("fit_perfil", "TEXT")],
    }
    for tabela, cols in novas.items():
        existentes = _colunas(conn, tabela)
        for nome, tipo in cols:
            if nome not in existentes:
                conn.execute(f"ALTER TABLE {tabela} ADD COLUMN {nome} {tipo}")
                if (tabela, nome) == ("users", "gestor_equipe"):
                    _definir_gestores(conn)


def _definir_gestores(conn):
    """Na primeira vez: em cada loja, o lojista ativo mais antigo passa a gerenciar a equipe."""
    conn.execute("""UPDATE users SET gestor_equipe = 1 WHERE id IN (
                      SELECT MIN(u.id) FROM users u JOIN lojas l ON l.id = u.loja_id
                      WHERE u.role = 'lojista' AND u.ativo = 1 AND l.tipo = 'loja' GROUP BY u.loja_id)""")


def _completar_decisoes_lgpd(conn):
    """Respostas de titulares gravadas antes de o nome ser registrado: identifica pelo perfil
    (se ainda existe) ou pelo nome do arquivo importado, guardado na auditoria."""
    rows = conn.execute("""SELECT id, alvo FROM auditoria WHERE acao IN ('titular_excluiu_dados','titular_manteve_dados')
                           AND (detalhe = '' OR detalhe = 'pelo link do e-mail')""").fetchall()
    for r in rows:
        uid = (r["alvo"] or "").split(":")[-1]
        u = conn.execute("SELECT nome, email FROM users WHERE id = ?", (uid,)).fetchone() if uid.isdigit() else None
        if u:
            from .lgpd import mascara_email
            det = f"{u['nome']} · {mascara_email(u['email'])}"
        else:
            imp = conn.execute("""SELECT detalhe FROM auditoria WHERE alvo = ? AND acao = 'importou_cv'
                                  ORDER BY id DESC LIMIT 1""", (r["alvo"],)).fetchone()
            arq = (imp["detalhe"].split(": ", 1)[-1] if imp else "") or "não identificado"
            det = f"Perfil importado do arquivo “{arq}”"
        conn.execute("UPDATE auditoria SET detalhe = ? WHERE id = ?", (det, r["id"]))


def init_db(app):
    import os
    os.makedirs(app.config["DATA_DIR"], exist_ok=True)
    os.makedirs(app.config["UPLOAD_DIR"], exist_ok=True)
    conn = connect(app.config["DATABASE_PATH"])
    conn.execute("PRAGMA journal_mode = WAL")
    conn.executescript(SCHEMA)
    _migrar(conn)
    # tarefas cortadas por reinício/deploy não podem ficar "em andamento" para sempre
    conn.execute("UPDATE tarefas SET status = 'interrompida', mensagem = mensagem || ' — interrompida (servidor reiniciado)' "
                 "WHERE status = 'executando' AND replace(replace(updated_at, 'T', ' '), 'Z', '') < datetime('now', '-30 seconds')")
    conn.execute("""UPDATE candidaturas SET etapa_alcancada = status
                    WHERE status IN ('em_analise','entrevista','proposta','aprovada') AND etapa_alcancada = 'recebida'""")
    _completar_decisoes_lgpd(conn)
    # aviso LGPD automático vale para quem for importado a partir de agora (os antigos: botão "Enviar agora")
    conn.execute("INSERT OR IGNORE INTO configuracoes (chave, valor) VALUES ('lgpd_auto_desde', ?)", (agora(),))
    if conn.execute("SELECT COUNT(*) FROM areas").fetchone()[0] == 0:
        conn.executemany("INSERT INTO areas (nome) VALUES (?)", [(a,) for a in AREAS_PADRAO])
    if conn.execute("SELECT COUNT(*) FROM lojas WHERE tipo = 'setor'").fetchone()[0] == 0:
        conn.executemany("INSERT INTO lojas (nome, segmento, tipo, created_at) VALUES (?, 'Setor interno', 'setor', ?)",
                         [(s, agora()) for s in SETORES_PADRAO])
    conn.commit()
    conn.close()
