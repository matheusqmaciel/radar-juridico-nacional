# Relatorio de Consumo de Recursos e Preservacao de Franquia

## 1. Limites Oficiais do GitHub Actions (Plano Gratuito, Repositorio Privado)

- Franquia mensal incluida em repositorios privados (GitHub Free): **2.000 minutos/mes** em runners Ubuntu Linux padrao (multiplicador 1x).
- Armazenamento gratuito de artefatos e pacotes: **500 MB** (alem de 10 GB separados para cache de dependencias por repositorio).

## 2. Estimativa Conservadora de Consumo do Radar Juridico Brasil

- **Execucao diaria (06h00 America/Bahia)**: 4 a 6 minutos por dia (aproximadamente 150 a 180 minutos/mes).
- **Checagem adicional P0 (18h00 America/Bahia)**: 2 a 3 minutos por dia (aproximadamente 60 a 90 minutos/mes).
- **Auditoria semanal + IBGE Bahia (domingo)**: 8 a 12 minutos por semana (aproximadamente 40 a 50 minutos/mes).
- **CI de testes em commits eventuais**: 15 minutos/mes.
- **Consumo mensal total estimado**: **265 a 335 minutos/mes** (cerca de 13% a 17% da franquia gratuita de 2.000 minutos/mes).
- **Margem de seguranca**: superior a **80%** da franquia mensal, sem custo financeiro.

## 3. Otimizacoes Implementadas

1. Requisicoes HTTP condicionais (`If-None-Match` / `If-Modified-Since`) para evitar download repetido de paginas sem alteracao (HTTP 304).
2. Hash SHA-256 de conteudo para pular reprocessamento identico.
3. Persistencia em branch dedicada `state` (sem consumo de cota de artefatos temporarios do GitHub Actions).
4. Classificacao deterministica em Python (elegibilidade inicial, filtro remuneratorio A/B/C, exclusoes e deduplicacao), reservando a IA apenas para leitura interpretativa do resumo JSON/Markdown.
