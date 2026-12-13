"""Controle de orcamento compartilhado e travas automaticas (70% / 85% / 100%).

Nunca interrompe rotinas de concursos ou outros modulos. Se a cota compartilhada
nao estiver verificada, bloqueia a ativacao recorrente na infraestrutura alvo.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from typing import Any

from .models import BudgetTier

BRT = timezone(timedelta(hours=-3))


@dataclass
class BudgetDecision:
    allowed: bool
    tier: BudgetTier
    module_cap: float
    module_used: float
    module_pct: float
    global_available_after_reserve: float
    reason: str


class SharedBudgetGuard:
    """Verifica saldo ANTES de cada lote, protegendo reserva global e concursos."""

    def __init__(self, config: dict[str, Any], ledger: dict[str, Any]) -> None:
        self.config = config
        self.ledger = ledger
        self.ledger.setdefault("services", {})
        self.ledger.setdefault("runs", [])

    def is_recurring_allowed(self, service: str) -> tuple[bool, str]:
        svc = self.config.get("services", {}).get(service)
        if not svc:
            return False, f"Servico '{service}' nao configurado."
        if svc.get("requires_quota_verification", False) and not svc.get("shared_quota_verified", False):
            return (
                False,
                f"Cota compartilhada de '{service}' nao verificada em conta autenticada. "
                "Execucao recorrente bloqueada por seguranca. Use apenas modo pontual.",
            )
        if not svc.get("recurring_enabled", False):
            return False, f"Execucao recorrente desabilitada em configuracao para '{service}'."
        return True, "Liberado."

    def compute_effective_module_cap(self, service: str) -> tuple[float, float]:
        """Retorna (teto_efetivo_do_modulo, saldo_global_disponivel_apos_reserva)."""
        svc = self.config["services"][service]
        monthly_quota = float(svc["monthly_free_quota"])
        max_share = float(svc.get("module_max_share", 0.05))
        global_reserve_share = float(svc.get("global_reserve_share", 0.30))

        other_used = float(svc.get("other_routines_used", 0.0))
        other_projected = float(svc.get("other_routines_projected_until_reset", 0.0))
        safety_margin = float(svc.get("variation_safety_margin", 0.0))
        user_reserve = float(svc.get("user_other_reserve", 0.0))
        global_reserve = monthly_quota * global_reserve_share

        committed = other_used + other_projected + safety_margin + user_reserve + global_reserve
        available_for_module = max(0.0, monthly_quota - committed)
        nominal_cap = monthly_quota * max_share
        effective_cap = min(nominal_cap, available_for_module)
        return round(effective_cap, 6), round(available_for_module, 6)

    def check_before_batch(self, service: str, estimated_units: float = 1.0) -> BudgetDecision:
        svc = self.config.get("services", {}).get(service)
        if not svc:
            return BudgetDecision(
                allowed=False,
                tier=BudgetTier.STOP_MODULE,
                module_cap=0.0,
                module_used=0.0,
                module_pct=100.0,
                global_available_after_reserve=0.0,
                reason=f"Servico '{service}' ausente na configuracao de orcamento.",
            )

        # Limite por execucao (para APIs publicas sem cota mensal declarada)
        if svc.get("quota_type") == "per_run_cap":
            cap = float(svc["max_units_per_run"])
            used = float(self.ledger["services"].get(service, {}).get("current_run_used", 0.0))
            avail = max(0.0, cap - used)
        else:
            cap, avail = self.compute_effective_module_cap(service)
            used = float(self.ledger["services"].get(service, {}).get("monthly_module_used", 0.0))

        if cap <= 0.0:
            return BudgetDecision(
                allowed=False,
                tier=BudgetTier.STOP_MODULE,
                module_cap=0.0,
                module_used=used,
                module_pct=100.0,
                global_available_after_reserve=avail,
                reason=f"Saldo disponivel zerado apos reserva global e prioridade dos concursos em '{service}'.",
            )

        projected_used = used + float(estimated_units)
        pct = (used / cap) * 100.0
        projected_pct = (projected_used / cap) * 100.0

        if used >= cap or projected_used > cap:
            return BudgetDecision(
                allowed=False,
                tier=BudgetTier.STOP_MODULE,
                module_cap=cap,
                module_used=used,
                module_pct=round(min(999.0, max(pct, projected_pct)), 2),
                global_available_after_reserve=max(0.0, round(avail - used, 6)),
                reason=f"Teto de 100% atingido para o modulo em '{service}'. Somente este modulo foi interrompido.",
            )
        if pct >= 85.0:
            return BudgetDecision(
                allowed=True,
                tier=BudgetTier.CRITICAL_ONLY,
                module_cap=cap,
                module_used=used,
                module_pct=round(pct, 2),
                global_available_after_reserve=round(avail - used, 6),
                reason=f"Faixa de 85% em '{service}': priorizar apenas prazos criticos, alteracoes e fontes principais.",
            )
        if pct >= 70.0:
            return BudgetDecision(
                allowed=True,
                tier=BudgetTier.REDUCE_LOW_PRIO,
                module_cap=cap,
                module_used=used,
                module_pct=round(pct, 2),
                global_available_after_reserve=round(avail - used, 6),
                reason=f"Faixa de 70% em '{service}': reduzir buscas redundantes e aprofundamentos de baixa prioridade.",
            )
        return BudgetDecision(
            allowed=True,
            tier=BudgetTier.NORMAL,
            module_cap=cap,
            module_used=used,
            module_pct=round(pct, 2),
            global_available_after_reserve=round(avail - used, 6),
            reason="Dentro do orcamento.",
        )

    def reset_run_counters(self) -> None:
        for entry in self.ledger.get("services", {}).values():
            entry["current_run_used"] = 0.0

    def record_usage(self, service: str, units: float, bytes_count: int = 0) -> None:
        entry = self.ledger["services"].setdefault(
            service,
            {
                "monthly_module_used": 0.0,
                "current_run_used": 0.0,
                "total_bytes": 0,
                "last_updated_at": None,
            },
        )
        entry["monthly_module_used"] = round(float(entry["monthly_module_used"]) + float(units), 6)
        entry["current_run_used"] = round(float(entry["current_run_used"]) + float(units), 6)
        entry["total_bytes"] = int(entry["total_bytes"]) + int(bytes_count)
        entry["last_updated_at"] = datetime.now(BRT).isoformat()
