# Guia Pedagogico da Ponte Automatica (GitHub Actions para Google Drive)

Este guia conecta o robo das 260 fontes no GitHub ao seu Google Drive em 4 passos (custo zero, sem senha pessoal e sem expiracao de login):

## Passo 1. Criar a conta de servico gratuita no Google Cloud
1. Acesse https://console.cloud.google.com/ com a mesma conta Google.
2. Crie um projeto gratuito chamado `radar-juridico-brasil` (ou selecione um existente).
3. No menu lateral, clique em **APIs e servicos > Biblioteca**, pesquise **Google Drive API** e clique em **Ativar**.
4. No menu lateral, clique em **IAM e administrador > Contas de servico** e clique em **Criar conta de servico**.
5. De o nome `radar-drive-sync`, clique em **Criar e continuar** e depois em **Concluir**.

## Passo 2. Baixar a chave JSON
1. Clique na conta de servico recem-criada (`radar-drive-sync@...iam.gserviceaccount.com`) e copie esse e-mail.
2. Abra a aba **Chaves**, clique em **Adicionar chave > Criar nova chave > JSON** e clique em **Criar**. Um arquivo `.json` sera baixado no seu computador.

## Passo 3. Compartilhar a pasta do Google Drive com o robo
1. Abra no seu Google Drive a pasta **Radar Juridico Brasil - Relatorios** (ja criada automaticamente para voce).
2. Clique em **Compartilhar**, cole o e-mail da conta de servico (`radar-drive-sync@...iam.gserviceaccount.com`), marque **Editor** e clique em **Enviar**.

## Passo 4. Colar a chave no GitHub (apenas 1 segredo)
1. Abra o arquivo `.json` baixado no Bloco de Notas e copie todo o texto dele.
2. No seu repositorio `radar-juridico-nacional` no GitHub, acesse **Settings > Secrets and variables > Actions**.
3. Clique em **New repository secret**, coloque o Name exatamente como `GDRIVE_SERVICE_ACCOUNT_JSON`, cole o conteudo do arquivo JSON em Secret e clique em **Add secret**.
4. Pronto! A pasta de destino ja esta pre-configurada no codigo. A partir da proxima rodada do GitHub Actions, os 7 arquivos de relatorio aparecerao automaticamente no seu Google Drive e serao lidos todos os dias as 08h00 pelo Gemini.
