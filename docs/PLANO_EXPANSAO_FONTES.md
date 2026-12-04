# Plano de Expansao das Fontes Ainda Nao Cobertas Diretamente

## Fase 1 (Imediata apos implantacao no GitHub)
- Ativar sincronizacao oficial dos 417 municipios da Bahia via `scripts/sync_ibge_bahia.py`.
- Validar coletores HTTP diretos das 13 frentes prioritarias e das 5 bancas principais (CEBRASPE, VUNESP, FGV, FCC, CEFETBAHIA).

## Fase 2 (Semanas 2 a 4)
- Expandir coletores individuais para as demais 20 bancas cadastradas em `config/bancas.yaml`.
- Integrar consulta estruturada a API publica do PNCP para detectar dispensas e contratos de contratacao de bancas organizadoras antes da publicacao do edital.
- Integrar consulta ao Querido Diario (Open Knowledge Brasil) para diarios oficiais municipais da Bahia e capitais.

## Fase 3 (Meses 2 e 3)
- Adicionar coletores diretos para todas as 27 PGEs, 26 MPEs, 27 TJs, 24 TRTs, 27 TREs e universidades federais/estaduais com curso de Direito.
- Ativar Playwright seletivamente em workflow dedicado apenas para portais estaduais que exijam renderizacao JavaScript, mantendo controle estrito de minutos do GitHub Actions.
