import json
import os

from flask import current_app

from .db import ESCOLARIDADES, STATUS_CANDIDATURA, TIPOS_CONTRATO, TURNOS, q
from .triagem import completude

ESC_LABEL = dict(ESCOLARIDADES)
TURNO_LABEL = dict(TURNOS)
CONTRATO_LABEL = dict(TIPOS_CONTRATO)
STATUS_LABEL = dict(STATUS_CANDIDATURA)

CAMPOS_PERFIL = ["telefone", "whatsapp", "cidade", "bairro", "escolaridade", "curso", "resumo", "experiencias",
                 "habilidades", "turnos", "pretensao_salarial", "disponibilidade_imediata", "primeiro_emprego",
                 "pcd", "linkedin", "no_banco", "receber_avisos"]
CAMPOS_BOOL = {"whatsapp", "disponibilidade_imediata", "primeiro_emprego", "pcd", "no_banco", "receber_avisos"}
LIMITES = {"resumo": 2000, "experiencias": 5000, "habilidades": 1000, "curso": 200, "linkedin": 300,
           "telefone": 30, "cidade": 80, "bairro": 80, "pretensao_salarial": 60}


def areas_do_candidato(uid):
    return [r["area_id"] for r in q("SELECT area_id FROM candidato_areas WHERE user_id = ?", (uid,))]


def carrega_candidato(uid, incluir_contato=True):
    row = q("""SELECT u.id, u.nome, u.email, u.created_at, u.ativo, c.*
               FROM users u JOIN candidatos c ON c.user_id = u.id WHERE u.id = ?""", (uid,), one=True)
    if not row:
        return None
    return formata_candidato(row, areas_do_candidato(uid), incluir_contato)


def formata_candidato(row, area_ids, incluir_contato=True):
    c = dict(row)
    c["id"] = c.get("id") or c.get("user_id")
    c["area_ids"] = area_ids
    nomes = {a["id"]: a["nome"] for a in q("SELECT id, nome FROM areas")}
    c["areas"] = [nomes[a] for a in area_ids if a in nomes]
    c["escolaridade_label"] = ESC_LABEL.get(c.get("escolaridade") or "", "")
    c["turnos_lista"] = [t for t in (c.get("turnos") or "").split(",") if t]
    c["completude"] = completude(c, len(area_ids))
    c["tem_cv"] = bool(c.get("cv_arquivo"))
    from .etapas import carrega_json
    c["fit_perfil"] = carrega_json(c.get("fit_perfil"))
    for b in CAMPOS_BOOL:
        if b in c:
            c[b] = bool(c[b])
    c.pop("cv_arquivo", None)
    c.pop("cv_texto", None)
    try:
        c["cv_analise"] = json.loads(c["cv_analise"]) if c.get("cv_analise") else None
    except ValueError:
        c["cv_analise"] = None
    c["importado"] = c.get("origem") == "importado"
    if not incluir_contato:
        for k in ("email", "telefone", "linkedin"):
            c.pop(k, None)
    return c


def formata_vaga(v, publico=False):
    v = dict(v)
    v["tipo_contrato_label"] = CONTRATO_LABEL.get(v.get("tipo_contrato") or "", "")
    v["turno_label"] = TURNO_LABEL.get(v.get("turno") or "", "")
    v["escolaridade_label"] = ESC_LABEL.get(v.get("escolaridade_min") or "", "")
    v["confidencial"] = bool(v.get("confidencial"))
    v["pcd"] = bool(v.get("pcd"))
    from .db import hoje_local
    encerra = (v.get("encerra_em") or "")[:10]
    v["inscricoes_abertas"] = v.get("status") == "aberta" and (not encerra or encerra >= hoje_local())
    v.pop("prazo_avisado_em", None)
    from .etapas import carrega_json, teste_para_candidato
    v["perguntas"] = carrega_json(v.get("perguntas"), [])
    v["fit_perfil"] = carrega_json(v.get("fit_perfil"))
    v["teste"] = carrega_json(v.get("teste"))
    if publico:
        # o candidato só vê o resumo das etapas; as questões do teste chegam ao iniciar, sem gabarito
        v["etapas"] = {"perguntas": len([p for p in v["perguntas"] if p["tipo"] == "sim_nao"]),
                       "situacionais": len([p for p in v["perguntas"] if p["tipo"] == "aberta"]),
                       "fit": bool(v["fit_perfil"]),
                       "teste": {"questoes": len(v["teste"]["questoes"]), "tempo_min": v["teste"]["tempo_min"],
                                 "titulo": v["teste"]["titulo"]} if v["teste"] else None}
        v.pop("fit_perfil", None)
        v.pop("teste", None)
    if v["confidencial"] and publico:
        v["loja_nome"] = "Loja do Shopping Carpina (confidencial)"
        v.pop("loja_id", None)
    if publico:
        for k in ("palavras_chave", "criado_por", "pessoas_viram", "total_candidaturas"):
            v.pop(k, None)
    return v


SQL_VAGA = """SELECT v.*, l.nome AS loja_nome, l.segmento AS loja_segmento, a.nome AS area_nome,
  (SELECT COUNT(*) FROM candidaturas c WHERE c.vaga_id = v.id) AS total_candidaturas,
  (SELECT COUNT(DISTINCT vv.visitante) FROM vaga_visualizacoes vv WHERE vv.vaga_id = v.id) AS pessoas_viram
  FROM vagas v LEFT JOIN lojas l ON l.id = v.loja_id LEFT JOIN areas a ON a.id = v.area_id"""


def aplica_analise_ao_perfil(uid, analise, sobrescrever=False):
    """Preenche campos vazios do perfil com o que foi detectado no PDF."""
    from .db import x
    c = q("SELECT * FROM candidatos WHERE user_id = ?", (uid,), one=True)
    mapa = {"telefone": analise.get("telefone"), "cidade": analise.get("cidade"),
            "escolaridade": analise.get("escolaridade"),
            "habilidades": ", ".join(analise.get("habilidades") or [])}
    sets, params = [], []
    for campo, valor in mapa.items():
        if valor and (sobrescrever or not (c.get(campo) or "").strip()):
            sets.append(f"{campo} = ?")
            params.append(valor)
    if sets:
        x(f"UPDATE candidatos SET {', '.join(sets)} WHERE user_id = ?", (*params, uid))
    if analise.get("areas") and (sobrescrever or not q("SELECT 1 FROM candidato_areas WHERE user_id = ?", (uid,), one=True)):
        ids = {a["nome"]: a["id"] for a in q("SELECT id, nome FROM areas WHERE ativo = 1")}
        if sobrescrever and any(n in ids for n in analise["areas"]):
            x("DELETE FROM candidato_areas WHERE user_id = ?", (uid,))
        for nome in analise["areas"]:
            if nome in ids:
                x("INSERT OR IGNORE INTO candidato_areas (user_id, area_id) VALUES (?,?)", (uid, ids[nome]))


def caminho_cv(nome_arquivo):
    return os.path.join(current_app.config["UPLOAD_DIR"], nome_arquivo)


def opcoes():
    return {
        "escolaridades": [{"valor": k, "label": v} for k, v in ESCOLARIDADES],
        "turnos": [{"valor": k, "label": v} for k, v in TURNOS],
        "tipos_contrato": [{"valor": k, "label": v} for k, v in TIPOS_CONTRATO],
        "status_candidatura": [{"valor": k, "label": v} for k, v in STATUS_CANDIDATURA],
        "areas": q("SELECT id, nome FROM areas WHERE ativo = 1 ORDER BY nome"),
        "setores": [r["nome"] for r in q("SELECT nome FROM lojas WHERE tipo = 'setor' AND ativo = 1 ORDER BY nome")],
        "cidade_sede": current_app.config["CIDADE_SEDE"],
    }


def analisar_cv(texto, nome_arquivo=""):
    """Análise completa por regras (imediata). A IA, se configurada, é agendada à parte via agendar_ia()."""
    from .analise_cv import analisar
    setores = [r["nome"] for r in q("SELECT nome FROM lojas WHERE tipo = 'setor' AND ativo = 1")]
    return analisar(texto, nome_arquivo, setores)


def agendar_ia(uid):
    from flask import current_app
    from .analise_ia import agendar
    agendar(current_app._get_current_object(), uid)


def recalcula_candidaturas(uid):
    """Recalcula a aderência de todas as candidaturas abertas de um candidato."""
    from .db import x
    from .triagem import calcula
    cand = q("SELECT * FROM candidatos WHERE user_id = ?", (uid,), one=True)
    areas = areas_do_candidato(uid)
    for c in q("""SELECT c.id AS cid, v.* FROM candidaturas c JOIN vagas v ON v.id = c.vaga_id
                  WHERE c.candidato_id = ? AND v.status != 'encerrada'""", (uid,)):
        score, _ = calcula(cand, areas, c)
        x("UPDATE candidaturas SET score = ? WHERE id = ?", (score, c["cid"]))


def revisar_candidato(uid):
    """Revisão detalhada de um currículo já no banco: relê o PDF do zero, refaz a análise completa e,
    para perfis importados (sem dados digitados pela pessoa), atualiza nome, contato, cidade, escolaridade,
    áreas e habilidades usados na triagem. Perfis cadastrados pelo próprio candidato só têm a análise renovada.
    Devolve um resumo do que mudou."""
    import json
    from .analise_cv import extrair_texto
    from .db import agora, x
    c = q("""SELECT u.nome, u.email, cd.* FROM users u JOIN candidatos cd ON cd.user_id = u.id
             WHERE u.id = ? AND u.role = 'candidato'""", (uid,), one=True)
    if not c or not c["cv_arquivo"]:
        return {"id": uid, "status": "sem_pdf"}
    try:
        with open(caminho_cv(c["cv_arquivo"]), "rb") as fh:
            texto = extrair_texto(fh.read())
    except OSError:
        return {"id": uid, "nome": c["nome"], "status": "arquivo_ausente"}
    analise = analisar_cv(texto, c["cv_nome_original"] or "")
    antes = {"nome": c["nome"], "areas": [a for a in formata_candidato(c, areas_do_candidato(uid))["areas"]],
             "setores": (json.loads(c["cv_analise"] or "{}") or {}).get("setores_sugeridos", []),
             "escolaridade": c["escolaridade"] or "", "cidade": c["cidade"] or ""}
    x("UPDATE candidatos SET cv_texto = ?, cv_analise = ? WHERE user_id = ?",
      (texto, json.dumps(analise, ensure_ascii=False), uid))
    importado = c["origem"] == "importado"
    if not analise.get("tem_texto"):
        recalcula_candidaturas(uid)
        return {"id": uid, "nome": c["nome"], "status": "sem_texto", "importado": importado}
    if importado:
        aplica_analise_ao_perfil(uid, analise, sobrescrever=True)
        if analise.get("nome") and analise["nome"] != c["nome"]:
            x("UPDATE users SET nome = ? WHERE id = ?", (analise["nome"][:120], uid))
        x("UPDATE candidatos SET updated_at = ? WHERE user_id = ?", (agora(), uid))
    recalcula_candidaturas(uid)
    agendar_ia(uid)
    depois_c = q("SELECT u.nome, cd.* FROM users u JOIN candidatos cd ON cd.user_id = u.id WHERE u.id = ?", (uid,), one=True)
    depois = {"nome": depois_c["nome"], "areas": formata_candidato(depois_c, areas_do_candidato(uid))["areas"],
              "setores": analise.get("setores_sugeridos", []), "escolaridade": depois_c["escolaridade"] or "",
              "cidade": depois_c["cidade"] or ""}
    mudancas = {k: {"antes": antes[k], "depois": depois[k]} for k in antes if antes[k] != depois[k]}
    return {"id": uid, "nome": depois["nome"], "status": "atualizado" if mudancas else "sem_mudanca",
            "importado": importado, "mudancas": mudancas}


def mudar_etapa(cand, novo_status, notificar=True):
    """Muda a etapa de uma candidatura, registra no histórico e prepara o e-mail automático.
    Devolve a mensagem de e-mail (ou None) para envio em lote."""
    from .db import ETAPAS, agora, x
    from . import mailer
    if novo_status == cand["status"]:
        return None
    alcancada = cand.get("etapa_alcancada") or "recebida"
    if novo_status in ETAPAS and ETAPAS.index(novo_status) > ETAPAS.index(alcancada if alcancada in ETAPAS else "recebida"):
        alcancada = novo_status
    if novo_status in ETAPAS and ETAPAS.index(novo_status) < ETAPAS.index(alcancada):
        alcancada = novo_status  # voltou uma etapa
    x("UPDATE candidaturas SET status = ?, etapa_alcancada = ?, updated_at = ? WHERE id = ?",
      (novo_status, alcancada, agora(), cand["id"]))
    x("INSERT INTO candidatura_historico (candidatura_id, status, created_at) VALUES (?,?,?)", (cand["id"], novo_status, agora()))
    if not notificar or novo_status in ("recebida", "desistiu"):
        return None
    u = q("""SELECT u.nome, u.email, cd.no_banco FROM users u JOIN candidatos cd ON cd.user_id = u.id
             WHERE u.id = ?""", (cand["candidato_id"],), one=True)
    if not u or u["email"].endswith(".invalid"):
        return None
    v = q("SELECT v.titulo, v.confidencial, l.nome AS loja FROM vagas v LEFT JOIN lojas l ON l.id = v.loja_id WHERE v.id = ?",
          (cand["vaga_id"],), one=True)
    loja = "Shopping Carpina" if v["confidencial"] or not v["loja"] else v["loja"]
    return mailer.montar_progresso(u["email"], u["nome"], v["titulo"], loja, novo_status, alcancada, bool(u["no_banco"]))
