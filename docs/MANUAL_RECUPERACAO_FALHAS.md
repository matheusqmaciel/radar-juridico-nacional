# Manual de Recuperacao de Falhas

1. **Falha temporaria de uma fonte**: Registrada automaticamente em `source_failures` e exposta em `reports/failed_sources.json`. Na execucao seguinte com sucesso, a falha e marcada como recuperada (`recovered = 1`).
2. **Interrupcao por varios dias**: A funcao `compute_recovery_window` detecta automaticamente a distancia desde a ultima execucao `completed` e expande a janela retroativa (minimo 14 dias ou `lacuna + 2 dias`).
3. **Execucao manual de recuperacao**: No GitHub, abra **Actions**, selecione **Recuperacao Manual e Testes**, clique em **Run workflow** e escolha `online`.
4. **Corrupcao do SQLite**: Restaure o arquivo mais recente da pasta `data/backups/` ou um commit anterior da branch `state`.
