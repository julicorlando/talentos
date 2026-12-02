import logging
import smtplib
import ssl
import threading
from email.message import EmailMessage
from email.utils import make_msgid

from flask import current_app

log = logging.getLogger("talentos.mail")

# Cores do manual de marca
NAVY = "#141F39"
TEAL = "#007879"


def _layout(titulo, corpo_html, public_url):
    barras = "".join(
        f'<td style="height:6px;background:{c};font-size:0;line-height:0">&nbsp;</td>'
        for c in ("#349F90", "#A2BF1A", "#EABC00", "#E74011", "#003F5D")
    )
    return f"""<!doctype html><html><body style="margin:0;background:#f3f5f7;font-family:Arial,Helvetica,sans-serif;color:{NAVY}">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f3f5f7;padding:24px 0"><tr><td align="center">
<table role="presentation" width="560" cellpadding="0" cellspacing="0" style="max-width:560px;width:100%;background:#ffffff;border-radius:6px;overflow:hidden">
<tr>{barras}</tr>
<tr><td colspan="5" style="padding:28px 32px 8px">
<img src="cid:logo-shopping-carpina" alt="Shopping Carpina" width="200" style="display:block;border:0;width:200px;height:auto">
</td></tr>
<tr><td colspan="5" style="padding:8px 32px 28px;font-size:15px;line-height:1.55">
<h1 style="font-size:20px;margin:16px 0 12px;color:{NAVY}">{titulo}</h1>
{corpo_html}
</td></tr>
<tr><td colspan="5" style="padding:16px 32px;background:{NAVY};color:#cfd6e4;font-size:12px">
Banco de Talentos Shopping Carpina · Este é um e-mail automático, não responda.
</td></tr></table></td></tr></table></body></html>"""


_LOGO = None


def _logo_bytes():
    global _LOGO
    if _LOGO is None:
        import os
        with open(os.path.join(os.path.dirname(__file__), "email_assets", "logo.png"), "rb") as fh:
            _LOGO = fh.read()
    return _LOGO


def _anexa_html(msg, html):
    """Adiciona o HTML com a logo embutida (CID), para aparecer mesmo com imagens externas bloqueadas."""
    msg.add_alternative(html, subtype="html")
    if "cid:logo-shopping-carpina" in html:
        msg.get_payload()[-1].add_related(_logo_bytes(), "image", "png", cid="<logo-shopping-carpina>",
                                          filename="logo.png", disposition="inline")


def _enviar_sync(cfg, para, assunto, html, texto):
    if not cfg["SMTP_HOST"] or cfg["MAIL_LOG_ONLY"]:
        log.warning("[MAIL-LOG] Para: %s | Assunto: %s | %s", para, assunto, texto)
        return
    msg = EmailMessage()
    msg["Subject"] = assunto
    msg["From"] = cfg["MAIL_FROM"]
    msg["To"] = para
    msg["Message-ID"] = make_msgid(domain="shoppingcarpina.com.br")
    msg.set_content(texto)
    _anexa_html(msg, html)
    try:
        if cfg["SMTP_SECURITY"] == "ssl":
            with smtplib.SMTP_SSL(cfg["SMTP_HOST"], cfg["SMTP_PORT"], context=ssl.create_default_context(), timeout=20) as s:
                if cfg["SMTP_USER"]:
                    s.login(cfg["SMTP_USER"], cfg["SMTP_PASSWORD"])
                s.send_message(msg)
        else:
            with smtplib.SMTP(cfg["SMTP_HOST"], cfg["SMTP_PORT"], timeout=20) as s:
                if cfg["SMTP_SECURITY"] == "starttls":
                    s.starttls(context=ssl.create_default_context())
                if cfg["SMTP_USER"]:
                    s.login(cfg["SMTP_USER"], cfg["SMTP_PASSWORD"])
                s.send_message(msg)
        log.info("E-mail enviado para %s (%s)", para, assunto)
    except Exception:
        log.exception("Falha ao enviar e-mail para %s", para)


def enviar(para, assunto, titulo, corpo_html, texto):
    cfg = dict(current_app.config)
    html = _layout(titulo, corpo_html, cfg["PUBLIC_URL"])
    if cfg.get("TESTING"):
        current_app.extensions.setdefault("outbox", []).append({"para": para, "assunto": assunto, "texto": texto})
        return
    threading.Thread(target=_enviar_sync, args=(cfg, para, assunto, html, texto), daemon=True).start()


FINALIDADES = {
    "login": ("Seu código de acesso", "Use o código abaixo para concluir seu login no Banco de Talentos."),
    "verificar": ("Confirme seu e-mail", "Bem-vindo(a)! Use o código abaixo para confirmar seu e-mail e ativar seu cadastro."),
    "reset": ("Redefinição de senha", "Recebemos um pedido para redefinir sua senha. Use o código abaixo para continuar."),
}


def enviar_codigo(para, nome, finalidade, codigo, ttl_min):
    titulo, intro = FINALIDADES[finalidade]
    corpo = f"""<p>Olá, {nome.split(' ')[0] if nome else ''}!</p><p>{intro}</p>
<p style="font-size:34px;letter-spacing:10px;font-weight:bold;color:{TEAL};margin:24px 0">{codigo}</p>
<p style="color:#5b6478;font-size:13px">O código expira em {ttl_min} minutos. Se não foi você, ignore este e-mail
e considere trocar sua senha.</p>"""
    texto = f"{intro}\n\nCódigo: {codigo}\n\nExpira em {ttl_min} minutos."
    enviar(para, f"{codigo} é o seu código — Banco de Talentos Shopping Carpina", titulo, corpo, texto)


def enviar_boas_vindas_equipe(para, nome, senha_temp, perfil):
    url = current_app.config["PUBLIC_URL"]
    corpo = f"""<p>Olá, {nome}!</p><p>Você recebeu acesso de <b>{perfil}</b> ao Banco de Talentos do Shopping Carpina.</p>
<p><b>Endereço:</b> <a href="{url}/entrar" style="color:{TEAL}">{url}/entrar</a><br>
<b>E-mail:</b> {para}<br><b>Senha provisória:</b> <code style="font-size:15px">{senha_temp}</code></p>
<p>No primeiro acesso você deverá definir uma nova senha pessoal.</p>"""
    texto = f"Acesso ao Banco de Talentos: {url}/entrar\nE-mail: {para}\nSenha provisória: {senha_temp}"
    enviar(para, "Seu acesso ao Banco de Talentos Shopping Carpina", "Acesso liberado", corpo, texto)


ETAPAS_EMAIL = [("recebida", "Inscrição"), ("em_analise", "Análise"), ("entrevista", "Entrevista"),
                ("proposta", "Proposta"), ("aprovada", "Contratação")]
MSG_ETAPA = {
    "em_analise": ("Seu currículo está em análise", "Seu currículo está sendo analisado pela equipe responsável pela vaga. "
                   "Assim que houver novidade, avisamos por aqui."),
    "entrevista": ("Você avançou para a entrevista! 🎉", "Parabéns! Você passou para a etapa de <b>entrevista</b>. "
                   "A equipe vai entrar em contato pelo telefone ou e-mail do seu cadastro para combinar data e horário."),
    "proposta": ("Você chegou à etapa de proposta!", "Ótima notícia: você está na etapa de <b>proposta</b>. "
                 "Em breve a equipe entra em contato com os detalhes."),
    "aprovada": ("Parabéns, você foi selecionado(a)!", "Temos o prazer de informar que você foi <b>selecionado(a)</b> para a vaga. "
                 "A equipe entrará em contato com as orientações para a contratação."),
}


def _barra_etapas(atual, alcancada, encerrada):
    ordem = [e for e, _ in ETAPAS_EMAIL]
    idx = ordem.index(alcancada) if alcancada in ordem else 0
    celulas = []
    for i, (cod, nome) in enumerate(ETAPAS_EMAIL):
        feito = i <= idx
        cor = ("#9aa3b5" if encerrada else TEAL) if feito else "#e4e8ee"
        texto = "#ffffff" if feito else "#8a93a6"
        celulas.append(f'<td style="background:{cor};color:{texto};font-size:11px;font-weight:bold;text-align:center;'
                       f'padding:7px 2px;border-right:2px solid #fff">{nome}</td>')
    return f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:18px 0"><tr>{"".join(celulas)}</tr></table>'


def montar_progresso(para, nome, vaga, loja, status, alcancada, no_banco):
    """E-mail automático de mudança de etapa (avanço ou encerramento). Devolve (para, assunto, html, texto)."""
    url = current_app.config["PUBLIC_URL"]
    primeiro = (nome or "").split(" ")[0]
    if status == "reprovada":
        titulo = "Obrigado por participar do nosso processo seletivo"
        banco = ("Seu currículo <b>continua no nosso Banco de Talentos</b> e será considerado nas próximas oportunidades "
                 "compatíveis com o seu perfil — você recebe um aviso por e-mail quando abrirmos novas vagas."
                 if no_banco else
                 f'Se quiser ser lembrado(a) nas próximas oportunidades, ative a opção <b>banco de talentos</b> no seu '
                 f'<a href="{url}/candidato" style="color:{TEAL}">perfil</a>.')
        msg = (f"Agradecemos muito o seu interesse na vaga de <b>{vaga}</b> ({loja}) e o tempo dedicado ao processo. "
               f"Desta vez seguimos com outros perfis, mas isso não diminui o seu potencial.</p><p>{banco}")
        assunto = f"Processo seletivo — {vaga}"
    else:
        titulo, msg = MSG_ETAPA[status]
        assunto = f"{titulo.replace(' 🎉', '')} — {vaga}"
    corpo = (f"<p>Olá, {primeiro}!</p><p>{msg}</p>"
             f"{_barra_etapas(status, alcancada, status == 'reprovada')}"
             f'<p style="font-size:13px;color:#5b6478">Vaga: <b>{vaga}</b> · {loja}</p>'
             f'<p><a href="{url}/candidato/candidaturas" style="display:inline-block;background:{TEAL};color:#fff;'
             f'padding:10px 18px;border-radius:4px;text-decoration:none;font-weight:bold">Acompanhar minhas candidaturas</a></p>')
    texto = f"{titulo}\nVaga: {vaga} ({loja})\nAcompanhe: {url}/candidato/candidaturas"
    return (para, assunto, _layout(titulo.replace(" 🎉", ""), corpo, url), texto)


def enviar_lote(mensagens):
    """Envia uma lista de (para, assunto, html, texto) em segundo plano."""
    cfg = dict(current_app.config)
    if cfg.get("TESTING"):
        current_app.extensions.setdefault("outbox", []).extend({"para": m[0], "assunto": m[1], "texto": m[3]} for m in mensagens)
        return

    def _lote():
        import time
        for m in mensagens:
            _enviar_sync(cfg, *m)
            time.sleep(1.5)
    threading.Thread(target=_lote, daemon=True).start()


def enviar_status_candidatura(para, nome, vaga, status_label):
    url = current_app.config["PUBLIC_URL"]
    corpo = f"""<p>Olá, {nome.split(' ')[0]}!</p><p>Sua candidatura para <b>{vaga}</b> foi atualizada:</p>
<p style="font-size:18px;font-weight:bold;color:{TEAL}">{status_label}</p>
<p><a href="{url}/candidato/candidaturas" style="color:{TEAL}">Acompanhe pelo portal</a>.</p>"""
    enviar(para, f"Atualização da sua candidatura — {vaga}", "Atualização de candidatura", corpo,
           f"Sua candidatura para {vaga} foi atualizada: {status_label}. {url}/candidato/candidaturas")


def testar_smtp(cfg, para, host=None, porta=None, seguranca=None):
    """Envia um e-mail de teste de forma síncrona e devolve o diagnóstico etapa a etapa.
    A senha sempre vem da variável SMTP_PASSWORD (nunca da tela)."""
    import socket
    host = (host or cfg["SMTP_HOST"] or "").strip()
    porta = int(porta or cfg["SMTP_PORT"])
    seguranca = (seguranca or cfg["SMTP_SECURITY"]).lower()
    etapas = []

    def etapa(nome, ok, detalhe=""):
        etapas.append({"etapa": nome, "ok": ok, "detalhe": detalhe})
        return ok

    if not host:
        etapa("Configuração", False, "SMTP_HOST não está definido.")
        return False, etapas
    try:
        ips = sorted({i[4][0] for i in socket.getaddrinfo(host, porta, proto=socket.IPPROTO_TCP)})
        etapa("DNS", True, f"{host} → {', '.join(ips)}")
    except socket.gaierror:
        etapa("DNS", False, f"O nome {host} não existe no DNS. Confira o nome do servidor de e-mail na hospedagem.")
        return False, etapas
    ctx = ssl.create_default_context()
    s = None
    try:
        if seguranca == "ssl":
            s = smtplib.SMTP_SSL(host, porta, context=ctx, timeout=15)
            etapa("Conexão SSL", True, f"Porta {porta}")
        else:
            s = smtplib.SMTP(host, porta, timeout=15)
            etapa("Conexão", True, f"Porta {porta}")
            if seguranca == "starttls":
                s.starttls(context=ctx)
                etapa("STARTTLS", True)
    except ssl.SSLCertVerificationError as e:
        etapa("Certificado", False, f"O certificado do servidor não vale para {host} ({e.verify_message}). "
                                    "Use o nome do servidor que aparece no certificado (o hostname da hospedagem).")
        return False, etapas
    except (socket.timeout, TimeoutError):
        etapa("Conexão", False, f"Tempo esgotado ao conectar em {host}:{porta}. A porta pode estar bloqueada ou o servidor errado.")
        return False, etapas
    except ConnectionRefusedError:
        etapa("Conexão", False, f"{host}:{porta} recusou a conexão — esse endereço não tem servidor de e-mail nessa porta.")
        return False, etapas
    except Exception as e:  # noqa: BLE001
        etapa("Conexão", False, f"{type(e).__name__}: {e}")
        return False, etapas
    try:
        if cfg["SMTP_USER"]:
            s.login(cfg["SMTP_USER"], cfg["SMTP_PASSWORD"])
            etapa("Autenticação", True, cfg["SMTP_USER"])
        msg = EmailMessage()
        msg["Subject"] = "Teste de e-mail — Banco de Talentos Shopping Carpina"
        msg["From"] = cfg["MAIL_FROM"]
        msg["To"] = para
        msg["Message-ID"] = make_msgid(domain="shoppingcarpina.com.br")
        texto = f"Este é um e-mail de teste do Banco de Talentos.\nServidor: {host}:{porta} ({seguranca})."
        msg.set_content(texto)
        _anexa_html(msg, _layout("E-mail funcionando!", f"<p>{texto.replace(chr(10), '<br>')}</p>"
                                    "<p>Se você recebeu esta mensagem, os candidatos já recebem os códigos de acesso.</p>",
                                    cfg["PUBLIC_URL"]))
        s.send_message(msg)
        etapa("Envio", True, f"Mensagem entregue ao servidor para {para}. Confira a caixa de entrada e o spam.")
        return True, etapas
    except smtplib.SMTPAuthenticationError:
        etapa("Autenticação", False, "Usuário ou senha do e-mail recusados (SMTP_USER / SMTP_PASSWORD).")
        return False, etapas
    except Exception as e:  # noqa: BLE001
        etapa("Envio", False, f"{type(e).__name__}: {e}")
        return False, etapas
    finally:
        try:
            s.quit()
        except Exception:  # noqa: BLE001
            pass


def enviar_indicacao(para, nome, candidato, por, mensagem, link):
    recado = f'<p style="background:#f3f5f7;border-left:4px solid {TEAL};padding:10px 14px">{mensagem}</p>' if mensagem else ""
    corpo = f"""<p>Olá, {nome.split(' ')[0]}!</p>
<p><b>{por}</b> disponibilizou para você o currículo de <b>{candidato}</b> no Banco de Talentos.</p>{recado}
<p><a href="{link}" style="display:inline-block;background:{TEAL};color:#fff;padding:10px 18px;border-radius:4px;text-decoration:none;font-weight:bold">Ver currículo</a></p>"""
    texto = f"{por} disponibilizou para você o currículo de {candidato}.\n{mensagem}\n{link}"
    enviar(para, f"Currículo disponibilizado para você: {candidato}", "Currículo indicado para você", corpo, texto)


def montar_aviso_vaga(para, nome, vaga, loja, meses, url, token):
    """Monta (sem enviar) o e-mail de nova vaga para candidato com currículo desatualizado."""
    primeiro = (nome or "").split(" ")[0]
    link_vaga = f"{url}/vagas/{vaga['id']}"
    tempo = f"há cerca de {meses} {'mês' if meses == 1 else 'meses'}" if meses else "há algum tempo"
    pcd = " (vaga PcD)" if vaga.get("pcd") else ""
    botao = (f'display:inline-block;padding:11px 18px;border-radius:4px;text-decoration:none;font-weight:bold;margin:4px 6px 4px 0')
    corpo = f"""<p>Olá, {primeiro}!</p>
<p>Abrimos uma nova vaga que combina com o seu perfil:</p>
<p style="font-size:19px;font-weight:bold;color:{NAVY};margin:6px 0 2px">{vaga['titulo']}{pcd}</p>
<p style="color:#5b6478;margin:0 0 18px">{loja}</p>
<p>Seu currículo no Banco de Talentos foi atualizado {tempo}. Para as lojas verem suas informações mais recentes,
vale revisar seu perfil antes de se candidatar.</p>
<p><a href="{link_vaga}" style="{botao};background:{TEAL};color:#fff">Ver a vaga</a>
<a href="{url}/candidato" style="{botao};background:#EABC00;color:{NAVY}">Atualizar meu currículo</a></p>
<p style="font-size:13px"><a href="{url}/aviso?acao=confirmar&t={token}" style="color:{TEAL}">Meu currículo continua atual</a></p>
<p style="font-size:12px;color:#8a93a6;margin-top:24px">Você recebe este aviso porque está no Banco de Talentos do Shopping Carpina.
<a href="{url}/aviso?acao=sair&t={token}" style="color:#8a93a6">Não quero mais receber avisos de vagas</a>.</p>"""
    texto = (f"Nova vaga: {vaga['titulo']}{pcd} — {loja}\nVer a vaga: {link_vaga}\nAtualizar currículo: {url}/candidato\n"
             f"Meu currículo continua atual: {url}/aviso?acao=confirmar&t={token}\n"
             f"Não quero mais receber avisos: {url}/aviso?acao=sair&t={token}")
    html = _layout("Nova vaga para você", corpo, url)
    return (para, f"Nova vaga: {vaga['titulo']} — atualize seu currículo", html, texto)
