#!/usr/bin/env bash
set -euo pipefail
git init
git checkout -b main
git add .
git commit -m "chore: implantacao inicial Radar Juridico Brasil v1.0.0"
echo "Repositorio local inicializado. Crie um repositorio PRIVADO no GitHub e execute:"
echo "  git remote add origin https://github.com/SEU_USUARIO/radar-juridico-brasil.git"
echo "  git push -u origin main"
