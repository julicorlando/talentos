"""Backup do banco de dados e dos currículos.

Um arquivo .zip por backup, com:
  talentos.db   cópia consistente do SQLite (API de backup: funciona com o sistema no ar)
  cvs/...       todos os currículos em PDF
  LEIA-ME.txt   como restaurar

Ficam em BACKUP_DIR (padrão: /data/backups). Para proteger contra perda do disco/volume,
monte BACKUP_DIR em outro disco no Coolify ou baixe os backups pelo painel.
"""
import logging
import os
import re
import sqlite3
import tempfile
import zipfile

from .db import agora_local

log = logging.getLogger("talentos.backup")
NOME_RE = re.compile(r"^talentos-\d{8}-\d{6}\.zip$")

LEIA_ME = """Backup do Banco de Talentos Shopping Carpina
Gerado em: {quando} (horário de Carpina)

Como restaurar:
1. Pare a aplicação no Coolify.
2. No volume de dados (/data), substitua o arquivo talentos.db e a pasta cvs/ pelos deste backup
   (apague também talentos.db-wal e talentos.db-shm, se existirem).
3. Inicie a aplicação de novo.
"""


def pasta(cfg):
    p = cfg.get("BACKUP_DIR") or os.path.join(cfg["DATA_DIR"], "backups")
    os.makedirs(p, exist_ok=True)
    return p


def listar(cfg):
    p = pasta(cfg)
    itens = []
    for nome in sorted(os.listdir(p), reverse=True):
        if NOME_RE.match(nome):
            st = os.stat(os.path.join(p, nome))
            m = re.match(r"talentos-(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})", nome)
            itens.append({"nome": nome, "bytes": st.st_size,
                          "quando": f"{m[1]}-{m[2]}-{m[3]}T{m[4]}:{m[5]}:{m[6]}-03:00"})
    return itens


def caminho(cfg, nome):
    if not NOME_RE.match(nome or ""):
        return None
    c = os.path.join(pasta(cfg), nome)
    return c if os.path.isfile(c) else None


def criar(cfg):
    """Cria um backup e apaga os mais antigos (mantém BACKUP_MANTER). Devolve o item criado."""
    destino = pasta(cfg)
    quando = agora_local()
    nome = f"talentos-{quando:%Y%m%d-%H%M%S}.zip"
    final = os.path.join(destino, nome)
    with tempfile.TemporaryDirectory(dir=destino, prefix=".tmp-") as tmp:
        copia_db = os.path.join(tmp, "talentos.db")
        src = sqlite3.connect(cfg["DATABASE_PATH"], timeout=30)
        dst = sqlite3.connect(copia_db)
        try:
            src.backup(dst)  # cópia consistente mesmo com gravações acontecendo
        finally:
            dst.close()
            src.close()
        parcial = os.path.join(tmp, nome)
        n_cvs = 0
        with zipfile.ZipFile(parcial, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(copia_db, "talentos.db")
            pasta_cvs = cfg["UPLOAD_DIR"]
            if os.path.isdir(pasta_cvs):
                for arq in sorted(os.listdir(pasta_cvs)):
                    c = os.path.join(pasta_cvs, arq)
                    if os.path.isfile(c):
                        z.write(c, f"cvs/{arq}", compress_type=zipfile.ZIP_STORED)  # PDFs já estão compactados
                        n_cvs += 1
            z.writestr("LEIA-ME.txt", LEIA_ME.format(quando=quando.strftime("%d/%m/%Y %H:%M")))
        os.replace(parcial, final)
    manter = max(1, int(cfg.get("BACKUP_MANTER") or 14))
    for antigo in listar(cfg)[manter:]:
        try:
            os.remove(os.path.join(destino, antigo["nome"]))
        except OSError:
            pass
    log.info("Backup criado: %s (%s currículos)", nome, n_cvs)
    item = next(i for i in listar(cfg) if i["nome"] == nome)
    item["curriculos"] = n_cvs
    return item
