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
<img src="{public_url}/logo.png" alt="Shopping Carpina" width="200" style="display:block;border:0;width:200px;height:auto">
</td></tr>
<tr><td colspan="5" style="padding:8px 32px 28px;font-size:15px;line-height:1.55">
<h1 style="font-size:20px;margin:16px 0 12px;color:{NAVY}">{titulo}</h1>
{corpo_html}
</td></tr>
<tr><td colspan="5" style="padding:16px 32px;background:{NAVY};color:#cfd6e4;font-size:12px">
Banco de Talentos Shopping Carpina · Este é um e-mail automático, não responda.
</td></tr></table></td></tr></table></body></html>"""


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
    msg.add_alternative(html, subtype="html")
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
<p>No primeiro acesso você receberá um código de verificação por e-mail e deverá definir uma nova senha.</p>"""
    texto = f"Acesso ao Banco de Talentos: {url}/entrar\nE-mail: {para}\nSenha provisória: {senha_temp}"
    enviar(para, "Seu acesso ao Banco de Talentos Shopping Carpina", "Acesso liberado", corpo, texto)


def enviar_status_candidatura(para, nome, vaga, status_label):
    url = current_app.config["PUBLIC_URL"]
    corpo = f"""<p>Olá, {nome.split(' ')[0]}!</p><p>Sua candidatura para <b>{vaga}</b> foi atualizada:</p>
<p style="font-size:18px;font-weight:bold;color:{TEAL}">{status_label}</p>
<p><a href="{url}/candidato/candidaturas" style="color:{TEAL}">Acompanhe pelo portal</a>.</p>"""
    enviar(para, f"Atualização da sua candidatura — {vaga}", "Atualização de candidatura", corpo,
           f"Sua candidatura para {vaga} foi atualizada: {status_label}. {url}/candidato/candidaturas")
