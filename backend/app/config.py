import os
import secrets


def _bool(name, default=False):
    v = os.environ.get(name)
    if v is None:
        return default
    return v.strip().lower() in ("1", "true", "yes", "sim", "on")


class Config:
    # Diretório persistente (volume no Coolify): banco SQLite + currículos
    DATA_DIR = os.environ.get("DATA_DIR", os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "data")))
    DATABASE_PATH = os.environ.get("DATABASE_PATH") or os.path.join(DATA_DIR, "talentos.db")
    UPLOAD_DIR = os.path.join(DATA_DIR, "cvs")

    SECRET_KEY = os.environ.get("SECRET_KEY") or ""
    PUBLIC_URL = os.environ.get("PUBLIC_URL", "https://talentos.shoppingcarpina.com.br").rstrip("/")

    # Sessão
    SESSION_HOURS = int(os.environ.get("SESSION_HOURS", "12"))
    COOKIE_SECURE = _bool("COOKIE_SECURE", True)
    COOKIE_NAME = "talentos_sessao"

    # MFA por e-mail
    OTP_TTL_MIN = int(os.environ.get("OTP_TTL_MIN", "10"))
    OTP_MAX_TENTATIVAS = 5
    OTP_REENVIO_SEG = 60
    LOGIN_MAX_FALHAS = 5
    LOGIN_BLOQUEIO_MIN = 15

    # SMTP
    SMTP_HOST = os.environ.get("SMTP_HOST", "")
    SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
    SMTP_USER = os.environ.get("SMTP_USER", "")
    SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
    SMTP_SECURITY = os.environ.get("SMTP_SECURITY", "starttls").lower()  # starttls | ssl | none
    MAIL_FROM = os.environ.get("MAIL_FROM", "Banco de Talentos Shopping Carpina <talentos@shoppingcarpina.com.br>")
    # Sem SMTP configurado, os códigos vão para o log (apenas para testes)
    MAIL_LOG_ONLY = _bool("MAIL_LOG_ONLY", False)

    # Admin inicial (criado apenas se não existir nenhum admin)
    ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "")
    ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")
    ADMIN_NOME = os.environ.get("ADMIN_NOME", "Administrador")

    MAX_CV_MB = int(os.environ.get("MAX_CV_MB", "5"))
    MAX_ZIP_MB = int(os.environ.get("MAX_ZIP_MB", "100"))
    MAX_ZIP_ARQUIVOS = int(os.environ.get("MAX_ZIP_ARQUIVOS", "300"))
    MAX_EMAIL_MENSAGENS = int(os.environ.get("MAX_EMAIL_MENSAGENS", "5000"))

    # Cidade-sede e cidades próximas (usadas na triagem)
    CIDADE_SEDE = os.environ.get("CIDADE_SEDE", "Carpina")
    CIDADES_PROXIMAS = [c.strip() for c in os.environ.get(
        "CIDADES_PROXIMAS",
        "Lagoa de Itaenga,Paudalho,Tracunhaém,Nazaré da Mata,Lagoa do Carro,Feira Nova,"
        "Limoeiro,Buenos Aires,Vicência,Glória do Goitá,Chã de Alegria,Aliança",
    ).split(",") if c.strip()]

    # Análise inteligente com IA (opcional): defina ANTHROPIC_API_KEY para ativar
    ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
    ANALISE_IA = _bool("ANALISE_IA", True)
    ANALISE_IA_MODELO = os.environ.get("ANALISE_IA_MODELO", "claude-haiku-5-5")

    # Backups: pasta (padrão /data/backups), quantos manter e hora diária (horário de Carpina)
    BACKUP_DIR = os.environ.get("BACKUP_DIR", "")
    BACKUP_MANTER = int(os.environ.get("BACKUP_MANTER", "14"))
    BACKUP_HORA = int(os.environ.get("BACKUP_HORA", "3"))

    # Rotinas automáticas (backup, LGPD, prazos, resumo diário). ROTINAS=0 desliga.
    ROTINAS = _bool("ROTINAS", True)

    # Endereço da vaga para o Google (vagas de emprego)
    ENDERECO_RUA = os.environ.get("ENDERECO_RUA", "Rodovia PE-41, Bairro Novo")
    ENDERECO_CEP = os.environ.get("ENDERECO_CEP", "55819-900")

    # Buscas de emprego: verificação no Google Search Console / Bing Webmaster (só o código do meta tag),
    # conta de serviço do Google para a Indexing API (JSON ou base64) e IndexNow (Bing etc., ligado por padrão)
    GOOGLE_SITE_VERIFICATION = os.environ.get("GOOGLE_SITE_VERIFICATION", "")
    BING_SITE_VERIFICATION = os.environ.get("BING_SITE_VERIFICATION", "")
    GOOGLE_INDEXING_JSON = os.environ.get("GOOGLE_INDEXING_JSON", "")
    INDEXNOW = _bool("INDEXNOW", True)
    ENDERECO_CIDADE = os.environ.get("ENDERECO_CIDADE", "Carpina")
    ENDERECO_UF = os.environ.get("ENDERECO_UF", "PE")

    TESTING = _bool("TESTING", False)


def ensure_secret(cfg):
    if not cfg.get("SECRET_KEY"):
        # Gera e persiste uma chave no volume para não derrubar sessões a cada deploy
        path = os.path.join(cfg["DATA_DIR"], ".secret_key")
        os.makedirs(cfg["DATA_DIR"], exist_ok=True)
        if os.path.exists(path):
            with open(path) as f:
                cfg["SECRET_KEY"] = f.read().strip()
        else:
            key = secrets.token_urlsafe(48)
            with open(path, "w") as f:
                f.write(key)
            os.chmod(path, 0o600)
            cfg["SECRET_KEY"] = key
