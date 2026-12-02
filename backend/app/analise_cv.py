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


def _nome_provavel(texto):
    for linha in texto.splitlines()[:12]:
        l = linha.strip(" :•-\t")
        if not l or len(l) > 60:
            continue
        ln = norm(l)
        if any(p in ln for p in ("curriculo", "curriculum", "vitae", "dados pessoais", "objetivo", "@", "telefone", "endereco")):
            continue
        palavras = l.split()
        if 2 <= len(palavras) <= 6 and all(re.fullmatch(r"[A-Za-zÀ-ÿ'.]+", p) for p in palavras):
            return " ".join(p.capitalize() if p.isupper() or p.islower() else p for p in palavras)
    return ""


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


def analisar(texto: str) -> dict:
    """Devolve um dicionário com o que foi detectado no currículo."""
    tn = norm(texto)
    resultado = {"tem_texto": len(tn) >= 150, "caracteres": len(texto)}
    if not resultado["tem_texto"]:
        resultado["aviso"] = "PDF sem texto legível (provavelmente escaneado ou imagem). Revise manualmente."
        return resultado

    emails = [e for e in EMAIL_RE.findall(texto) if not e.lower().endswith((".png", ".jpg"))]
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
    for nivel, padroes in ESCOLARIDADE_REGRAS:
        if any(re.search(p, texto, re.I) or re.search(p, tn) for p in padroes):
            escolaridade = nivel
            break

    pontos_area = {}
    for area, chaves in AREAS_CHAVES.items():
        achados = _achar_termos(tn, chaves)
        if achados:
            pontos_area[area] = len(achados)
    areas = [a for a, n in sorted(pontos_area.items(), key=lambda kv: -kv[1]) if n >= 2][:3]
    if not areas and pontos_area:
        areas = [max(pontos_area, key=pontos_area.get)]

    resultado.update({
        "nome": _nome_provavel(texto),
        "email": emails[0].lower() if emails else "",
        "telefone": fones[0] if fones else "",
        "cidade": cidade[0] if cidade else "",
        "escolaridade": escolaridade,
        "areas": areas,
        "habilidades": _achar_termos(tn, HABILIDADES)[:20],
        "anos_experiencia": _anos_experiencia(texto),
        "cnh": bool(re.search(r"\bcnh\b|habilita[cç][aã]o", tn)),
    })
    return resultado


def nivel(escolaridade):
    return ESCOLARIDADE_NIVEL.get(escolaridade or "", -1)
