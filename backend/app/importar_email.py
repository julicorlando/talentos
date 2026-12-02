"""Busca temporária de currículos numa caixa de e-mail (IMAP).

O administrador informa servidor, e-mail e senha; a senha fica só na memória da tarefa e não é salva.
A caixa é aberta em modo somente leitura (as mensagens continuam como estão, inclusive "não lidas").
Cada anexo PDF (ou ZIP com PDFs) passa pela mesma importação da tela "Importar PDFs".
Anexos idênticos já importados antes são pulados.
"""
import email
import hashlib
import imaplib
import io
import os
import re
import zipfile
from datetime import datetime
from email.header import decode_header, make_header

from flask import current_app

from .converter import EXTENSOES_WORD
from . import tarefas
from .db import q


class ErroEmail(Exception):
    pass


def conectar(host, porta, usuario, senha):
    try:
        m = imaplib.IMAP4_SSL(host, int(porta or 993), timeout=30)
    except Exception as e:  # noqa: BLE001
        raise ErroEmail(f"Não foi possível conectar em {host}:{porta} ({type(e).__name__}). Confira o servidor e a porta.")
    try:
        m.login(usuario, senha)
    except imaplib.IMAP4.error:
        raise ErroEmail("E-mail ou senha recusados pelo servidor.")
    return m


def listar_pastas(m):
    _, dados = m.list()
    pastas = []
    for linha in dados or []:
        txt = linha.decode(errors="ignore")
        nome = re.search(r'"([^"]*)"\s*$|(\S+)\s*$', txt)
        if nome:
            pastas.append((nome.group(1) or nome.group(2)).strip('"'))
    return sorted(set(pastas), key=lambda p: (p.upper() != "INBOX", p.lower()))


def _nome_anexo(part):
    nome = part.get_filename() or ""
    try:
        nome = str(make_header(decode_header(nome)))
    except Exception:  # noqa: BLE001
        pass
    return os.path.basename(nome.strip()) or "anexo"


def executar(tid, params, senha):
    from .routes.recrutamento import ErroImportacao, _importar_um, importar_zip_aberto
    cfg = current_app.config
    res = {"mensagens": 0, "anexos": 0, "criado": 0, "atualizado": 0, "ja_cadastrado": 0, "repetido": 0,
           "erro": 0, "word": 0, "ignorado": 0, "itens": []}

    def registra(item, remetente=""):
        st = item.get("status", "erro")
        res[st] = res.get(st, 0) + 1
        if len(res["itens"]) < 400:
            res["itens"].append({k: item.get(k) for k in ("status", "arquivo", "nome", "email", "areas", "erro", "candidato_id")}
                                | {"remetente": remetente})

    m = conectar(params["host"], params["porta"], params["usuario"], senha)
    try:
        st, _ = m.select(f'"{params["pasta"]}"', readonly=True)
        if st != "OK":
            raise ErroEmail(f"Pasta '{params['pasta']}' não encontrada.")
        criterio = ["ALL"]
        if params.get("desde"):
            criterio = ["SINCE", datetime.strptime(params["desde"], "%Y-%m-%d").strftime("%d-%b-%Y")]
        _, dados = m.search(None, *criterio)
        ids = (dados[0] or b"").split()[-cfg["MAX_EMAIL_MENSAGENS"]:]
        tarefas.atualizar(tid, total=len(ids), mensagem=f"{len(ids)} mensagem(ns) encontrada(s). Lendo anexos…")
        limite_cv = cfg["MAX_CV_MB"] * 1024 * 1024
        for n, mid in enumerate(ids, 1):
            _, partes = m.fetch(mid, "(BODY.PEEK[])")  # PEEK: não marca como lida
            bruto = next((p[1] for p in partes if isinstance(p, tuple)), None)
            res["mensagens"] += 1
            if bruto:
                msg = email.message_from_bytes(bruto)
                remetente = str(make_header(decode_header(msg.get("From", ""))))[:120]
                for part in msg.walk():
                    if part.get_content_maintype() == "multipart":
                        continue
                    nome = _nome_anexo(part)
                    tipo = (part.get_content_type() or "").lower()
                    ext = nome.lower().rsplit(".", 1)[-1] if "." in nome else ""
                    eh_word = ext in EXTENSOES_WORD or "word" in tipo or "opendocument.text" in tipo or tipo == "application/rtf"
                    if not eh_word and ext not in ("pdf", "zip") and tipo not in ("application/pdf", "application/zip", "application/x-zip-compressed"):
                        continue
                    conteudo = part.get_payload(decode=True) or b""
                    res["anexos"] += 1
                    hsh = hashlib.sha256(conteudo).hexdigest()
                    if q("SELECT 1 FROM cv_hashes WHERE hash = ?", (hsh,), one=True):
                        res["repetido"] += 1
                        continue
                    try:
                        if ext == "zip" or "zip" in tipo:
                            if len(conteudo) > cfg["MAX_ZIP_MB"] * 1024 * 1024:
                                raise ErroImportacao("ZIP muito grande")
                            for item in importar_zip_aberto(zipfile.ZipFile(io.BytesIO(conteudo)), params.get("area_id"), params.get("vaga_id")):
                                registra(item, remetente)
                        else:
                            if len(conteudo) > limite_cv:
                                raise ErroImportacao(f"Maior que {cfg['MAX_CV_MB']} MB")
                            if eh_word:
                                res["word"] += 1  # convertidos de Word para PDF
                            elif not nome.lower().endswith(".pdf"):
                                nome += ".pdf"
                            registra(_importar_um(conteudo, nome, params.get("area_id"), params.get("vaga_id")), remetente)
                    except (ErroImportacao, zipfile.BadZipFile) as e:
                        registra({"status": "erro", "arquivo": nome, "erro": str(e)}, remetente)
                    except Exception as e:  # noqa: BLE001
                        current_app.logger.exception("Falha ao importar anexo %s", nome)
                        registra({"status": "erro", "arquivo": nome, "erro": type(e).__name__}, remetente)
            if True:  # sinal de vida a cada mensagem
                tarefas.atualizar(tid, progresso=n, resultado=res,
                                  mensagem=f"{n} de {len(ids)} mensagens · {res['criado']} novo(s) no banco")
    finally:
        try:
            m.logout()
        except Exception:  # noqa: BLE001
            pass
    tarefas.atualizar(tid, status="concluida", resultado=res,
                      mensagem=f"Concluído: {res['criado']} novo(s), {res['atualizado']} atualizado(s), "
                               f"{res['repetido']} repetido(s), {res['erro']} com erro.")
