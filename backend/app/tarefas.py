"""Tarefas demoradas em segundo plano (importação de e-mail, compactação), com progresso salvo no banco
para que qualquer processo do servidor consiga informar o andamento."""
import json
import logging
import threading

from flask import current_app, g

from .db import agora, q, x

log = logging.getLogger("talentos.tarefas")


def criar(tipo, total=0, mensagem=""):
    return x("INSERT INTO tarefas (tipo, total, mensagem, criado_por, created_at, updated_at) VALUES (?,?,?,?,?,?)",
             (tipo, total, mensagem, g.user["id"] if getattr(g, "user", None) else None, agora(), agora()))


def atualizar(tid, **campos):
    if "resultado" in campos:
        campos["resultado"] = json.dumps(campos["resultado"], ensure_ascii=False)
    campos["updated_at"] = agora()
    x(f"UPDATE tarefas SET {', '.join(k + ' = ?' for k in campos)} WHERE id = ?", (*campos.values(), tid))


def obter(tid):
    t = q("SELECT * FROM tarefas WHERE id = ?", (tid,), one=True)
    if t:
        t["resultado"] = json.loads(t["resultado"] or "{}")
    return t


def em_execucao(tipo):
    # considera viva só se deu sinal nos últimos 3 minutos (as tarefas atualizam o progresso a cada arquivo)
    return q("SELECT id FROM tarefas WHERE tipo = ? AND status = 'executando' "
             "AND replace(replace(updated_at, 'T', ' '), 'Z', '') >= datetime('now', '-3 minutes')", (tipo,), one=True)


def iniciar(tid, funcao, *args):
    """Roda funcao(tid, *args) numa thread com contexto da aplicação e o mesmo usuário logado."""
    app = current_app._get_current_object()
    usuario = dict(g.user) if getattr(g, "user", None) else None

    def alvo():
        with app.app_context():
            g.user = usuario
            try:
                funcao(tid, *args)
            except Exception as e:  # noqa: BLE001
                log.exception("Tarefa %s falhou", tid)
                atualizar(tid, status="erro", mensagem=f"Erro: {e}"[:300])
    threading.Thread(target=alvo, daemon=True, name=f"tarefa-{tid}").start()
