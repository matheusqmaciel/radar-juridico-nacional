# Manual de Manutencao

- **Cadastrar novo concurso monitorado (P0)**: Edite apenas `config/monitored_contests.yaml` adicionando o novo bloco de concurso e faca commit na branch `main`. Nenhuma alteracao de codigo Python e necessaria.
- **Adicionar ou reverter exclusao**: Edite `config/exclusions.yaml` alterando `active: false` ou incluindo novo item com escopo `specific_contest` (nunca `institution`, para nao bloquear futuros editais).
- **Adicionar nova banca ou fonte**: Inclua o registro em `config/bancas.yaml` e `config/sources.yaml`.
- **Auditoria semanal**: Todo domingo o workflow `weekly_audit.yml` executa backup verificado (`PRAGMA integrity_check`), compactacao (`VACUUM`), sincronizacao IBGE e geracao de `reports/weekly_audit.json`.
