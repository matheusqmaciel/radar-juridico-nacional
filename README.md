# Radar Juridico Brasil

Sistema autonomo de descoberta, monitoramento, classificacao, acompanhamento e auditoria de concursos publicos juridicos e selecoes docentes em todo o territorio nacional, projetado com prioridade operacional absoluta, persistencia em SQLite, execucao independente em GitHub Actions e interface estruturada em JSON e Markdown para leitura por tarefa agendada de IA.

## Situacao Atual do Sistema

Classificacao honesta conforme criterios de aceitacao: **Parcialmente Operacional (Pronto para Implantacao em Repositorio Privado no GitHub)**. Toda a engenharia de software, banco SQLite, configuracoes, 5 workflows do GitHub Actions, 15 testes automatizados de regressao e os 9 arquivos de interface JSON/Markdown estao implementados e validados localmente. A ativacao autonoma na nuvem depende exclusivamente da criacao do repositorio privado no GitHub pelo usuario (etapa detalhada em `docs/MANUAL_INSTALACAO.md`).

## Execucao Local

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 -m unittest discover -s tests -v
python3 main.py --mode online
```
