"""Análise automática de currículos em PDF.

Extrai o texto do PDF (pypdf) e identifica, por regras e dicionários em português:
contato (e-mail, telefone), nome provável, cidade, escolaridade, áreas de atuação,
habilidades e tempo aproximado de experiência. O resultado alimenta a triagem.
PDFs escaneados (só imagem) não têm texto: são marcados para revisão manual.
"""
import io
import re
import unicodedata
from datetime import date

from .db import ESCOLARIDADE_NIVEL


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s).strip()


def extrair_texto(dados: bytes, max_paginas=12, max_chars=60000) -> str:
    try:
        from pypdf import PdfReader
        leitor = PdfReader(io.BytesIO(dados))
        partes = []
        for pagina in leitor.pages[:max_paginas]:
            try:
                partes.append(pagina.extract_text() or "")
            except Exception:
                continue
        texto = "\n".join(partes)
    except Exception:
        return ""
    texto = texto.replace("\x00", " ")
    texto = re.sub(r"[ \t]+", " ", texto)
    return re.sub(r"\n{3,}", "\n\n", texto).strip()[:max_chars]


# ----------------------------------------------------------------- dicionários
AREAS_CHAVES = {
    "Vendas / Atendimento": ["vendedor", "vendedora", "vendas", "atendimento ao cliente", "consultor de vendas",
                             "balconista", "promotor", "promotora", "loja", "metas de vendas", "pos-venda", "crediario"],
    "Caixa / Operador(a)": ["operador de caixa", "operadora de caixa", "caixa", "fechamento de caixa", "pdv",
                            "frente de loja", "troco", "sangria"],
    "Estoque / Logística": ["estoque", "estoquista", "almoxarife", "almoxarifado", "logistica", "repositor",
                            "reposicao", "inventario", "conferente", "expedicao", "recebimento de mercadorias", "empilhadeira"],
    "Alimentação / Cozinha": ["cozinha", "cozinheiro", "cozinheira", "auxiliar de cozinha", "chapeiro", "pizzaiolo",
                              "confeiteiro", "confeiteira", "padeiro", "lanchonete", "restaurante", "manipulacao de alimentos", "fast food"],
    "Garçom / Salão": ["garcom", "garconete", "atendente de salao", "salao", "barista", "bartender", "cumim", "copeiro", "copeira"],
    "Gerência / Supervisão": ["gerente", "gerencia", "supervisor", "supervisora", "coordenador", "coordenadora",
                              "lider de equipe", "encarregado", "encarregada", "gestao de equipe", "subgerente"],
    "Administrativo / Financeiro": ["administrativo", "auxiliar administrativo", "assistente administrativo", "financeiro",
                                    "contas a pagar", "contas a receber", "faturamento", "departamento pessoal", "rh",
                                    "recursos humanos", "contabil", "contabilidade", "nota fiscal", "tesouraria"],
    "Marketing / Mídias sociais": ["marketing", "midias sociais", "redes sociais", "social media", "instagram", "design grafico",
                                   "designer", "canva", "photoshop", "illustrator", "trafego pago", "eventos", "comunicacao",
                                   "fotografia", "audiovisual", "copywriting"],
    "Limpeza / Serviços gerais": ["limpeza", "servicos gerais", "auxiliar de servicos gerais", "zelador", "zeladora",
                                  "higienizacao", "faxina", "conservacao", "asg"],
    "Segurança": ["seguranca", "vigilante", "vigilancia", "porteiro", "portaria", "controlador de acesso", "cftv", "brigadista", "bombeiro civil"],
    "Manutenção": ["manutencao", "eletricista", "eletrica", "encanador", "hidraulica", "refrigeracao", "ar condicionado",
                   "ar-condicionado", "pintor", "pedreiro", "soldador", "mecanico", "predial"],
    "Estética / Beleza": ["cabeleireiro", "cabeleireira", "manicure", "pedicure", "maquiagem", "maquiadora", "esteticista",
                          "estetica", "barbeiro", "design de sobrancelhas", "depilacao", "salao de beleza"],
    "Tecnologia": ["informatica", "ti", "suporte tecnico", "programacao", "desenvolvedor", "redes de computadores",
                   "manutencao de computadores", "manutencao de celulares", "assistencia tecnica", "hardware", "software"],
    "Recepção": ["recepcionista", "recepcao", "telefonista", "agendamento", "atendimento telefonico", "secretaria", "secretario"],
}

HABILIDADES = [
    "atendimento ao cliente", "vendas", "negociação", "caixa", "pacote office", "excel", "word", "powerpoint",
    "informática", "inglês", "espanhol", "libras", "estoque", "inventário", "controle de estoque", "organização",
    "trabalho em equipe", "liderança", "comunicação", "proatividade", "pontualidade", "cozinha", "manipulação de alimentos",
    "barista", "garçom", "limpeza", "segurança", "primeiros socorros", "brigada de incêndio", "cnh", "moto", "carro",
    "redes sociais", "instagram", "canva", "photoshop", "illustrator", "marketing digital", "tráfego pago", "fotografia",
    "contas a pagar", "contas a receber", "faturamento", "nota fiscal", "departamento pessoal", "financeiro", "crediário",
    "cobrança", "telemarketing", "recepção", "agendamento", "visual merchandising", "vitrinismo", "manicure",
    "cabeleireiro", "maquiagem", "estética", "eletricista", "manutenção predial", "ar-condicionado", "refrigeração",
    "solda", "empilhadeira", "nr-10", "nr-35", "manutenção de celulares", "suporte técnico", "programação", "whatsapp business",
    "pix", "maquininha de cartão", "sistema pdv", "erp", "sap", "totvs",
]

CIDADES = ["Carpina", "Lagoa de Itaenga", "Paudalho", "Tracunhaém", "Nazaré da Mata", "Lagoa do Carro", "Feira Nova",
           "Limoeiro", "Buenos Aires", "Vicência", "Glória do Goitá", "Chã de Alegria", "Aliança", "Timbaúba",
           "Goiana", "Recife", "Olinda", "Paulista", "Camaragibe", "São Lourenço da Mata", "Vitória de Santo Antão",
           "Surubim", "Bom Jardim", "João Alfredo", "Macaparana", "Itambé", "Condado", "Igarassu", "Abreu e Lima"]

# do maior para o menor nível; a primeira regra que casar vence
ESCOLARIDADE_REGRAS = [
    ("pos", [r"p[oó]s[- ]gradua", r"especializa[cç][aã]o", r"\bmba\b", r"mestrado", r"doutorado"]),
    ("superior_incompleto", [r"(gradua[cç][aã]o|superior|bacharelado|licenciatura|tecn[oó]logo)[^.\n]{0,40}(cursando|em andamento|incomplet|trancad|\d+º? ?(per[ií]odo|semestre))",
                             r"cursando[^.\n]{0,30}(gradua|superior|bacharel|licenciatura|faculdade|tecn[oó]logo)"]),
    ("superior", [r"superior completo", r"bacharel", r"licenciad[oa]", r"graduad[oa] em", r"gradua[cç][aã]o em",
                  r"licenciatura em", r"tecn[oó]logo em", r"ensino superior"]),
    ("tecnico", [r"t[eé]cnico em", r"curso t[eé]cnico", r"ensino t[eé]cnico"]),
    ("medio_incompleto", [r"(m[eé]dio|2º grau|segundo grau)[^.\n]{0,20}(incomplet|cursando|em andamento)",
                          r"cursando[^.\n]{0,20}(ensino m[eé]dio|\d[ºª] ano)"]),
    ("medio", [r"(ensino )?m[eé]dio completo", r"2º grau completo", r"segundo grau completo", r"ensino m[eé]dio"]),
    ("fundamental", [r"fundamental completo", r"1º grau completo"]),
    ("fundamental_incompleto", [r"fundamental incompleto", r"1º grau incompleto"]),
]

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
FONE_RE = re.compile(r"(?:\+?55\s?)?\(?\b(\d{2})\)?\s?(9?\s?\d{4})[\s.-]?(\d{4})\b")
PERIODO_RE = re.compile(r"\b((?:19|20)\d{2})\s*(?:-|–|—|a|até|ate|à)\s*((?:19|20)\d{2}|atual(?:mente)?|o momento|presente|hoje|os dias atuais)",
                        re.I)


def _achar_termos(texto_norm, termos):
    achados = []
    for t in termos:
        tn = norm(t)
        if re.search(r"(?<![a-z0-9])" + re.escape(tn) + r"(?![a-z0-9])", texto_norm):
            achados.append(t)
    return achados


def _contar_termos(texto_norm, termos):
    total = 0
    for t in termos:
        total += len(re.findall(r"(?<![a-z0-9])" + re.escape(norm(t)) + r"(?![a-z0-9])", texto_norm))
    return total


# ----------------------------------------------------------------- nome próprio
PARTICULAS = {"da", "de", "do", "das", "dos", "e", "d'"}
NAO_NOME = ("curriculo", "curriculum", "vitae", "dados pessoais", "objetivo", "telefone", "endereco", "rua ", "avenida",
            "av.", "bairro", "cidade", "estado civil", "solteir", "casad", "brasileir", "nascimento", "idade", " anos",
            "cpf", "rg ", "e-mail", "email", "celular", "whatsapp", "experiencia", "formacao", "escolaridade",
            "perfil", "resumo", "contato", "informacoes", "pessoais", "profissional", "habilidades", "cursos",
            "linkedin", "cep", "pernambuco", "brasil", "assistente", "auxiliar", "vendedor", "operador", "gerente")


def formata_nome(nome):
    partes = []
    for i, p in enumerate(nome.split()):
        pl = p.lower()
        partes.append(pl if i and pl in PARTICULAS else pl[:1].upper() + pl[1:])
    return " ".join(partes)


def _nome_provavel(texto, email="", nome_arquivo=""):
    linhas = [l.strip(" :•-–\t|") for l in texto.splitlines()]
    # 1) rótulo explícito "Nome: ..."
    for l in linhas[:40]:
        m = re.match(r"(?i)^nome(?: completo)?\s*[:\-]\s*(.+)$", l)
        if m and 2 <= len(m.group(1).split()) <= 7:
            return formata_nome(re.sub(r"[^A-Za-zÀ-ÿ' ]", " ", m.group(1)).strip())
    # 2) melhor linha candidata no topo do documento
    tokens_email = set(re.split(r"[._\-\d]+", email.split("@")[0].lower())) if email else set()
    tokens_arquivo = set(norm(nome_arquivo).replace("_", " ").replace("-", " ").split())
    melhor, melhor_pts = "", 0
    for i, l in enumerate(linhas[:18]):
        if not l or len(l) > 70:
            continue
        ln = " " + norm(l) + " "
        if any(p in ln for p in NAO_NOME) or "@" in l or re.search(r"\d", l):
            continue
        palavras = l.split()
        if not 2 <= len(palavras) <= 7 or not all(re.fullmatch(r"[A-Za-zÀ-ÿ'.]+", p) for p in palavras):
            continue
        principais = [p for p in palavras if p.lower() not in PARTICULAS]
        if len(principais) < 2 or not all(p[0].isupper() for p in principais):
            continue
        pts = 10 - i * 0.5
        pts += 3 if l.isupper() else 0
        tn = {norm(p) for p in principais}
        pts += 6 * len(tn & tokens_email) + 3 * len(tn & tokens_arquivo)
        if pts > melhor_pts:
            melhor, melhor_pts = l, pts
    return formata_nome(melhor) if melhor else ""


# ----------------------------------------------------------------- seções do currículo
SECOES = {
    "objetivo": r"objetivo(s)?( profissional)?|resumo( profissional)?|perfil( profissional)?|sobre mim",
    "experiencia": r"experi[eê]ncias?( profissionais| profissional)?|hist[oó]rico profissional|atua[cç][aã]o profissional",
    "formacao": r"forma[cç][aã]o( acad[eê]mica)?|escolaridade|educa[cç][aã]o",
    "cursos": r"cursos?( complementares| e certifica[cç][oõ]es| extracurriculares| profissionalizantes)?|certifica[cç][oõ]es|qualifica[cç][oõ]es",
    "idiomas": r"idiomas?|l[ií]nguas?",
    "habilidades": r"habilidades|compet[eê]ncias|conhecimentos|qualidades",
}


def separar_secoes(texto):
    secoes, atual = {"topo": []}, "topo"
    for linha in texto.splitlines():
        l = linha.strip(" :•-–\t")
        achou = None
        if 0 < len(l) <= 45:
            for nome, padrao in SECOES.items():
                if re.fullmatch(r"(?i)(" + padrao + r")\s*:?", l):
                    achou = nome
                    break
        if achou:
            atual = achou
            secoes.setdefault(atual, [])
        else:
            secoes.setdefault(atual, []).append(linha.strip())
    return {k: "\n".join(v).strip() for k, v in secoes.items() if any(x.strip() for x in v)}


def _itens(bloco, limite=12):
    out = []
    for l in (bloco or "").splitlines():
        l = l.strip(" •-–*\t")
        if 3 <= len(l) <= 160 and l not in out:
            out.append(l)
    return out[:limite]


IDIOMAS = {"ingles": "Inglês", "espanhol": "Espanhol", "frances": "Francês", "italiano": "Italiano",
           "alemao": "Alemão", "libras": "Libras", "mandarim": "Mandarim"}
NIVEIS = r"(b[aá]sico|intermedi[aá]rio|avan[cç]ado|fluente|nativo|t[eé]cnico)"


def _idiomas(texto):
    out = []
    for chave, nome in IDIOMAS.items():
        m = re.search(r"(?i)" + chave.replace("e", "[eê]").replace("a", "[aã]") + r"[^\n]{0,25}?" + NIVEIS, texto) \
            or re.search(r"(?i)" + NIVEIS + r"[^\n]{0,12}?" + chave.replace("e", "[eê]").replace("a", "[aã]"), texto)
        if m:
            out.append(f"{nome} ({norm(m.group(m.lastindex)).replace('basico', 'básico').replace('intermediario', 'intermediário').replace('avancado', 'avançado')})")
        elif re.search(r"(?<![a-z])" + chave + r"(?![a-z])", norm(texto)):
            out.append(nome)
    return out


def _experiencias(bloco):
    out = []
    for l in (bloco or "").splitlines():
        if PERIODO_RE.search(l) or re.search(r"\b(19|20)\d{2}\b", l):
            l = l.strip(" •-–*\t")
            if 6 <= len(l) <= 160:
                out.append(l)
    return out[:10]


# ----------------------------------------------------------------- setores internos do shopping
SETORES_CHAVES = {
    "Comercial": ["comercial", "vendas", "negociacao", "prospeccao", "atendimento ao cliente", "consultor", "representante",
                  "locacao", "mall", "merchandising", "contratos", "relacionamento com cliente", "metas", "crm"],
    "Marketing": ["marketing", "redes sociais", "midias sociais", "social media", "instagram", "design", "canva", "photoshop",
                  "eventos", "comunicacao", "fotografia", "video", "trafego pago", "publicidade", "conteudo", "endomarketing"],
    "Administrativo": ["administrativo", "financeiro", "contas a pagar", "contas a receber", "faturamento", "rh",
                       "recursos humanos", "departamento pessoal", "contabil", "nota fiscal", "planilhas", "excel",
                       "arquivo", "compras", "recepcao", "secretaria", "juridico", "tesouraria"],
    "Estacionamento": ["estacionamento", "manobrista", "valet", "cancela", "operador de caixa", "caixa", "cobranca",
                       "atendimento", "seguranca", "vigilante", "controlador de acesso", "portaria", "cnh", "orientador de trafego"],
}


def sugerir_setores(texto_norm, setores_existentes=None):
    nomes = setores_existentes or list(SETORES_CHAVES)
    pontos = {}
    for s in nomes:
        chaves = SETORES_CHAVES.get(s) or [norm(s)]
        n = _contar_termos(texto_norm, chaves)
        if n:
            pontos[s] = n
    return [s for s, n in sorted(pontos.items(), key=lambda kv: -kv[1]) if n >= 2][:2]


# ----------------------------------------------------------------- tempo de experiência
def _anos_experiencia(texto):
    hoje = date.today().year
    total, vistos = 0, set()
    for ini, fim in PERIODO_RE.findall(texto):
        a = int(ini)
        b = int(fim) if fim[:2] in ("19", "20") and fim[:4].isdigit() else hoje
        if a > hoje or b < a or b - a > 40 or (a, b) in vistos:
            continue
        vistos.add((a, b))
        total += max(b - a, 0.5)
    return round(min(total, 40), 1)


def analisar(texto: str, nome_arquivo: str = "", setores=None) -> dict:
    """Análise completa por regras: lê o currículo inteiro, separa as seções e identifica o que importa."""
    tn = norm(texto)
    resultado = {"tem_texto": len(tn) >= 150, "caracteres": len(texto), "metodo": "regras"}
    if not resultado["tem_texto"]:
        resultado["aviso"] = "PDF sem texto legível (provavelmente escaneado ou imagem). Revise manualmente."
        return resultado

    secoes = separar_secoes(texto)
    emails = [e for e in EMAIL_RE.findall(texto) if not e.lower().endswith((".png", ".jpg"))]
    email = emails[0].lower() if emails else ""
    fones = []
    for ddd, p1, p2 in FONE_RE.findall(texto):
        n = f"({ddd}) {p1.replace(' ', '')}-{p2}"
        if n not in fones and 10 <= len(re.sub(r"\D", "", n)) <= 11:
            fones.append(n)

    cidade = ""
    for c in CIDADES:  # primeira cidade citada no texto
        m = re.search(r"(?<![a-z])" + re.escape(norm(c)) + r"(?![a-z])", tn)
        if m and (not cidade or m.start() < cidade[1]):
            cidade = (c, m.start())
    escolaridade = ""
    for nivel_, padroes in ESCOLARIDADE_REGRAS:
        if any(re.search(p, texto, re.I) or re.search(p, tn) for p in padroes):
            escolaridade = nivel_
            break

    # áreas: o que a pessoa FEZ (seção de experiência) pesa o dobro do restante do texto
    exp_norm = norm(secoes.get("experiencia", ""))
    pontos_area = {}
    for area, chaves in AREAS_CHAVES.items():
        n = _contar_termos(tn, chaves) + _contar_termos(exp_norm, chaves)
        if n:
            pontos_area[area] = n
    areas = [a for a, n in sorted(pontos_area.items(), key=lambda kv: -kv[1]) if n >= 2][:3]
    if not areas and pontos_area:
        areas = [max(pontos_area, key=pontos_area.get)]

    objetivo = " ".join(secoes.get("objetivo", "").split())[:400]
    resultado.update({
        "nome": _nome_provavel(texto, email, nome_arquivo),
        "email": email,
        "telefone": fones[0] if fones else "",
        "cidade": cidade[0] if cidade else "",
        "escolaridade": escolaridade,
        "areas": areas,
        "setores_sugeridos": sugerir_setores(tn, setores),
        "habilidades": _achar_termos(tn, HABILIDADES)[:20],
        "anos_experiencia": _anos_experiencia(texto),
        "experiencias": _experiencias(secoes.get("experiencia", "")),
        "cursos": _itens(secoes.get("cursos", ""), 10),
        "idiomas": _idiomas(texto),
        "objetivo": objetivo,
        "cnh": bool(re.search(r"\bcnh\b|habilita[cç][aã]o", tn)),
        "secoes": sorted(k for k in secoes if k != "topo"),
    })
    return resultado


def nivel(escolaridade):
    return ESCOLARIDADE_NIVEL.get(escolaridade or "", -1)


# ----------------------------------------------------------------- é currículo?
NAO_CV = {
    "nota fiscal": "nota fiscal", "danfe": "nota fiscal (DANFE)", "chave de acesso": "nota fiscal", "cupom fiscal": "cupom fiscal",
    "boleto": "boleto", "linha digitavel": "boleto", "codigo de barras": "boleto", "vencimento": "cobrança/boleto",
    "fatura": "fatura", "extrato": "extrato", "comprovante de pagamento": "comprovante", "comprovante de transferencia": "comprovante",
    "pix": None, "recibo": "recibo", "pedido de compra": "pedido de compra", "orcamento": "orçamento",
    "proposta comercial": "proposta comercial", "contrato de": "contrato", "clausula": "contrato", "holerite": "holerite",
    "contracheque": "contracheque", "declaracao de imposto": "imposto de renda", "ordem de servico": "ordem de serviço",
    "certificado de conclusao": "certificado", "certificamos que": "certificado", "carga horaria": None,
    "relatorio": "relatório", "ata de reuniao": "ata", "cardapio": "cardápio", "tabela de precos": "tabela de preços",
}
SECOES_CV = ("objetivo", "experiencia", "formacao", "cursos", "idiomas", "habilidades")


def avaliar_documento(texto, analise=None):
    """Classifica o PDF: 'curriculo', 'incerto', 'nao_curriculo' ou 'sem_texto'. Devolve (classe, pontos, motivos)."""
    tn = norm(texto)
    if len(tn) < 150:
        return "sem_texto", 0, ["PDF sem texto (escaneado/imagem) — não dá para avaliar automaticamente"]
    analise = analise or analisar(texto)
    pontos, motivos = 0, []
    if re.search(r"curricul|curriculum|resume\b|vitae", tn[:800]):
        pontos += 3
        motivos.append("título de currículo")
    secoes = [s for s in (analise.get("secoes") or []) if s in SECOES_CV]
    pontos += min(8, 2 * len(secoes))
    if secoes:
        motivos.append("seções: " + ", ".join(secoes))
    for campo, peso in (("email", 2), ("telefone", 2), ("nome", 1), ("escolaridade", 1)):
        if analise.get(campo):
            pontos += peso
    if (analise.get("anos_experiencia") or 0) > 0:
        pontos += 1
    achados = []
    for termo, rotulo in NAO_CV.items():
        n = len(re.findall(r"(?<![a-z])" + re.escape(termo) + r"(?![a-z])", tn))
        if n and rotulo:
            pontos -= min(3 * n, 8)
            achados.append(rotulo)
    if achados:
        motivos.append("parece " + ", ".join(sorted(set(achados))))
    if len(tn) > 25000 and len(secoes) < 2:
        pontos -= 3
        motivos.append("documento muito longo para um currículo")
    if pontos >= 5:
        return "curriculo", pontos, motivos
    if pontos <= 1:
        return "nao_curriculo", pontos, motivos or ["sem características de currículo"]
    return "incerto", pontos, motivos
