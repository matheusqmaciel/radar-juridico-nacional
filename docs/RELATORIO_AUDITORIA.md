# Relatorio de Auditoria Inicial e Auditoria Especial dos 6 TRFs

Data de referencia: 03/12/2026 (America/Bahia).

## 1. Auditoria Especial dos 6 Tribunais Regionais Federais

- **TRF1**: Fonte cadastrada (`src_trf1_mag`, portal institucional com fallback em PCI Nacional). Ponto de atencao: atos administrativos e anexos de concursos costumam ser publicados em paginas secundarias e no Diario da Justica, exigindo validacao de links PDF na primeira execucao online.
- **TRF2**: Fonte verificada em 03/12/2026 (`src_trf2_mag`). O 19o Concurso para Juiz Federal Substituto encontra-se em fase de prova oral, com Edital TRF2 n 118/2026 publicado em 25/11/2026.
- **TRF3**: Fonte prioritaria P0 (`src_trf3_concursos` + VUNESP). Concurso de servidores Edital n 01/2026 (Oficial de Justica Avaliador Federal, monitorado individualmente) teve inscricoes encerradas em 23/11/2026, remuneracao inicial de R$ 20.013,11 e prova prevista para 31/01/2027.
- **TRF4**: Fonte cadastrada (`src_trf4_concursos`). Ponto de atencao: paginacao do portal e documentos PDF de atos administrativos devem ser auditados na primeira execucao online no GitHub Actions.
- **TRF5**: Fonte oficial na FGV verificada (`src_trf5_mag_fgv`, XVI Concurso para Juiz Federal Substituto da 5a Regiao em andamento).
- **TRF6**: Fonte oficial na FGV verificada (`src_trf6_mag_fgv`). Edital de classificacao dos aprovados e chamamento para manifestacao de interesse na nomeacao publicado em 02/12/2026.

## 2. Cobertura Territorial da Bahia (417 municipios)

Conforme exigencia de transparencia absoluta, **nao declaramos cobertura integral dos 417 municipios nesta etapa offline**. O banco inicial contem 10 municipios polo da Bahia (Salvador, Lauro de Freitas, Camacari, Simoes Filho, Feira de Santana, Vitoria da Conquista, Ilheus, Itabuna, Juazeiro e Barreiras). O script `scripts/sync_ibge_bahia.py` consulta diretamente a API oficial do IBGE (`servicodados.ibge.gov.br/api/v1/localidades/estados/29/municipios`) e cadastrara automaticamente todos os 417 municipios na primeira execucao online do workflow semanal no GitHub Actions.
