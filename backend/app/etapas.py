"""Etapas extras da candidatura (todas opcionais, definidas no cadastro da vaga):

1. Perguntas eliminatórias (sim/não): obrigatórias ou desejáveis.
2. Fit cultural: o ambiente da vaga em 6 escalas x como o candidato prefere trabalhar.
3. Perguntas situacionais (respostas abertas): lidas pelo recrutador; a IA pode resumir e destacar.
4. Teste rápido de conhecimento (múltipla escolha, com tempo opcional): modelos prontos por área.

Nada reprova automaticamente: os resultados só ordenam e sinalizam os candidatos.
"""
import json
import logging
import re
import threading
import unicodedata

log = logging.getLogger("talentos.etapas")

# ------------------------------------------------------------------ fit cultural
EIXOS_FIT = [
    {"id": "ritmo", "nome": "Ritmo de trabalho", "min": "Calmo, sem pressa", "max": "Intenso, muito movimento"},
    {"id": "rotina", "nome": "Tipo de tarefa", "min": "Rotina previsível", "max": "Tarefas variadas a cada dia"},
    {"id": "equipe", "nome": "Forma de trabalhar", "min": "Mais individual", "max": "Sempre em equipe"},
    {"id": "publico", "nome": "Contato com o público", "min": "Pouco contato", "max": "Atendendo o tempo todo"},
    {"id": "metas", "nome": "Remuneração", "min": "Salário fixo, sem metas", "max": "Metas e comissão"},
    {"id": "horario", "nome": "Horários", "min": "Horário fixo", "max": "Escala variável, fins de semana"},
]
IDS_FIT = [e["id"] for e in EIXOS_FIT]


def normaliza_fit(d):
    if not d or not isinstance(d, dict):
        return None
    out = {}
    for k in IDS_FIT:
        try:
            v = int(d.get(k))
        except (TypeError, ValueError):
            return None
        if not 1 <= v <= 5:
            return None
        out[k] = v
    return out


def compatibilidade(vaga_fit, cand_fit):
    """% de compatibilidade (0-100) e detalhe por eixo (ok = diferença de no máximo 1 ponto)."""
    if not vaga_fit or not cand_fit:
        return None, []
    detalhes, soma = [], 0.0
    for e in EIXOS_FIT:
        dif = abs(vaga_fit[e["id"]] - cand_fit[e["id"]])
        soma += 1 - dif / 4
        detalhes.append({"eixo": e["nome"], "vaga": vaga_fit[e["id"]], "candidato": cand_fit[e["id"]], "ok": dif <= 1,
                         "min": e["min"], "max": e["max"]})
    return round(100 * soma / len(EIXOS_FIT)), detalhes


# ------------------------------------------------------------------ perguntas
def _sem_acento(t):
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


# Perguntas que não podem ser feitas em seleção (discriminação / LGPD)
PROIBIDAS = [
    (r"\bestado civil\b|\bcasad[oa]s?\b|\bsolteir[oa]s?\b|\bdivorciad|\bnamorad[oa]|\bvoce e casad", "estado civil ou relacionamento"),
    (r"\bgravid|\bgestante|\bgestacao\b|\bengravidar|\b(planeja|pretende|quer) ter filho|\banticoncepc|\blaqueadura|\bvasectomia", "gravidez ou planos de ter filhos"),
    (r"\b(tem|possui|quantos) filhos?\b|\bfilhos? pequenos?\b|\bcom quem (ficam|fica|deixa)\b.*\bfilh", "filhos ou com quem ficam"),
    (r"\breligiao\b|\breligios|\bqual (sua|a sua) igreja\b|\bfrequenta (alguma )?igreja\b|\bevangelic|\bcatolic|\bespirita\b|\bcandomble|\bumbanda", "religião"),
    (r"\bqual (a sua|sua) idade\b|\bquantos anos (voce )?tem\b|\bano de nascimento\b|\bdata de nascimento\b|\bem que ano (voce )?nasceu", "idade"),
    (r"\borientacao sexual\b|\bgay\b|\blesbica|\bhomossexual|\bbissexual|\btransgenero|\bheterossexual|\bidentidade de genero", "orientação sexual ou identidade de gênero"),
    (r"\bcor da (sua )?pele\b|\b(sua )?raca\b|\betnia\b|\betnico", "cor, raça ou etnia"),
    (r"\bpartido\b|\bem quem (voce )?vot|\bvotou\b|\bpolitica partidaria\b|\bopiniao politica\b", "opinião ou filiação política"),
    (r"\bsindicat|\bsindicaliz", "filiação sindical"),
    (r"\bspc\b|\bserasa\b|\bnome sujo\b|\bnome limpo\b|\bnegativad|\b(tem|possui) dividas?\b|\bscore de credito\b", "situação de crédito"),
    (r"\bantecedentes\b|\bja foi pres|\bprocesso criminal\b|\bficha criminal\b|\bpassagem pela policia", "antecedentes criminais"),
    (r"\b(tem|possui) (alguma )?doenca\b|\bhiv\b|\bsoropositiv|\bcancer\b|\bdepressao\b|\btoma (algum )?remedio\b|\bproblema de saude\b", "saúde"),
    (r"\baparencia\b|\bquanto (voce )?pesa\b|\bseu peso\b|\bsua altura\b|\btatuag|\bpiercing", "aparência física"),
]


def checar_pergunta(texto):
    t = _sem_acento(texto or "")
    for padrao, motivo in PROIBIDAS:
        if re.search(padrao, t):
            return motivo
    return None


def normaliza_perguntas(lista):
    """Devolve (perguntas, erro). Tipos: sim_nao (obrigatoria: precisa responder 'sim') e aberta."""
    if not lista:
        return [], None
    if not isinstance(lista, list):
        return None, "Perguntas inválidas."
    out, abertas = [], 0
    for i, p in enumerate(lista[:15]):
        if not isinstance(p, dict):
            continue
        texto = " ".join(str(p.get("texto") or "").split())[:300]
        if not texto:
            continue
        motivo = checar_pergunta(texto)
        if motivo:
            return None, (f"A pergunta “{texto}” não pode ser feita: trata de {motivo}, o que é proibido em processo "
                          "seletivo (discriminação / LGPD). Reescreva focando no trabalho.")
        tipo = "aberta" if p.get("tipo") == "aberta" else "sim_nao"
        abertas += tipo == "aberta"
        if abertas > 3:
            return None, "Use no máximo 3 perguntas situacionais."
        pid = re.sub(r"[^a-z0-9]", "", str(p.get("id") or ""))[:12] or f"p{i + 1}"
        out.append({"id": pid, "tipo": tipo, "texto": texto, "obrigatoria": bool(p.get("obrigatoria")) and tipo == "sim_nao"})
    ids = [p["id"] for p in out]
    if len(set(ids)) != len(ids):
        for i, p in enumerate(out):
            p["id"] = f"p{i + 1}"
    return out, None


def avaliar_perguntas(perguntas, respostas):
    """Resultado das sim/não: obrigatórias atendidas? % das desejáveis atendidas."""
    respostas = respostas or {}
    sim_nao = [p for p in perguntas or [] if p["tipo"] == "sim_nao"]
    if not sim_nao:
        return {"atende_obrigatorias": None, "nao_atende": [], "desejaveis_pct": None}
    nao_atende = [p["texto"] for p in sim_nao if p["obrigatoria"] and respostas.get(p["id"]) != "sim"]
    desejaveis = [p for p in sim_nao if not p["obrigatoria"]]
    pct = round(100 * sum(respostas.get(p["id"]) == "sim" for p in desejaveis) / len(desejaveis)) if desejaveis else None
    return {"atende_obrigatorias": not nao_atende, "nao_atende": nao_atende, "desejaveis_pct": pct}


def faltando(perguntas, respostas):
    respostas = respostas or {}
    for p in perguntas or []:
        r = respostas.get(p["id"])
        if p["tipo"] == "sim_nao" and r not in ("sim", "nao"):
            return p["texto"]
        if p["tipo"] == "aberta" and len(str(r or "").strip()) < 5:
            return p["texto"]
    return None


def limpa_respostas(perguntas, respostas):
    respostas = respostas if isinstance(respostas, dict) else {}
    out = {}
    for p in perguntas or []:
        r = respostas.get(p["id"])
        if p["tipo"] == "sim_nao":
            if r in ("sim", "nao"):
                out[p["id"]] = r
        elif r:
            out[p["id"]] = str(r).strip()[:1500]
    return out


# ------------------------------------------------------------------ testes
def _q(texto, opcoes, correta):
    return {"texto": texto, "opcoes": opcoes, "correta": correta}


MODELOS_TESTE = {
    "caixa": {"titulo": "Caixa: troco, descontos e rotina", "tempo_min": 10, "questoes": [
        _q("Um cliente compra R$ 37,50 e paga com uma nota de R$ 50,00. Qual é o troco?", ["R$ 12,50", "R$ 13,50", "R$ 22,50", "R$ 12,00"], 0),
        _q("Um produto custa R$ 80,00 e tem 15% de desconto. Quanto o cliente paga?", ["R$ 65,00", "R$ 68,00", "R$ 72,00", "R$ 12,00"], 1),
        _q("O cliente leva 3 itens de R$ 4,90 cada. Qual é o total?", ["R$ 12,70", "R$ 14,70", "R$ 14,90", "R$ 15,70"], 1),
        _q("Compra de R$ 63,20 paga com R$ 100,00. Qual é o troco?", ["R$ 36,80", "R$ 37,80", "R$ 36,20", "R$ 46,80"], 0),
        _q("Uma compra de R$ 240,00 foi parcelada em 4 vezes sem juros. Qual é o valor de cada parcela?", ["R$ 40,00", "R$ 50,00", "R$ 60,00", "R$ 80,00"], 2),
        _q("Antes de liberar uma compra paga por Pix, o correto é:",
           ["Aceitar a foto do comprovante no celular do cliente", "Confirmar que o valor entrou na conta/sistema da loja",
            "Pedir o CPF do cliente e liberar", "Liberar se o cliente for conhecido"], 1),
        _q("No fechamento, o dinheiro do caixa está menor do que o registrado no sistema. O que fazer?",
           ["Completar com dinheiro próprio sem avisar", "Ajustar o valor no sistema para bater",
            "Recontar, conferir comprovantes e comunicar o responsável", "Deixar para resolver no dia seguinte"], 2),
    ]},
    "atendimento": {"titulo": "Atendimento e português", "tempo_min": 10, "questoes": [
        _q("Qual frase está correta?", ["Fazem dois anos que trabalho aqui.", "Faz dois anos que trabalho aqui.",
                                         "Fazem dois ano que trabalho aqui.", "Faz dois anos que trabalham aqui eu."], 1),
        _q("Complete: “Gostaria de ajudar, ____ o produto acabou.”", ["mais", "mas", "más", "mau"], 1),
        _q("Um cliente chega irritado com um produto com defeito. Qual é a melhor primeira atitude?",
           ["Dizer que a culpa é do fabricante", "Ouvir com calma, pedir desculpas pelo transtorno e buscar uma solução",
            "Pedir que volte outro dia", "Chamar a segurança"], 1),
        _q("Você está atendendo e outro cliente chega esperando. O que fazer?",
           ["Ignorar até terminar", "Cumprimentar e avisar que já vai atendê-lo",
            "Largar o cliente atual e atender o novo", "Pedir que procure outra loja"], 1),
        _q("Qual mensagem é mais adequada para enviar a um cliente pelo WhatsApp da loja?",
           ["blz, ja chegou ai vem pegar", "Olá, Maria! Seu pedido já está disponível para retirada na loja. Qualquer dúvida, estou à disposição.",
            "CHEGOU!!!! CORRE!!!", "Seu pedido chegou."], 1),
        _q("O cliente pede um produto que está em falta. A melhor resposta é:",
           ["“Não tem.”", "Informar a falta, oferecer uma alternativa e, se possível, verificar a reposição",
            "Dizer que vai chegar amanhã, mesmo sem saber", "Mandar procurar na internet"], 1),
    ]},
    "informatica": {"titulo": "Informática básica", "tempo_min": 8, "questoes": [
        _q("Qual atalho copia um texto selecionado (Windows)?", ["Ctrl + V", "Ctrl + C", "Ctrl + X", "Ctrl + Z"], 1),
        _q("Qual é o atalho para desfazer a última ação?", ["Ctrl + Z", "Ctrl + Y", "Ctrl + S", "Ctrl + P"], 0),
        _q("Na planilha, qual fórmula soma os valores das células A1 até A5?", ["=SOMA(A1+A5)", "=SOMA(A1:A5)", "=A1:A5", "=TOTAL(A1;A5)"], 1),
        _q("Chegou um e-mail pedindo sua senha por um link “urgente”. O que fazer?",
           ["Clicar e informar a senha", "Encaminhar para os colegas", "Não clicar e avisar o responsável", "Responder pedindo mais detalhes"], 2),
        _q("Qual destas senhas é a mais segura?", ["123456", "senha2026", "Carp!na#Loja2026", "maria1990"], 2),
        _q("Para enviar um documento sem que ele seja alterado, o melhor formato é:", ["PDF", "TXT", "Imagem de tela tirada pelo celular", "Arquivo temporário"], 0),
    ]},
    "estoque": {"titulo": "Estoque e logística", "tempo_min": 8, "questoes": [
        _q("Chegaram 12 caixas com 24 unidades cada. Quantas unidades ao todo?", ["248", "268", "288", "298"], 2),
        _q("Na organização do estoque, qual produto deve sair primeiro?",
           ["O que está mais fácil de pegar", "O que chegou primeiro / vence antes", "O mais caro", "O que chegou por último"], 1),
        _q("A nota fiscal diz 50 unidades, mas chegaram 46. O que fazer?",
           ["Assinar e não falar nada", "Registrar a divergência e avisar o responsável antes de assinar",
            "Devolver tudo ao entregador", "Completar com produtos de outra caixa"], 1),
        _q("Onde guardar as caixas mais pesadas?", ["Nas prateleiras mais altas", "Nas prateleiras de baixo", "No corredor", "Em cima das leves"], 1),
        _q("Para que serve o inventário?", ["Para limpar o estoque", "Para conferir se a quantidade física bate com o sistema",
                                             "Para trocar os preços", "Para escolher o fornecedor"], 1),
        _q("Encontrou um produto avariado no estoque. O correto é:",
           ["Colocar à venda normalmente", "Separar, registrar e avisar o responsável", "Jogar fora sem avisar", "Esconder no fundo da prateleira"], 1),
    ]},
    "alimentacao": {"titulo": "Alimentação: boas práticas", "tempo_min": 8, "questoes": [
        _q("Quando lavar as mãos na cozinha?",
           ["Só no início do turno", "Antes de manipular alimentos e depois de ir ao banheiro, mexer no lixo ou em dinheiro",
            "Só quando estiverem sujas", "Apenas no fim do expediente"], 1),
        _q("Alimentos refrigerados devem ficar em qual temperatura?", ["Até 5 °C", "Entre 10 °C e 15 °C", "Em temperatura ambiente", "Acima de 20 °C"], 0),
        _q("Alimentos quentes expostos para venda devem ficar:", ["Abaixo de 30 °C", "Acima de 60 °C", "Entre 30 °C e 40 °C", "Em qualquer temperatura"], 1),
        _q("Qual é um exemplo de contaminação cruzada?",
           ["Lavar as verduras", "Usar a mesma tábua para carne crua e salada sem lavar", "Guardar alimentos tampados", "Usar touca"], 1),
        _q("Durante o preparo dos alimentos, anéis, relógios e pulseiras:", ["Podem ser usados", "Não devem ser usados", "Só anéis podem", "Só relógio pode"], 1),
        _q("Um ingrediente está com a validade vencida. O que fazer?",
           ["Usar se parecer bom", "Separar, não usar e avisar o responsável", "Misturar com outro ingrediente", "Congelar para usar depois"], 1),
    ]},
}


def modelos_publicos():
    return [{"id": k, "titulo": m["titulo"], "tempo_min": m["tempo_min"], "questoes": m["questoes"]}
            for k, m in MODELOS_TESTE.items()]


def normaliza_teste(d):
    """Devolve (teste, erro). Aceita questões próprias além dos modelos prontos."""
    if not d:
        return None, None
    if not isinstance(d, dict):
        return None, "Teste inválido."
    questoes = []
    for i, qst in enumerate((d.get("questoes") or [])[:20]):
        texto = " ".join(str(qst.get("texto") or "").split())[:400]
        opcoes = [" ".join(str(o).split())[:200] for o in (qst.get("opcoes") or []) if str(o).strip()][:5]
        if not texto:
            continue
        if len(opcoes) < 2:
            return None, f"A questão {i + 1} do teste precisa de pelo menos 2 alternativas."
        try:
            correta = int(qst.get("correta"))
        except (TypeError, ValueError):
            return None, f"Marque a alternativa correta da questão {i + 1}."
        if not 0 <= correta < len(opcoes):
            return None, f"Marque a alternativa correta da questão {i + 1}."
        motivo = checar_pergunta(texto)
        if motivo:
            return None, f"A questão “{texto}” trata de {motivo}, o que é proibido em processo seletivo."
        questoes.append({"id": f"q{i + 1}", "texto": texto, "opcoes": opcoes, "correta": correta})
    if not questoes:
        return None, None
    try:
        tempo = int(d.get("tempo_min") or 0)
    except (TypeError, ValueError):
        tempo = 0
    return {"titulo": " ".join(str(d.get("titulo") or "Teste rápido").split())[:120], "tempo_min": max(0, min(60, tempo)),
            "questoes": questoes}, None


def teste_para_candidato(teste):
    """Sem a resposta correta."""
    return {"titulo": teste["titulo"], "tempo_min": teste["tempo_min"],
            "questoes": [{"id": q_["id"], "texto": q_["texto"], "opcoes": q_["opcoes"]} for q_ in teste["questoes"]]}


def corrigir(teste, respostas):
    respostas = respostas if isinstance(respostas, dict) else {}
    detalhe, acertos = [], 0
    for q_ in teste["questoes"]:
        r = respostas.get(q_["id"])
        try:
            r = int(r)
        except (TypeError, ValueError):
            r = None
        ok = r == q_["correta"]
        acertos += ok
        detalhe.append({"id": q_["id"], "texto": q_["texto"], "resposta": q_["opcoes"][r] if r is not None and 0 <= r < len(q_["opcoes"]) else None,
                        "correta": q_["opcoes"][q_["correta"]], "ok": ok})
    return round(100 * acertos / len(teste["questoes"])), {"acertos": acertos, "total": len(teste["questoes"]), "questoes": detalhe}


# ------------------------------------------------------------------ nota geral
PESOS = {"triagem": 0.40, "teste": 0.25, "fit": 0.15, "desejaveis": 0.10, "situacionais": 0.10}


def nota_geral(componentes):
    """Média ponderada só do que existe para a vaga/candidato (cada componente 0-100)."""
    presentes = {k: v for k, v in componentes.items() if v is not None}
    if not presentes:
        return 0
    peso = sum(PESOS[k] for k in presentes)
    return round(sum(PESOS[k] * v for k, v in presentes.items()) / peso)


def carrega_json(texto, padrao=None):
    if not texto:
        return padrao
    try:
        return json.loads(texto)
    except (TypeError, ValueError):
        return padrao


# ------------------------------------------------------------------ IA nas respostas situacionais
PROMPT_SITUACIONAIS = """Você ajuda o RH de um shopping center em Carpina (PE) a ler respostas de candidatos à vaga de "{vaga}".
Para cada pergunta situacional abaixo, avalie a resposta do candidato quanto a bom senso, cuidado com o cliente,
responsabilidade e clareza. Não penalize erros de português simples, gírias ou falta de formalidade.
Não faça juízo sobre idade, gênero, origem, religião, saúde ou aparência.
Devolva SOMENTE um objeto JSON: {{"respostas": [{{"id": "...", "nota": 1-5, "comentario": "1 frase objetiva"}}],
"resumo": "1 a 2 frases para quem vai recrutar", "destaque": true/false}}
(destaque = respostas acima da média, que valem uma conversa).

{pares}"""


def agendar_ia_situacionais(app, candidatura_id):
    """Em segundo plano: resumo e nota 1-5 das respostas abertas (só com ANTHROPIC_API_KEY)."""
    from .analise_ia import habilitada
    if not habilitada(app.config) or app.config.get("TESTING"):
        return False

    def tarefa():
        from .analise_ia import _chamar
        from .db import q, x
        with app.app_context():
            try:
                c = q("""SELECT c.respostas, v.perguntas, v.titulo FROM candidaturas c JOIN vagas v ON v.id = c.vaga_id
                         WHERE c.id = ?""", (candidatura_id,), one=True)
                perguntas = [p for p in carrega_json(c["perguntas"], []) if p["tipo"] == "aberta"]
                respostas = carrega_json(c["respostas"], {})
                pares = "\n\n".join(f'id: {p["id"]}\nPergunta: {p["texto"]}\nResposta: """{respostas.get(p["id"], "")}"""'
                                    for p in perguntas)
                if not pares:
                    return
                r = _chamar(app.config, PROMPT_SITUACIONAIS.format(vaga=c["titulo"], pares=pares))
                notas = [max(1, min(5, int(i.get("nota", 3)))) for i in r.get("respostas", []) if isinstance(i, dict)]
                saida = {"respostas": [{"id": str(i.get("id")), "nota": max(1, min(5, int(i.get("nota", 3)))),
                                        "comentario": str(i.get("comentario") or "")[:300]} for i in r.get("respostas", []) if isinstance(i, dict)],
                         "resumo": str(r.get("resumo") or "")[:600], "destaque": bool(r.get("destaque")),
                         "nota": round(sum(notas) / len(notas), 1) if notas else None}
                x("UPDATE candidaturas SET ia_respostas = ? WHERE id = ?", (json.dumps(saida, ensure_ascii=False), candidatura_id))
            except Exception:  # noqa: BLE001
                log.exception("IA nas respostas situacionais falhou (candidatura %s)", candidatura_id)
    threading.Thread(target=tarefa, daemon=True).start()
    return True


def resultado(vaga, candidatura, cand_fit, score_triagem, detalhado=False):
    """Junta as etapas de uma candidatura para o recrutador (recalculado com a vaga atual)."""
    perguntas = carrega_json(vaga.get("perguntas"), []) if isinstance(vaga.get("perguntas"), (str, type(None))) else vaga["perguntas"]
    vfit = carrega_json(vaga.get("fit_perfil")) if isinstance(vaga.get("fit_perfil"), (str, type(None))) else vaga["fit_perfil"]
    respostas = carrega_json(candidatura.get("respostas"), {}) or {}
    av = avaliar_perguntas(perguntas, respostas) if respostas else {"atende_obrigatorias": None, "nao_atende": [], "desejaveis_pct": None}
    fit_pct, fit_det = compatibilidade(vfit, carrega_json(cand_fit) if isinstance(cand_fit, (str, type(None))) else cand_fit)
    ia = carrega_json(candidatura.get("ia_respostas"))
    ia_pct = round((ia["nota"] - 1) / 4 * 100) if ia and ia.get("nota") else None
    comp = {"triagem": score_triagem, "teste": candidatura.get("teste_nota"), "fit": fit_pct,
            "desejaveis": av["desejaveis_pct"], "situacionais": ia_pct}
    out = {"nota_geral": nota_geral(comp), "componentes": comp, "atende_obrigatorias": av["atende_obrigatorias"],
           "nao_atende": av["nao_atende"], "fit_pct": fit_pct, "teste_nota": candidatura.get("teste_nota"),
           "tem_respostas": bool(respostas), "ia_destaque": bool(ia and ia.get("destaque"))}
    if detalhado:
        ia_por_id = {i["id"]: i for i in (ia or {}).get("respostas", [])}
        out.update({
            "perguntas": [{**p, "resposta": respostas.get(p["id"]), "ia": ia_por_id.get(p["id"])} for p in perguntas],
            "fit_detalhes": fit_det, "teste_detalhe": carrega_json(candidatura.get("teste_detalhe")),
            "ia_resumo": (ia or {}).get("resumo"),
        })
    return out
