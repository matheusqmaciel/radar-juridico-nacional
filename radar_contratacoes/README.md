# Radar de Contratacoes Juridicas (PJ), Modulo Isolado v1.0.0

Modulo independente, aditivo e reversivel projetado para ser copiado na raiz do repositorio `matheusqmaciel/radar-juridico-nacional` sem alterar, renomear, apagar ou competir com nenhum arquivo, cache, secret ou job do monitoramento de concursos.

## Caracteristicas principais

- Zero dependencias externas obrigatorias (Python 3.11 biblioteca padrao).
- Zero uso de Firecrawl, proxies, APIs pagas, IA cobrada por token ou bypass de bloqueios.
- Diretorio, estado (`state/`), configuracoes (`config/`), relatorios (`reports/`) e grupo de concorrencia no GitHub Actions (`radar-contratacoes-pj-only`) totalmente isolados.
- Workflow publicado com `workflow_dispatch` manual apenas. O gatilho `schedule` permanece comentado ate confirmacao manual de saldo disponivel em GitHub Settings, Billing.
- Orçamento compartilhado com teto inicial de 5% da franquia mensal gratuita, reserva global minima de 30% e degraus automaticos em 70%, 85% e 100%, verificado antes de cada lote.
- Nove estados explicitos de coleta e falha (ausencia de resultado nunca se confunde com HTTP 403, 429, 503 ou pagina vazia incompleta).
- Inventario oficial IBGE Censo 2022 (Tabela 4714, 5.570 municipios classificados em Tier 1, Tier 2 A/B e Tier 3 em 13 blocos nacionais, com ES excluido).

## Instalacao aditiva no repositorio local

1. Extraia este pacote na raiz do repositorio `radar-juridico-nacional`, mantendo as pastas `radar_contratacoes/` e `.github/workflows/radar_contratacoes.yml`.
2. Verifique com `git status` que nenhum arquivo dos concursos foi modificado.
3. Rode os testes: `python3 -m unittest discover -s radar_contratacoes/tests -v`.
4. Rode uma validacao sem rede: `python3 -m radar_contratacoes.runner --mode dry-run`.
5. Rode uma coleta economica manual: `python3 -m radar_contratacoes.runner --mode limited-run --max-slices 6 --max-pages 1 --delay 1.8`.
6. Para ativar o agendamento automatico no futuro, confira o saldo real mensal em GitHub Settings, Billing, atualize `shared_quota_verified: true`, `recurring_enabled: true` e os valores de `other_routines_used` / `other_routines_projected_until_reset` em `radar_contratacoes/config/budget_config.json`, e descomente o bloco `schedule` em `.github/workflows/radar_contratacoes.yml`.

## Reversao completa

Para remover sem efeito colateral nos concursos, apague apenas a pasta `radar_contratacoes/` e o arquivo `.github/workflows/radar_contratacoes.yml`.
