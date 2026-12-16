from typing import Optional, Tuple
from parsers.text_normalizer import normalize_text

GROUP_A_KEYWORDS = [
    "juiz", "magistrat", "procurador", "promotor", "defensor publico",
    "advogado da uniao", "advogado publico", "delegado", "oficial de justica",
    "analista judiciario", "tecnico judiciario", "assessor juridico",
    "consultor juridico", "professor", "docente", "magisterio", "direito",
]

MUNICIPAL_KEYWORDS = [
    "municipal", "prefeitura", "municipio", "camara municipal",
    "procurador do municipio", "procuradoria do municipio",
    "advogado do municipio", "autarquia municipal",
]

UNRESTRICTED_SCOPES = {"regional", "estadual", "distrital", "federal"}


def _is_municipal_contest(role: str, institution: str = "", scope: Optional[str] = None) -> bool:
    if scope:
        norm_scope = normalize_text(scope)
        if norm_scope in UNRESTRICTED_SCOPES:
            return False
        if "municipal" in norm_scope:
            return True
    combined = f"{normalize_text(institution)} {normalize_text(role)}"
    return any(k in combined for k in MUNICIPAL_KEYWORDS)


def classify_salary(
    role: str,
    uf: Optional[str],
    initial_salary_brl: Optional[float],
    is_teaching: bool = False,
    floor_brl: float = 20000.00,
    is_end_of_career_only: bool = False,
    institution: str = "",
    scope: Optional[str] = None,
    immediate_vacancies: Optional[int] = None,
    is_bahia: Optional[bool] = None,
    is_enrolled: bool = False,
    municipal_min_immediate_vacancies: int = 6,
    municipal_min_salary_exclusive_brl: float = 10000.00,
) -> Tuple[str, bool, str]:
    norm_role = normalize_text(role)
    norm_inst = normalize_text(institution)
    uf_upper = (uf or "").upper()
    in_bahia = bool(is_bahia) or uf_upper == "BA" or "bahia" in norm_inst
    is_group_a = is_teaching or any(k in norm_role for k in GROUP_A_KEYWORDS)
    is_municipal = _is_municipal_contest(role=role, institution=institution, scope=scope)

    if in_bahia:
        if is_group_a:
            return ("Grupo A", True, "Concurso juridico na Bahia (estadual ou municipal, sem piso de vagas ou remuneracao)")
        return ("Grupo C", True, "Excecao territorial da Bahia (piso de R$ 20.000,00 nao aplicado automaticamente)")

    if is_municipal and is_enrolled:
        group = "Grupo A" if is_group_a else "Grupo B"
        return (group, True, "Certame municipal ja cadastrado como inscrito pelo candidato (preservado)")

    if is_municipal:
        if is_end_of_career_only:
            return (
                "Grupo A" if is_group_a else "Grupo B",
                False,
                "Concurso municipal fora da Bahia rejeitado: apenas remuneracao de final de carreira informada",
            )
        has_enough_vacancies = immediate_vacancies is not None and immediate_vacancies >= municipal_min_immediate_vacancies
        has_enough_salary = initial_salary_brl is not None and initial_salary_brl > municipal_min_salary_exclusive_brl
        if not has_enough_vacancies or not has_enough_salary:
            return (
                "Grupo A" if is_group_a else "Grupo B",
                False,
                f"Concurso municipal fora da Bahia rejeitado: exige >= {municipal_min_immediate_vacancies} vagas imediatas (sem CR) e remuneracao inicial > R$ {municipal_min_salary_exclusive_brl:,.2f}",
            )
        if is_group_a:
            return (
                "Grupo A",
                True,
                f"Concurso municipal juridico fora da Bahia aprovado ({immediate_vacancies} vagas imediatas e inicial R$ {initial_salary_brl:,.2f})",
            )
        if initial_salary_brl >= floor_brl:
            return ("Grupo B", True, f"Concurso municipal residual aprovado ({immediate_vacancies} vagas imediatas e inicial R$ {initial_salary_brl:,.2f})")
        return ("Grupo B", False, f"Concurso municipal residual abaixo do piso de R$ {floor_brl:,.2f} (inicial R$ {initial_salary_brl:,.2f})")

    if is_group_a:
        return ("Grupo A", True, "Carreira juridica de ambito regional, estadual, distrital ou federal (sem restricao de vagas ou remuneracao)")

    if is_end_of_career_only:
        return ("Grupo B", False, "Apenas remuneracao de final de carreira informada (proibido usar topo de carreira para inclusao)")

    if initial_salary_brl is None:
        return ("Grupo B", True, "Remuneracao inicial nao confirmada (registrada pendencia para verificacao legislativa)")

    if initial_salary_brl >= floor_brl:
        return ("Grupo B", True, f"Carreira nacional residual com remuneracao inicial de R$ {initial_salary_brl:,.2f} (atende piso de R$ 20.000,00)")

    return ("Grupo B", False, f"Carreira nacional residual abaixo do piso remuneratorio de R$ 20.000,00 (inicial R$ {initial_salary_brl:,.2f})")
