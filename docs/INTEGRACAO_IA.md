# Documentacao da Integracao com a IA (Interface Estruturada)

O coletor autonomo no GitHub Actions gera 9 arquivos estruturados na pasta `reports/` da branch `state`:

1. `latest_report.json` (resumo completo nas secoes A a I)
2. `latest_report.md` (versao pronta para leitura imediata)
3. `new_opportunities.json` (apenas novidades efetivas desde a ultima execucao)
4. `monitored_contests.json` (TRF3 Oficial de Justica, PCPE Delegado e futuros inscritos)
5. `upcoming_deadlines.json` (prazos ordenados por urgencia com marcadores D-15, D-7, D-3, D-1, D-0)
6. `coverage_status.json` (matriz de fontes e cobertura territorial da Bahia)
7. `failed_sources.json` (falhas nao recuperadas)
8. `weekly_audit.json` (auditoria semanal e TRFs)
9. `execution_status.json` (horario real de inicio, termino e status da coleta)

A tarefa agendada diaria da IA (08h00 America/Bahia) consulta exclusivamente esses arquivos ja processados, evitando repetir a coleta pesada e preservando a franquia da IA. Caso nao consiga acessar o repositorio privado, a tarefa esta instruida a jamais inventar relatorio e a reportar exatamente a falha de autenticacao ou conector.
