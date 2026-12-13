# Bloco aditivo opcional para o agendamento no Gemini (NAO ativado)

Este bloco nao foi aplicado automaticamente ao agendamento existente **Monitorar Radar Juridico Brasil** porque a cota mensal/diaria compartilhada do ambiente e do GitHub Actions nao pode ser auditada programaticamente nesta sessao. A regra do projeto exige manter a automacao atual de concursos intacta ate confirmacao de disponibilidade de cota.

Caso voce autorize apos verificar o saldo, basta acrescentar o passo abaixo ao final do prompt existente, sem renomear, apagar ou reduzir nenhum passo de concursos:

```text
8. Modulo isolado e subordinado de contratacoes juridicas (PJ): somente se restar margem de cota e apos concluir integralmente as secoes A a I dos concursos (nunca reduzindo nem omitindo concursos), apresente uma secao separada "J. Radar de Contratacoes Juridicas (PJ)" lendo os arquivos da pasta isolada de contratacoes (ou revalidando apenas itens abertos em faixa critica <= 72h). Nunca misture contratacoes de escritorios com concursos, docencia ou processos pessoais. Nunca use Firecrawl ou servicos pagos. Respeite o filtro permanente de presenca fisica obrigatoria, todas as exclusoes expressas (incluindo ES, BANESE, Metro-SP, CONVALE, MGI, CIMINAS, Contagem, Fortim, Reginopolis, Paracambi REURB e processos especificos) e a vedacao de indicar Germano Construcao Ltda. Se nao houver margem de cota ou ocorrer falha 403/429/503, registre apenas o estado de cobertura parcial ou orcamento insuficiente sem interromper o relatorio de concursos.
```
