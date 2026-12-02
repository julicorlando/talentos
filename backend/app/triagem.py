"""Triagem automática: calcula a aderência (0–100) de um candidato a uma vaga.
Usa o perfil preenchido e também o texto e a análise automática do currículo em PDF.

Pesos:
  Área de interesse ........ 30
  Palavras-chave ........... 30
  Escolaridade mínima ...... 15
  Turno .................... 10
  Localização .............. 10
  Disponibilidade imediata .  5
"""
import json
import re
import unicodedata

from flask import current_app

from .db import ESCOLARIDADE_NIVEL


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s).strip()


def lista(s: str):
    return [p.strip() for p in (s or "").split(",") if p.strip()]


def analise_de(cand):
    a = cand.get("cv_analise")
    if isinstance(a, dict):
        return a
    try:
        return json.loads(a) if a else {}
    except ValueError:
        return {}


def calcula(cand: dict, cand_area_ids, vaga: dict):
    pontos = 0
    motivos = []
    analise = analise_de(cand)

    # Área (declarada pelo candidato ou detectada no PDF)
    area_cv = vaga.get("area_nome") or ""
    if not area_cv and vaga.get("area_id"):
        from .db import q
        r = q("SELECT nome FROM areas WHERE id = ?", (vaga["area_id"],), one=True)
        area_cv = r["nome"] if r else ""
    if vaga.get("area_id") and vaga["area_id"] in cand_area_ids:
        pontos += 30
        motivos.append("Área de interesse compatível")
    elif area_cv and area_cv in (analise.get("areas") or []):
        pontos += 22
        motivos.append("Área identificada no currículo (PDF)")
    elif not vaga.get("area_id"):
        pontos += 15

    # Palavras-chave
    chaves = [norm(k) for k in lista(vaga.get("palavras_chave"))]
    if chaves:
        texto = " ".join(norm(cand.get(c) or "") for c in ("habilidades", "resumo", "experiencias", "curso"))
        texto_cv = norm(cand.get("cv_texto") or "")
        achou, no_pdf = [], 0
        for k in chaves:
            if not k:
                continue
            padrao = r"\b" + re.escape(k)
            if re.search(padrao, texto):
                achou.append(k)
            elif texto_cv and re.search(padrao, texto_cv):
                achou.append(k)
                no_pdf += 1
        pontos += round(30 * len(achou) / len(chaves))
        if achou:
            motivos.append(f"Palavras-chave: {len(achou)}/{len(chaves)}" + (f" ({no_pdf} no PDF)" if no_pdf else ""))
    else:
        pontos += 15

    # Escolaridade
    nivel_min = ESCOLARIDADE_NIVEL.get(vaga.get("escolaridade_min") or "", -1)
    nivel = ESCOLARIDADE_NIVEL.get(cand.get("escolaridade") or analise.get("escolaridade") or "", -1)
    if nivel_min < 0:
        pontos += 15
    elif nivel >= nivel_min:
        pontos += 15
        motivos.append("Escolaridade atende")
    elif nivel == nivel_min - 1:
        pontos += 5

    # Turno
    turnos = set(lista(cand.get("turnos")))
    if not vaga.get("turno") or vaga["turno"] in turnos or "flexivel" in turnos:
        pontos += 10
        if vaga.get("turno"):
            motivos.append("Turno compatível")

    # Localização
    cidade = norm(cand.get("cidade") or analise.get("cidade"))
    if cidade and cidade == norm(current_app.config["CIDADE_SEDE"]):
        pontos += 10
        motivos.append(f"Mora em {current_app.config['CIDADE_SEDE']}")
    elif cidade and cidade in {norm(c) for c in current_app.config["CIDADES_PROXIMAS"]}:
        pontos += 6
        motivos.append("Mora em cidade próxima")

    if vaga.get("pcd") and cand.get("pcd"):
        pontos += 10
        motivos.append("PcD (vaga afirmativa)")

    if cand.get("disponibilidade_imediata"):
        pontos += 5
        motivos.append("Disponibilidade imediata")

    return min(100, pontos), motivos


def completude(cand: dict, n_areas: int) -> int:
    analise = analise_de(cand)
    itens = [
        bool(cand.get("telefone")), bool(cand.get("cidade")), bool(cand.get("escolaridade")),
        bool(cand.get("resumo")), bool(cand.get("experiencias")) or bool(cand.get("primeiro_emprego")),
        bool(cand.get("habilidades")) or bool(analise.get("habilidades")), bool(cand.get("turnos")), n_areas > 0, bool(cand.get("cv_arquivo")),
    ]
    return round(100 * sum(itens) / len(itens))
