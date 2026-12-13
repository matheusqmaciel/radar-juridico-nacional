"""Modelos de dados e estados explicitos de coleta e compatibilidade."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any, Optional


class FetchStatus(str, Enum):
    """Nove estados explicitos exigidos pela especificacao de falhas."""

    OK_WITH_RESULTS = "consulta_concluida_com_resultados"
    OK_NO_RESULTS = "consulta_concluida_sem_resultados"
    PARTIAL_COVERAGE = "cobertura_parcial"
    ACCESS_BLOCKED = "acesso_bloqueado"
    TEMP_UNAVAILABLE = "indisponibilidade_temporaria"
    AUTH_REQUIRED = "autenticacao_necessaria"
    DOC_NOT_RETRIEVED = "documento_nao_recuperado"
    ANALYSIS_PENDING = "analise_pendente"
    INSUFFICIENT_BUDGET = "orcamento_insuficiente"


class PresenceStatus(str, Enum):
    """Classificacao permanente do filtro de presenca fisica."""

    REMOTE_CONFIRMED = "remoto_confirmado"
    REMOTE_WITH_EVENTUAL_CAP = "remoto_com_visitas_eventuais_teto"
    PENDING_CONFIRMATION = "compatibilidade_operacional_pendente"
    BLOCKED_PERIODIC_PRESENCE = "bloqueado_presenca_periodica_obrigatoria"
    BLOCKED_LOCAL_BASE = "bloqueado_exige_sede_filial_equipe_residente"


class OpportunityCategory(str, Enum):
    """Categorias estritamente separadas de relatorio."""

    OPEN = "oportunidade_aberta"
    FUTURE_DEMAND = "demanda_futura"
    UNVALIDATED_LEAD = "pista_nao_validada"
    MARKET_INTELLIGENCE = "inteligencia_de_mercado"
    SUSPENDED_MONITORING = "acompanhamento_suspenso_adiado"
    DISCARDED = "descartada"


class BudgetTier(str, Enum):
    """Degraus automaticos de protecao de cota compartilhada."""

    NORMAL = "normal"          # < 70%
    REDUCE_LOW_PRIO = "70pct"  # 70% a < 85%
    CRITICAL_ONLY = "85pct"    # 85% a < 100%
    STOP_MODULE = "100pct"     # >= 100% ou reserva global violada


@dataclass
class HttpOutcome:
    ok: bool
    url: str
    final_url: str
    status_code: Optional[int]
    fetch_status: FetchStatus
    headers: dict[str, str] = field(default_factory=dict)
    raw_bytes: bytes = b""
    json_data: Any = None
    content_sha256: Optional[str] = None
    elapsed_seconds: float = 0.0
    retry_after_seconds: Optional[float] = None
    error_detail: Optional[str] = None
    not_modified: bool = False
    truncated: bool = False
    redirect_count: int = 0

    def to_log_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "url": self.url,
            "final_url": self.final_url,
            "status_code": self.status_code,
            "fetch_status": self.fetch_status.value,
            "bytes": len(self.raw_bytes),
            "content_sha256": self.content_sha256,
            "elapsed_seconds": self.elapsed_seconds,
            "retry_after_seconds": self.retry_after_seconds,
            "error_detail": self.error_detail,
            "not_modified": self.not_modified,
            "truncated": self.truncated,
            "redirect_count": self.redirect_count,
        }


@dataclass
class SourceCheckpoint:
    source_id: str
    last_attempt_at: Optional[str] = None
    last_success_at: Optional[str] = None
    covered_interval: Optional[str] = None
    last_status: str = FetchStatus.ANALYSIS_PENDING.value
    pages_fetched: int = 0
    pages_pending: int = 0
    total_pages: Optional[int] = None
    total_records: Optional[int] = None
    cursor: dict[str, Any] = field(default_factory=dict)
    consecutive_failures: int = 0
    last_error: Optional[str] = None
    requests_consumed: int = 0
    bytes_consumed: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class OpportunityRecord:
    canonical_id: str
    numero_controle_pncp: Optional[str]
    data_ato: Optional[str]
    contratante: str
    natureza: str
    uf: str
    municipio: str
    objeto: str
    areas: list[str]
    modalidade_numero: str
    prazo_e_fuso: str
    valor_exibicao: str
    valor_estimado: Optional[float]
    regime_legal: str
    categoria: str
    status_presenca: str
    justificativa_presenca: str
    recomendada: bool
    aderencia: str
    justificativa_aderencia: str
    urgencia: str
    link_oficial: str
    plataforma: Optional[str] = None
    processo: Optional[str] = None
    situacao_fonte: Optional[str] = None
    data_atualizacao_fonte: Optional[str] = None
    admite_pj: Optional[bool] = None
    justificativa_pj: str = ""
    content_hash: str = ""
    version: int = 1
    first_seen_at: Optional[str] = None
    last_checked_at: Optional[str] = None
    divergencias: list[str] = field(default_factory=list)
    habilitacao_documental: str = "a confirmar com Matheus"
    pontuacao_tecnica: str = "a confirmar com Matheus"
    viabilidade_economico_operacional: str = "a confirmar com Matheus"
    vantagem_concreta: str = ""
    obstaculo_objetivo: str = ""
    exigencia_documental_decisiva: str = ""
    pontos_a_confirmar: list[str] = field(default_factory=list)
    proxima_acao: str = ""
    citacoes_documentais: list[str] = field(default_factory=list)
    fontes_urls: list[str] = field(default_factory=list)
    document_hashes: dict[str, str] = field(default_factory=dict)
    matched_terms: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
