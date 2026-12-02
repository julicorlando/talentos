# Banco de Talentos · Shopping Carpina

Portal de vagas e banco de currículos do Shopping Carpina — `talentos.shoppingcarpina.com.br`.
Visual conforme o Manual de Identidade Visual (Estúdio Mola): logotipo vetorial extraído do manual, padrão cromático oficial e elementos gráficos a 30º.

## Perfis de acesso

| Perfil | O que faz |
|---|---|
| **Candidato** | Cria conta (e-mail confirmado por código), monta o perfil, envia o currículo em PDF, se candidata às vagas, acompanha a situação, recebe sugestões de vagas, baixa ou exclui os próprios dados (LGPD). |
| **Lojista** | Cadastrado pelo admin e vinculado a uma loja. Vê as candidaturas das vagas da loja já ranqueadas pela triagem, muda a situação (o candidato é avisado por e-mail) e, se liberado, consulta o banco de talentos — limitado às áreas que o admin permitir. Pode publicar vagas, se tiver permissão. |
| **Admin** | Acesso total: visão geral, vagas de todas as lojas, todos os candidatos, lojas, usuários e permissões, áreas e auditoria. |

**Segurança:** senha (hash scrypt) + **MFA por e-mail** (código de 6 dígitos, 10 min, 5 tentativas) em todo login, para todos os perfis · bloqueio após 5 senhas erradas · sessão em cookie httpOnly/Secure/SameSite · proteção CSRF · senha provisória com troca obrigatória para a equipe · “sair de todos os dispositivos” · auditoria de cada acesso a perfil/currículo · PDFs fora da pasta pública, servidos só para quem tem permissão.

**Triagem automática (0–100):** área de interesse 30 · palavras-chave da vaga (ocultas ao candidato) 30 · escolaridade mínima 15 · turno 10 · mora em Carpina/cidade próxima 10 · disponibilidade imediata 5.

## Tecnologia

- **Frontend:** React 19 + Vite (sem dependências extras)
- **Backend:** Python 3.13 + Flask + Gunicorn
- **Banco:** SQLite (modo WAL) em volume persistente — suficiente para milhares de candidatos e sem serviço extra para manter. Backup = copiar o volume `/data`.
- Um único container serve a API (`/api`) e o site.

## Deploy no Coolify

1. **DNS:** crie um registro `A` para `talentos` apontando para o IP do servidor Coolify (ou `CNAME` para o host do Coolify).
2. No Coolify: **+ New → Public/Private Repository → `julicorlando/talentos`**, build pack **Docker Compose** (usa o `docker-compose.yml`) — ou **Dockerfile**, com volume em `/data` e porta 8000.
3. Domínio do serviço: `https://talentos.shoppingcarpina.com.br` (o Coolify emite o SSL).
4. Variáveis de ambiente (veja `.env.example`): `SECRET_KEY`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `SMTP_*`, `MAIL_FROM`.
5. Deploy. Entre em `/entrar` com o admin — o código chegará por e-mail.

> Sem SMTP configurado ninguém consegue entrar (o MFA depende do e-mail). Para teste, `MAIL_LOG_ONLY=1` faz os códigos aparecerem nos logs do Coolify — **não use em produção**. Configure SPF/DKIM do domínio remetente para os e-mails não caírem no spam.

## Desenvolvimento local

```bash
# backend
cd backend && pip install -r requirements.txt
DATA_DIR=./data-demo ADMIN_EMAIL=admin@demo.com ADMIN_PASSWORD=Admin12345 python -m scripts.dados_demo   # dados fictícios (opcional)
DATA_DIR=./data-demo COOKIE_SECURE=0 MAIL_LOG_ONLY=1 python wsgi.py                                    # http://localhost:8000
python -m pytest tests                                                                                  # testes

# frontend (outro terminal)
cd frontend && npm install && npm run dev   # http://localhost:5173 (proxy /api → 8000)
```

## Tipografia

O manual pede **Speak-TF Bold** (títulos) e **Frutiger 57 Condensed** (textos). São fontes pagas: o site as usa se estiverem disponíveis e, caso contrário, cai para **Fira Sans / Fira Sans Condensed**. Com as licenças web em mãos, adicione os `.woff2` em `frontend/public/fonts/` e inclua `url()` nos `@font-face` do topo de `frontend/src/styles.css`.

## LGPD

A política em `/privacidade` é um **texto-base** — revise com o jurídico/DPO antes de publicar.
