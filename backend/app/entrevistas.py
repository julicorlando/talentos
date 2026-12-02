"""Agendamento de entrevistas: convite por e-mail com arquivo de calendário (.ics)."""
from datetime import datetime, timedelta, timezone

from flask import current_app

from .db import FUSO_LOCAL, q

MODALIDADES = ("presencial", "video", "telefone")
STATUS = {"agendada": "Agendada", "confirmada": "Confirmada", "remarcar": "Pediu outro horário",
          "cancelada": "Cancelada", "realizada": "Realizada"}


def valida_inicio(texto):
    """'2026-12-10T14:30' (horário de Carpina) -> datetime com fuso; None se inválido."""
    try:
        return datetime.strptime((texto or "")[:16], "%Y-%m-%dT%H:%M").replace(tzinfo=FUSO_LOCAL)
    except ValueError:
        return None


def _ics_texto(t):
    return (t or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def gerar_ics(e, vaga, loja, para, cancelar=False):
    inicio = valida_inicio(e["inicio"])
    fim = inicio + timedelta(minutes=int(e["duracao_min"] or 30))
    fmt = "%Y%m%dT%H%M%SZ"

    def utc(d):
        return d.astimezone(timezone.utc).strftime(fmt)
    dominio = current_app.config["PUBLIC_URL"].split("//")[-1]
    org = current_app.config["MAIL_FROM"].split("<")[-1].rstrip(">").strip()
    linhas = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Shopping Carpina//Banco de Talentos//PT",
        f"METHOD:{'CANCEL' if cancelar else 'REQUEST'}", "BEGIN:VEVENT",
        f"UID:entrevista-{e['id']}@{dominio}", f"SEQUENCE:{e.get('sequencia') or 0}",
        f"DTSTAMP:{datetime.now(timezone.utc).strftime(fmt)}",
        f"DTSTART:{utc(inicio)}", f"DTEND:{utc(fim)}",
        f"SUMMARY:{_ics_texto('Entrevista — ' + vaga + ' (' + loja + ')')}",
        f"LOCATION:{_ics_texto(e.get('local') or ('Shopping Carpina' if e['modalidade'] == 'presencial' else ''))}",
        f"DESCRIPTION:{_ics_texto(e.get('observacao') or 'Entrevista do processo seletivo pelo Banco de Talentos Shopping Carpina.')}",
        f"ORGANIZER;CN=Shopping Carpina:mailto:{org}",
        f"ATTENDEE;ROLE=REQ-PARTICIPANT;RSVP=FALSE:mailto:{para}",
        f"STATUS:{'CANCELLED' if cancelar else 'CONFIRMED'}",
        "BEGIN:VALARM", "TRIGGER:-PT2H", "ACTION:DISPLAY", "DESCRIPTION:Entrevista em 2 horas", "END:VALARM",
        "END:VEVENT", "END:VCALENDAR",
    ]
    return ("\r\n".join(linhas) + "\r\n").encode("utf-8")


def contexto(candidatura_id):
    """Dados da candidatura para os e-mails: candidato, vaga e loja exibida."""
    return q("""SELECT c.id, c.vaga_id, c.candidato_id, c.status, c.etapa_alcancada, u.nome, u.email,
                       v.titulo, v.confidencial, v.criado_por, v.loja_id, l.nome AS loja
                FROM candidaturas c JOIN users u ON u.id = c.candidato_id JOIN vagas v ON v.id = c.vaga_id
                LEFT JOIN lojas l ON l.id = v.loja_id WHERE c.id = ?""", (candidatura_id,), one=True)


def loja_exibida(ctx):
    return "Shopping Carpina" if ctx["confidencial"] or not ctx["loja"] else ctx["loja"]


def formata(e):
    e = dict(e)
    e["status_label"] = STATUS.get(e["status"], e["status"])
    return e
