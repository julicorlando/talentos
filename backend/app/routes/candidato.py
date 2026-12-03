import json
import time
import os
import secrets

from flask import Blueprint, current_app, g, jsonify, request, send_file

from .. import entrevistas as ent_mod
from .. import etapas
from ..routes.publico import ORIGENS
from ..rotinas import inscricoes_abertas_sql
from ..converter import ErroConversao, nome_pdf, para_pdf
from ..db import agora, q, x
from ..security import auditar, confere_senha, erro, fecha_sessao, requer
from ..analise_cv import extrair_texto
from ..compactar import compactar_pdf
from ..servicos import (CAMPOS_BOOL, CAMPOS_PERFIL, LIMITES, SQL_VAGA, STATUS_LABEL, agendar_ia, analisar_cv, aplica_analise_ao_perfil,
                        areas_do_candidato, caminho_cv, carrega_candidato, formata_vaga)
from ..triagem import calcula

bp = Blueprint("candidato", __name__, url_prefix="/api/candidato")


@bp.get("/perfil")
@requer("candidato")
def get_perfil():
    return jsonify(carrega_candidato(g.user["id"]))


@bp.put("/perfil")
@requer("candidato")
def put_perfil():
    d = request.get_json(silent=True) or {}
    uid = g.user["id"]
    sets, params = [], []
    for campo in CAMPOS_PERFIL:
        if campo not in d:
            continue
        val = d[campo]
        if campo in CAMPOS_BOOL:
            val = 1 if val else 0
        elif campo == "turnos":
            if isinstance(val, list):
                val = ",".join(t for t in val if t in ("manha", "tarde", "noite", "integral", "flexivel"))
        else:
            val = str(val or "").strip()[: LIMITES.get(campo, 500)]
        sets.append(f"{campo} = ?")
        params.append(val)
    nome = (d.get("nome") or "").strip()
    if nome:
        if len(nome) < 3:
            return erro("Informe seu nome completo.")
        x("UPDATE users SET nome = ? WHERE id = ?", (nome[:120], uid))
    if sets:
        sets.append("updated_at = ?")
        params.append(agora())
        x(f"UPDATE candidatos SET {', '.join(sets)} WHERE user_id = ?", (*params, uid))
    if "area_ids" in d and isinstance(d["area_ids"], list):
        validas = {a["id"] for a in q("SELECT id FROM areas WHERE ativo = 1")}
        ids = [int(a) for a in d["area_ids"] if str(a).isdigit() and int(a) in validas][:5]
        x("DELETE FROM candidato_areas WHERE user_id = ?", (uid,))
        for a in ids:
            x("INSERT INTO candidato_areas (user_id, area_id) VALUES (?,?)", (uid, a))
    recalcula_scores(uid)
    return jsonify(carrega_candidato(uid))


def recalcula_scores(uid):
    cand = q("SELECT * FROM candidatos WHERE user_id = ?", (uid,), one=True)
    areas = areas_do_candidato(uid)
    for c in q("""SELECT c.id, v.* FROM candidaturas c JOIN vagas v ON v.id = c.vaga_id
                  WHERE c.candidato_id = ? AND v.status != 'encerrada'""", (uid,)):
        score, _ = calcula(cand, areas, c)
        x("UPDATE candidaturas SET score = ? WHERE id = ?", (score, c["id"]))


@bp.post("/cv")
@requer("candidato")
def enviar_cv():
    f = request.files.get("arquivo")
    if not f or not f.filename:
        return erro("Selecione o arquivo do currículo (PDF ou Word).")
    dados = f.read(current_app.config["MAX_CV_MB"] * 1024 * 1024 + 1)
    if len(dados) > current_app.config["MAX_CV_MB"] * 1024 * 1024:
        return erro(f"O arquivo deve ter no máximo {current_app.config['MAX_CV_MB']} MB.")
    try:
        dados, _formato = para_pdf(dados, f.filename)  # Word (.docx/.doc/.odt/.rtf) vira PDF aqui
    except ErroConversao as e:
        return erro(str(e))
    uid = g.user["id"]
    antigo = q("SELECT cv_arquivo FROM candidatos WHERE user_id = ?", (uid,), one=True)
    nome = f"{uid}_{secrets.token_hex(12)}.pdf"
    compactado, _info = compactar_pdf(dados)
    with open(caminho_cv(nome), "wb") as out:
        out.write(compactado)
    original = nome_pdf(f.filename)
    texto = extrair_texto(dados)
    analise = analisar_cv(texto, original)
    x("""UPDATE candidatos SET cv_arquivo = ?, cv_nome_original = ?, cv_enviado_em = ?, cv_texto = ?, cv_analise = ?,
         updated_at = ? WHERE user_id = ?""",
      (nome, original, agora(), texto, json.dumps(analise, ensure_ascii=False), agora(), uid))
    aplica_analise_ao_perfil(uid, analise)
    recalcula_scores(uid)
    agendar_ia(uid)
    if antigo and antigo["cv_arquivo"]:
        try:
            os.remove(caminho_cv(antigo["cv_arquivo"]))
        except OSError:
            pass
    return jsonify(carrega_candidato(uid))


@bp.get("/cv")
@requer("candidato")
def baixar_cv():
    c = q("SELECT cv_arquivo, cv_nome_original FROM candidatos WHERE user_id = ?", (g.user["id"],), one=True)
    if not c or not c["cv_arquivo"] or not os.path.exists(caminho_cv(c["cv_arquivo"])):
        return erro("Nenhum currículo enviado.", 404)
    return send_file(caminho_cv(c["cv_arquivo"]), mimetype="application/pdf",
                     download_name=c["cv_nome_original"] or "curriculo.pdf")


@bp.delete("/cv")
@requer("candidato")
def remover_cv():
    c = q("SELECT cv_arquivo FROM candidatos WHERE user_id = ?", (g.user["id"],), one=True)
    if c and c["cv_arquivo"]:
        try:
            os.remove(caminho_cv(c["cv_arquivo"]))
        except OSError:
            pass
    x("UPDATE candidatos SET cv_arquivo = NULL, cv_nome_original = NULL, cv_enviado_em = NULL, cv_texto = NULL, "
      "cv_analise = NULL WHERE user_id = ?",
      (g.user["id"],))
    return jsonify(carrega_candidato(g.user["id"]))


@bp.get("/candidaturas")
@requer("candidato")
def minhas_candidaturas():
    rows = q("""SELECT c.id, c.status, c.etapa_alcancada, c.created_at, c.updated_at, v.id AS vaga_id, v.titulo, v.status AS vaga_status,
                       v.confidencial, l.nome AS loja_nome
                FROM candidaturas c JOIN vagas v ON v.id = c.vaga_id LEFT JOIN lojas l ON l.id = v.loja_id
                WHERE c.candidato_id = ? ORDER BY c.created_at DESC""", (g.user["id"],))
    for r in rows:
        r["status_label"] = STATUS_LABEL.get(r["status"], r["status"])
        if r["confidencial"]:
            r["loja_nome"] = "Confidencial"
        r["historico"] = {h["status"]: h["created_at"] for h in
                          q("SELECT status, MIN(created_at) AS created_at FROM candidatura_historico WHERE candidatura_id = ? GROUP BY status", (r["id"],))}
        r["historico"].setdefault("recebida", r["created_at"])
        r["entrevistas"] = [ent_mod.formata(e) for e in q(
            "SELECT id, inicio, duracao_min, modalidade, local, observacao, status, resposta FROM entrevistas "
            "WHERE candidatura_id = ? AND status != 'realizada' ORDER BY inicio DESC LIMIT 3", (r["id"],))]
    return jsonify(rows)


@bp.post("/entrevistas/<int:eid>/responder")
@requer("candidato")
def responder_entrevista(eid):
    from .. import mailer
    e = q("""SELECT e.*, c.candidato_id, c.vaga_id FROM entrevistas e JOIN candidaturas c ON c.id = e.candidatura_id
             WHERE e.id = ?""", (eid,), one=True)
    if not e or e["candidato_id"] != g.user["id"]:
        return erro("Entrevista não encontrada.", 404)
    if e["status"] in ("cancelada", "realizada"):
        return erro("Esta entrevista não está mais ativa.")
    d = request.get_json(silent=True) or {}
    status = {"confirmar": "confirmada", "remarcar": "remarcar"}.get(d.get("resposta"))
    if not status:
        return erro("Resposta inválida.")
    mensagem = str(d.get("mensagem") or "").strip()[:500]
    if status == "remarcar" and not mensagem:
        return erro("Conte quais dias e horários são melhores para você.")
    x("UPDATE entrevistas SET status = ?, resposta = ?, updated_at = ? WHERE id = ?", (status, mensagem, agora(), eid))
    e = q("SELECT * FROM entrevistas WHERE id = ?", (eid,), one=True)
    ctx = ent_mod.contexto(e["candidatura_id"])
    dest = q("SELECT nome, email, role FROM users WHERE id = ? AND ativo = 1", (e["criado_por"],), one=True) if e["criado_por"] else None
    if dest:
        base = {"admin": "/admin", "lojista": "/painel", "interno": "/interno"}.get(dest["role"], "/admin")
        link = f"{current_app.config['PUBLIC_URL']}{base}/vagas/{ctx['vaga_id']}"
        mailer.enviar_lote([mailer.montar_resposta_entrevista(dest["email"], dest["nome"], g.user["nome"], ctx["titulo"], e, link)])
    return jsonify(ent_mod.formata(e))


@bp.post("/vagas/<int:vid>/candidatar")
@requer("candidato")
def candidatar(vid):
    uid = g.user["id"]
    vaga = q("SELECT * FROM vagas WHERE id = ?", (vid,), one=True)
    if not vaga or vaga["status"] != "aberta":
        return erro("Esta vaga não está aberta para candidaturas.", 400)
    if not formata_vaga(vaga)["inscricoes_abertas"]:
        return erro("As inscrições para esta vaga foram encerradas.", 400)
    cand = q("SELECT * FROM candidatos WHERE user_id = ?", (uid,), one=True)
    if not cand.get("telefone") or not cand.get("escolaridade") or not cand.get("cidade"):
        return erro("Complete seu perfil (telefone, cidade e escolaridade) antes de se candidatar.", 400,
                    codigo="perfil_incompleto")
    if q("SELECT id FROM candidaturas WHERE vaga_id = ? AND candidato_id = ?", (vid, uid), one=True):
        x("UPDATE candidaturas SET status = 'recebida', updated_at = ? WHERE vaga_id = ? AND candidato_id = ? "
          "AND status = 'desistiu'", (agora(), vid, uid))
        return jsonify({"ok": True, "mensagem": "Você já se candidatou a esta vaga."})
    corpo = request.get_json(silent=True) or {}
    perguntas = etapas.carrega_json(vaga["perguntas"], [])
    vaga_fit = etapas.carrega_json(vaga["fit_perfil"])
    teste = etapas.carrega_json(vaga["teste"])
    # 1 e 3: perguntas eliminatórias e situacionais
    respostas = etapas.limpa_respostas(perguntas, corpo.get("respostas"))
    falta = etapas.faltando(perguntas, respostas)
    if falta:
        return erro(f"Responda a pergunta: “{falta}”", 400, codigo="etapas")
    # 2: fit cultural (fica salvo no perfil e vale para as próximas vagas)
    if vaga_fit:
        fit = etapas.normaliza_fit(corpo.get("fit")) or etapas.carrega_json(cand.get("fit_perfil"))
        if not fit:
            return erro("Conte como você prefere trabalhar (as 6 escalas) para concluir.", 400, codigo="etapas")
        x("UPDATE candidatos SET fit_perfil = ? WHERE user_id = ?", (json.dumps(fit), uid))
    # 4: teste (corrigido no servidor; o tempo conta a partir de quando o candidato abriu o teste)
    teste_nota = teste_detalhe = None
    if teste:
        sessao = q("SELECT iniciado_em FROM teste_sessoes WHERE vaga_id = ? AND candidato_id = ?", (vid, uid), one=True)
        if not sessao:
            return erro("Faça o teste rápido da vaga para concluir.", 400, codigo="etapas")
        teste_nota, det = etapas.corrigir(teste, corpo.get("teste_respostas"))
        duracao = time.time() - sessao["iniciado_em"]
        det["minutos"] = round(duracao / 60, 1)
        det["fora_do_tempo"] = bool(teste["tempo_min"]) and duracao > teste["tempo_min"] * 60 + 90
        teste_detalhe = json.dumps(det, ensure_ascii=False)
    score, _ = calcula(cand, areas_do_candidato(uid), vaga)
    av = etapas.avaliar_perguntas(perguntas, respostas)
    now = agora()
    origem = str(corpo.get("origem") or "")[:20]
    origem = origem if origem in ORIGENS else "site"
    cid = x("""INSERT INTO candidaturas (vaga_id, candidato_id, score, origem, respostas, atende_obrigatorias, desejaveis_pct,
                                         teste_nota, teste_detalhe, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (vid, uid, score, origem, json.dumps(respostas, ensure_ascii=False) if respostas else None,
             None if av["atende_obrigatorias"] is None else int(av["atende_obrigatorias"]), av["desejaveis_pct"],
             teste_nota, teste_detalhe, now, now))
    if any(p["tipo"] == "aberta" for p in perguntas):
        etapas.agendar_ia_situacionais(current_app._get_current_object(), cid)
    return jsonify({"ok": True, "mensagem": "Candidatura enviada! Acompanhe o andamento em Minhas candidaturas."})


@bp.post("/vagas/<int:vid>/teste")
@requer("candidato")
def iniciar_teste(vid):
    """Entrega as questões (sem gabarito) e marca o início; abrir de novo não reinicia o tempo."""
    vaga = q("SELECT * FROM vagas WHERE id = ? AND status = 'aberta'", (vid,), one=True)
    teste = etapas.carrega_json(vaga["teste"]) if vaga else None
    if not teste:
        return erro("Esta vaga não tem teste.", 404)
    uid = g.user["id"]
    x("INSERT OR IGNORE INTO teste_sessoes (vaga_id, candidato_id, iniciado_em) VALUES (?,?,?)", (vid, uid, time.time()))
    ini = q("SELECT iniciado_em FROM teste_sessoes WHERE vaga_id = ? AND candidato_id = ?", (vid, uid), one=True)["iniciado_em"]
    restante = max(0, int(teste["tempo_min"] * 60 - (time.time() - ini))) if teste["tempo_min"] else None
    return jsonify({**etapas.teste_para_candidato(teste), "segundos_restantes": restante})


@bp.put("/fit")
@requer("candidato")
def salvar_fit():
    fit = etapas.normaliza_fit((request.get_json(silent=True) or {}).get("fit"))
    if not fit:
        return erro("Responda as 6 escalas.")
    x("UPDATE candidatos SET fit_perfil = ? WHERE user_id = ?", (json.dumps(fit), g.user["id"]))
    return jsonify({"fit_perfil": fit})


@bp.get("/fit/eixos")
@requer("candidato")
def eixos_fit():
    return jsonify(etapas.EIXOS_FIT)


@bp.post("/candidaturas/<int:cid>/desistir")
@requer("candidato")
def desistir(cid):
    x("UPDATE candidaturas SET status = 'desistiu', updated_at = ? WHERE id = ? AND candidato_id = ?",
      (agora(), cid, g.user["id"]))
    return jsonify({"ok": True})


@bp.get("/meus-dados")
@requer("candidato")
def exportar():
    """LGPD: portabilidade dos dados do titular."""
    uid = g.user["id"]
    dados = {
        "perfil": carrega_candidato(uid),
        "candidaturas": q("""SELECT v.titulo, c.status, c.created_at, c.respostas, c.teste_nota FROM candidaturas c
                             JOIN vagas v ON v.id = c.vaga_id WHERE c.candidato_id = ?""", (uid,)),
        "acessos_ao_seu_perfil": q("""SELECT user_nome AS quem, acao, created_at FROM auditoria
                                      WHERE alvo = ? ORDER BY id DESC LIMIT 200""", (f"candidato:{uid}",)),
    }
    resp = current_app.response_class(json.dumps(dados, ensure_ascii=False, indent=2), mimetype="application/json")
    resp.headers["Content-Disposition"] = "attachment; filename=meus-dados-banco-de-talentos.json"
    return resp


@bp.post("/excluir-conta")
@requer("candidato")
def excluir_conta():
    d = request.get_json(silent=True) or {}
    if not confere_senha(d.get("senha") or "", g.user["senha_hash"]):
        return erro("Senha incorreta.")
    uid = g.user["id"]
    c = q("SELECT cv_arquivo FROM candidatos WHERE user_id = ?", (uid,), one=True)
    if c and c["cv_arquivo"]:
        try:
            os.remove(caminho_cv(c["cv_arquivo"]))
        except OSError:
            pass
    auditar("conta_excluida_pelo_titular", f"user:{uid}")
    x("DELETE FROM users WHERE id = ?", (uid,))
    return fecha_sessao(jsonify({"ok": True}))


@bp.get("/vagas-sugeridas")
@requer("candidato")
def sugeridas():
    uid = g.user["id"]
    cand = q("SELECT * FROM candidatos WHERE user_id = ?", (uid,), one=True)
    areas = areas_do_candidato(uid)
    ja = {r["vaga_id"] for r in q("SELECT vaga_id FROM candidaturas WHERE candidato_id = ?", (uid,))}
    out = []
    for v in q(SQL_VAGA + " WHERE " + inscricoes_abertas_sql("v")):
        if v["id"] in ja:
            continue
        score, _ = calcula(cand, areas, v)
        fv = formata_vaga(v, publico=True)
        fv["aderencia"] = score
        out.append(fv)
    out.sort(key=lambda v: -v["aderencia"])
    return jsonify(out[:6])


@bp.post("/confirmar-atual")
@requer("candidato")
def confirmar_atual():
    x("UPDATE candidatos SET updated_at = ? WHERE user_id = ?", (agora(), g.user["id"]))
    return jsonify(carrega_candidato(g.user["id"]))
