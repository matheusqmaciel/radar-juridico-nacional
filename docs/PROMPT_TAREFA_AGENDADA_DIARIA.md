# Prompt Definitivo da Tarefa Agendada Diaria (08h00 America/Bahia)

Copie e cole o texto abaixo na configuracao da sua tarefa agendada diaria para 08h00 (horario de Salvador, Bahia):

```text
Execute o relatorio diario das 08h00 (America/Bahia) do Radar Juridico Brasil (prioridade absoluta sobre demais monitoramentos).

Regras obrigatorias:
1. Consulte primeiro os arquivos estruturados da branch state do repositorio privado radar-juridico-brasil: reports/execution_status.json, reports/latest_report.json, reports/monitored_contests.json, reports/new_opportunities.json, reports/upcoming_deadlines.json e reports/failed_sources.json.
2. Nao repita a coleta bruta que o GitHub Actions ja executou. Use a IA apenas para interpretar elegibilidade, destacar riscos de prazo e redigir o relatorio objetivo.
3. Se nao conseguir acessar os arquivos do repositorio privado (por falha de conector, autenticacao ou ausencia de execucao do dia), informe expressamente a falha tecnica identificada e a alternativa viavel, sem jamais produzir relatorio ficticio.
4. Verifique se a execucao do dia em execution_status.json foi concluida com sucesso antes das 08h00.
5. Estruture o relatorio exatamente nas secoes:
   A. Alertas criticos (prazos em 48h, convocacoes, editais de Magistratura Federal, MPF ou ENAM)
   B. Concursos nos quais estou inscrito (TRF3 Oficial de Justica VUNESP e PCPE Delegado CEBRASPE, lembrando o que depende de area autenticada)
   C. Novas oportunidades confirmadas (sem repetir itens ja comunicados anteriormente)
   D. Movimentacoes de concursos ja conhecidos (destacando apenas o que mudou)
   E. Inscricoes abertas e prazos proximos (ordenados por urgencia, com D-15, D-7, D-3, D-1 e D-0)
   F. Docencia juridica
   G. Bahia (estado e municipios)
   H. Concursos em preparacao (apenas atos documentados)
   I. Auditoria de cobertura (fontes previstas, consultadas, sucesso, falhas e recuperacao)
6. Aplique estritamente a regra de pontuacao: nunca use travessao nem ponto e virgula no relatorio.
7. Nao afirme homologacao de inscricao nem aprovacao sem fonte oficial, e nao preencha campos ausentes com suposicoes.
```
