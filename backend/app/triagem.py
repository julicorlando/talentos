"""Triagem automática: calcula a aderência (0–100) de um candidato a uma vaga.

Pesos:
  Área de interesse ........ 30
  Palavras-chave ........... 30
  Escolaridade mínima ...... 15
  Turno .................... 10
  Localização .............. 10
  Disponibilidade imediata .  5
"""
import re
import unicodedata

from flask import current_app

from .db import ESCOLARIDADE_NIVEL


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s).strip()


def lista(s: str):
    return [p.strip() for p in (s or "").split(",") if p.strip()]


def calcula(cand: dict, cand_area_ids, vaga: dict):
    pontos = 0
    motivos = []

    # Área
    if vaga.get("area_id") and vaga["area_id"] in cand_area_ids:
        pontos += 30
        motivos.append("Área de interesse compatível")
    elif not vaga.get("area_id"):
        pontos += 15

    # Palavras-chave
    chaves = [norm(k) for k in lista(vaga.get("palavras_chave"))]
    if chaves:
        texto = " ".join(norm(cand.get(c, "")) for c in ("habilidades", "resumo", "experiencias", "curso"))
        achou = [k for k in chaves if k and re.search(r"\b" + re.escape(k), texto)]
        pontos += round(30 * len(achou) / len(chaves))
        if achou:
            motivos.append(f"Palavras-chave: {len(achou)}/{len(chaves)}")
    else:
        pontos += 15

    # Escolaridade
    nivel_min = ESCOLARIDADE_NIVEL.get(vaga.get("escolaridade_min") or "", -1)
    nivel = ESCOLARIDADE_NIVEL.get(cand.get("escolaridade") or "", -1)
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
    cidade = norm(cand.get("cidade"))
    if cidade and cidade == norm(current_app.config["CIDADE_SEDE"]):
        pontos += 10
        motivos.append(f"Mora em {current_app.config['CIDADE_SEDE']}")
    elif cidade and cidade in {norm(c) for c in current_app.config["CIDADES_PROXIMAS"]}:
        pontos += 6
        motivos.append("Mora em cidade próxima")

    if cand.get("disponibilidade_imediata"):
        pontos += 5
        motivos.append("Disponibilidade imediata")

    return min(100, pontos), motivos


def completude(cand: dict, n_areas: int) -> int:
    itens = [
        bool(cand.get("telefone")), bool(cand.get("cidade")), bool(cand.get("escolaridade")),
        bool(cand.get("resumo")), bool(cand.get("experiencias")) or bool(cand.get("primeiro_emprego")),
        bool(cand.get("habilidades")), bool(cand.get("turnos")), n_areas > 0, bool(cand.get("cv_arquivo")),
    ]
    return round(100 * sum(itens) / len(itens))
