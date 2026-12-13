"""Filtros semanticos de escopo juridico PJ e regra permanente de presenca fisica."""
from __future__ import annotations

import re
from typing import Optional

from .exclusions import normalize_text
from .models import OpportunityCategory, PresenceStatus

# Sinais positivos de contratacao juridica ou consultoria especializada
LEGAL_SCOPE_KEYWORDS = [
    "escritorio de advocacia",
    "escritorios de advocacia",
    "sociedade de advogados",
    "sociedades de advogados",
    "servicos advocaticios",
    "servico advocaticio",
    "servicos juridicos",
    "servico juridico",
    "assessoria juridica",
    "consultoria juridica",
    "assessoria e consultoria juridica",
    "consultoria e assessoria juridica",
    "patrocinio judicial",
    "patrocinio administrativo",
    "pareceres juridicos",
    "parecer juridico",
    "treinamento juridico",
    "recuperacao judicial",
    "recuperacao extrajudicial",
    "arbitragem e mediacao",
    "contencioso tributario",
    "contencioso trabalhista",
    "contencioso civel",
    "consultoria tributaria",
    "juridico-tributaria",
    "compliance e integridade",
    "programa de integridade",
    "lgpd",
    "protecao de dados",
    "reestruturacao societaria",
    "due diligence juridica",
    "defesa em processos administrativos",
    "sustentacao oral",
    "cobranca judicial",
    "cobranca extrajudicial",
    "auditoria juridica",
    "regularizacao fundiaria",
    "reurb",
    "licitacoes e contratos",
    "contratacao de advogado",
    "contratacao de advogados",
    "credenciamento de advogados",
    "siga/tcm",
]

# Evita palavras negativas cegas: 'concurso' so descarta se for provimento de cargo sem consultoria
EMPLOYMENT_EXCLUSION_PATTERNS = [
    r"\bvaga de emprego\b",
    r"\bclt\b.*\badvogado\b",
    r"\badvogado (junior|pleno|senior)\b",
    r"\bestagiari[oa] de direito\b",
    r"\bprograma de estagio\b",
    r"\bprograma de trainee\b",
    r"\bprocesso seletivo simplificado para contratacao temporaria de servidor\b",
    r"\bingresso como socio\b",
    r"\bassociacao profissional de advogado\b",
]

CONTEST_ROLE_PATTERNS = [
    r"\bconcurso publico para provimento de cargos\b",
    r"\bprovimento de cargo(s)? efetivo(s)?\b",
    r"\bedital de abertura de concurso publico\b",
]

CONSULTING_FOR_CONTEST_PATTERNS = [
    r"\bconsultoria juridica para (planejamento|organizacao|elaboracao|acompanhamento) de concurso\b",
    r"\bassessoria juridica (ao|no|para) concurso\b",
]

COURSE_EVENT_PATTERNS = [
    r"\binscric(ao|oes) (no|em) curso\b",
    r"\bparticipacao de servidor(es)? em (curso|congresso|seminario|simposio|workshop|forum)\b",
    r"\bpagamento de taxa de inscricao em (curso|evento)\b",
]

PF_EXCLUSIVE_PATTERNS = [
    r"\bexclusiv(a|o|amente) (para )?pessoa fisica\b",
    r"\badvogado dativo\b",
    r"\bprofissional autonomo pessoa fisica\b",
    r"\bsomente pessoas fisicas\b",
]

PJ_EXPLICIT_PATTERNS = [
    r"\bpessoa juridica\b",
    r"\bsociedade(s)? de advogados\b",
    r"\bsociedade unipessoal de advocacia\b",
    r"\bsociedade individual de advocacia\b",
    r"\bescritorio(s)? de advocacia\b",
    r"\bempresa especializada\b",
    r"\bconsorcio\b",
    r"\bcnpj\b",
]

CLOSED_CONTRACT_SIGNALS = [
    "adjudicada",
    "adjudicado",
    "homologada",
    "homologado",
    "contrato assinado",
    "contrato original",
    "extrato de contrato",
    "encerrada",
    "revogada",
    "anulada",
    "cancelada",
    "fracassada",
    "deserta",
]

INEXIG_CLOSED_SIGNALS = [
    "termo de ratificacao",
    "ratificacao de inexigibilidade",
    "autorizacao de inexigibilidade",
    "fornecedor escolhido",
    "contratada:",
]

# Padroes de presenca fisica (Secao 7)
LOCAL_BASE_PATTERNS = [
    r"\bsede (ou filial )?(propria )?(local|no municipio|na capital|no estado)\b",
    r"\bmanter (filial|escritorio local|posto de atendimento|posto local|base operacional)\b",
    r"\bequipe residente\b",
    r"\bdisponibilidade presencial diaria\b",
]

# Teto de visitas eventuais ("ate N visitas por ano, quando solicitadas") NAO e frequencia minima
EVENTUAL_CAP_PATTERNS = [
    r"\bate \d+ (\([a-z ]+\) )?visitas? (presenciais? )?(por ano|anuais?)\b",
    r"\bnao superior a \d+ (\([a-z ]+\) )?visitas? (presenciais? )?por ano\b",
    r"\bvisitas? (presenciais? )?(em quantidade )?nao superior a \d+ (\([a-z ]+\) )?(por ano|anuais?)\b",
    r"\bvisitas? (presenciais? )?(apenas )?eventuais?\b",
    r"\bquando solicitad(a|as|o|os) formalmente\b.*\bnao superior a \d+\b",
    r"\bmediante solicitacao formal\b.*\bconforme (a )?necessidade\b",
]

PERIODIC_MANDATORY_PATTERNS = [
    r"\bvisitas? (presenciais? )?(semanais?|quinzenais?|mensais?) obrigatori(a|as)\b",
    r"\bcomparecimento presencial (semanal|quinzenal|mensal|diario|recorrente)\b",
    r"\bminimo de \d+ (\([a-z ]+\) )?(visitas?|dias?|horas?) presenciais? por (semana|quinzena|mes)\b",
    r"\b\d+ (\([a-z ]+\) )?horas? presenciais? (semanais?|quinzenais?|mensais?)\b",
    r"\bplant(ao|oes) presencia(l|is)\b",
    r"\bregime hibrido com .* presencial (semanal|quinzenal|mensal|obrigatori)\b",
    r"\bcomparecimento recorrente em dias a combinar\b",
    r"\bpresenca fisica (semanal|quinzenal|mensal|diaria)\b",
    r"\b\d+ vezes? por semana na sede\b",
    r"\b(uma|\d+) visitas? (presencia(l|is) )?obrigatori(a|as) por (semana|quinzena|mes)\b",
]

AMBIGUOUS_ADMIN_DISCRETION_PATTERNS = [
    r"reunioes? (periodicas? )?.*(presencial(mente)? ou (por )?(videoconferencia|virtua(l|is)|remot(a|amente))).*(criterio|conveniencia|entender necessario|definicao) da administracao",
    r"reunioes? presenciais? ou virtuais? poderao ser marcadas.*sempre que .* entender necessario",
    r"podendo ser realizadas? presencialmente ou por videoconferencia.*conveniencia da administracao",
    r"frequencia minima (semanal|quinzenal|mensal).*presencialmente ou por videoconferencia",
]

REMOTE_CONFIRMED_PATTERNS = [
    r"\bexclusivamente remot(a|o)\b",
    r"\b100% remot(a|o)\b",
    r"\bintegralmente (a distancia|remot(a|o))\b",
    r"\bexecucao (totalmente )?remota\b",
]


QUALIFIED_INTELLECTUAL_TERMS = [
    "notoria especializacao",
    "servicos tecnicos especializados de natureza intelectual",
]
LEGAL_CONTEXT_RE = re.compile(
    r"\b(juridic[oa]s?|advocaci[oa]?|advogad[oa]s?|tributari[oa]s?|licitac(?:ao|oes)|"
    r"compliance|reurb|arbitrag(?:em|ens)|mediac(?:ao|oes)|parecer(?:es)?|"
    r"contencios[oa]s?|procuradori[ao]s?|procurador(?:es|a|as)?)\b"
)

def match_legal_terms(objeto: str, info_complementar: str = "") -> list[str]:
    text = normalize_text(f"{objeto} {info_complementar}")
    hits: list[str] = []
    for kw in LEGAL_SCOPE_KEYWORDS:
        if kw in text:
            hits.append(kw)
    text_no_pj = re.sub(r"\bpessoas? juridicas?\b", " ", text)
    if LEGAL_CONTEXT_RE.search(text_no_pj):
        for q in QUALIFIED_INTELLECTUAL_TERMS:
            if q in text and q not in hits:
                hits.append(q)
    if "siga" in re.findall(r"\bsiga\b", text) and ("tcm" in text or "assessoria" in text) and "siga/tcm" not in hits:
        hits.append("siga/tcm")
    return hits


def classify_pj_scope(objeto: str, contexto: str = "") -> tuple[bool, Optional[bool], str]:
    """Retorna (entra_no_radar, admite_pj, motivo).

    Nao aplica palavras negativas cegas sobre 'concurso' nem 'sociedade de advogados'.
    """
    text = normalize_text(f"{objeto} {contexto}")
    for pat in EMPLOYMENT_EXCLUSION_PATTERNS:
        if re.search(pat, text):
            return False, False, "Excluido: emprego, estagio, trainee ou associacao profissional."

    is_contest = any(re.search(p, text) for p in CONTEST_ROLE_PATTERNS)
    is_contest_consulting = any(re.search(p, text) for p in CONSULTING_FOR_CONTEST_PATTERNS)
    if is_contest and not is_contest_consulting:
        return False, False, "Excluido: concurso para provimento de cargos."

    if any(re.search(p, text) for p in COURSE_EVENT_PATTERNS):
        if "ministrar curso" not in text and "treinamento juridico" not in text:
            return False, None, "Excluido: inscricao de servidores em curso ou evento."

    if any(re.search(p, text) for p in PF_EXCLUSIVE_PATTERNS):
        if not any(re.search(p, text) for p in PJ_EXPLICIT_PATTERNS):
            return False, False, "Excluido: contratacao exclusiva de pessoa fisica/autonomo."

    has_pj = any(re.search(p, text) for p in PJ_EXPLICIT_PATTERNS)
    mentions_generic_lawyer = bool(re.search(r"\bcontratacao de advogado(s)?\b", text))
    if mentions_generic_lawyer and not has_pj:
        return False, None, "Descartado na triagem: menciona 'contratacao de advogado' sem confirmar admissao de PJ."

    terms = match_legal_terms(objeto, contexto)
    if not terms and not is_contest_consulting:
        return False, has_pj or None, "Fora do escopo juridico/consultoria especializada."

    if has_pj:
        return True, True, "Objeto juridico/consultoria com admissao de pessoa jurídica identificada."
    return True, None, "Objeto juridico/consultoria, confirmar admissao expressa de PJ no edital."


def evaluate_physical_presence(text: str) -> tuple[PresenceStatus, bool, str]:
    """Avalia filtro permanente de presenca fisica.

    Retorna (PresenceStatus, recomendada_permitida, justificativa).
    """
    t = normalize_text(text)
    if not t:
        return (
            PresenceStatus.PENDING_CONFIRMATION,
            False,
            "Texto de condicoes de execucao nao analisado. Confirmar regime presencial/remoto no TR.",
        )

    for pat in LOCAL_BASE_PATTERNS:
        if re.search(pat, t):
            return (
                PresenceStatus.BLOCKED_LOCAL_BASE,
                False,
                "Exige sede, filial, posto local, equipe residente ou disponibilidade presencial diaria.",
            )

    # Verifica primeiro redacao ambigua a criterio da Administracao (pendente, nunca remoto garantido)
    for pat in AMBIGUOUS_ADMIN_DISCRETION_PATTERNS:
        if re.search(pat, t):
            return (
                PresenceStatus.PENDING_CONFIRMATION,
                False,
                "Permite reunioes presenciais ou virtuais a criterio da Administracao, sem garantir formato remoto.",
            )

    # Verifica presenca periodica obrigatoria explicita
    for pat in PERIODIC_MANDATORY_PATTERNS:
        if re.search(pat, t):
            return (
                PresenceStatus.BLOCKED_PERIODIC_PRESENCE,
                False,
                "Exige presenca fisica periodica obrigatoria (visitas/horas/plantoes recorrentes).",
            )

    # Diferencia teto anual eventual de frequencia minima obrigatoria
    for pat in EVENTUAL_CAP_PATTERNS:
        if re.search(pat, t):
            return (
                PresenceStatus.REMOTE_WITH_EVENTUAL_CAP,
                True,
                "Execucao remota com comparecimentos eventuais ou teto de visitas quando solicitadas, sem frequencia minima obrigatoria.",
            )

    for pat in REMOTE_CONFIRMED_PATTERNS:
        if re.search(pat, t):
            return (
                PresenceStatus.REMOTE_CONFIRMED,
                True,
                "Execucao remota confirmada no texto examinado.",
            )

    if "remota" in t or "remoto" in t or "videoconferencia" in t:
        return (
            PresenceStatus.PENDING_CONFIRMATION,
            False,
            "Menciona execucao remota ou videoconferencia, mas exige leitura integral do TR para descartar obrigacao presencial.",
        )

    return (
        PresenceStatus.PENDING_CONFIRMATION,
        False,
        "Sem clausula conclusiva sobre presenca fisica no trecho analisado.",
    )


def classify_lifecycle_category(
    *,
    modalidade: str,
    situacao: str = "",
    has_signed_contract: bool = False,
    is_expiring_contract: bool = False,
    is_pmi_or_future: bool = False,
    is_suspended: bool = False,
    is_unvalidated_lead: bool = False,
    context_text: str = "",
) -> OpportunityCategory:
    """Garante que contrato assinado ou vencimento de contrato nunca vire oportunidade aberta."""
    if has_signed_contract or is_expiring_contract:
        return OpportunityCategory.MARKET_INTELLIGENCE
    sit_norm = normalize_text(f"{situacao} {context_text}")
    if any(sig in sit_norm for sig in CLOSED_CONTRACT_SIGNALS):
        return OpportunityCategory.MARKET_INTELLIGENCE
    if is_suspended or "adiado sine die" in sit_norm or "suspens" in sit_norm:
        return OpportunityCategory.SUSPENDED_MONITORING
    mod_norm = normalize_text(modalidade)
    if "inexigibilidade" in mod_norm:
        # Inexigibilidade publicada sem chamamento/participacao aberta vai para inteligencia de mercado
        if "credenciamento" not in mod_norm and "chamamento" not in sit_norm:
            return OpportunityCategory.MARKET_INTELLIGENCE
    if is_pmi_or_future or "pmi" in mod_norm or "manifestacao de interesse" in sit_norm:
        return OpportunityCategory.FUTURE_DEMAND
    if is_unvalidated_lead:
        return OpportunityCategory.UNVALIDATED_LEAD
    return OpportunityCategory.OPEN
