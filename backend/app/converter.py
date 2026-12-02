"""Conversão de currículos em Word/LibreOffice (.docx, .doc, .odt, .rtf) para PDF.

1) LibreOffice em modo headless (fiel ao layout original: fontes, tabelas, fotos).
2) Se o LibreOffice não estiver instalado ou falhar, um .docx ainda é convertido
   em Python puro (texto, títulos, listas e tabelas) com o ReportLab.

Tudo o que entra no sistema passa a ser PDF: a análise, a triagem, a compactação
e o botão "Abrir currículo" continuam iguais para todos os formatos.
"""
import io
import os
import re
import shutil
import signal
import subprocess
import tempfile
import threading
import zipfile
from xml.etree import ElementTree as ET

EXTENSOES = ("pdf", "docx", "doc", "odt", "rtf")
EXTENSOES_WORD = ("docx", "doc", "odt", "rtf")
ACCEPT = ".pdf,.docx,.doc,.odt,.rtf"
TIMEOUT = 90
LIMITE_XML = 40 * 1024 * 1024  # protege contra "zip-bomb" disfarçada de .docx
_SEMAFORO = threading.BoundedSemaphore(2)  # no máximo 2 conversões simultâneas


class ErroConversao(Exception):
    pass


def extensao(nome):
    nome = (nome or "").lower()
    return nome.rsplit(".", 1)[-1] if "." in nome else ""


def detectar(dados, nome=""):
    """Formato real do arquivo pelo conteúdo (não confia só na extensão)."""
    if dados.startswith(b"%PDF-"):
        return "pdf"
    if dados.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(dados)) as z:
                nomes = set(z.namelist())
                if "word/document.xml" in nomes:
                    return "docx"
                if "mimetype" in nomes and z.read("mimetype").strip() == b"application/vnd.oasis.opendocument.text":
                    return "odt"
        except zipfile.BadZipFile:
            return None
        return None
    if dados.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):  # OLE (Word 97-2003)
        return "doc"
    if dados.lstrip()[:5] == b"{\\rtf":
        return "rtf"
    return None


def nome_pdf(nome):
    """'Curriculo Maria.docx' -> 'Curriculo Maria.pdf'"""
    base = os.path.basename(nome or "curriculo")
    if extensao(base) in EXTENSOES:
        base = base.rsplit(".", 1)[0]
    return (base or "curriculo")[:115] + ".pdf"


def para_pdf(dados, nome=""):
    """Devolve (bytes_pdf, formato_original). PDFs passam direto."""
    tipo = detectar(dados, nome)
    if tipo == "pdf":
        return dados, "pdf"
    if not tipo:
        raise ErroConversao("Formato não aceito. Envie PDF ou Word (.docx, .doc).")
    if tipo == "docx":
        _checar_docx(dados)
    erro_lo = None
    if libreoffice():
        try:
            return _via_libreoffice(dados, tipo), tipo
        except ErroConversao as e:
            erro_lo = e
    if tipo == "docx":
        try:
            return _docx_reportlab(dados), tipo
        except Exception as e:  # noqa: BLE001
            raise ErroConversao("Não foi possível converter o arquivo Word para PDF.") from e
    raise erro_lo or ErroConversao(f"Não foi possível converter o arquivo .{tipo}. Salve-o como PDF ou .docx e envie de novo.")


# ---------------------------------------------------------------- LibreOffice
def libreoffice():
    return shutil.which("soffice") or shutil.which("libreoffice")


def _via_libreoffice(dados, tipo):
    with _SEMAFORO, tempfile.TemporaryDirectory(prefix="conv_") as tmp:
        entrada = os.path.join(tmp, f"curriculo.{tipo}")
        with open(entrada, "wb") as fh:
            fh.write(dados)
        perfil = os.path.join(tmp, "perfil")  # perfil isolado: permite conversões em paralelo
        cmd = [libreoffice(), "--headless", "--norestore", "--nolockcheck", "--nodefault", "--nologo",
               f"-env:UserInstallation=file://{perfil}", "--convert-to", "pdf:writer_pdf_Export",
               "--outdir", tmp, entrada]
        env = dict(os.environ, HOME=tmp)
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
                                start_new_session=True)
        try:
            proc.communicate(timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                pass
            proc.communicate()
            raise ErroConversao("A conversão do arquivo demorou demais.")
        saida = os.path.join(tmp, "curriculo.pdf")
        if not os.path.exists(saida):
            raise ErroConversao("O LibreOffice não conseguiu converter o arquivo.")
        with open(saida, "rb") as fh:
            pdf = fh.read()
        if not pdf.startswith(b"%PDF-"):
            raise ErroConversao("A conversão gerou um arquivo inválido.")
        return pdf


# ---------------------------------------------------------------- .docx em Python puro
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _checar_docx(dados):
    with zipfile.ZipFile(io.BytesIO(dados)) as z:
        total = sum(i.file_size for i in z.infolist() if i.filename.endswith(".xml"))
        if total > LIMITE_XML:
            raise ErroConversao("Arquivo Word inválido ou grande demais.")


def _texto_run(r):
    partes = []
    for el in r.iter():
        if el.tag == W + "t" and el.text:
            partes.append(el.text)
        elif el.tag == W + "tab":
            partes.append("    ")
        elif el.tag in (W + "br", W + "cr"):
            partes.append("\n")
    return "".join(partes)


def _paragrafo(p):
    """(texto, estilo, negrito_total, lista)"""
    ppr = p.find(W + "pPr")
    estilo = ""
    lista = False
    if ppr is not None:
        ps = ppr.find(W + "pStyle")
        if ps is not None:
            estilo = (ps.get(W + "val") or "").lower()
        lista = ppr.find(W + "numPr") is not None
    runs = [r for r in p.iter(W + "r")]
    texto = "".join(_texto_run(r) for r in runs)
    negrito = bool(runs) and all(
        (r.find(W + "rPr") is not None and r.find(W + "rPr").find(W + "b") is not None
         and r.find(W + "rPr").find(W + "b").get(W + "val") not in ("0", "false"))
        for r in runs if _texto_run(r).strip())
    return texto, estilo, negrito, lista


def _blocos_docx(dados):
    with zipfile.ZipFile(io.BytesIO(dados)) as z:
        raiz = ET.fromstring(z.read("word/document.xml"))
        cabecalhos = [n for n in z.namelist() if re.match(r"word/header\d*\.xml$", n)]
        extras = [ET.fromstring(z.read(n)) for n in cabecalhos]
    corpo = raiz.find(W + "body")
    blocos = []
    for h in extras:
        for p in h.iter(W + "p"):
            t, *_ = _paragrafo(p)
            if t.strip():
                blocos.append(("p", t, "", False, False))

    def percorre(el):
        for filho in el:
            if filho.tag == W + "p":
                blocos.append(("p", *_paragrafo(filho)))
            elif filho.tag == W + "tbl":
                linhas = []
                for tr in filho.iter(W + "tr"):
                    cel = []
                    for tc in tr.findall(W + "tc"):
                        cel.append("\n".join(_paragrafo(p)[0] for p in tc.iter(W + "p")).strip())
                    if any(cel):
                        linhas.append(cel)
                if linhas:
                    blocos.append(("tabela", linhas))
            elif filho.tag == W + "sdt":
                c = filho.find(W + "sdtContent")
                if c is not None:
                    percorre(c)
    percorre(corpo if corpo is not None else raiz)
    return blocos


def _docx_reportlab(dados):
    from xml.sax.saxutils import escape

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    base = getSampleStyleSheet()
    normal = ParagraphStyle("n", parent=base["Normal"], fontName="Helvetica", fontSize=10.5, leading=14, spaceAfter=3)
    titulo = ParagraphStyle("t", parent=normal, fontName="Helvetica-Bold", fontSize=16, leading=20, spaceAfter=6)
    sub = ParagraphStyle("s", parent=normal, fontName="Helvetica-Bold", fontSize=12, leading=16, spaceBefore=8, spaceAfter=4)
    celula = ParagraphStyle("c", parent=normal, fontSize=9.5, leading=12, spaceAfter=0)

    def fmt(t):
        return escape(t).replace("\n", "<br/>")

    historia, itens = [], []

    def fecha_lista():
        if itens:
            historia.append(ListFlowable([ListItem(Paragraph(fmt(i), normal), leftIndent=12) for i in itens],
                                         bulletType="bullet", start="•", leftIndent=14))
            itens.clear()

    primeiro = True
    for b in _blocos_docx(dados):
        if b[0] == "tabela":
            fecha_lista()
            linhas = b[1]
            ncol = max(len(r) for r in linhas)
            dados_tab = [[Paragraph(fmt(c), celula) for c in r] + [""] * (ncol - len(r)) for r in linhas]
            t = Table(dados_tab, colWidths=[(A4[0] - 36 * mm) / ncol] * ncol, hAlign="LEFT")
            t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#BBBBBB")),
                                   ("VALIGN", (0, 0), (-1, -1), "TOP")]))
            historia += [t, Spacer(1, 6)]
            continue
        _, texto, estilo, negrito, lista = b
        if not texto.strip():
            fecha_lista()
            historia.append(Spacer(1, 4))
            continue
        if lista or texto.lstrip().startswith(("•", "- ", "– ")):
            itens.append(texto.lstrip("•-– \t"))
            continue
        fecha_lista()
        if estilo in ("title", "titulo", "título") or (primeiro and (negrito or estilo.startswith("heading"))):
            historia.append(Paragraph(fmt(texto), titulo))
        elif estilo.startswith(("heading", "ttulo", "titulo")) or (negrito and len(texto) < 70):
            historia.append(Paragraph(fmt(texto), sub))
        else:
            historia.append(Paragraph(fmt(texto), normal))
        primeiro = False
    fecha_lista()
    if not historia:
        raise ErroConversao("O arquivo Word está vazio.")
    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                      bottomMargin=16 * mm, title="Currículo").build(historia)
    return buf.getvalue()
