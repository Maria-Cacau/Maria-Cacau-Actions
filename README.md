# Maria-Cacau-Actions

![GitHub Actions](https://img.shields.io/badge/GitHub_Actions-2088FF?logo=githubactions&logoColor=white)

</br>

Repositório central de CI da organização [Maria Cacau](https://github.com/Maria-Cacau): os
Reusable Workflows consumidos pelos demais repositórios. A lógica genérica (actions e workflows)
vive no [KingsActions](https://github.com/Kings-Platform/KingsActions); aqui ficam só os
*wrappers* finos com os valores específicos da Maria Cacau.

- [Estrutura](#estrutura)
- [Como consumir](#como-consumir)
- [Versionamento](#versionamento)
- [Validação](#validação)
- [Workflows](#workflows)

## Estrutura

| Caminho | O que é |
|---|---|
| `.github/workflows/` | Wrappers (`on: workflow_call`) que chamam o workflow de mesmo nome do [KingsActions](https://github.com/Kings-Platform/KingsActions) (`@v1`) com os valores da Maria Cacau. O contrato (inputs, outputs) é o que os repos consumidores usam e não muda |
| `.github/workflows/main.yml`, `pr.yml` | CI do próprio repo: release a cada bump do `pyproject.toml` e auditoria dos workflows em todo PR |
| `zizmor.yml` | Política do zizmor: actions do GitHub e do KingsActions por tag, o resto por hash |

Não há mais actions próprias: as Composite Actions e a lógica de build/release ficam no
KingsActions. Este repo só define *o que é específico da Maria Cacau*, como plugin `pyqt6`,
diretório de assets do Nuitka, `tzdata`, tags sem prefixo `v` e o badge laranja.

## Como consumir

Cada repo consumidor declara seu próprio gatilho (`on: push`, `paths`, etc.) e chama o Reusable
Workflow daqui — este repositório não sabe *quando* deve rodar, só *o que* faz.

```yaml
# ex: Maria-Cacau-App/.github/workflows/develop.yml
on:
  push:
    branches: [develop]
    paths: ['maria_cacau/**/*.py']

jobs:
  standardize:
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/code-standardize.yml@v2
```

### Evidence check

O check `evidence-approved` exige o secret `NOTION_EVIDENCE_TOKEN` no repo consumidor. O gatilho
`schedule` reavalia os PRs abertos quando o status da evidência muda no Notion, sem novo push.

```yaml
# ex: Maria-Cacau-App/.github/workflows/evidence-check.yml
on:
  pull_request:
    types: [opened, edited, synchronize, reopened, labeled, unlabeled]
  schedule:
    - cron: '*/15 * * * *'
  workflow_dispatch:

permissions:
  checks: write
  pull-requests: read
  contents: read

jobs:
  evidence:
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/evidence-check.yml@v2
    secrets:
      notion-token: ${{ secrets.NOTION_EVIDENCE_TOKEN }}
```

## Versionamento

Repositório **trunk-based** — sem branch `develop`, tudo flui direto pra `main` via PR. Releases
são marcadas por tag (`v2`, `2.4.0`), nunca referenciadas por `@main` em produção.

Subir a versão no `pyproject.toml` e fazer o merge na `main` dispara o `main.yml`: ele publica a
release com a tag da versão exata e move a tag de major (`v2`) para o mesmo commit — é por ela que
os repos consumidores referenciam os workflows (`@v2`).

## Validação

Todo PR roda o [`pr.yml`](.github/workflows/pr.yml): auditoria de segurança dos workflows com
[zizmor](https://docs.zizmor.sh) (via `workflow-audit`, falha em severidade `high`). Localmente:

```bash
actionlint
zizmor --offline --min-severity high .
```

Fluxos que criam artefatos reais (release, tag, `.exe`) são arriscados de testar direto num repo
de produção — para esses, a validação acontece via
[`Maria-Cacau-App-Sandbox`](https://github.com/Maria-Cacau/Maria-Cacau-App-Sandbox), um fork do
`Maria-Cacau-App` isolado só pra esse propósito, apontando os workflows para a branch em teste.

## Workflows

Cada um chama o workflow de mesmo nome do [KingsActions](https://github.com/Kings-Platform/KingsActions#workflows-and-actions), onde estão os detalhes.

<table>
  <tr>
    <th>Nome</th>
    <th>Descrição</th>
  </tr>
  <tr>
    <td><a href=".github/workflows/code-standardize.yml">code-standardize</a></td>
    <td>Ajusta imports (isort) e atualiza o grafo de conhecimento (graphify) do repo consumidor.</td>
  </tr>
  <tr>
    <td><a href=".github/workflows/app-distribution.yml">app-distribution</a></td>
    <td>Valida versão/branch, gera o <code>.exe</code> via Nuitka e publica a release com o asset.</td>
  </tr>
  <tr>
    <td><a href=".github/workflows/app-snapshot.yml">app-snapshot</a></td>
    <td>Gera o <code>.exe</code> de qualquer branch e publica como pre-release <code>x.y.z.&lt;run&gt;-SNAPSHOT</code>, para validação antes da release.</td>
  </tr>
  <tr>
    <td><a href=".github/workflows/publish-release.yml">publish-release</a></td>
    <td>Valida versão/branch e publica a release — sem etapa de build, pra repos sem app distribuível. Expõe <code>changed</code> e <code>version</code> pra quem chama.</td>
  </tr>
  <tr>
    <td><a href=".github/workflows/workflow-audit.yml">workflow-audit</a></td>
    <td>Audita os workflows do repo consumidor com zizmor; falha em severidade <code>high</code>.</td>
  </tr>
  <tr>
    <td><a href=".github/workflows/pr-release.yml">pr-release</a></td>
    <td>Cria a branch de release, faz o bump de versão e abre o PR pra main.</td>
  </tr>
  <tr>
    <td><a href=".github/workflows/evidence-check.yml">evidence-check</a></td>
    <td>Check de PR que só fica verde quando toda evidência do Notion linkada na seção <code>Evidências</code> da descrição está <code>Aprovada</code>. Label <code>no-evidence</code> dispensa o check; <code>base</code> (opcional) restringe a varredura agendada.</td>
  </tr>
</table>
