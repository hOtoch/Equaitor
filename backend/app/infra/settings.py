from decimal import Decimal
from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuracao lida do ambiente e do `.env` na raiz do repositorio."""

    # `../.env` (raiz do repo, rodando de backend/) e `.env` (rodando da raiz); o ultimo vence.
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql+asyncpg://atendimento:atendimento@localhost:5432/atendimento"
    test_database_url: str = "postgresql+asyncpg://teste:teste@localhost:5433/teste"
    redis_url: str = "redis://localhost:6379/0"
    fila_janela_s: float = 6.0
    """Debounce: espera sem mensagem nova antes de processar. Era 10 s (decisao de 2026-11-22);
    revista em 2026-12-09 (spec 022) para encurtar a resposta no pico."""
    worker_max_jobs: int = Field(default=40, ge=1)
    """Conversas (jobs) atendidas ao mesmo tempo por worker. Teste de 2026-12-09: com 10 (padrao do
    arq) a fila somava ~20 s a resposta no pico de 30+ conversas."""
    fila_max_descartes: int = 2
    """Quantas respostas seguidas de uma conversa podem ser descartadas porque o cliente escreveu
    durante a geracao; passado o limite a resposta sai mesmo assim."""
    fila_trava_ttl_s: float = 300.0  # cobre o turno inteiro (ate 5 min); expira se o worker morrer
    fila_trava_renovacao_s: float = 60.0  # de quanto em quanto tempo o turno renova a trava
    vigia_segundos: float = 300.0
    """Vigia do silencio: se uma mensagem do cliente ficar tanto tempo sem nenhuma resposta (IA ou
    vendedor), o cliente recebe um aviso e o evento `vigia_disparou` e gravado."""
    mensagem_parte_limite: int = 200
    """Resposta da IA maior que isso sai em ate 4 mensagens (WhatsApp le melhor texto curto)."""
    mensagem_pausa_s: float = 1.5
    """Pausa (com o "digitando...") entre as partes de uma resposta."""
    llm_provider: Literal["anthropic", "openai"] = "anthropic"
    """Quem atende a conversa. `openai` usa `OPENAI_API_KEY` e modelos `gpt-*` em `LLM_MODEL`."""
    llm_model: str = "claude-sonnet-5-5"
    llm_fallback_model: str = "claude-haiku-5-5"
    llm_effort: str = "low"
    anthropic_api_key: str | None = None
    llm_fake_latencia_ms: int | None = None
    """So para teste de carga: se definido, o LLM e simulado (texto fixo, sem custo) com essa
    latencia. `None` (padrao) = LLM real. Nunca ligar em producao."""
    llm_fake_jitter_ms: int = 0
    """Variacao (+/-) da latencia simulada, em ms."""
    cadastro_erp_modelo: str = ""
    """Modelo que sugere o cadastro dos pendentes do ERP (spec 042). Vazio (padrao) = o modelo da
    conversa (`LLM_MODEL`), sempre do provedor certo; se definido, precisa ser do mesmo provedor
    de `LLM_PROVIDER` e ter preco em `app/domain/precos.py`."""
    cadastro_erp_teto_diario: int = 200
    """Sugestoes (validas ou invalidas) por loja por dia; passou disso, espera o dia seguinte."""
    openai_api_key: str | None = None
    """Chave da OpenAI (STT e TTS). Vazia = sem audio: pede texto e responde so em texto."""
    stt_model: str = "gpt-4o-mini-transcribe"
    tts_model: str = "gpt-4o-mini-tts"
    tts_voz: str = "cedar"
    midia_dir: str = "./.midias"
    """Pasta das midias enviadas pelo cliente (relativa ao cwd; ignorada pelo git)."""
    midia_max_bytes: int = 10 * 1024 * 1024
    api_publica_url: str = "http://localhost:8000"
    """Base publica da API: vira o prefixo das `midia_url` de midias que chegam pelo WhatsApp."""
    evolution_api_url: str = "http://localhost:8080"
    evolution_api_key: str = "troque-esta-chave"
    evolution_webhook_url: str = "http://host.docker.internal:8000/webhooks/evolution"
    """URL do webhook vista de dentro do container da Evolution (aponta para a nossa API)."""
    evolution_webhook_token: str = "troque-este-token"
    """Segredo compartilhado: a Evolution o envia em `X-Webhook-Token` (ou `?token=`)."""
    whatsapp_eco_graca_s: float = 0.5
    """Espera antes de tratar um `fromMe` desconhecido como do vendedor (corrida com o envio)."""
    painel_url: str = "http://localhost:3000"
    """Base do painel: vira o link `/conversas?lead=<id>` enviado ao vendedor no handoff."""
    mercadophone_mcp_url: str = "https://platform.mercadophone.tech/mcp/platform/"
    """Servidor MCP do Mercado Phone (ERP dos lojistas). Nao e segredo."""
    chave_mestra_segredos: str | None = None
    """Chave Fernet (segredo) que cifra as chaves por loja no banco. Sem ela o cofre fica
    indisponivel: nada e gravado em claro e o ERP das lojas fica desligado."""
    rastro_dias: int = 30
    """Retencao do rastro de turnos (`rastro_turno`); o cron `limpar_rastros` apaga o mais velho."""
    rastro_saida_kb: int = 4
    """Limite (KB) da entrada/saida de cada ferramenta no rastro; acima disso so fica uma previa."""
    qualidade_dias: int = 90
    """Retencao da analise de qualidade da IA; o cron `analisar_qualidade` apaga o mais velho."""
    qualidade_respostas_ate_o_preco: int = 2
    """Respostas da IA que o cliente espera ate o primeiro preco (acima disso: `preco_demorou`)."""
    qualidade_ferramentas_por_turno: int = 4
    """Ferramentas chamadas num turno acima das quais a conversa perde em eficiencia."""
    qualidade_repeticoes_loop: int = 2
    """Mesma ferramenta com a mesma entrada, no mesmo turno, a partir de quantas vezes e loop."""
    qualidade_fator_custo: Decimal = Decimal(2)
    """Custo do dia acima de quantas vezes a mediana do modelo conta como custo alto."""
    qualidade_amostra_minima_custo: int = 20
    """Conversas do modelo nos 30 dias anteriores para a mediana valer; abaixo, sem base."""
    sessao_ttl_horas: int = 168
    """Validade da sessao de login (renovada a cada uso) e do cookie."""
    cookie_secure: bool = False
    """Marca o cookie de sessao como `Secure` (exige HTTPS). Ligar em producao."""
    login_max_falhas_email: int = 5
    """Falhas de login por e-mail dentro da janela antes de bloquear."""
    login_max_falhas_ip: int = 20
    """Falhas de login por IP dentro da janela antes de bloquear."""
    login_janela_min: int = 15
    """Janela (minutos, a partir da primeira falha) do limite de tentativas de login."""
    confiar_proxy: bool = False
    """Usa o IP de `X-Forwarded-For` (acrescentado pelo proxy, ex. Caddy). So atras de proxy."""
    turnstile_secret: str = ""
    """Segredo do Turnstile (Cloudflare) para conferir o login no servidor. Vazio = desligado."""
    seed_senha_demo: str | None = None
    """Senha do login `demo@atendimento.local` do seed. Sem valor, o seed pula o usuario."""
    cors_origins: str = "http://localhost:3000"
    """Origens do painel (separadas por virgula) liberadas no CORS."""

    @property
    def origens_cors(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
