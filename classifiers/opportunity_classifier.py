from typing import Dict
from parsers.text_normalizer import normalize_text
from classifiers.salary_classifier import classify_salary
from eligibility.evaluator import evaluate_eligibility

PRIORITY_MAX_INSTITUTIONS = [
    "trf1", "trf2", "trf3", "trf4", "trf5", "trf6",
    "mpf", "ministerio publico federal", "enam", "enfam",
]

PRIORITY_HIGH_INSTITUTIONS = [
    "agu", "enap", "pge-ba", "pge ba", "mpba", "mp-ba", "tjba", "tj-ba", "prf",
    "ufba", "uneb", "ufrb", "uesc", "uefs", "uesb", "ufob", "ufsb", "univasf", "ifba",
]


def classify_opportunity(opp: Dict) -> Dict:
    result = dict(opp)
    norm_inst = normalize_text(opp.get("institution", ""))
    norm_role = normalize_text(opp.get("role", ""))
    uf = (opp.get("uf") or "").upper()
    is_teaching = bool(opp.get("is_teaching", False)) or any(k in norm_role for k in ["professor", "docente", "magisterio"])
    is_bahia = bool(opp.get("is_bahia", False)) or uf == "BA" or "bahia" in norm_inst

    result["is_teaching"] = is_teaching
    result["is_bahia"] = is_bahia

    # 1. Prioridade profissional
    if any(k in norm_inst for k in PRIORITY_MAX_INSTITUTIONS) or "juiz federal" in norm_role or "procurador da republica" in norm_role:
        priority = "Prioridade maxima"
    elif any(k in norm_inst for k in PRIORITY_HIGH_INSTITUTIONS) or any(k in norm_role for k in ["juiz", "promotor", "procurador", "defensor publico", "delegado"]):
        priority = "Prioridade alta"
    elif is_teaching or is_bahia or any(k in norm_role for k in ["oficial de justica", "analista judiciario"]):
        priority = "Prioridade intermediaria"
    else:
        priority = "Oportunidade complementar"
    result["priority_level"] = priority

    # 2. Filtro remuneratorio e de vagas
    sal_group, passes_salary, sal_reason = classify_salary(
        role=opp.get("role", ""),
        uf=uf,
        initial_salary_brl=opp.get("salary_initial_brl"),
        is_teaching=is_teaching,
        is_end_of_career_only=bool(opp.get("is_end_of_career_only", False)),
        institution=opp.get("institution", ""),
        scope=opp.get("scope"),
        immediate_vacancies=opp.get("immediate_vacancies"),
        is_bahia=is_bahia,
        is_enrolled=bool(opp.get("is_enrolled", False)),
    )
    result["salary_group"] = sal_group
    result["passes_salary_filter"] = passes_salary
    result["salary_filter_reason"] = sal_reason

    # 3. Elegibilidade
    elig_status, elig_reason = evaluate_eligibility(result)
    result["eligibility_status"] = elig_status
    result["eligibility_reason"] = elig_reason

    # 4. Confiabilidade
    source_type = opp.get("source_type", "")
    if source_type in ("oficial_primaria", "banca_oficial"):
        result.setdefault("reliability_status", "Confirmado por fonte oficial")
    else:
        result.setdefault("reliability_status", "Informacao secundaria aguardando confirmacao")

    return result
    "trf1", "trf2", "trf3", "trf4", "trf5", "trf6",
    "mpf", "ministerio publico federal", "enam", "enfam",
]

PRIORITY_HIGH_INSTITUTIONS = [
    "agu", "enap", "pge-ba", "pge ba", "mpba", "mp-ba", "tjba", "tj-ba", "prf",
    "ufba", "uneb", "ufrb", "uesc", "uefs", "uesb", "ufob", "ufsb", "univasf", "ifba",
]


def classify_opportunity(opp: Dict) -> Dict:
    result = dict(opp)
    norm_inst = normalize_text(opp.get("institution", ""))
    norm_role = normalize_text(opp.get("role", ""))
    uf = (opp.get("uf") or "").upper()
    is_teaching = bool(opp.get("is_teaching", False)) or any(k in norm_role for k in ["professor", "docente", "magisterio"])
    is_bahia = bool(opp.get("is_bahia", False)) or uf == "BA" or "bahia" in norm_inst

    result["is_teaching"] = is_teaching
    result["is_bahia"] = is_bahia

    # 1. Prioridade profissional
    if any(k in norm_inst for k in PRIORITY_MAX_INSTITUTIONS) or "juiz federal" in norm_role or "procurador da republica" in norm_role:
        priority = "Prioridade maxima"
    elif any(k in norm_inst for k in PRIORITY_HIGH_INSTITUTIONS) or any(k in norm_role for k in ["juiz", "promotor", "procurador", "defensor publico", "delegado"]):
        priority = "Prioridade alta"
    elif is_teaching or is_bahia or any(k in norm_role for k in ["oficial de justica", "analista judiciario"]):
        priority = "Prioridade intermediaria"
    else:
        priority = "Oportunidade complementar"
    result["priority_level"] = priority

    # 2. Filtro remuneratorio
    sal_group, passes_salary, sal_reason = classify_salary(
        role=opp.get("role", ""),
        uf=uf,
        initial_salary_brl=opp.get("salary_initial_brl"),
        is_teaching=is_teaching,
        is_end_of_career_only=bool(opp.get("is_end_of_career_only", False)), 
        ,
    )
    result["salary_group"] = sal_group
    result["passes_salary_filter"] = passes_salary
    result["salary_filter_reason"] = sal_reason

    # 3. Elegibilidade
    elig_status, elig_reason = evaluate_eligibility(result)
    result["eligibility_status"] = elig_status
    result["eligibility_reason"] = elig_reason

    # 4. Confiabilidade
    source_type = opp.get("source_type", "")
    if source_type in ("oficial_primaria", "banca_oficial"):
        result.setdefault("reliability_status", "Confirmado por fonte oficial")
    else:
        result.setdefault("reliability_status", "Informacao secundaria aguardando confirmacao")

    return result
