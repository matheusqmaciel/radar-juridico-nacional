# Relatorio de Testes Automatizados e Regressao

Executado em ambiente Python 3.11 sobre o codigo real do Radar Juridico Brasil em 03/12/2026.

## Cenarios Cobertos (15 testes executados)

1. Edital geral com varias areas e apenas uma vaga juridica (Procurador Municipal)
2. Edital docente com requisito interdisciplinar ou area correlata
3. Procuradoria municipal de baixa remuneracao (Grupo A, sem piso)
4. Concurso nacional residual abaixo de R$ 20.000,00 (Grupo B, rejeitado)
5. Concurso residual informando apenas final de carreira (rejeitado)
6. Concurso na Bahia abaixo do piso (Grupo C, excecao territorial aplicada)
7. Deduplicacao de edital publicado em multiplas fontes
8. Retificacao que altera prazo de inscricao com preservacao integral do estado anterior
9. Transicao de concurso suspenso para reaberto com historico versionado
10. Exclusoes (CACD permanente e PCAC 001/2026 especifico sem bloquear futuros editais da PCAC)
11. Validacao de HTML vazio, bloqueio/CAPTCHA com HTTP 200 e alteracao estrutural
12. Extracao real de paginacao (`rel=next` e link Proxima)
13. Recuperacao retroativa apos 20 dias sem coleta (expansao automatica da janela)
14. Controle de prazos (D-15, D-7, D-3, D-1, D-0) sem duplicacao de lembretes
15. Integridade SQLite (`PRAGMA integrity_check`) e consistencia dos 9 arquivos JSON/Markdown

## Saida Literal da Execucao

```text
test_01_edital_varias_areas_uma_vaga_juridica (test_radar_suite.TestRadarJuridicoBrasil.test_01_edital_varias_areas_uma_vaga_juridica) ... ok
test_02_edital_docente_interdisciplinar (test_radar_suite.TestRadarJuridicoBrasil.test_02_edital_docente_interdisciplinar) ... ok
test_03_procuradoria_municipal_baixa_remuneracao_grupo_a (test_radar_suite.TestRadarJuridicoBrasil.test_03_procuradoria_municipal_baixa_remuneracao_grupo_a) ... ok
test_04_concurso_residual_abaixo_do_piso_grupo_b (test_radar_suite.TestRadarJuridicoBrasil.test_04_concurso_residual_abaixo_do_piso_grupo_b) ... ok
test_05_concurso_residual_fim_de_carreira_rejeitado (test_radar_suite.TestRadarJuridicoBrasil.test_05_concurso_residual_fim_de_carreira_rejeitado) ... ok
test_06_concurso_bahia_abaixo_do_piso_grupo_c (test_radar_suite.TestRadarJuridicoBrasil.test_06_concurso_bahia_abaixo_do_piso_grupo_c) ... ok
test_07_deduplicacao_varias_fontes (test_radar_suite.TestRadarJuridicoBrasil.test_07_deduplicacao_varias_fontes) ... ok
test_08_retificacao_prazo_preserva_historico (test_radar_suite.TestRadarJuridicoBrasil.test_08_retificacao_prazo_preserva_historico) ... ok
test_09_suspensao_e_reabertura (test_radar_suite.TestRadarJuridicoBrasil.test_09_suspensao_e_reabertura) ... ok
test_10_exclusoes_cacd_e_especificas_sem_banir_instituicao (test_radar_suite.TestRadarJuridicoBrasil.test_10_exclusoes_cacd_e_especificas_sem_banir_instituicao) ... ok
test_11_validacao_html_vazio_captcha_e_estrutura_alterada (test_radar_suite.TestRadarJuridicoBrasil.test_11_validacao_html_vazio_captcha_e_estrutura_alterada) ... ok
test_12_paginacao_real (test_radar_suite.TestRadarJuridicoBrasil.test_12_paginacao_real) ... ok
test_13_recuperacao_retroativa_apos_dias_sem_coleta (test_radar_suite.TestRadarJuridicoBrasil.test_13_recuperacao_retroativa_apos_dias_sem_coleta) ... ok
test_14_prazos_d15_d7_d3_d1_d0_sem_redundancia (test_radar_suite.TestRadarJuridicoBrasil.test_14_prazos_d15_d7_d3_d1_d0_sem_redundancia) ... ok
test_15_integridade_db_e_consistencia_9_arquivos_json_md (test_radar_suite.TestRadarJuridicoBrasil.test_15_integridade_db_e_consistencia_9_arquivos_json_md) ... ok

----------------------------------------------------------------------
Ran 15 tests in 0.031s

OK
```
