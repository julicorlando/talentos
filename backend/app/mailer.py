from html import escape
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


def _enviar_sync(cfg, para, assunto, html, texto, anexos=None):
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
    for nome, mime, dados in anexos or []:
        principal, sub = mime.split("/", 1)
        params = {"method": "REQUEST"} if sub == "calendar" else {}
        msg.add_attachment(dados, maintype=principal, subtype=sub, filename=nome, params=params)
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


def enviar_boas_vindas_equipe(para, nome, senha_temp, perfil, convite=None):
    url = current_app.config["PUBLIC_URL"]
    quem = (f"<p><b>{escape(convite[0])}</b> convidou você para a equipe da loja <b>{escape(convite[1])}</b> "
            f"no Banco de Talentos do Shopping Carpina.</p>") if convite else \
        f"<p>Você recebeu acesso de <b>{perfil}</b> ao Banco de Talentos do Shopping Carpina.</p>"
    corpo = f"""<p>Olá, {escape(nome)}!</p>{quem}
<p><b>Endereço:</b> <a href="{url}/entrar" style="color:{TEAL}">{url}/entrar</a><br>
<b>E-mail:</b> {para}<br><b>Senha provisória:</b> <code style="font-size:15px">{senha_temp}</code></p>
<p>No primeiro acesso você deverá definir uma nova senha pessoal.</p>"""
    texto = (f"{convite[0]} convidou você para a equipe da loja {convite[1]}.\n" if convite else "") + \
        f"Acesso ao Banco de Talentos: {url}/entrar\nE-mail: {para}\nSenha provisória: {senha_temp}"
    assunto = f"Convite para a equipe da {convite[1]} no Banco de Talentos" if convite else "Seu acesso ao Banco de Talentos Shopping Carpina"
    enviar(para, assunto, "Convite para a equipe" if convite else "Acesso liberado", corpo, texto)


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
    """Envia uma lista de (para, assunto, html, texto[, anexos]) em segundo plano."""
    mensagens = [m for m in mensagens if m and m[0] and not m[0].endswith(".invalid")]
    if not mensagens:
        return
    cfg = dict(current_app.config)
    if cfg.get("TESTING"):
        current_app.extensions.setdefault("outbox", []).extend(
            {"para": m[0], "assunto": m[1], "texto": m[3], "anexos": [a[0] for a in (m[4] if len(m) > 4 else [])]}
            for m in mensagens)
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


# ---------------------------------------------------------------- modelos novos (LGPD, entrevistas, prazos, resumo)
def botao(url, texto, fundo=TEAL, cor="#fff"):
    return (f'<a href="{url}" style="display:inline-block;background:{fundo};color:{cor};padding:11px 18px;border-radius:4px;'
            f'text-decoration:none;font-weight:bold;margin:4px 6px 4px 0">{texto}</a>')


def montar(para, assunto, titulo, corpo_html, texto, anexos=None):
    url = current_app.config["PUBLIC_URL"]
    return (para, assunto, _layout(titulo, corpo_html, url), texto, anexos or [])


def montar_lgpd_importado(para, nome, token):
    """Aviso ao titular cujo currículo foi incluído pelo RH (importação de PDF/e-mail)."""
    url = current_app.config["PUBLIC_URL"]
    primeiro = (nome or "").split(" ")[0]
    from urllib.parse import quote
    corpo = f"""<p>Olá, {primeiro}!</p>
<p>O currículo que você enviou ao <b>Shopping Carpina</b> foi incluído no nosso <b>Banco de Talentos</b>. Assim, as lojas e
setores do shopping podem considerar o seu perfil quando abrirem vagas compatíveis.</p>
<p>Você decide o que fazer com os seus dados:</p>
<p>{botao(f"{url}/cadastro?email={quote(para)}", "Criar senha e atualizar meu perfil")}
{botao(f"{url}/dados?acao=manter&t={token}", "Quero continuar no banco", "#EABC00", NAVY)}</p>
<p style="font-size:13px"><a href="{url}/dados?acao=excluir&t={token}" style="color:#5b6478">Não quero participar: excluir meus dados</a></p>
<p style="font-size:12px;color:#8a93a6;margin-top:20px">Tratamos seus dados conforme a Lei Geral de Proteção de Dados (LGPD),
apenas para recrutamento. Saiba mais em <a href="{url}/privacidade" style="color:#8a93a6">{url}/privacidade</a>.</p>"""
    texto = (f"Seu currículo foi incluído no Banco de Talentos do Shopping Carpina.\n"
             f"Criar senha e atualizar o perfil: {url}/cadastro?email={quote(para)}\n"
             f"Continuar no banco: {url}/dados?acao=manter&t={token}\nExcluir meus dados: {url}/dados?acao=excluir&t={token}")
    return montar(para, "Seu currículo está no Banco de Talentos do Shopping Carpina", "Seu currículo no Banco de Talentos", corpo, texto)


def montar_retencao(para, nome, token, data_exclusao):
    url = current_app.config["PUBLIC_URL"]
    primeiro = (nome or "").split(" ")[0]
    corpo = f"""<p>Olá, {primeiro}!</p>
<p>Seu perfil no Banco de Talentos do Shopping Carpina está sem atualização há bastante tempo. Para proteger seus dados (LGPD),
perfis inativos são <b>excluídos automaticamente</b>. O seu será excluído em <b>{data_exclusao}</b>.</p>
<p>Se ainda quiser ser considerado(a) para vagas no shopping, é só confirmar:</p>
<p>{botao(f"{url}/dados?acao=manter&t={token}", "Quero continuar no banco")}{botao(f"{url}/candidato", "Atualizar meu currículo", "#EABC00", NAVY)}</p>
<p style="font-size:13px;color:#5b6478">Se não fizer nada, seus dados e seu currículo serão apagados na data indicada.</p>"""
    texto = f"Seu perfil será excluído em {data_exclusao} por inatividade. Para continuar: {url}/dados?acao=manter&t={token}"
    return montar(para, "Seu perfil no Banco de Talentos será excluído por inatividade", "Você ainda quer participar?", corpo, texto)


def montar_entrevista(para, nome, vaga, loja, e, ics, tipo="nova"):
    """Convite/alteração/cancelamento de entrevista, com o arquivo .ics para a agenda."""
    url = current_app.config["PUBLIC_URL"]
    primeiro = (nome or "").split(" ")[0]
    quando = data_hora_extenso(e["inicio"])
    onde = {"presencial": "Presencial", "video": "Por vídeo", "telefone": "Por telefone"}.get(e["modalidade"], "")
    if tipo == "cancelada":
        titulo = "Entrevista cancelada"
        intro = f"A entrevista para a vaga de <b>{vaga}</b> marcada para <b>{quando}</b> foi <b>cancelada</b>. Se houver um novo horário, você recebe outro e-mail."
    else:
        titulo = "Entrevista agendada" if tipo == "nova" else "Entrevista remarcada"
        intro = (f"{'Você foi convidado(a) para uma' if tipo == 'nova' else 'Sua'} entrevista para a vaga de <b>{vaga}</b> "
                 f"({loja}){' foi remarcada' if tipo != 'nova' else ''}.")
    detalhes = "" if tipo == "cancelada" else f"""
<table role="presentation" cellpadding="0" cellspacing="0" style="margin:14px 0;background:#f3f5f7;border-left:4px solid {TEAL};width:100%">
<tr><td style="padding:12px 16px;font-size:15px"><b>Quando:</b> {quando}<br><b>Duração prevista:</b> {e['duracao_min']} min<br>
<b>Formato:</b> {onde}{('<br><b>Local / link:</b> ' + e['local']) if e.get('local') else ''}
{('<br><b>Orientações:</b> ' + e['observacao']) if e.get('observacao') else ''}</td></tr></table>
<p>Confirme sua presença ou peça outro horário:</p>
<p>{botao(f"{url}/candidato/candidaturas", "Confirmar ou pedir outro horário")}</p>
<p style="font-size:13px;color:#5b6478">O convite anexo (.ics) adiciona a entrevista à sua agenda do celular.</p>"""
    corpo = f"<p>Olá, {primeiro}!</p><p>{intro}</p>{detalhes}"
    texto = f"{titulo}: {vaga} ({loja})\nQuando: {quando}\nFormato: {onde} {e.get('local') or ''}\nResponder: {url}/candidato/candidaturas"
    return montar(para, f"{titulo} — {vaga}", titulo, corpo, texto, [("entrevista.ics", "text/calendar", ics)] if ics else [])


def montar_resposta_entrevista(para, nome_recrutador, candidato, vaga, e, link):
    situacao = "confirmou presença" if e["status"] == "confirmada" else "pediu outro horário"
    recado = f'<p style="background:#f3f5f7;border-left:4px solid {TEAL};padding:10px 14px">{e["resposta"]}</p>' if e.get("resposta") else ""
    corpo = f"""<p>Olá, {(nome_recrutador or '').split(' ')[0]}!</p>
<p><b>{candidato}</b> {situacao} na entrevista da vaga <b>{vaga}</b> ({data_hora_extenso(e['inicio'])}).</p>{recado}
<p>{botao(link, "Abrir a vaga")}</p>"""
    return montar(para, f"{candidato} {situacao} — {vaga}", "Resposta à entrevista", corpo,
                  f"{candidato} {situacao} na entrevista ({vaga}). {e.get('resposta') or ''} {link}")


def montar_prazo_encerrado(para, nome, vaga, total, link):
    corpo = f"""<p>Olá, {(nome or '').split(' ')[0]}!</p>
<p>As inscrições da vaga <b>{vaga}</b> foram encerradas automaticamente (fim do prazo). Ela recebeu <b>{total}</b> candidatura(s).</p>
<p>O processo seletivo continua normalmente: avance os candidatos pelas etapas e, ao final, <b>encerre a vaga</b> para que os
não selecionados recebam o agradecimento e continuem no banco de talentos.</p><p>{botao(link, "Ver candidatos")}</p>"""
    return montar(para, f"Inscrições encerradas — {vaga}", "Inscrições encerradas", corpo,
                  f"As inscrições da vaga {vaga} foram encerradas. {total} candidatura(s). {link}")


def montar_resumo(para, nome, blocos, link, link_sair):
    """blocos: lista de (titulo, [linhas html])"""
    partes = []
    for titulo, linhas in blocos:
        itens = "".join(f'<li style="margin:4px 0">{li}</li>' for li in linhas[:15])
        mais = f'<li style="color:#8a93a6">e mais {len(linhas) - 15}…</li>' if len(linhas) > 15 else ""
        partes.append(f'<h3 style="font-size:15px;margin:18px 0 6px;color:{TEAL}">{titulo}</h3><ul style="padding-left:18px;margin:0">{itens}{mais}</ul>')
    corpo = (f"<p>Olá, {(nome or '').split(' ')[0]}! Este é o resumo das últimas 24 horas no Banco de Talentos.</p>{''.join(partes)}"
             f"<p style='margin-top:20px'>{botao(link, 'Abrir o Banco de Talentos')}</p>"
             f'<p style="font-size:12px;color:#8a93a6">Não quer receber este resumo? <a href="{link_sair}" style="color:#8a93a6">Desativar</a> '
             f"(também dá para mudar em Minha conta).</p>")
    import re as _re
    texto = "\n".join(f"{t}: " + "; ".join(_re.sub("<[^>]+>", "", li) for li in linhas[:15]) for t, linhas in blocos) + f"\n{link}"
    return montar(para, "Resumo do dia — Banco de Talentos Shopping Carpina", "Resumo do dia", corpo, texto)


MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]
DIAS_SEMANA = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]


def data_hora_extenso(inicio):
    from datetime import datetime
    d = datetime.strptime(inicio[:16], "%Y-%m-%dT%H:%M")
    return f"{DIAS_SEMANA[d.weekday()]}, {d.day} de {MESES[d.month - 1]} de {d.year}, às {d:%H:%M}"


# ---------------------------------------------------------------- autocadastro de lojas e convites a candidatos
def montar_loja_admin(para, loja, responsavel, aprovado, itens, link):
    linhas = "".join(f"<li>{'✔' if i['ok'] else ('?' if i['ok'] is None else '✘')} {i['texto']}</li>" for i in itens)
    situacao = ("foi <b>aprovado automaticamente</b> (todos os dados conferem)" if aprovado
                else "está <b>aguardando a sua análise</b>")
    corpo = f"""<p>Um cadastro de loja pelo link de convite {situacao}.</p>
<p><b>{loja}</b><br>Responsável: {responsavel}</p><ul style="padding-left:18px">{linhas}</ul>
<p>{botao(link, "Abrir cadastros de lojas")}</p>"""
    assunto = f"{'Nova loja cadastrada' if aprovado else 'Cadastro de loja para analisar'}: {loja}"
    return montar(para, assunto, "Cadastro de loja", corpo, f"{assunto}. {link}")


def montar_loja_decisao(para, nome, loja, aprovado, motivo=""):
    url = current_app.config["PUBLIC_URL"]
    if aprovado:
        corpo = f"""<p>Olá, {(nome or '').split(' ')[0]}!</p><p>O cadastro da <b>{loja}</b> no Banco de Talentos do Shopping Carpina
foi <b>aprovado</b>. Você já pode entrar, publicar vagas e ver os currículos do banco que combinam com cada vaga.</p>
<p>{botao(f"{url}/entrar", "Entrar no painel da loja")}</p>"""
        return montar(para, "Cadastro aprovado — Banco de Talentos Shopping Carpina", "Cadastro aprovado", corpo,
                      f"O cadastro da {loja} foi aprovado. Entre em {url}/entrar")
    corpo = f"""<p>Olá, {(nome or '').split(' ')[0]}!</p><p>Não foi possível aprovar o cadastro da <b>{loja}</b> no Banco de Talentos.</p>
{f'<p style="background:#f3f5f7;padding:10px 14px">{motivo}</p>' if motivo else ''}
<p>Em caso de dúvida, procure a administração do shopping.</p>"""
    return montar(para, "Cadastro não aprovado — Banco de Talentos Shopping Carpina", "Cadastro não aprovado", corpo,
                  f"O cadastro da {loja} não foi aprovado. {motivo}")


def montar_convite_vaga(para, nome, vaga, loja, link):
    corpo = f"""<p>Olá, {(nome or '').split(' ')[0]}!</p>
<p>A <b>{loja}</b> viu o seu perfil no Banco de Talentos do Shopping Carpina e convida você a se candidatar à vaga de
<b>{vaga}</b>.</p><p>{botao(link, "Ver a vaga e me candidatar")}</p>
<p style="font-size:13px;color:#5b6478">Você recebeu este convite porque seu currículo está no banco de talentos e tem experiência
ou interesse na área da vaga.</p>"""
    return montar(para, f"Convite para a vaga de {vaga} — Shopping Carpina", "Você foi convidado(a) para uma vaga", corpo,
                  f"A {loja} convida você para a vaga de {vaga}: {link}")
