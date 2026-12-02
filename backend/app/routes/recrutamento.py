"""Rotas compartilhadas entre admin (acesso total) e lojista (escopo da própria loja)."""
import csv
import io
import os

from flask import Blueprint, Response, g, jsonify, request, send_file

from .. import mailer
from ..db import ESCOLARIDADE_NIVEL, STATUS_CANDIDATURA, agora, q, x
from ..security import auditar, erro, requer
from ..servicos import (SQL_VAGA, STATUS_LABEL, areas_do_candidato, caminho_cv, carrega_candidato,
                        formata_candidato, formata_vaga)
from ..triagem import calcula, norm

bp = Blueprint("recrutamento", __name__, url_prefix="/api/recrutamento")

CAMPOS_VAGA = ["titulo", "loja_id", "area_id", "descricao", "requisitos", "beneficios", "tipo_contrato", "turno",
               "salario", "escolaridade_min", "palavras_chave", "quantidade", "status", "confidencial", "encerra_em"]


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
    if g.user["loja_id"] and q("""SELECT 1 FROM candidaturas c JOIN vagas v ON v.id = c.vaga_id
                                  WHERE c.candidato_id = ? AND v.loja_id = ?""", (uid, g.user["loja_id"]), one=True):
        return True
    if not g.user["ver_banco"]:
        return False
    c = q("SELECT no_banco FROM candidatos WHERE user_id = ?", (uid,), one=True)
    if not c or not c["no_banco"]:
        return False
    perm = areas_permitidas()
    return perm is None or bool(set(perm) & set(areas_do_candidato(uid)))


# ------------------------------------------------------------------ vagas
@bp.get("/vagas")
@requer("admin", "lojista")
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
        elif k == "confidencial":
            v = 1 if v else 0
        elif k == "status":
            if v not in ("aberta", "pausada", "encerrada"):
                continue
        else:
            v = str(v or "").strip()[:5000]
        out[k] = v
    return out


@bp.post("/vagas")
@requer("admin", "lojista")
def criar_vaga():
    if not is_admin() and not g.user["pode_publicar"]:
        return erro("Seu usuário não tem permissão para publicar vagas.", 403)
    dados = _dados_vaga(request.get_json(silent=True) or {})
    if len(dados.get("titulo", "")) < 3:
        return erro("Informe o título da vaga.")
    if not is_admin():
        dados["loja_id"] = g.user["loja_id"]
    dados.setdefault("status", "aberta")
    now = agora()
    dados.update({"criado_por": g.user["id"], "created_at": now, "updated_at": now})
    cols = ", ".join(dados)
    vid = x(f"INSERT INTO vagas ({cols}) VALUES ({', '.join('?' * len(dados))})", tuple(dados.values()))
    auditar("vaga_criada", f"vaga:{vid}", dados["titulo"])
    return jsonify(formata_vaga(q(SQL_VAGA + " WHERE v.id = ?", (vid,), one=True)))


@bp.put("/vagas/<int:vid>")
@requer("admin", "lojista")
def editar_vaga(vid):
    v = vaga_no_escopo(vid)
    if not v:
        return erro("Vaga não encontrada.", 404)
    if not is_admin() and not g.user["pode_publicar"]:
        return erro("Seu usuário não tem permissão para editar vagas.", 403)
    dados = _dados_vaga(request.get_json(silent=True) or {})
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
    return jsonify(formata_vaga(q(SQL_VAGA + " WHERE v.id = ?", (vid,), one=True)))


@bp.delete("/vagas/<int:vid>")
@requer("admin")
def excluir_vaga(vid):
    x("DELETE FROM vagas WHERE id = ?", (vid,))
    auditar("vaga_excluida", f"vaga:{vid}")
    return jsonify({"ok": True})


@bp.get("/vagas/<int:vid>/candidatos")
@requer("admin", "lojista")
def candidatos_da_vaga(vid):
    vaga = vaga_no_escopo(vid)
    if not vaga:
        return erro("Vaga não encontrada.", 404)
    rows = q("""SELECT c.id AS candidatura_id, c.status, c.score, c.observacao, c.created_at AS candidatou_em,
                       u.id, u.nome, u.email, cd.*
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
        out.append(item)
    out.sort(key=lambda i: (-i["score"], i["candidatou_em"]))
    return jsonify({"vaga": formata_vaga(vaga), "candidatos": out})


@bp.put("/candidaturas/<int:cid>")
@requer("admin", "lojista")
def atualizar_candidatura(cid):
    c = q("SELECT * FROM candidaturas WHERE id = ?", (cid,), one=True)
    if not c or not vaga_no_escopo(c["vaga_id"]):
        return erro("Candidatura não encontrada.", 404)
    d = request.get_json(silent=True) or {}
    status = d.get("status", c["status"])
    if status not in dict(STATUS_CANDIDATURA):
        return erro("Status inválido.")
    obs = str(d.get("observacao", c["observacao"]) or "")[:2000]
    x("UPDATE candidaturas SET status = ?, observacao = ?, updated_at = ? WHERE id = ?", (status, obs, agora(), cid))
    if status != c["status"]:
        auditar("status_candidatura", f"candidato:{c['candidato_id']}", f"vaga {c['vaga_id']}: {status}")
        if d.get("notificar") and status in ("entrevista", "aprovada", "reprovada", "em_analise"):
            u = q("SELECT nome, email FROM users WHERE id = ?", (c["candidato_id"],), one=True)
            v = q("SELECT titulo FROM vagas WHERE id = ?", (c["vaga_id"],), one=True)
            mailer.enviar_status_candidatura(u["email"], u["nome"], v["titulo"], STATUS_LABEL[status])
    return jsonify({"ok": True, "status": status, "status_label": STATUS_LABEL[status]})


# ------------------------------------------------------------------ banco de talentos
def _busca_banco():
    if not is_admin() and not g.user["ver_banco"]:
        return None, erro("Seu usuário não tem acesso ao banco de talentos. Solicite à administração.", 403)
    a = request.args
    sql = """SELECT u.id, u.nome, u.email, u.created_at, cd.* FROM users u JOIN candidatos cd ON cd.user_id = u.id
             WHERE u.role = 'candidato' AND u.ativo = 1 AND u.email_verificado = 1"""
    params = []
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
    rows = q(sql + " ORDER BY cd.updated_at DESC LIMIT 2000", params)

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
                                  ("nome", "habilidades", "resumo", "experiencias", "curso", "cidade", "bairro")))
            if not all(t in texto for t in termos):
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
@requer("admin", "lojista")
def banco():
    out, err = _busca_banco()
    if err:
        return err
    auditar("busca_banco", "banco", request.query_string.decode()[:300])
    pagina = max(1, request.args.get("pagina", 1, type=int))
    por = 30
    resumo = [{k: i.get(k) for k in ("id", "nome", "cidade", "bairro", "areas", "escolaridade_label", "turnos_lista",
                                     "completude", "tem_cv", "disponibilidade_imediata", "primeiro_emprego", "pcd",
                                     "score", "motivos", "updated_at", "resumo")} for i in out]
    return jsonify({"total": len(out), "pagina": pagina, "por_pagina": por,
                    "itens": resumo[(pagina - 1) * por: pagina * por]})


@bp.get("/banco.csv")
@requer("admin", "lojista")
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
@requer("admin", "lojista")
def ver_candidato(uid):
    if not candidato_no_escopo(uid):
        return erro("Candidato não encontrado.", 404)
    c = carrega_candidato(uid)
    if not c:
        return erro("Candidato não encontrado.", 404)
    sql = """SELECT c.id, c.status, c.score, c.observacao, c.created_at, v.id AS vaga_id, v.titulo, l.nome AS loja_nome
             FROM candidaturas c JOIN vagas v ON v.id = c.vaga_id LEFT JOIN lojas l ON l.id = v.loja_id
             WHERE c.candidato_id = ?"""
    params = [uid]
    if not is_admin():
        sql += " AND v.loja_id = ?"
        params.append(g.user["loja_id"] or -1)
    c["candidaturas"] = q(sql + " ORDER BY c.created_at DESC", params)
    for cc in c["candidaturas"]:
        cc["status_label"] = STATUS_LABEL.get(cc["status"])
    auditar("visualizou_perfil", f"candidato:{uid}", c["nome"])
    return jsonify(c)


@bp.get("/candidatos/<int:uid>/cv")
@requer("admin", "lojista")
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
