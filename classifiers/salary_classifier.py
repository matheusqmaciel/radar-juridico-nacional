from typing import Dict, Optional, Tuple
from parsers.text_normalizer import normalize_text

GROUP_A_KEYWORDS = [
    "juiz", "magistrat", "procurador", "promotor", "defensor publico",
    "advogado da uniao", "advogado publico", "delegado", "oficial de justica",
    "analista judiciario", "tecnico judiciario", "assessor juridico",
    "consultor juridico", "professor", "docente", "magisterio", "direito",
]


def classify_salary(
    role: str,
    uf: Optional[str],
    initial_salary_brl: Optional[float],
    is_teaching: bool = False,
    floor_brl: float = 20000.00,
    is_end_of_career_only: bool = False,
) -> Tuple[str, bool, str]:
    norm_role = normalize_text(role)
    is_group_a = is_teaching or any(k in norm_role for k in GROUP_A_KEYWORDS)

    if is_group_a:
        return ("Grupo A", True, "Carreira juridica, concurso-meio juridico, procuradoria municipal ou docencia juridica (sem piso remuneratorio)")

    if (uf or "").upper() == "BA":
        return ("Grupo C", True, "Excecao territorial da Bahia (piso de R$ 20.000,00 nao aplicado automaticamente)")

    if is_end_of_career_only:
        return ("Grupo B", False, "Apenas remuneracao de final de carreira informada (proibido usar topo de carreira para inclusao)")

    if initial_salary_brl is None:
        return ("Grupo B", True, "Remuneracao inicial nao confirmada (registrada pendencia para verificacao legislativa)")

    if initial_salary_brl >= floor_brl:
        return ("Grupo B", True, f"Carreira nacional residual com remuneracao inicial de R$ {initial_salary_brl:,.2f} (atende piso de R$ 20.000,00)")

    return ("Grupo B", False, f"Carreira nacional residual abaixo do piso remuneratorio de R$ 20.000,00 (inicial R$ {initial_salary_brl:,.2f})")
