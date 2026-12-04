# Manual de Instalacao e Implantacao Definitiva

## Passo 1. Extrair o backup ZIP e criar o repositorio privado no GitHub

1. Extraia o arquivo `radar-juridico-brasil.zip` em uma pasta local no seu computador.
2. Acesse `https://github.com/new`, informe o nome `radar-juridico-brasil` e marque obrigatoriamente a opcao **Private**.
3. No terminal, dentro da pasta extraida, execute:

```bash
bash scripts/init_repo.sh
git remote add origin https://github.com/SEU_USUARIO/radar-juridico-brasil.git
git push -u origin main
```

## Passo 2. Habilitar permissao de escrita dos workflows

1. No repositorio no GitHub, acesse **Settings**, depois **Actions**, depois **General**.
2. Em **Workflow permissions**, selecione **Read and write permissions** e clique em **Save**.

## Passo 3. Primeira execucao manual e sincronizacao dos 417 municipios da Bahia

1. Acesse a aba **Actions** do repositorio.
2. Execute o workflow **Auditoria Semanal, IBGE Bahia e Recuperacao** clicando em **Run workflow**. Isso sincronizara automaticamente os 417 municipios oficiais da Bahia via API do IBGE, rodara a coleta online completa e criara a branch `state` com `data/radar.db` e os 9 arquivos de `reports/`.
3. A partir desse momento, o workflow **Radar Diario** executara autonomamente todos os dias as 09h00 UTC (06h00 de Salvador), garantindo os resultados prontos antes das 08h00, sem computador ligado e sem sessao aberta de IA.
