# Maria-Cacau-Actions

[![Release](https://img.shields.io/badge/release-v3-orange)](https://github.com/Maria-Cacau/Maria-Cacau-Actions/releases)
![GitHub Actions](https://img.shields.io/badge/GitHub_Actions-2088FF?logo=githubactions&logoColor=white)
[![License](https://img.shields.io/badge/license-GPL--3.0-brightgreen)](./LICENSE)

CI dos repositórios da [Maria Cacau](https://github.com/Maria-Cacau): workflows prontos para validar PRs,
publicar versões e sincronizar wiki e branches. Cada um chama o
[KingsActions](https://github.com/Kings-Platform/KingsActions) com os valores da Maria Cacau.

<details>
<summary>Índice</summary>

- [Requisitos](#requisitos)
- [Uso rápido](#uso-rápido)
- [O que tem aqui](#o-que-tem-aqui)
- [Documentação](#documentação)
- [Autor](#autor)

</details>

## Requisitos

- O arquivo [`zizmor.yml`](./zizmor.yml) na raiz do repositório que vai usar
- O secret `NOTION_EVIDENCE_TOKEN`, que já é da organização

## Uso rápido

O PR de um módulo Python roda um workflow só:

```yaml
# .github/workflows/pr.yml
name: pr

on:
  pull_request:
    types: [opened, synchronize, reopened, ready_for_review]

permissions: {}

jobs:
  pipeline:
    if: ${{ github.event.pull_request.draft != true }}
    permissions:
      actions: write
      contents: write
      issues: write
      pull-requests: write
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/module-pipeline.yml@v3
    with:
      pr-title: true
    secrets:
      notion-token: ${{ secrets.NOTION_EVIDENCE_TOKEN }}
```

Repositório novo segue o
[checklist completo](https://github.com/Maria-Cacau/Maria-Cacau-Docs/blob/main/workflow/novo-repositorio.md).

## O que tem aqui

| Para | PR | Versão |
|---|---|---|
| Módulo Python | [module-pipeline](https://maria-cacau.github.io/Maria-Cacau-Actions/workflows/module-pipeline.html) | [module-release](https://maria-cacau.github.io/Maria-Cacau-Actions/workflows/module-release.html) |
| Assets | [assets-pipeline](https://maria-cacau.github.io/Maria-Cacau-Actions/workflows/assets-pipeline.html) | [assets-release](https://maria-cacau.github.io/Maria-Cacau-Actions/workflows/assets-release.html) |
| App | [app-pipeline](https://maria-cacau.github.io/Maria-Cacau-Actions/workflows/app-pipeline.html) | [app-distribution](https://maria-cacau.github.io/Maria-Cacau-Actions/workflows/app-distribution.html) |
| Docs | [docs-pipeline](https://maria-cacau.github.io/Maria-Cacau-Actions/workflows/docs-pipeline.html) | — |

## Documentação

- [Catálogo](https://maria-cacau.github.io/Maria-Cacau-Actions/): todos os workflows e actions, com inputs e exemplos
  (usando o [Actions Atlas](https://github.com/Kings-Products/actions-atlas))
- [Guia da CI](https://github.com/Maria-Cacau/Maria-Cacau-Docs/blob/main/ci/README.md): o que cada job faz, releases e
  manutenção
- [Checks vermelhos](https://github.com/Maria-Cacau/Maria-Cacau-Docs/blob/main/ci/checks-vermelhos.md): o que fazer
  quando um check falha

## Autor

<table>
    <tr>
        <td align="center">
            <a href="https://github.com/Gui25Reis">
                <img src="https://avatars1.githubusercontent.com/u/48360732" width="100px;" alt="Foto do Gui Reis no GitHub"/><br>
                <sub>
                    <b>Gui Reis</b>
                </sub>
            </a>
        </td>
    </tr>
</table>
