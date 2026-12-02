"""Análise inteligente opcional com IA (Claude, da Anthropic).

Ativada só quando ANTHROPIC_API_KEY está definida. A análise por regras (analise_cv.py) roda sempre,
na hora; a IA roda em segundo plano logo depois e enriquece/corrige o resultado:
nome próprio, experiências, áreas, setores sugeridos, resumo do perfil e pontos fortes.
Se a IA falhar ou estiver desligada, fica valendo a análise por regras.
"""
import json
import logging
import queue
import threading
import urllib.error
import urllib.request

from .db import ESCOLARIDADES

log = logging.getLogger("talentos.ia")
_fila = queue.Queue()
_worker = None
_lock = threading.Lock()


def habilitada(cfg):
    return bool(cfg.get("ANTHROPIC_API_KEY")) and cfg.get("ANALISE_IA", True)


PROMPT = """Você analisa currículos para o Banco de Talentos de um shopping center em Carpina (PE).
Leia o currículo INTEIRO abaixo e devolva SOMENTE um objeto JSON válido, sem texto antes ou depois, com estes campos:
{{
 "nome": "nome próprio completo da pessoa, com maiúsculas corretas (ex.: Maria das Graças de Oliveira); \\"\\" se não houver",
 "email": "", "telefone": "(DD) 99999-9999", "cidade": "",
 "escolaridade": "um destes códigos ou \\"\\": {escolaridades}",
 "areas": ["até 3 áreas, escolhidas SOMENTE desta lista: {areas}"],
 "setores_sugeridos": ["até 2 setores internos do shopping, SOMENTE desta lista: {setores}"],
 "habilidades": ["até 15 habilidades concretas, em minúsculas"],
 "anos_experiencia": 0,
 "experiencias": ["Cargo — Empresa (ano início–ano fim ou atual)"],
 "cursos": ["..."], "idiomas": ["Inglês (básico)"],
 "objetivo": "objetivo profissional declarado, se houver",
 "resumo_ia": "2 a 3 frases objetivas sobre o perfil, para quem vai recrutar",
 "pontos_fortes": ["até 4 itens curtos"],
 "cnh": false
}}
Não invente informações que não estão no currículo. Não faça juízo sobre idade, gênero, origem, religião, saúde ou aparência.

CURRÍCULO:
\"\"\"
{texto}
\"\"\""""


def _chamar(cfg, prompt):
    corpo = json.dumps({"model": cfg.get("ANALISE_IA_MODELO") or "claude-haiku-5-5", "max_tokens": 1500,
                        "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=corpo, method="POST", headers={
        "x-api-key": cfg["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01", "content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        dados = json.loads(r.read())
    texto = "".join(b.get("text", "") for b in dados.get("content", []) if b.get("type") == "text")
    ini, fim = texto.find("{"), texto.rfind("}")
    return json.loads(texto[ini:fim + 1])


def _limpa_lista(v, permitidos=None, limite=15):
    if not isinstance(v, list):
        return []
    out = []
    for item in v:
        if not isinstance(item, str) or not item.strip():
            continue
        item = item.strip()[:160]
        if permitidos is not None and item not in permitidos:
            continue
        if item not in out:
            out.append(item)
    return out[:limite]


def enriquecer(cfg, texto, base, areas, setores):
    """Chama a IA e mescla com a análise por regras. Devolve o dicionário final."""
    codigos = [k for k, _ in ESCOLARIDADES]
    prompt = PROMPT.format(escolaridades=", ".join(codigos), areas="; ".join(areas), setores="; ".join(setores) or "nenhum",
                           texto=texto[:18000])
    ia = _chamar(cfg, prompt)
    final = dict(base)
    for campo in ("nome", "email", "telefone", "cidade", "objetivo", "resumo_ia"):
        v = ia.get(campo)
        if isinstance(v, str) and v.strip():
            final[campo] = v.strip()[:600]
    if ia.get("escolaridade") in codigos:
        final["escolaridade"] = ia["escolaridade"]
    final["areas"] = _limpa_lista(ia.get("areas"), set(areas), 3) or base.get("areas", [])
    final["setores_sugeridos"] = _limpa_lista(ia.get("setores_sugeridos"), set(setores), 2) or base.get("setores_sugeridos", [])
    for campo, lim in (("habilidades", 20), ("experiencias", 10), ("cursos", 10), ("idiomas", 6), ("pontos_fortes", 4)):
        v = _limpa_lista(ia.get(campo), None, lim)
        if v:
            final[campo] = v
    try:
        final["anos_experiencia"] = round(min(max(float(ia.get("anos_experiencia") or 0), 0), 45), 1) or base.get("anos_experiencia", 0)
    except (TypeError, ValueError):
        pass
    if isinstance(ia.get("cnh"), bool):
        final["cnh"] = ia["cnh"] or base.get("cnh", False)
    final["metodo"] = "ia"
    return final


# ----------------------------------------------------------------- fila em segundo plano
def agendar(app, uid):
    if not habilitada(app.config) or app.config.get("TESTING"):
        return
    global _worker
    with _lock:
        if _worker is None or not _worker.is_alive():
            _worker = threading.Thread(target=_trabalhar, args=(app,), daemon=True, name="analise-ia")
            _worker.start()
    _fila.put(uid)


def _trabalhar(app):
    while True:
        uid = _fila.get()
        try:
            with app.app_context():
                processar(app, uid)
        except Exception:  # noqa: BLE001
            log.exception("Falha na análise por IA do candidato %s", uid)


def processar(app, uid):
    from .db import q, x
    from .servicos import aplica_analise_ao_perfil, recalcula_candidaturas
    c = q("SELECT cv_texto, cv_analise, origem FROM candidatos WHERE user_id = ?", (uid,), one=True)
    if not c or not c["cv_texto"] or len(c["cv_texto"]) < 150:
        return
    base = json.loads(c["cv_analise"] or "{}")
    areas = [a["nome"] for a in q("SELECT nome FROM areas WHERE ativo = 1")]
    setores = [s["nome"] for s in q("SELECT nome FROM lojas WHERE tipo = 'setor' AND ativo = 1")]
    try:
        final = enriquecer(app.config, c["cv_texto"], base, areas, setores)
    except (urllib.error.URLError, ValueError, KeyError, TimeoutError) as e:
        log.warning("IA indisponível para o candidato %s: %s", uid, e)
        return
    x("UPDATE candidatos SET cv_analise = ? WHERE user_id = ?", (json.dumps(final, ensure_ascii=False), uid))
    aplica_analise_ao_perfil(uid, final, sobrescrever=(c["origem"] == "importado"))
    if c["origem"] == "importado" and final.get("nome"):
        x("UPDATE users SET nome = ? WHERE id = ?", (final["nome"][:120], uid))
    recalcula_candidaturas(uid)
    log.info("Análise por IA concluída para o candidato %s", uid)
