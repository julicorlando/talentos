"""Compactação de PDFs para economizar espaço no servidor.

1) Ghostscript (se instalado, como no Docker): reprocessa o PDF com imagens a 150 dpi (/ebook),
   o que reduz muito currículos escaneados ou com fotos.
2) pypdf (sempre disponível): recomprime os fluxos de conteúdo, reduz imagens grandes (JPEG) e
   remove objetos duplicados.
O resultado só é usado se for válido, menor e mantiver o texto do original; senão fica o original.
"""
import io
import logging
import os
import shutil
import subprocess
import tempfile

log = logging.getLogger("talentos.compactar")

LADO_MAX_IMAGEM = 1600   # px
QUALIDADE_JPEG = 70


def _texto(dados):
    try:
        from pypdf import PdfReader
        r = PdfReader(io.BytesIO(dados))
        return len(r.pages), sum(len((p.extract_text() or "").strip()) for p in r.pages[:12])
    except Exception:  # noqa: BLE001
        return 0, -1


def _ghostscript(dados):
    gs = shutil.which("gs")
    if not gs:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        ent, sai = os.path.join(tmp, "in.pdf"), os.path.join(tmp, "out.pdf")
        with open(ent, "wb") as f:
            f.write(dados)
        cmd = [gs, "-sDEVICE=pdfwrite", "-dCompatibilityLevel=1.5", "-dPDFSETTINGS=/ebook", "-dNOPAUSE", "-dQUIET",
               "-dBATCH", "-dSAFER", "-dDetectDuplicateImages=true", "-dCompressFonts=true",
               "-dColorImageResolution=150", "-dGrayImageResolution=150", "-dMonoImageResolution=300",
               f"-sOutputFile={sai}", ent]
        try:
            subprocess.run(cmd, check=True, timeout=90, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            with open(sai, "rb") as f:
                return f.read()
        except Exception as e:  # noqa: BLE001
            log.warning("Ghostscript falhou: %s", e)
            return None


def _pypdf(dados):
    try:
        from pypdf import PdfReader, PdfWriter
        writer = PdfWriter(clone_from=PdfReader(io.BytesIO(dados)))
        for pagina in writer.pages:
            try:
                for img in pagina.images:
                    im = img.image
                    if im is None:
                        continue
                    grande = max(im.size) > LADO_MAX_IMAGEM
                    if grande:
                        im.thumbnail((LADO_MAX_IMAGEM, LADO_MAX_IMAGEM))
                    if im.mode not in ("RGB", "L"):
                        im = im.convert("RGB")
                    if grande or len(img.data) > 150_000:
                        img.replace(im, quality=QUALIDADE_JPEG)
            except Exception as e:  # noqa: BLE001
                log.debug("Imagem não reduzida: %s", e)
            pagina.compress_content_streams(level=9)
        writer.compress_identical_objects(remove_identicals=True, remove_orphans=True)
        buf = io.BytesIO()
        writer.write(buf)
        return buf.getvalue()
    except Exception as e:  # noqa: BLE001
        log.warning("pypdf não conseguiu compactar: %s", e)
        return None


def compactar_pdf(dados: bytes):
    """Devolve (bytes_finais, info) — info = {antes, depois, metodo}."""
    antes = len(dados)
    paginas, texto = _texto(dados)
    melhor, metodo = dados, "original"
    for nome, func in (("ghostscript", _ghostscript), ("pypdf", _pypdf)):
        novo = func(dados)
        if not novo or not novo.startswith(b"%PDF") or len(novo) >= len(melhor) * 0.97:
            continue
        p2, t2 = _texto(novo)
        if p2 != paginas or (texto > 50 and t2 < texto * 0.8):  # não pode perder páginas nem texto
            continue
        melhor, metodo = novo, nome
    return melhor, {"antes": antes, "depois": len(melhor), "metodo": metodo}
