"""Rotas compartilhadas entre admin (acesso total) e lojista (escopo da própria loja)."""
import csv
import hashlib
import io
import json
import os
import re
import secrets

from flask import Blueprint, Response, current_app, g, jsonify, request, send_file

from ..converter import EXTENSOES, ErroConversao, extensao, nome_pdf, para_pdf
from .. import avisos, mailer, seo
from .. import entrevistas as ent_mod
from .. import etapas

from ..analise_cv import extrair_texto
from ..compactar import compactar_pdf
from ..db import ESCOLARIDADE_NIVEL, STATUS_CANDIDATURA, agora, q, x
from ..security import auditar, erro, requer
from ..servicos import (SQL_VAGA, STATUS_LABEL, agendar_ia, mudar_etapa, revisar_candidato, analisar_cv, aplica_analise_ao_perfil, areas_do_candidato, caminho_cv,
                        carrega_candidato, formata_candidato, formata_vaga)
from ..triagem import calcula, norm

bp = Blueprint("recrutamento", __name__, url_prefix="/api/recrutamento")

CAMPOS_VAGA = ["titulo", "loja_id", "area_id", "descricao", "requisitos", "beneficios", "tipo_contrato", "turno",
               "salario", "escolaridade_min", "palavras_chave", "quantidade", "status", "confidencial", "pcd", "encerra_em"]


def is_admin():
    return g.user["role"] == "admin"


def areas_permitidas():
    """None = todas as áreas."""
    if is_admin():
        return None
    ids = [r["area_id"] for r in q("SELECT area_id FROM lojista_areas WHERE user_id = ?", (g.user["id"],))]
    return ids or None


def vaga_no_escopo(vid):
    v = q(SQL_VAGA + " WHERE v.id = ?", (vid,), one=True)
    if not v:
        return None
    if is_admin() or (g.user["loja_id"] and v["loja_id"] == g.user["loja_id"]):
        return v
    return None


def candidato_no_escopo(uid):
    if is_admin():
        return True
    if q("SELECT 1 FROM indicacoes WHERE candidato_id = ? AND para_user_id = ?", (uid, g.user["id"]), one=True):
        return True
    if g.user["loja_id"] and q("""SELECT 1 FROM candidaturas c JOIN vagas v ON v.id = c.vaga_id
                                  WHERE c.candidato_id = ? AND v.loja_id = ?""", (uid, g.user["loja_id"]), one=True):
        return True
    if g.user["loja_id"] and sugerido_para_loja(uid, g.user["loja_id"]):
        return True
    if not g.user["ver_banco"]:
        return False
    c = q("SELECT no_banco FROM candidatos WHERE user_id = ?", (uid,), one=True)
    if not c or not c["no_banco"]:
        return False
    perm = areas_permitidas()
    return perm is None or bool(set(perm) & set(areas_do_candidato(uid)))


# ------------------------------------------------------------------ sugestões do banco para cada vaga
def areas_relacionadas(cand):
    """Áreas declaradas pelo candidato + áreas que a análise do currículo identificou."""
    ids = set(areas_do_candidato(cand["user_id"] if "user_id" in cand else cand["id"]))
    analise = cand.get("cv_analise")
    if isinstance(analise, str):
        analise = etapas.carrega_json(analise, {})
    nomes = set((analise or {}).get("areas") or [])
    if nomes:
        ids |= {a["id"] for a in q(f"SELECT id FROM areas WHERE nome IN ({','.join('?' * len(nomes))})", tuple(nomes))}
    return ids


SQL_BANCO_SUGESTOES = """SELECT u.id, u.nome, u.email, cd.* FROM users u JOIN candidatos cd ON cd.user_id = u.id
                         WHERE u.role = 'candidato' AND u.ativo = 1 AND cd.no_banco = 1
                           AND (u.email_verificado = 1 OR cd.origem = 'importado')"""


def sugestoes_para_vaga(vaga, limite=40):
    """Currículos do banco com área relacionada à vaga, ordenados pela triagem. Sem área na vaga, não há sugestão."""
    if not vaga.get("area_id"):
        return []
    ja = {r["candidato_id"] for r in q("SELECT candidato_id FROM candidaturas WHERE vaga_id = ?", (vaga["id"],))}
    convidados = {r["candidato_id"]: r["created_at"] for r in q("SELECT candidato_id, created_at FROM convites_vaga WHERE vaga_id = ?", (vaga["id"],))}
    out = []
    for r in q(SQL_BANCO_SUGESTOES):
        if r["id"] in ja or vaga["area_id"] not in areas_relacionadas(r):
            continue
        score, motivos = calcula(r, areas_do_candidato(r["id"]), vaga)
        out.append({"id": r["id"], "nome": r["nome"], "cidade": r.get("cidade"), "bairro": r.get("bairro"),
                    "escolaridade_label": formata_candidato(dict(r), [], False).get("escolaridade_label"),
                    "score": score, "motivos": motivos, "tem_cv": bool(r.get("cv_arquivo")),
                    "importado": r.get("origem") == "importado", "pode_convidar": not r["email"].endswith(".invalid"),
                    "convidado_em": convidados.get(r["id"]), "atualizado": r.get("updated_at")})
    out.sort(key=lambda i: -i["score"])
    return out[:limite]


def sugerido_para_loja(uid, loja_id):
    """O lojista pode abrir o perfil de quem aparece nas sugestões das vagas abertas da loja dele."""
    vagas = q("SELECT area_id FROM vagas WHERE loja_id = ? AND status IN ('aberta','pausada') AND area_id IS NOT NULL", (loja_id,))
    if not vagas:
        return False
    c = q("""SELECT u.id, cd.* FROM users u JOIN candidatos cd ON cd.user_id = u.id
             WHERE u.id = ? AND u.role = 'candidato' AND cd.no_banco = 1""", (uid,), one=True)
    return bool(c) and bool({v["area_id"] for v in vagas} & areas_relacionadas(c))


@bp.get("/vagas/<int:vid>/sugestoes")
@requer("admin", "lojista", "interno")
def sugestoes(vid):
    vaga = vaga_no_escopo(vid)
    if not vaga:
        return erro("Vaga não encontrada.", 404)
    itens = sugestoes_para_vaga(vaga)
    auditar("viu_sugestoes", f"vaga:{vid}", f"{len(itens)} sugestão(ões)")
    return jsonify({"tem_area": bool(vaga.get("area_id")), "area": vaga.get("area_nome"), "itens": itens})


@bp.post("/vagas/<int:vid>/sugestoes/<int:uid>/<acao>")
@requer("admin", "lojista", "interno")
def agir_sugestao(vid, uid, acao):
    vaga = vaga_no_escopo(vid)
    if not vaga or acao not in ("convidar", "adicionar"):
        return erro("Vaga não encontrada.", 404)
    sug = {s["id"]: s for s in sugestoes_para_vaga(vaga, limite=10000)}
    if uid not in sug:
        return erro("Este currículo não está entre as sugestões da vaga.", 404)
    cand = q("SELECT id, nome, email FROM users WHERE id = ?", (uid,), one=True)
    if acao == "convidar":
        if not sug[uid]["pode_convidar"]:
            return erro("Este currículo não tem e-mail. Use “Adicionar à vaga”.")
        if sug[uid]["convidado_em"]:
            return erro("Esta pessoa já foi convidada para a vaga.")
        x("INSERT INTO convites_vaga (vaga_id, candidato_id, convidado_por, created_at) VALUES (?,?,?,?)", (vid, uid, g.user["id"], agora()))
        loja = "Shopping Carpina" if vaga["confidencial"] or not vaga.get("loja_nome") else vaga["loja_nome"]
        link = f"{current_app.config['PUBLIC_URL']}/vagas/{vid}?o=convite"
        mailer.enviar_lote([mailer.montar_convite_vaga(cand["email"], cand["nome"], vaga["titulo"], loja, link)])
        auditar("convidou_para_vaga", f"candidato:{uid}", f"vaga {vid}")
        return jsonify({"ok": True, "mensagem": f"Convite enviado para {cand['nome'].split(' ')[0]}."})
    now = agora()
    x("""INSERT INTO candidaturas (vaga_id, candidato_id, score, origem, created_at, updated_at)
         VALUES (?,?,?,'banco',?,?)""", (vid, uid, sug[uid]["score"], now, now))
    auditar("adicionou_do_banco", f"candidato:{uid}", f"vaga {vid}")
    return jsonify({"ok": True, "mensagem": f"{cand['nome'].split(' ')[0]} foi adicionado(a) à vaga."})


# ------------------------------------------------------------------ vagas
@bp.get("/vagas")
@requer("admin", "lojista", "interno")
def listar_vagas():
    sql, params = SQL_VAGA + " WHERE 1=1", []
    if not is_admin():
        sql += " AND v.loja_id = ?"
        params.append(g.user["loja_id"] or -1)
    status = request.args.get("status")
    if status:
        sql += " AND v.status = ?"
        params.append(status)
    sql += " ORDER BY CASE v.status WHEN 'aberta' THEN 0 WHEN 'pausada' THEN 1 ELSE 2 END, v.created_at DESC"
    return jsonify([formata_vaga(v) for v in q(sql, params)])


def _dados_vaga(d):
    out = {}
    for k in CAMPOS_VAGA:
        if k not in d:
            continue
        v = d[k]
        if k in ("loja_id", "area_id"):
            v = int(v) if v not in (None, "", 0, "0") else None
        elif k == "quantidade":
            v = max(1, min(999, int(v or 1)))
        elif k in ("confidencial", "pcd"):
            v = 1 if v else 0
        elif k == "status":
            if v not in ("aberta", "pausada", "encerrada"):
                continue
        else:
            v = str(v or "").strip()[:5000]
        out[k] = v
    return out


def _etapas_vaga(d, dados):
    """Valida perguntas, fit e teste do corpo da requisição. Devolve mensagem de erro ou None."""
    if "perguntas" in d:
        perguntas, msg = etapas.normaliza_perguntas(d.get("perguntas"))
        if msg:
            return msg
        dados["perguntas"] = json.dumps(perguntas, ensure_ascii=False) if perguntas else None
    if "fit_perfil" in d:
        fit = etapas.normaliza_fit(d.get("fit_perfil"))
        dados["fit_perfil"] = json.dumps(fit) if fit else None
    if "teste" in d:
        teste, msg = etapas.normaliza_teste(d.get("teste"))
        if msg:
            return msg
        dados["teste"] = json.dumps(teste, ensure_ascii=False) if teste else None
    return None


@bp.get("/etapas/modelos")
@requer("admin", "lojista", "interno")
def modelos_etapas():
    return jsonify({"testes": etapas.modelos_publicos(), "eixos_fit": etapas.EIXOS_FIT})


@bp.post("/vagas")
@requer("admin", "lojista", "interno")
def criar_vaga():
    if not is_admin() and not g.user["pode_publicar"]:
        return erro("Seu usuário não tem permissão para publicar vagas.", 403)
    corpo = request.get_json(silent=True) or {}
    dados = _dados_vaga(corpo)
    if len(dados.get("titulo", "")) < 3:
        return erro("Informe o título da vaga.")
    msg = _etapas_vaga(corpo, dados)
    if msg:
        return erro(msg)
    if not is_admin():
        dados["loja_id"] = g.user["loja_id"]
    dados.setdefault("status", "aberta")
    now = agora()
    dados.update({"criado_por": g.user["id"], "created_at": now, "updated_at": now})
    cols = ", ".join(dados)
    vid = x(f"INSERT INTO vagas ({cols}) VALUES ({', '.join('?' * len(dados))})", tuple(dados.values()))
    auditar("vaga_criada", f"vaga:{vid}", dados["titulo"])
    out = formata_vaga(q(SQL_VAGA + " WHERE v.id = ?", (vid,), one=True))
    if dados["status"] == "aberta":
        out["avisos_enviados"] = avisos.disparar(vid)
        seo.notificar_estado(vid)
    out["sugestoes"] = len(sugestoes_para_vaga(vaga_no_escopo(vid)))
    return jsonify(out)


@bp.put("/vagas/<int:vid>")
@requer("admin", "lojista", "interno")
def editar_vaga(vid):
    v = vaga_no_escopo(vid)
    if not v:
        return erro("Vaga não encontrada.", 404)
    if not is_admin() and not g.user["pode_publicar"]:
        return erro("Seu usuário não tem permissão para editar vagas.", 403)
    corpo = request.get_json(silent=True) or {}
    dados = _dados_vaga(corpo)
    msg = _etapas_vaga(corpo, dados)
    if msg:
        return erro(msg)
    if not is_admin():
        dados.pop("loja_id", None)
    if not dados:
        return jsonify(formata_vaga(v))
    dados["updated_at"] = agora()
    x(f"UPDATE vagas SET {', '.join(k + ' = ?' for k in dados)} WHERE id = ?", (*dados.values(), vid))
    # Recalcula a triagem das candidaturas se os critérios mudaram
    nova = q("SELECT * FROM vagas WHERE id = ?", (vid,), one=True)
    for c in q("SELECT c.id, c.candidato_id, cd.* FROM candidaturas c JOIN candidatos cd ON cd.user_id = c.candidato_id "
               "WHERE c.vaga_id = ?", (vid,)):
        score, _ = calcula(c, areas_do_candidato(c["candidato_id"]), nova)
        x("UPDATE candidaturas SET score = ? WHERE id = ?", (score, c["id"]))
    auditar("vaga_editada", f"vaga:{vid}", ", ".join(k for k in dados if k != "updated_at"))
    if dados.get("status") == "encerrada" and v["status"] != "encerrada" and (request.get_json(silent=True) or {}).get("encerrar_candidatos"):
        msgs, n = [], 0
        for cand in q("""SELECT * FROM candidaturas WHERE vaga_id = ?
                         AND status IN ('recebida','em_analise','entrevista','proposta')""", (vid,)):
            m = mudar_etapa(cand, "reprovada")
            n += 1
            if m:
                msgs.append(m)
        mailer.enviar_lote(msgs)
        auditar("encerrou_processo", f"vaga:{vid}", f"{n} candidato(s)")
    out = formata_vaga(q(SQL_VAGA + " WHERE v.id = ?", (vid,), one=True))
    if dados.get("status") == "aberta" and v["status"] != "aberta":  # vaga reaberta
        out["avisos_enviados"] = avisos.disparar(vid)
    if v["status"] == "aberta" or dados.get("status") == "aberta":  # Google/Bing: atualiza ou tira do ar
        seo.notificar_estado(vid)
    return jsonify(out)


@bp.get("/vagas/<int:vid>/visualizacoes")
@requer("admin", "lojista", "interno")
def visualizacoes(vid):
    if not vaga_no_escopo(vid):
        return erro("Vaga não encontrada.", 404)
    pessoas = q("SELECT COUNT(DISTINCT visitante) n FROM vaga_visualizacoes WHERE vaga_id = ?", (vid,), one=True)["n"]
    visitas = q("SELECT COUNT(*) n FROM vaga_visualizacoes WHERE vaga_id = ?", (vid,), one=True)["n"]
    candidaturas = q("SELECT COUNT(*) n FROM candidaturas WHERE vaga_id = ?", (vid,), one=True)["n"]
    por_origem = q("""SELECT origem, COUNT(DISTINCT visitante) AS pessoas FROM vaga_visualizacoes WHERE vaga_id = ?
                      GROUP BY origem ORDER BY pessoas DESC""", (vid,))
    por_dia = q("""SELECT dia, COUNT(DISTINCT visitante) AS pessoas FROM vaga_visualizacoes
                   WHERE vaga_id = ? AND dia >= date('now', '-13 day') GROUP BY dia ORDER BY dia""", (vid,))
    return jsonify({"pessoas": pessoas, "visitas": visitas, "candidaturas": candidaturas,
                    "conversao": round(100 * candidaturas / pessoas, 1) if pessoas else 0,
                    "por_origem": por_origem, "por_dia": por_dia})


@bp.get("/vagas/<int:vid>/avisos")
@requer("admin")
def previa_avisos(vid):
    vaga, lista = avisos.destinatarios(vid)
    enviados = q("SELECT COUNT(*) n FROM avisos_enviados WHERE vaga_id = ?", (vid,), one=True)["n"]
    return jsonify({"pendentes": len(lista), "enviados": enviados, "config": avisos.config()})


@bp.post("/vagas/<int:vid>/avisos")
@requer("admin")
def enviar_avisos(vid):
    n = avisos.disparar(vid, forcar=True)
    auditar("avisos_vaga", f"vaga:{vid}", f"{n} e-mail(s)")
    return jsonify({"enviados": n})


@bp.delete("/vagas/<int:vid>")
@requer("admin")
def excluir_vaga(vid):
    era_aberta = q("SELECT status FROM vagas WHERE id = ?", (vid,), one=True)
    x("DELETE FROM vagas WHERE id = ?", (vid,))
    auditar("vaga_excluida", f"vaga:{vid}")
    if era_aberta and era_aberta["status"] == "aberta":
        seo.notificar(vid, removida=True)
    return jsonify({"ok": True})


@bp.get("/vagas/<int:vid>/candidatos")
@requer("admin", "lojista", "interno")
def candidatos_da_vaga(vid):
    vaga = vaga_no_escopo(vid)
    if not vaga:
        return erro("Vaga não encontrada.", 404)
    rows = q("""SELECT c.id AS candidatura_id, c.status, c.score, c.observacao, c.created_at AS candidatou_em,
                       c.respostas, c.teste_nota, c.ia_respostas, cd.fit_perfil AS cand_fit, u.id, u.nome, u.email, cd.*
                FROM candidaturas c JOIN users u ON u.id = c.candidato_id JOIN candidatos cd ON cd.user_id = u.id
                WHERE c.vaga_id = ? ORDER BY c.score DESC, c.created_at""", (vid,))
    out = []
    for r in rows:
        areas = areas_do_candidato(r["id"])
        score, motivos = calcula(r, areas, vaga)
        item = formata_candidato(r, areas)
        item.update({"candidatura_id": r["candidatura_id"], "status": r["status"],
                     "status_label": STATUS_LABEL.get(r["status"]), "score": score, "motivos": motivos,
                     "observacao": r["observacao"], "candidatou_em": r["candidatou_em"]})
        ent = q("""SELECT * FROM entrevistas WHERE candidatura_id = ? AND status != 'cancelada'
                   ORDER BY inicio DESC LIMIT 1""", (r["candidatura_id"],), one=True)
        item["entrevista"] = ent_mod.formata(ent) if ent else None
        item["favorito"] = bool(q("SELECT 1 FROM favoritos WHERE user_id = ? AND candidato_id = ?", (g.user["id"], r["id"]), one=True))
        item["etapas"] = etapas.resultado(vaga, r, r["cand_fit"], score)
        for k in ("respostas", "ia_respostas", "cand_fit", "fit_perfil"):
            item.pop(k, None)
        out.append(item)
    # quem não atende a uma pergunta obrigatória vai para o fim (sinalizado, nunca descartado)
    out.sort(key=lambda i: (i["etapas"]["atende_obrigatorias"] is False, -i["etapas"]["nota_geral"], i["candidatou_em"]))
    return jsonify({"vaga": formata_vaga(vaga), "candidatos": out})


@bp.put("/candidaturas/<int:cid>")
@requer("admin", "lojista", "interno")
def atualizar_candidatura(cid):
    c = q("SELECT * FROM candidaturas WHERE id = ?", (cid,), one=True)
    if not c or not vaga_no_escopo(c["vaga_id"]):
        return erro("Candidatura não encontrada.", 404)
    d = request.get_json(silent=True) or {}
    status = d.get("status", c["status"])
    if status not in dict(STATUS_CANDIDATURA):
        return erro("Status inválido.")
    obs = str(d.get("observacao", c["observacao"]) or "")[:2000]
    x("UPDATE candidaturas SET observacao = ? WHERE id = ?", (obs, cid))
    avisado = False
    if status != c["status"]:
        msg = mudar_etapa(c, status, notificar=d.get("notificar", True))
        if msg:
            mailer.enviar_lote([msg])
            avisado = True
        auditar("status_candidatura", f"candidato:{c['candidato_id']}", f"vaga {c['vaga_id']}: {status}")
    atual = q("SELECT status, etapa_alcancada FROM candidaturas WHERE id = ?", (cid,), one=True)
    return jsonify({"ok": True, "status": status, "status_label": STATUS_LABEL[status], "avisado": avisado,
                    "etapa_alcancada": atual["etapa_alcancada"]})


# ------------------------------------------------------------------ banco de talentos
def _busca_banco():
    if not is_admin() and not g.user["ver_banco"]:
        return None, erro("Seu usuário não tem acesso ao banco de talentos. Solicite à administração.", 403)
    a = request.args
    sql = """SELECT u.id, u.nome, u.email, u.created_at, cd.* FROM users u JOIN candidatos cd ON cd.user_id = u.id
             WHERE u.role = 'candidato' AND u.ativo = 1 AND (u.email_verificado = 1 OR cd.origem = 'importado')"""
    params = []
    if a.get("origem") in ("cadastro", "importado"):
        sql += " AND cd.origem = ?"
        params.append(a["origem"])
    if not is_admin() or a.get("somente_banco", "1") == "1":
        sql += " AND cd.no_banco = 1"
    perm = areas_permitidas()
    area = a.get("area", type=int)
    if area:
        if perm is not None and area not in perm:
            return [], None
        sql += " AND u.id IN (SELECT user_id FROM candidato_areas WHERE area_id = ?)"
        params.append(area)
    elif perm is not None:
        sql += f" AND u.id IN (SELECT user_id FROM candidato_areas WHERE area_id IN ({','.join('?' * len(perm))}))"
        params += perm
    if a.get("turno"):
        sql += " AND (',' || cd.turnos || ',') LIKE ?"
        params.append(f"%,{a['turno']},%")
    if a.get("cidade"):
        sql += " AND cd.cidade LIKE ?"
        params.append(f"%{a['cidade']}%")
    for flag in ("disponibilidade_imediata", "primeiro_emprego", "pcd"):
        if a.get(flag) == "1":
            sql += f" AND cd.{flag} = 1"
    if a.get("com_cv") == "1":
        sql += " AND cd.cv_arquivo IS NOT NULL"
    if a.get("marcador"):
        sql += " AND u.id IN (SELECT candidato_id FROM candidato_marcadores WHERE marcador = ?)"
        params.append(a["marcador"])
    if a.get("favoritos") == "1":
        sql += " AND u.id IN (SELECT candidato_id FROM favoritos WHERE user_id = ?)"
        params.append(g.user["id"])
    rows = q(sql + " ORDER BY cd.updated_at DESC LIMIT 2000", params)
    setor = a.get("setor") or ""
    if a.get("meu_setor") == "1" and g.user.get("loja_id"):
        r = q("SELECT nome FROM lojas WHERE id = ? AND tipo = 'setor'", (g.user["loja_id"],), one=True)
        setor = r["nome"] if r else setor

    esc_min = ESCOLARIDADE_NIVEL.get(a.get("escolaridade") or "", -1)
    termos = [norm(t) for t in (a.get("q") or "").split() if t.strip()]
    vaga = None
    if a.get("vaga_id", type=int):
        vaga = vaga_no_escopo(a.get("vaga_id", type=int))
    out = []
    for r in rows:
        if esc_min >= 0 and ESCOLARIDADE_NIVEL.get(r["escolaridade"] or "", -1) < esc_min:
            continue
        if termos:
            texto = norm(" ".join(str(r.get(k) or "") for k in
                                  ("nome", "habilidades", "resumo", "experiencias", "curso", "cidade", "bairro", "cv_texto")))
            if not all(t in texto for t in termos):
                continue
        if setor and setor not in (json.loads(r.get("cv_analise") or "{}").get("setores_sugeridos") or []):
            continue
        areas = areas_do_candidato(r["id"])
        item = formata_candidato(r, areas)
        if vaga:
            item["score"], item["motivos"] = calcula(r, areas, vaga)
        out.append(item)
    if vaga:
        out.sort(key=lambda i: -i["score"])
    else:
        out.sort(key=lambda i: i["updated_at"] or "", reverse=True)
        out.sort(key=lambda i: -i["completude"])
    return out, None


@bp.get("/banco")
@requer("admin", "lojista", "interno")
def banco():
    out, err = _busca_banco()
    if err:
        return err
    auditar("busca_banco", "banco", request.query_string.decode()[:300])
    pagina = max(1, request.args.get("pagina", 1, type=int))
    por = 30
    resumo = [{k: i.get(k) for k in ("id", "nome", "cidade", "bairro", "areas", "escolaridade_label", "turnos_lista",
                                     "completude", "tem_cv", "disponibilidade_imediata", "primeiro_emprego", "pcd",
                                     "score", "motivos", "updated_at", "resumo", "importado")} | {
                  "setores_sugeridos": (i.get("cv_analise") or {}).get("setores_sugeridos", [])} for i in out]
    pag = resumo[(pagina - 1) * por: pagina * por]
    if pag:
        ids = [i["id"] for i in pag]
        marc = {}
        for m in q(f"SELECT candidato_id, marcador FROM candidato_marcadores WHERE candidato_id IN ({','.join('?' * len(ids))})", ids):
            marc.setdefault(m["candidato_id"], []).append(m["marcador"])
        fav = {r["candidato_id"] for r in q(f"SELECT candidato_id FROM favoritos WHERE user_id = ? AND candidato_id IN ({','.join('?' * len(ids))})",
                                            (g.user["id"], *ids))}
        for i in pag:
            i["marcadores"] = sorted(marc.get(i["id"], []), key=str.lower)
            i["favorito"] = i["id"] in fav
    return jsonify({"total": len(out), "pagina": pagina, "por_pagina": por,
                    "itens": pag})


@bp.get("/banco.csv")
@requer("admin", "lojista", "interno")
def banco_csv():
    out, err = _busca_banco()
    if err:
        return err
    auditar("exportou_csv", "banco", f"{len(out)} registros")
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["Nome", "E-mail", "Telefone", "Cidade", "Bairro", "Escolaridade", "Áreas", "Turnos",
                "Disponibilidade imediata", "Aderência", "Atualizado em"])
    for i in out:
        w.writerow([i["nome"], i.get("email"), i.get("telefone"), i.get("cidade"), i.get("bairro"),
                    i["escolaridade_label"], ", ".join(i["areas"]), ", ".join(i["turnos_lista"]),
                    "Sim" if i["disponibilidade_imediata"] else "Não", i.get("score", ""), i["updated_at"]])
    return Response("﻿" + buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=banco-de-talentos.csv"})


@bp.get("/candidatos/<int:uid>")
@requer("admin", "lojista", "interno")
def ver_candidato(uid):
    if not candidato_no_escopo(uid):
        return erro("Candidato não encontrado.", 404)
    c = carrega_candidato(uid)
    if not c:
        return erro("Candidato não encontrado.", 404)
    sql = """SELECT c.id, c.status, c.score, c.observacao, c.created_at, c.vaga_id AS vid, v.id AS vaga_id, v.titulo, l.nome AS loja_nome,
                    c.respostas, c.teste_nota, c.teste_detalhe, c.ia_respostas, v.perguntas, v.fit_perfil, v.teste IS NOT NULL AS tem_teste
             FROM candidaturas c JOIN vagas v ON v.id = c.vaga_id LEFT JOIN lojas l ON l.id = v.loja_id
             WHERE c.candidato_id = ?"""
    params = [uid]
    if not is_admin():
        sql += " AND v.loja_id = ?"
        params.append(g.user["loja_id"] or -1)
    c["candidaturas"] = q(sql + " ORDER BY c.created_at DESC", params)
    for cc in c["candidaturas"]:
        cc["status_label"] = STATUS_LABEL.get(cc["status"])
        cc["entrevistas"] = [ent_mod.formata(e) for e in q("SELECT * FROM entrevistas WHERE candidatura_id = ? ORDER BY inicio", (cc["id"],))]
        cc["etapas"] = etapas.resultado(cc, cc, c.get("fit_perfil"), cc["score"], detalhado=True)
        cc["etapas"]["tem_teste"] = bool(cc.pop("tem_teste"))
        for k in ("respostas", "teste_detalhe", "ia_respostas", "perguntas", "fit_perfil"):
            cc.pop(k, None)
    c["notas"] = notas_visiveis(uid)
    c["marcadores"] = [m["marcador"] for m in q("SELECT marcador FROM candidato_marcadores WHERE candidato_id = ? ORDER BY marcador COLLATE NOCASE", (uid,))]
    c["favorito"] = bool(q("SELECT 1 FROM favoritos WHERE user_id = ? AND candidato_id = ?", (g.user["id"], uid), one=True))
    c["indicacao"] = q("""SELECT i.mensagem, i.created_at, u.nome AS por FROM indicacoes i LEFT JOIN users u ON u.id = i.por_user_id
                           WHERE i.candidato_id = ? AND i.para_user_id = ?""", (uid, g.user["id"]), one=True)
    if c["indicacao"]:
        x("UPDATE indicacoes SET visto_em = COALESCE(visto_em, ?) WHERE candidato_id = ? AND para_user_id = ?",
          (agora(), uid, g.user["id"]))
    auditar("visualizou_perfil", f"candidato:{uid}", c["nome"])
    return jsonify(c)


@bp.get("/candidatos/<int:uid>/cv")
@requer("admin", "lojista", "interno")
def cv_candidato(uid):
    if not candidato_no_escopo(uid):
        return erro("Candidato não encontrado.", 404)
    c = q("SELECT cv_arquivo, cv_nome_original FROM candidatos WHERE user_id = ?", (uid,), one=True)
    if not c or not c["cv_arquivo"] or not os.path.exists(caminho_cv(c["cv_arquivo"])):
        return erro("Currículo não enviado.", 404)
    auditar("baixou_cv", f"candidato:{uid}")
    return send_file(caminho_cv(c["cv_arquivo"]), mimetype="application/pdf",
                     download_name=c["cv_nome_original"] or f"curriculo-{uid}.pdf",
                     as_attachment=request.args.get("download") == "1")


# ------------------------------------------------------------------ importação interna de PDFs
def _nome_do_arquivo(nome):
    base = os.path.splitext(os.path.basename(nome or ""))[0]
    base = re.sub(r"(?i)(curr[ií]culo|curriculum|vitae|cv)[\s_-]*", " ", base)
    base = re.sub(r"[_\-.]+", " ", base)
    base = re.sub(r"\s+", " ", base).strip()
    return base.title() if len(base) >= 3 else ""


class ErroImportacao(Exception):
    pass


def entradas_zip(z):
    return [i for i in z.infolist() if not i.is_dir() and "__MACOSX" not in i.filename
            and not os.path.basename(i.filename).startswith(".")]


def importar_zip_aberto(z, area=None, vaga_id=None):
    """Importa os PDFs de um zipfile.ZipFile já aberto. Devolve a lista de resultados."""
    limite_cv = current_app.config["MAX_CV_MB"] * 1024 * 1024
    itens = []
    for info in entradas_zip(z)[:current_app.config["MAX_ZIP_ARQUIVOS"]]:
        nome = info.filename
        try:
            nome = info.filename.encode("cp437").decode("utf-8") if not info.flag_bits & 0x800 else info.filename
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
        base = os.path.basename(nome)
        if extensao(base) not in EXTENSOES:
            itens.append({"status": "ignorado", "arquivo": base, "erro": "Não é PDF nem Word"})
            continue
        if info.file_size > limite_cv:  # tamanho descompactado declarado (protege contra zip-bomb)
            itens.append({"status": "erro", "arquivo": base, "erro": f"Maior que {current_app.config['MAX_CV_MB']} MB"})
            continue
        try:
            with z.open(info) as fh:
                conteudo = fh.read(limite_cv + 1)
            itens.append(_importar_um(conteudo, base, area, vaga_id))
        except ErroImportacao as e:
            itens.append({"status": "erro", "arquivo": base, "erro": str(e)})
        except Exception:  # noqa: BLE001
            current_app.logger.exception("Falha ao importar %s", base)
            itens.append({"status": "erro", "arquivo": base, "erro": "Não foi possível ler o arquivo"})
    return itens


def _importar_um(dados, nome_arquivo, area_forcada=None, vaga_id=None):
    """Analisa 1 PDF e cria/atualiza o perfil no banco de talentos. Devolve o resumo do resultado."""
    limite = current_app.config["MAX_CV_MB"] * 1024 * 1024
    if len(dados) > limite:
        raise ErroImportacao(f"Arquivo maior que {current_app.config['MAX_CV_MB']} MB.")
    hash_original = hashlib.sha256(dados).hexdigest()  # do arquivo recebido (evita reimportar o mesmo anexo)
    try:
        dados, formato = para_pdf(dados, nome_arquivo)  # Word (.docx/.doc/.odt/.rtf) vira PDF aqui
    except ErroConversao as e:
        raise ErroImportacao(str(e)) from e
    texto = extrair_texto(dados)
    analise = analisar_cv(texto, nome_arquivo or "")
    analise_json = json.dumps(analise, ensure_ascii=False)
    nome = analise.get("nome") or _nome_do_arquivo(nome_arquivo) or "Candidato sem nome"
    email = analise.get("email") or ""
    original = nome_pdf(nome_arquivo or "curriculo.pdf")
    now = agora()

    existente = q("SELECT u.*, c.origem, c.cv_arquivo FROM users u LEFT JOIN candidatos c ON c.user_id = u.id "
                  "WHERE u.email = ?", (email,), one=True) if email else None
    if existente and existente["role"] != "candidato":
        raise ErroImportacao(f"O e-mail {email} pertence a um usuário da equipe.")

    status = "criado"
    if existente and existente["origem"] != "importado":
        uid, status = existente["id"], "ja_cadastrado"  # perfil do próprio candidato: não substitui o CV dele
    else:
        arquivo = f"imp_{secrets.token_hex(14)}.pdf"
        compactado, _info = compactar_pdf(dados)
        with open(caminho_cv(arquivo), "wb") as out:
            out.write(compactado)
        if existente:
            uid, status = existente["id"], "atualizado"
            if existente["cv_arquivo"]:
                try:
                    os.remove(caminho_cv(existente["cv_arquivo"]))
                except OSError:
                    pass
            x("""UPDATE candidatos SET cv_arquivo = ?, cv_nome_original = ?, cv_enviado_em = ?, cv_texto = ?,
                 cv_analise = ?, updated_at = ? WHERE user_id = ?""", (arquivo, original, now, texto, analise_json, now, uid))
        else:
            email_conta = email or f"sem-email-{secrets.token_hex(6)}@importado.invalid"
            # senha "!" = conta sem login; a pessoa assume o perfil ao se cadastrar com o mesmo e-mail
            uid = x("""INSERT INTO users (email, nome, senha_hash, role, email_verificado, created_at)
                       VALUES (?,?, '!', 'candidato', 0, ?)""", (email_conta, nome[:120], now))
            x("""INSERT INTO candidatos (user_id, origem, importado_por, cv_arquivo, cv_nome_original, cv_enviado_em,
                 cv_texto, cv_analise, no_banco, updated_at) VALUES (?, 'importado', ?, ?, ?, ?, ?, ?, 1, ?)""",
              (uid, g.user["id"], arquivo, original, now, texto, analise_json, now))
        aplica_analise_ao_perfil(uid, analise, sobrescrever=(status == "atualizado"))
        if area_forcada and q("SELECT 1 FROM areas WHERE id = ?", (area_forcada,), one=True):
            x("INSERT OR IGNORE INTO candidato_areas (user_id, area_id) VALUES (?,?)", (uid, area_forcada))

    score = None
    if vaga_id:
        vaga = vaga_no_escopo(vaga_id)
        if vaga:
            cand = q("SELECT * FROM candidatos WHERE user_id = ?", (uid,), one=True)
            score, _ = calcula(cand, areas_do_candidato(uid), vaga)
            if not q("SELECT 1 FROM candidaturas WHERE vaga_id = ? AND candidato_id = ?", (vaga_id, uid), one=True):
                x("INSERT INTO candidaturas (vaga_id, candidato_id, score, origem, created_at, updated_at) VALUES (?,?,?,'importacao',?,?)",
                  (vaga_id, uid, score, now, now))
    x("INSERT OR IGNORE INTO cv_hashes (hash, candidato_id, created_at) VALUES (?,?,?)", (hash_original, uid, now))
    if status != "ja_cadastrado":
        agendar_ia(uid)
    auditar("importou_cv", f"candidato:{uid}", f"{status}: {original}")
    c = carrega_candidato(uid)
    return {"status": status, "candidato_id": uid, "nome": c["nome"], "convertido_de": None if formato == "pdf" else formato,
            "email": "" if c["email"].endswith("@importado.invalid") else c["email"],
            "telefone": c.get("telefone"), "cidade": c.get("cidade"), "areas": c["areas"],
            "escolaridade_label": c["escolaridade_label"], "analise": analise, "score": score, "arquivo": original}


@bp.post("/importar")
@requer("admin", "interno")
def importar_pdf():
    """Recebe 1 PDF (os que chegam por e-mail), analisa e cria/atualiza o perfil no banco de talentos."""
    f = request.files.get("arquivo")
    if not f or not f.filename:
        return erro("Selecione um PDF ou arquivo Word.")
    dados = f.read(current_app.config["MAX_CV_MB"] * 1024 * 1024 + 1)
    try:
        return jsonify(_importar_um(dados, f.filename, request.form.get("area_id", type=int),
                                    request.form.get("vaga_id", type=int)))
    except ErroImportacao as e:
        return erro(str(e))


@bp.post("/importar-zip")
@requer("admin", "interno")
def importar_zip():
    """Recebe um .zip com vários PDFs (pastas internas são aceitas) e importa todos."""
    import zipfile
    f = request.files.get("arquivo")
    if not f or not f.filename:
        return erro("Selecione um arquivo .zip.")
    max_zip = current_app.config["MAX_ZIP_MB"] * 1024 * 1024
    dados = f.read(max_zip + 1)
    if len(dados) > max_zip:
        return erro(f"O .zip deve ter no máximo {current_app.config['MAX_ZIP_MB']} MB.")
    try:
        z = zipfile.ZipFile(io.BytesIO(dados))
    except zipfile.BadZipFile:
        return erro("Arquivo .zip inválido ou corrompido.")
    if len(entradas_zip(z)) > current_app.config["MAX_ZIP_ARQUIVOS"]:
        return erro(f"O .zip tem {len(entradas_zip(z))} arquivos; o limite é {current_app.config['MAX_ZIP_ARQUIVOS']} por envio.")
    itens = importar_zip_aberto(z, request.form.get("area_id", type=int), request.form.get("vaga_id", type=int))
    resumo = {k: sum(1 for i in itens if i["status"] == k) for k in ("criado", "atualizado", "ja_cadastrado", "ignorado", "erro")}
    auditar("importou_zip", "banco", f"{os.path.basename(f.filename)}: {resumo}")
    return jsonify({"itens": itens, "resumo": resumo})


@bp.post("/reanalisar")
@requer("admin")
def reanalisar_todos():
    n = 0
    for c in q("SELECT user_id, cv_arquivo, cv_nome_original FROM candidatos WHERE cv_arquivo IS NOT NULL"):
        try:
            with open(caminho_cv(c["cv_arquivo"]), "rb") as fh:
                texto = extrair_texto(fh.read())
        except OSError:
            continue
        x("UPDATE candidatos SET cv_texto = ?, cv_analise = ? WHERE user_id = ?",
          (texto, json.dumps(analisar_cv(texto, c.get("cv_nome_original") or ""), ensure_ascii=False), c["user_id"]))
        agendar_ia(c["user_id"])
        n += 1
    for cd in q("SELECT c.id, c.candidato_id, v.* FROM candidaturas c JOIN vagas v ON v.id = c.vaga_id"):
        cand = q("SELECT * FROM candidatos WHERE user_id = ?", (cd["candidato_id"],), one=True)
        score, _ = calcula(cand, areas_do_candidato(cd["candidato_id"]), cd)
        x("UPDATE candidaturas SET score = ? WHERE id = ?", (score, cd["id"]))
    auditar("reanalisou_cvs", "banco", f"{n} PDFs")
    return jsonify({"ok": True, "analisados": n})


@bp.post("/revisar")
@requer("admin")
def revisar_curriculos():
    """Revisão detalhada dos currículos já no banco (padrão: os importados de PDF)."""
    d = request.get_json(silent=True) or {}
    escopo = d.get("escopo", "importados")
    if d.get("ids"):
        ids = [int(i) for i in d["ids"] if str(i).isdigit()]
    else:
        sql = "SELECT user_id FROM candidatos WHERE cv_arquivo IS NOT NULL"
        if escopo == "importados":
            sql += " AND origem = 'importado'"
        ids = [r["user_id"] for r in q(sql + " ORDER BY user_id")]
    itens = []
    for uid in ids:
        try:
            itens.append(revisar_candidato(uid))
        except Exception:  # noqa: BLE001
            current_app.logger.exception("Falha ao revisar candidato %s", uid)
            itens.append({"id": uid, "status": "erro"})
    resumo = {k: sum(1 for i in itens if i["status"] == k)
              for k in ("atualizado", "sem_mudanca", "sem_texto", "sem_pdf", "arquivo_ausente", "erro")}
    resumo["total"] = len(itens)
    resumo["nomes_corrigidos"] = sum(1 for i in itens if "nome" in (i.get("mudancas") or {}))
    resumo["areas_alteradas"] = sum(1 for i in itens if "areas" in (i.get("mudancas") or {}))
    resumo["ia"] = bool(current_app.config.get("ANTHROPIC_API_KEY")) and bool(current_app.config.get("ANALISE_IA"))
    auditar("revisou_cvs", "banco", f"{escopo}: {resumo}")
    alterados = [i for i in itens if i["status"] in ("atualizado", "sem_texto", "erro", "arquivo_ausente")]
    return jsonify({"resumo": resumo, "itens": alterados[:300]})


# ------------------------------------------------------------------ limpeza: apagar o que não é currículo
@bp.post("/limpeza/avaliar")
@requer("admin")
def limpeza_avaliar():
    """Avalia os PDFs importados e lista os que não parecem currículo (nada é apagado aqui)."""
    from ..analise_cv import avaliar_documento
    from ..triagem import analise_de
    itens, ok = [], 0
    for c in q("""SELECT u.id, u.nome, u.email, cd.cv_texto, cd.cv_analise, cd.cv_nome_original,
                         (SELECT COUNT(*) FROM candidaturas k WHERE k.candidato_id = u.id) AS candidaturas
                  FROM users u JOIN candidatos cd ON cd.user_id = u.id
                  WHERE u.role = 'candidato' AND cd.origem = 'importado'"""):
        classe, pontos, motivos = avaliar_documento(c["cv_texto"] or "", analise_de(c) or None)
        if classe == "curriculo":
            ok += 1
            continue
        itens.append({"id": c["id"], "nome": c["nome"], "arquivo": c["cv_nome_original"], "classe": classe,
                      "pontos": pontos, "motivos": motivos, "candidaturas": c["candidaturas"],
                      "trecho": " ".join((c["cv_texto"] or "").split())[:180]})
    ordem = {"nao_curriculo": 0, "incerto": 1, "sem_texto": 2}
    itens.sort(key=lambda i: (ordem[i["classe"]], i["pontos"]))
    return jsonify({"curriculos_ok": ok, "itens": itens})


@bp.post("/limpeza/apagar")
@requer("admin")
def limpeza_apagar():
    """Apaga definitivamente os registros selecionados — somente perfis importados (nunca contas de candidatos)."""
    ids = [int(i) for i in (request.get_json(silent=True) or {}).get("ids") or [] if str(i).isdigit()]
    apagados = 0
    for uid in ids:
        c = q("SELECT cv_arquivo FROM candidatos WHERE user_id = ? AND origem = 'importado'", (uid,), one=True)
        if not c:
            continue
        if c["cv_arquivo"]:
            try:
                os.remove(caminho_cv(c["cv_arquivo"]))
            except OSError:
                pass
        x("DELETE FROM users WHERE id = ? AND role = 'candidato'", (uid,))
        apagados += 1
    auditar("limpeza_nao_curriculos", "banco", f"{apagados} registro(s) apagado(s)")
    return jsonify({"apagados": apagados})


# ------------------------------------------------------------------ disponibilizar currículo para usuários da equipe
@bp.get("/candidatos/<int:uid>/indicacoes")
@requer("admin")
def listar_indicacoes(uid):
    return jsonify(q("""SELECT i.id, i.para_user_id, i.mensagem, i.visto_em, i.created_at, u.nome, u.email, u.role,
                               l.nome AS loja_nome, p.nome AS por
                        FROM indicacoes i JOIN users u ON u.id = i.para_user_id
                        LEFT JOIN lojas l ON l.id = u.loja_id LEFT JOIN users p ON p.id = i.por_user_id
                        WHERE i.candidato_id = ? ORDER BY i.created_at DESC""", (uid,)))


@bp.post("/candidatos/<int:uid>/indicacoes")
@requer("admin")
def criar_indicacoes(uid):
    cand = q("SELECT nome FROM users WHERE id = ? AND role = 'candidato'", (uid,), one=True)
    if not cand:
        return erro("Candidato não encontrado.", 404)
    d = request.get_json(silent=True) or {}
    ids = [int(i) for i in d.get("user_ids") or [] if str(i).isdigit()]
    if not ids:
        return erro("Selecione pelo menos um usuário.")
    mensagem = str(d.get("mensagem") or "").strip()[:1000]
    novos = []
    for u in q(f"SELECT * FROM users WHERE role IN ('lojista','interno') AND ativo = 1 AND id IN ({','.join('?' * len(ids))})", ids):
        ja = q("SELECT id FROM indicacoes WHERE candidato_id = ? AND para_user_id = ?", (uid, u["id"]), one=True)
        if ja:
            x("UPDATE indicacoes SET mensagem = ?, por_user_id = ?, visto_em = NULL, created_at = ? WHERE id = ?",
              (mensagem, g.user["id"], agora(), ja["id"]))
        else:
            x("INSERT INTO indicacoes (candidato_id, para_user_id, por_user_id, mensagem, created_at) VALUES (?,?,?,?,?)",
              (uid, u["id"], g.user["id"], mensagem, agora()))
        novos.append(u["nome"])
        if d.get("notificar", True):
            base = "/interno" if u["role"] == "interno" else "/painel"
            mailer.enviar_indicacao(u["email"], u["nome"], cand["nome"], g.user["nome"], mensagem,
                                    f"{current_app.config['PUBLIC_URL']}{base}/indicados?candidato={uid}")
        auditar("disponibilizou_cv", f"candidato:{uid}", f"para {u['email']}")
    if not novos:
        return erro("Nenhum usuário ativo de loja ou setor foi selecionado.")
    return jsonify({"ok": True, "usuarios": novos})


@bp.delete("/indicacoes/<int:iid>")
@requer("admin")
def remover_indicacao(iid):
    i = q("SELECT * FROM indicacoes WHERE id = ?", (iid,), one=True)
    if i:
        x("DELETE FROM indicacoes WHERE id = ?", (iid,))
        auditar("removeu_acesso_cv", f"candidato:{i['candidato_id']}", f"user:{i['para_user_id']}")
    return jsonify({"ok": True})


@bp.get("/indicados")
@requer("lojista", "interno")
def meus_indicados():
    rows = q("""SELECT i.id AS indicacao_id, i.mensagem, i.visto_em, i.created_at AS indicado_em, p.nome AS por,
                       u.id, u.nome, u.email, cd.*
                FROM indicacoes i JOIN users u ON u.id = i.candidato_id JOIN candidatos cd ON cd.user_id = u.id
                LEFT JOIN users p ON p.id = i.por_user_id
                WHERE i.para_user_id = ? AND u.ativo = 1 ORDER BY i.created_at DESC""", (g.user["id"],))
    out = []
    for r in rows:
        item = formata_candidato(r, areas_do_candidato(r["id"]))
        item.update({k: r[k] for k in ("indicacao_id", "mensagem", "visto_em", "indicado_em", "por")})
        out.append(item)
    return jsonify(out)


# ------------------------------------------------------------------ entrevistas
def _candidatura_no_escopo(cid):
    c = q("SELECT * FROM candidaturas WHERE id = ?", (cid,), one=True)
    return c if c and vaga_no_escopo(c["vaga_id"]) else None


def _dados_entrevista(d):
    inicio = ent_mod.valida_inicio(d.get("inicio"))
    if not inicio:
        return None, "Informe a data e o horário da entrevista."
    modalidade = d.get("modalidade") if d.get("modalidade") in ent_mod.MODALIDADES else "presencial"
    return {"inicio": inicio.strftime("%Y-%m-%dT%H:%M"), "duracao_min": max(10, min(240, int(d.get("duracao_min") or 30))),
            "modalidade": modalidade, "local": str(d.get("local") or "").strip()[:300],
            "observacao": str(d.get("observacao") or "").strip()[:1000]}, None


def _email_entrevista(e, tipo):
    ctx = ent_mod.contexto(e["candidatura_id"])
    if not ctx or ctx["email"].endswith(".invalid"):
        return False
    loja = ent_mod.loja_exibida(ctx)
    ics = ent_mod.gerar_ics(e, ctx["titulo"], loja, ctx["email"], cancelar=(tipo == "cancelada"))
    mailer.enviar_lote([mailer.montar_entrevista(ctx["email"], ctx["nome"], ctx["titulo"], loja, e, ics, tipo)])
    return True


@bp.get("/candidaturas/<int:cid>/entrevistas")
@requer("admin", "lojista", "interno")
def listar_entrevistas(cid):
    if not _candidatura_no_escopo(cid):
        return erro("Candidatura não encontrada.", 404)
    return jsonify([ent_mod.formata(e) for e in q("SELECT * FROM entrevistas WHERE candidatura_id = ? ORDER BY inicio DESC", (cid,))])


@bp.post("/candidaturas/<int:cid>/entrevistas")
@requer("admin", "lojista", "interno")
def agendar_entrevista(cid):
    c = _candidatura_no_escopo(cid)
    if not c:
        return erro("Candidatura não encontrada.", 404)
    dados, msg = _dados_entrevista(request.get_json(silent=True) or {})
    if msg:
        return erro(msg)
    now = agora()
    eid = x("""INSERT INTO entrevistas (candidatura_id, inicio, duracao_min, modalidade, local, observacao, criado_por, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?)""", (cid, dados["inicio"], dados["duracao_min"], dados["modalidade"], dados["local"],
                                              dados["observacao"], g.user["id"], now, now))
    # a etapa passa para "Entrevista" (o convite substitui o e-mail genérico da etapa)
    from ..db import ETAPAS
    if c["status"] in ETAPAS and ETAPAS.index(c["status"]) < ETAPAS.index("entrevista"):
        mudar_etapa(c, "entrevista", notificar=False)
    e = q("SELECT * FROM entrevistas WHERE id = ?", (eid,), one=True)
    avisado = _email_entrevista(e, "nova")
    auditar("agendou_entrevista", f"candidato:{c['candidato_id']}", f"vaga {c['vaga_id']}: {dados['inicio']}")
    return jsonify({"entrevista": ent_mod.formata(e), "avisado": avisado, "status": "entrevista"
                    if c["status"] in ("recebida", "em_analise") else c["status"]})


@bp.put("/entrevistas/<int:eid>")
@requer("admin", "lojista", "interno")
def alterar_entrevista(eid):
    e = q("SELECT * FROM entrevistas WHERE id = ?", (eid,), one=True)
    if not e or not _candidatura_no_escopo(e["candidatura_id"]):
        return erro("Entrevista não encontrada.", 404)
    d = request.get_json(silent=True) or {}
    acao = d.get("acao")
    if acao == "cancelar":
        x("UPDATE entrevistas SET status = 'cancelada', sequencia = sequencia + 1, updated_at = ? WHERE id = ?", (agora(), eid))
        e = q("SELECT * FROM entrevistas WHERE id = ?", (eid,), one=True)
        avisado = _email_entrevista(e, "cancelada") if d.get("avisar", True) else False
    elif acao == "realizada":
        x("UPDATE entrevistas SET status = 'realizada', updated_at = ? WHERE id = ?", (agora(), eid))
        avisado = False
    elif acao == "remarcar":
        dados, msg = _dados_entrevista(d)
        if msg:
            return erro(msg)
        x("""UPDATE entrevistas SET inicio = ?, duracao_min = ?, modalidade = ?, local = ?, observacao = ?, status = 'agendada',
             resposta = '', sequencia = sequencia + 1, updated_at = ? WHERE id = ?""",
          (dados["inicio"], dados["duracao_min"], dados["modalidade"], dados["local"], dados["observacao"], agora(), eid))
        e = q("SELECT * FROM entrevistas WHERE id = ?", (eid,), one=True)
        avisado = _email_entrevista(e, "remarcada")
    else:
        return erro("Ação inválida.")
    auditar(f"entrevista_{acao}", f"entrevista:{eid}")
    return jsonify({"entrevista": ent_mod.formata(q("SELECT * FROM entrevistas WHERE id = ?", (eid,), one=True)), "avisado": avisado})


# ------------------------------------------------------------------ anotações, marcadores e favoritos
def notas_visiveis(uid):
    """Admin vê todas; os demais veem as próprias e as da mesma loja/setor."""
    sql = "SELECT id, texto, autor_id, autor_nome, created_at FROM candidato_notas WHERE candidato_id = ?"
    params = [uid]
    if not is_admin():
        sql += " AND (autor_id = ? OR (autor_loja_id IS NOT NULL AND autor_loja_id = ?))"
        params += [g.user["id"], g.user["loja_id"] or -1]
    notas = q(sql + " ORDER BY id DESC", params)
    for n in notas:
        n["minha"] = n["autor_id"] == g.user["id"]
    return notas


@bp.post("/candidatos/<int:uid>/notas")
@requer("admin", "lojista", "interno")
def criar_nota(uid):
    if not candidato_no_escopo(uid):
        return erro("Candidato não encontrado.", 404)
    texto = str((request.get_json(silent=True) or {}).get("texto") or "").strip()[:2000]
    if not texto:
        return erro("Escreva a anotação.")
    x("""INSERT INTO candidato_notas (candidato_id, autor_id, autor_nome, autor_loja_id, texto, created_at)
         VALUES (?,?,?,?,?,?)""", (uid, g.user["id"], g.user["nome"], None if is_admin() else g.user["loja_id"], texto, agora()))
    return jsonify(notas_visiveis(uid))


@bp.delete("/notas/<int:nid>")
@requer("admin", "lojista", "interno")
def apagar_nota(nid):
    n = q("SELECT * FROM candidato_notas WHERE id = ?", (nid,), one=True)
    if not n or (n["autor_id"] != g.user["id"] and not is_admin()):
        return erro("Anotação não encontrada.", 404)
    x("DELETE FROM candidato_notas WHERE id = ?", (nid,))
    return jsonify(notas_visiveis(n["candidato_id"]))


@bp.put("/candidatos/<int:uid>/marcadores")
@requer("admin", "lojista", "interno")
def salvar_marcadores(uid):
    if not candidato_no_escopo(uid):
        return erro("Candidato não encontrado.", 404)
    lista = (request.get_json(silent=True) or {}).get("marcadores") or []
    limpos = []
    for m in lista[:20]:
        m = re.sub(r"\s+", " ", str(m)).strip()[:40]
        if m and m.lower() not in [x_.lower() for x_ in limpos]:
            limpos.append(m)
    x("DELETE FROM candidato_marcadores WHERE candidato_id = ?", (uid,))
    for m in limpos:
        x("INSERT OR IGNORE INTO candidato_marcadores (candidato_id, marcador) VALUES (?,?)", (uid, m))
    return jsonify({"marcadores": sorted(limpos, key=str.lower)})


@bp.get("/marcadores")
@requer("admin", "lojista", "interno")
def listar_marcadores():
    return jsonify(q("""SELECT marcador, COUNT(*) AS total FROM candidato_marcadores
                        GROUP BY marcador COLLATE NOCASE ORDER BY total DESC, marcador COLLATE NOCASE LIMIT 200"""))


@bp.post("/candidatos/<int:uid>/favorito")
@requer("admin", "lojista", "interno")
def favoritar(uid):
    if not candidato_no_escopo(uid):
        return erro("Candidato não encontrado.", 404)
    if q("SELECT 1 FROM favoritos WHERE user_id = ? AND candidato_id = ?", (g.user["id"], uid), one=True):
        x("DELETE FROM favoritos WHERE user_id = ? AND candidato_id = ?", (g.user["id"], uid))
        return jsonify({"favorito": False})
    x("INSERT INTO favoritos (user_id, candidato_id, created_at) VALUES (?,?,?)", (g.user["id"], uid, agora()))
    return jsonify({"favorito": True})


# ------------------------------------------------------------------ equipe da loja (lojista que gerencia)
def _gestor():
    u = g.user
    if u["role"] != "lojista" or not u.get("gestor_equipe") or not u["loja_id"]:
        return None
    return u


def _membro(u, eu):
    return {"id": u["id"], "nome": u["nome"], "email": u["email"], "pode_publicar": bool(u["pode_publicar"]),
            "gestor_equipe": bool(u["gestor_equipe"]), "ver_banco": bool(u["ver_banco"]), "ativo": bool(u["ativo"]),
            "ultimo_login": u["ultimo_login"], "created_at": u["created_at"], "eu": u["id"] == eu}


def _da_minha_equipe(uid, gestor):
    return q("SELECT * FROM users WHERE id = ? AND role = 'lojista' AND loja_id = ?", (uid, gestor["loja_id"]), one=True)


@bp.get("/equipe")
@requer("lojista")
def equipe_listar():
    gestor = _gestor()
    if not gestor:
        return erro("Só quem gerencia a equipe da loja pode ver esta página.", 403)
    rows = q("SELECT * FROM users WHERE role = 'lojista' AND loja_id = ? ORDER BY gestor_equipe DESC, nome", (gestor["loja_id"],))
    return jsonify([_membro(r, gestor["id"]) for r in rows])


@bp.post("/equipe")
@requer("lojista")
def equipe_convidar():
    from .admin import _senha_provisoria
    from .auth import EMAIL_RE
    from ..security import hash_senha
    gestor = _gestor()
    if not gestor:
        return erro("Só quem gerencia a equipe da loja pode convidar pessoas.", 403)
    d = request.get_json(silent=True) or {}
    nome = (d.get("nome") or "").strip()[:120]
    email = (d.get("email") or "").strip().lower()
    if len(nome) < 3 or not EMAIL_RE.match(email):
        return erro("Informe o nome e um e-mail válido.")
    if q("SELECT id FROM users WHERE email = ?", (email,), one=True):
        return erro("Este e-mail já tem cadastro no sistema. Se a pessoa já trabalha em outra loja, fale com a administração do shopping.")
    if q("SELECT COUNT(*) n FROM users WHERE role = 'lojista' AND loja_id = ?", (gestor["loja_id"],), one=True)["n"] >= 15:
        return erro("A loja já tem 15 acessos. Remova alguém antes de convidar outra pessoa.")
    senha = _senha_provisoria()
    # nunca dá mais do que quem convida tem; ver o banco inteiro continua sendo decisão da administração
    uid = x("""INSERT INTO users (email, nome, senha_hash, role, loja_id, ver_banco, pode_publicar, gestor_equipe, trocar_senha, created_at)
               VALUES (?,?,?,'lojista',?,0,?,?,1,?)""",
            (email, nome, hash_senha(senha), gestor["loja_id"],
             1 if d.get("pode_publicar") and gestor["pode_publicar"] else 0, 1 if d.get("gestor_equipe") else 0, agora()))
    loja = q("SELECT nome FROM lojas WHERE id = ?", (gestor["loja_id"],), one=True)
    mailer.enviar_boas_vindas_equipe(email, nome, senha, "Lojista", convite=(gestor["nome"], loja["nome"] if loja else ""))
    auditar("equipe_convite", f"user:{uid}", f"{email} por {gestor['email']}")
    out = _membro(q("SELECT * FROM users WHERE id = ?", (uid,), one=True), gestor["id"])
    out["senha_provisoria"] = senha
    return jsonify(out)


@bp.put("/equipe/<int:uid>")
@requer("lojista")
def equipe_editar(uid):
    gestor = _gestor()
    if not gestor:
        return erro("Só quem gerencia a equipe da loja pode alterar acessos.", 403)
    if uid == gestor["id"]:
        return erro("Você não pode alterar o próprio acesso. Peça a outra pessoa que gerencia a equipe ou à administração.")
    u = _da_minha_equipe(uid, gestor)
    if not u:
        return erro("Pessoa não encontrada na equipe da loja.", 404)
    d = request.get_json(silent=True) or {}
    publicar = (1 if d["pode_publicar"] and gestor["pode_publicar"] else 0) if "pode_publicar" in d else u["pode_publicar"]
    gestor_eq = (1 if d["gestor_equipe"] else 0) if "gestor_equipe" in d else u["gestor_equipe"]
    x("UPDATE users SET pode_publicar = ?, gestor_equipe = ?, token_version = token_version + ? WHERE id = ?",
      (publicar, gestor_eq, 1 if publicar < u["pode_publicar"] else 0, uid))
    auditar("equipe_editada", f"user:{uid}", f"publicar={publicar} gestor={gestor_eq} por {gestor['email']}")
    return jsonify(_membro(q("SELECT * FROM users WHERE id = ?", (uid,), one=True), gestor["id"]))


@bp.post("/equipe/<int:uid>/reenviar")
@requer("lojista")
def equipe_reenviar(uid):
    from .admin import _senha_provisoria
    from ..security import hash_senha
    gestor = _gestor()
    if not gestor:
        return erro("Só quem gerencia a equipe da loja pode reenviar convites.", 403)
    u = _da_minha_equipe(uid, gestor)
    if not u or uid == gestor["id"]:
        return erro("Pessoa não encontrada na equipe da loja.", 404)
    if u["ultimo_login"]:
        return erro("Esta pessoa já entrou no sistema. Se esqueceu a senha, ela pode usar 'Esqueci minha senha' na tela de entrada.")
    senha = _senha_provisoria()
    x("UPDATE users SET senha_hash = ?, trocar_senha = 1, token_version = token_version + 1 WHERE id = ?", (hash_senha(senha), uid))
    loja = q("SELECT nome FROM lojas WHERE id = ?", (gestor["loja_id"],), one=True)
    mailer.enviar_boas_vindas_equipe(u["email"], u["nome"], senha, "Lojista", convite=(gestor["nome"], loja["nome"] if loja else ""))
    auditar("equipe_convite_reenviado", f"user:{uid}", gestor["email"])
    return jsonify({"senha_provisoria": senha})


@bp.delete("/equipe/<int:uid>")
@requer("lojista")
def equipe_remover(uid):
    gestor = _gestor()
    if not gestor:
        return erro("Só quem gerencia a equipe da loja pode remover pessoas.", 403)
    if uid == gestor["id"]:
        return erro("Você não pode remover o próprio acesso.")
    u = _da_minha_equipe(uid, gestor)
    if not u:
        return erro("Pessoa não encontrada na equipe da loja.", 404)
    x("DELETE FROM users WHERE id = ?", (uid,))
    auditar("equipe_removida", f"user:{uid}", f"{u['email']} por {gestor['email']}")
    return jsonify({"ok": True})
