# Matriz Nacional de Cobertura

A matriz dinamica atualizada a cada execucao e gravada automaticamente em `reports/coverage_status.json` e na tabela `sources_registry` do SQLite `data/radar.db`.

Classificacao oficial adotada em todas as auditorias:
- `cobertura_confirmada`: coletor executado com validacao estrutural positiva.
- `cobertura_parcial`: fonte cadastrada e validada parcialmente ou coberta via agregador oficial.
- `falha_temporaria`: erro HTTP ou estrutural em recuperacao automatica.
- `falha_persistente`: 3 ou mais falhas consecutivas exigindo intervencao.
- `nao_implementada`: fonte mapeada no catalogo aguardando coletor dedicado (nunca contabilizada como coberta).
