from typing import Any, Dict, List, Tuple
from parsers.text_normalizer import normalize_text


def check_exclusion(opp: Dict[str, Any], exclusions: List[Dict[str, Any]]) -> Tuple[bool, str]:
    norm_inst = normalize_text(opp.get("institution", ""))
    norm_role = normalize_text(opp.get("role", ""))
    norm_edital = normalize_text(str(opp.get("edital_number") or ""))
    edital_year = opp.get("edital_year")
    temporal = normalize_text(opp.get("temporal_status", ""))

    for exc in exclusions:
        if not exc.get("active", True):
            continue
        scope = exc.get("scope")
        exc_career = normalize_text(exc.get("career") or "")
        exc_inst = normalize_text(exc.get("institution") or "")
        exc_edital = normalize_text(exc.get("edital_number") or "")
        exc_year = exc.get("edital_year")

        # Carreira desativada permanentemente (ex: CACD)
        if scope == "career" and exc_career:
            if exc_career in norm_role or "diplomata" in norm_role or "cacd" in norm_inst:
                return (True, exc["reason"])

        # Concurso especifico excluido (nunca exclui futuros editais da instituicao)
        if scope == "specific_contest":
            if exc_inst and exc_inst in norm_inst:
                if exc_edital and exc_edital not in ("pendente_confirmacao", "suspenso_judicialmente"):
                    if exc_edital in norm_edital:
                        return (True, exc["reason"])
                elif exc_edital == "suspenso_judicialmente" and "suspenso" in temporal and (not exc_career or exc_career in norm_role):
                    return (True, exc["reason"])
                elif exc_career and exc_career in norm_role and exc_year and edital_year == exc_year:
                    return (True, exc["reason"])
    return (False, "")
