# Banco de Talentos · Shopping Carpina

Portal de vagas e banco de currículos do Shopping Carpina — `talentos.shoppingcarpina.com.br`.
Visual conforme o Manual de Identidade Visual (Estúdio Mola): logotipo vetorial extraído do manual, padrão cromático oficial e elementos gráficos a 30º.

## Perfis de acesso

| Perfil | O que faz |
|---|---|
| **Candidato** | Cria conta (e-mail confirmado por código), monta o perfil, envia o currículo em PDF, se candidata às vagas, acompanha a situação, recebe sugestões de vagas, baixa ou exclui os próprios dados (LGPD). |
| **Lojista** | Cadastrado pelo admin e vinculado a uma loja. Vê as candidaturas das vagas da loja já ranqueadas pela triagem, muda a situação (o candidato é avisado por e-mail) e, se liberado, consulta o banco de talentos — limitado às áreas que o admin permitir. Pode publicar vagas, se tiver permissão. |
| **Setor interno** | Comercial, Marketing, Administrativo, Estacionamento (e outros que o admin criar). Consulta o banco de talentos, **importa PDFs** recebidos por e-mail e acompanha as vagas do setor. |
| **Admin** | Acesso total: visão geral, vagas de todas as lojas e setores, todos os candidatos, importação de PDFs, lojas/setores, usuários e permissões, áreas e auditoria. |

**Segurança:** senha (hash scrypt) · **MFA por e-mail só para candidatos** (código de 6 dígitos, 10 min, 5 tentativas); a equipe entra com e-mail e senha · bloqueio após 5 senhas erradas · sessão em cookie httpOnly/Secure/SameSite · proteção CSRF · senha provisória com troca obrigatória para a equipe · “sair de todos os dispositivos” · auditoria de cada acesso a perfil/currículo · PDFs fora da pasta pública, servidos só para quem tem permissão.

**Triagem inteligente de PDFs:** todo currículo enviado (pelo candidato ou importado em lote pela equipe) tem o texto extraído e analisado automaticamente: nome, e-mail, telefone, cidade, escolaridade, áreas de atuação, habilidades, CNH e anos de experiência. Campos vazios do perfil são preenchidos, a busca livre procura dentro do PDF e a triagem usa o conteúdo do currículo. PDFs escaneados (só imagem) são sinalizados para revisão manual. A importação aceita vários PDFs ou um **.zip** (até 100 MB / 300 currículos, com pastas). Perfis importados ficam no banco sem login; se a pessoa se cadastrar com o mesmo e-mail, assume o perfil.

**Análise completa do currículo:** o texto inteiro do PDF é dividido em seções (objetivo, experiências, formação, cursos, idiomas, habilidades). O sistema identifica o **nome próprio** (rótulo "Nome:", linha de destaque no topo, cruzado com o e-mail e o nome do arquivo), experiências com período, cursos, idiomas, áreas e **setores internos sugeridos** (Comercial, Marketing, Administrativo, Estacionamento). Opcional: defina `ANTHROPIC_API_KEY` para uma segunda leitura com IA (Claude) em segundo plano, que refina nome, áreas e setores e gera um resumo do perfil e pontos fortes. Sem a chave, fica a análise por regras.

**Aviso de currículo desatualizado:** ao abrir uma vaga, candidatos da mesma área, com aderência mínima e currículo sem atualização há 3, 6 ou 12 meses (configurável em *E-mails e avisos*), recebem um e-mail com a vaga, botão para atualizar o currículo, botão "Meu currículo continua atual" e link de descadastro. Cada pessoa recebe no máximo um aviso por intervalo (padrão 30 dias).

**Triagem automática (0–100):** área de interesse 30 (22 se só detectada no PDF) · palavras-chave da vaga, buscadas no perfil e no PDF (ocultas ao candidato) 30 · escolaridade mínima 15 · turno 10 · mora em Carpina/cidade próxima 10 · disponibilidade imediata 5.

**Compartilhar vagas:** a página da vaga tem botões para WhatsApp, Instagram, Telegram, LinkedIn, Facebook e copiar link. O link gera prévia com título da vaga e imagem (Open Graph). No Instagram, que não aceita compartilhamento por link na web, o celular abre o menu de compartilhar e o computador copia o link.

**Buscar currículos em e-mail:** em *Admin → Buscar em e-mail* o admin conecta temporariamente uma caixa (IMAP/SSL, porta 993). A caixa é lida em modo somente leitura, os anexos PDF e ZIP são importados com a análise completa e anexos idênticos são pulados. A senha é usada só naquela busca e não é salva. Currículos em Word (.doc/.docx) são contados, mas não importados.

**Economia de espaço:** todo PDF é compactado ao ser enviado (Ghostscript a 150 dpi, com reserva em pypdf), mantendo o texto e as páginas. O botão *Compactar arquivos existentes* (Visão geral) reduz os PDFs já guardados e compacta o banco.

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
5. Deploy. Entre em `/entrar` com o e-mail e a senha do admin.

> Sem SMTP configurado os candidatos não conseguem entrar (o código chega por e-mail). Para teste, `MAIL_LOG_ONLY=1` faz os códigos aparecerem nos logs do Coolify — **não use em produção**. Configure SPF/DKIM do domínio remetente para os e-mails não caírem no spam.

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

## Rotinas automáticas, LGPD e backups

Uma rotina interna roda a cada 5 minutos (uma única execução por período, mesmo com vários processos do Gunicorn):

| Quando (horário de Carpina) | O quê |
|---|---|
| a cada hora | vagas com prazo vencido: inscrições encerram e quem publicou recebe um aviso; limpeza do controle de tentativas |
| 3h (`BACKUP_HORA`) | backup completo (banco + currículos) em `BACKUP_DIR` (padrão `/data/backups`), mantendo `BACKUP_MANTER` cópias |
| 4h | retenção LGPD: avisa 30 dias antes e exclui perfis inativos pelo prazo configurado (padrão 2 anos) |
| 8h | resumo diário por e-mail para admin, lojistas e setores (só quando há novidade) |
| 10h | aviso LGPD aos currículos importados que ainda não foram avisados (pode desligar no painel) |

`ROTINAS=0` desliga tudo. Backups podem ser baixados em **Admin → Backups**; cada .zip traz um LEIA-ME com o passo a passo para restaurar.

As vagas abertas saem em `/sitemap.xml` com dados estruturados `JobPosting` (Google for Jobs). Defina `ENDERECO_RUA` e `ENDERECO_CEP` para o Google mostrar o endereço completo.

## Buscas de emprego (Google, Bing, Jooble...)

- Cada vaga aberta tem dados estruturados `JobPosting` (cargo, salário, turno, escolaridade, endereço do shopping) e título/descrição voltados a "vagas de emprego em Carpina - PE e região".
- `/sitemap.xml`, `/vagas.xml` (formato Jooble/Talent.com) e `/vagas.rss`.
- Ao abrir, editar, pausar, vencer ou encerrar uma vaga, o sistema avisa o **IndexNow** (Bing e outros, sem cadastro) e, se configurado, a **Indexing API do Google**.
- Variáveis: `GOOGLE_SITE_VERIFICATION`, `BING_SITE_VERIFICATION` (código da meta tag), `GOOGLE_INDEXING_JSON` (JSON ou base64 da conta de serviço, proprietária no Search Console), `INDEXNOW=0` para desligar, `ENDERECO_RUA`/`ENDERECO_CEP`.
- Passo a passo na tela **Admin → Divulgação**.

## Etapas da candidatura (opcionais, por vaga)

1. **Perguntas eliminatórias** (sim/não): obrigatórias ou desejáveis. Quem não atende a uma obrigatória fica sinalizado e vai para o fim da lista — nunca é descartado automaticamente.
2. **Fit cultural**: 6 escalas (ritmo, rotina, equipe, público, metas, horários). O candidato responde uma vez (fica no perfil) e o sistema calcula a % de compatibilidade.
3. **Perguntas situacionais** (até 3, resposta escrita): com `ANTHROPIC_API_KEY`, a IA resume, dá nota 1–5 e destaca as melhores.
4. **Teste rápido** (múltipla escolha, tempo opcional): modelos prontos (caixa, atendimento, informática, estoque, alimentação) ou questões próprias. Corrigido no servidor; o candidato não vê o gabarito.

A **nota geral** combina triagem do perfil (40%), teste (25%), fit (15%), perguntas desejáveis (10%) e situacionais (10%), só com o que existir na vaga. Perguntas sobre estado civil, filhos, gravidez, religião, idade, saúde, aparência, política, crédito e antecedentes são bloqueadas.
