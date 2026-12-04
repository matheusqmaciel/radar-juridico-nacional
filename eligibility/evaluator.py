from typing import Dict, Tuple
from parsers.text_normalizer import normalize_text


def evaluate_eligibility(opp: Dict) -> Tuple[str, str]:
    role = normalize_text(opp.get("role", ""))
    req = normalize_text(opp.get("requirements", ""))
    is_teaching = bool(opp.get("is_teaching", False))

    if not req:
        return (
            "Elegibilidade nao confirmada",
            "Requisitos literais do edital ainda nao extraidos. Pendente de leitura integral do edital.",
        )

    if is_teaching:
        if "doutorado" in req and "mestrado" not in req and "especializacao" not in req and "graduacao" not in req:
            return (
                "Inelegivel",
                "Edital exige exclusivamente titulo de Doutor e o perfil possui dois mestrados concluidos (UFBA e FLACSO).",
            )
        if "mestrado em direito" in req and not any(x in req for x in ["correlata", "afim", "afins", "interdisciplinar", "politicas publicas", "saude"]):
            return (
                "Elegibilidade condicionada",
                "Edital menciona mestrado em Direito. Necessario confirmar aceitacao dos mestrados interdisciplinares (UFBA Saude, Ambiente e Trabalho e FLACSO Estado, Governo e Politicas Publicas).",
            )
        if any(x in req for x in ["correlata", "afim", "afins", "interdisciplinar", "politicas publicas", "graduacao em direito", "especializacao"]):
            return (
                "Provavelmente elegivel",
                "Edital admite graduacao em Direito, especializacao ou mestrado em area correlata/interdisciplinar, compativel com a formacao do candidato.",
            )
        return (
            "Elegibilidade condicionada",
            "Necessario conferir anexos do edital docente quanto a area de titulacao, regime de dedicacao exclusiva e compatibilidade com a advocacia.",
        )

    # Carreiras juridicas e gerais
    if "bacharel em direito" in req or "graduacao em direito" in req or "nivel superior em direito" in req:
        if "3 anos de atividade juridica" in req or "tres anos de atividade juridica" in req:
            return (
                "Provavelmente elegivel",
                "Bacharel em Direito desde 2017 com OAB ativa e experiencia em advocacia. Confirmar contagem literal dos 3 anos de atividade juridica conforme resolucao do certame.",
            )
        return (
            "Elegivel",
            "Requisitos literais atendidos (Bacharel em Direito desde 2017, inscricao regular na OAB e experiencia em advocacia).",
        )

    if "qualquer area" in req or "nivel superior em qualquer" in req:
        return (
            "Elegivel",
            "Cargo exige nivel superior em qualquer area, atendido pela graduacao em Direito (2017).",
        )

    if any(excl in req for excl in ["medicina", "engenharia civil", "enfermagem", "odontologia", "arquitetura"]) and "direito" not in req:
        return (
            "Inelegivel",
            "Cargo exige formacao especifica em area diversa do Direito.",
        )

    return (
        "Elegibilidade condicionada",
        "Redacao dos requisitos exige conferencia literal no edital completo e seus anexos.",
    )
