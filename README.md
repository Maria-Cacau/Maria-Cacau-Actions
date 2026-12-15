# Maria-Cacau-Actions

![GitHub Actions](https://img.shields.io/badge/GitHub_Actions-2088FF?logo=githubactions&logoColor=white)

</br>

Repositório central de CI da organização [Maria Cacau](https://github.com/Maria-Cacau): os
Reusable Workflows consumidos pelos demais repositórios. A lógica genérica (actions e workflows)
vive no [KingsActions](https://github.com/Kings-Platform/KingsActions); aqui ficam só os
*wrappers* finos com os valores específicos da Maria Cacau.

- [Estrutura](#estrutura)
- [Como consumir](#como-consumir)
- [CI do app](#ci-do-app)
- [Módulos Python](#módulos-python)
- [Módulo de assets](#módulo-de-assets)
- [Repositório de docs](#repositório-de-docs)
- [Pipeline de PR: docs e assets](#pipeline-de-pr-docs-e-assets)
- [Pipeline de PR: módulo Python](#pipeline-de-pr-módulo-python)
- [Pipeline de PR: app](#pipeline-de-pr-app)
- [Wiki publicada no merge](#wiki-publicada-no-merge)
- [Regressão do app (release)](#regressão-do-app-release)
- [Testes de UI (snapshots)](#testes-de-ui-snapshots)
- [Instalador do app](#instalador-do-app)
- [Escrita como Kings Actions Bot](#escrita-como-kings-actions-bot)
- [Versionamento](#versionamento)
- [Validação](#validação)
- [Testes](#testes)
- [Workflows](#workflows)

## Estrutura

| Caminho | O que é |
|---|---|
| `.github/workflows/` | Wrappers (`on: workflow_call`) que chamam o workflow de mesmo nome do [KingsActions](https://github.com/Kings-Platform/KingsActions) (`@v2`) com os valores da Maria Cacau. O contrato (inputs, outputs) é o que os repos consumidores usam e não muda |
| `actions/assets-generate/` | Composite Action que roda o gerador do módulo de assets. Ver [Módulo de assets](#módulo-de-assets) |
| `actions/docs-check/` | Composite Action da checagem de ajuda do PR do app: regra de labels e build do site. Ver [Pipeline de PR: app](#pipeline-de-pr-app) |
| `.github/workflows/main.yml`, `pr.yml`, `pipeline.yml` | CI do próprio repo. O `pipeline.yml` é um grafo só, `Verify` (título do PR e auditoria dos workflows) → `Tests` (Bats) → `Result`; o `pr.yml` o chama só em PR pronto para review (em draft nada roda) e o único check a exigir é `pipeline / Result`; o `title-recheck.yml` roda `Verify` de novo quando uma edição do título muda o veredito. A cada merge na `main`, o `main.yml` roda `ci` (o `pipeline.yml`) → `release` (versão pelo título do PR) → `deploy` (move a tag de major) |
| `zizmor.yml` | Política do zizmor: actions do GitHub e do KingsActions por tag, o resto por hash |

As actions próprias são a `assets-generate` e a `docs-check`: as demais Composite Actions e a lógica de build/release
ficam no KingsActions. Este repo só define *o que é específico da Maria Cacau*, como plugin `pyqt6`,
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

### Pre-merge

O `pre-merge` reúne as verificações de PR num só workflow (repos de docs e de assets migram para os [pipelines de PR](#pipeline-de-pr-docs-e-assets)): a evidência do Notion e, opcionalmente,
o tipo de release no título. O job de evidência exige ao menos uma evidência `Aprovada` na seção
`Evidências` (a label `no-evidence` dispensa) e, a cada execução, preenche na evidência o link do PR
(propriedade `PR`) e a relação `GitHub` com a linha do PR na tabela sincronizada. Esse preenchimento
nunca derruba o job; quem decide é a verificação.

Secrets do repo consumidor: `NOTION_EVIDENCE_TOKEN` (leitura) e `NOTION_EVIDENCE_SYNC_TOKEN`
(escrita na base de evidências, opcional: sem ele o PR não é preenchido). O `workflow_dispatch`
reavalia os PRs abertos quando o status da evidência muda no Notion, sem novo push.

```yaml
# ex: Maria-Cacau-App/.github/workflows/pre-merge.yml
name: pre-merge

on:
  pull_request:
    types: [opened, edited, synchronize, reopened, labeled, unlabeled, ready_for_review, converted_to_draft]
  workflow_dispatch:

permissions:
  actions: write
  pull-requests: read
  contents: read

jobs:
  pre-merge:
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/pre-merge.yml@v2
    with:
      pr-title: false
    secrets:
      notion-token: ${{ secrets.NOTION_EVIDENCE_TOKEN }}
      notion-sync-token: ${{ secrets.NOTION_EVIDENCE_SYNC_TOKEN }}
```

> [!NOTE]
> O `evidence-check` continua disponível (só a verificação, sem preencher o PR no Notion), mas foi
> substituído pelo `pre-merge`. Ele agora exige `actions: write` em vez de `checks: write`.

## CI do app

> [!NOTE]
> O PR do app migra para o [`app-pipeline`](#pipeline-de-pr-app), que traz o `Tests` desta seção. O `app-ci`
> continua para as branches que ainda não migraram.

O `app-ci` é a checagem rápida de PR do app PyQt (`Maria-Cacau-App`), no `windows-2025` (onde o Qt tem a
plataforma real). Para no primeiro passo que falha, do mais barato ao mais caro: instalação, compilação
(erro de sintaxe), import de todos os módulos do pacote, smoke tests, ruff e testes unitários. Os passos
de smoke (`tests/smoke`) e de testes (`tests`, sem o smoke) são **pulados com um aviso** enquanto a pasta
não existe: o fluxo pode entrar antes dos testes. Os detalhes de cada passo estão no
[KingsActions](https://github.com/Kings-Platform/KingsActions#pyqt-apps).

```yaml
# ex: Maria-Cacau-App/.github/workflows/app-ci.yml
name: app-ci

on:
  pull_request:

permissions: {}

jobs:
  app-ci:
    permissions:
      contents: read
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/app-ci.yml@v2
    with:
      install: .[test]   # só se o pyproject tiver o extra test; o padrão é `.`
```

## Módulos Python

Um módulo Python da Maria Cacau (biblioteca publicada no PyPI, como o `MC-DesignSystem`) usa dois
wrappers daqui: `module-ci` (ruff, testes, build do pacote) e `module-release` (`ci` → `release`:
os mesmos checks e, depois, tag, GitHub Release e build do pacote). O módulo não usa o `pr-release` nem o `publish-release`: não há `pyproject.toml`
com versão, a **tag da última release é a fonte da versão** e o tipo vem do título do PR.

| Wrapper | O que faz | Padrões da Maria Cacau |
|---|---|---|
| `module-ci` | Compila, roda `ruff check` e `ruff format --check`, os testes e um build do pacote (sem publicar) | ruff e build-check ligados, Python 3.13; `qt`, `install`, `tests-dir`, `artifacts`, `python-versions` e `os` repassados |
| `module-dev-release` | Pre-release de qualquer branch (execução manual): roda o `ci` do commit (mesmos inputs do `module-ci`), cria a tag e a GitHub pre-release `X.Y.Z-dev.N` e gera o pacote **a partir da tag** (artefato `python-dist`); ver [Dev release de módulo](#dev-release-de-módulo) | tags sem prefixo, Python 3.13; expõe `version` e `tag` |
| `module-release` | Roda o `ci` do commit (mesmos inputs do `module-ci`: `qt`, `install`, `tests-dir`, `artifacts`, `python-versions`, `os`; ruff e build-check ligados); depois lê o tipo do commit do merge (ou `release-type`), cria a tag e a GitHub Release, gera o pacote **a partir da tag** e o envia como artefato `python-dist` | tags sem prefixo (`1.0.0`), Python 3.13; expõe `released`, `version` e `tag` |

Num PR, o módulo migra do `module-ci`, do `pre-merge` e do `ui-snapshot` para o
[pipeline de PR de módulo](#pipeline-de-pr-módulo-python); os três wrappers continuam valendo para quem ainda não migrou.
Os wrappers de release e de dev release não publicam no PyPI: o *trusted publishing* não funciona dentro de um Reusable Workflow,
então o job `deploy` (PyPI) fica no `release.yml` do próprio módulo, depois do `release`.

O `pre-merge` do módulo roda com `pr-title: true`: além da evidência do Notion, o título do PR
precisa do tipo de release (`[KTK-1][MINOR] Título`, com `MAJOR`, `MINOR`, `PATCH` ou `NONE`).
É o título que vira o assunto do squash-merge e, por ele, o `module-release` decide a versão.
Use sempre **squash merge**.

Com `dev-dependency-check: true`, o `pre-merge` também reprova o PR cujo alvo é `main` ou `release/*`
quando o `pyproject.toml` fixa dependência de pré-release (`==1.2.0-dev.3`, `>=2.0.0.dev1`), pra
nenhuma build de desenvolvimento chegar numa release. `extra-patterns` (regexes, uma por linha) soma
padrões aos de `-dev` e `.devN`, ex.: `\.charlie`. Desligado por padrão; exige o KingsActions já
liberado com a action `dev-dependency-check`.

O exemplo abaixo é o `MC-DesignSystem` (pacote `mc-designsystem`, PyQt, então `qt: true`). São os
cinco arquivos que um módulo precisa, prontos pra copiar:

```yaml
# MC-DesignSystem/.github/workflows/ci.yml
name: ci

on:
  pull_request:

permissions:
  contents: read

jobs:
  ci:
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/module-ci.yml@v2
    with:
      qt: true
      # install: '.[test]'
      # tests-dir: tests
      # artifacts: tests/**/diff_*.png   # enviado só se os testes falharem
      # python-versions: '["3.13"]'
      # os: '["ubuntu-latest", "macos-latest"]'
```

```yaml
# MC-DesignSystem/.github/workflows/pre-merge.yml
name: pre-merge

on:
  pull_request:
    types: [opened, edited, synchronize, reopened, labeled, unlabeled, ready_for_review, converted_to_draft]
  workflow_dispatch:

permissions:
  actions: write
  pull-requests: read
  contents: read

jobs:
  pre-merge:
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/pre-merge.yml@v2
    with:
      pr-title: true
      dev-dependency-check: true
      # extra-patterns: '\.charlie'
    secrets:
      notion-token: ${{ secrets.NOTION_EVIDENCE_TOKEN }}
      notion-sync-token: ${{ secrets.NOTION_EVIDENCE_SYNC_TOKEN }}
```

```yaml
# MC-DesignSystem/.github/workflows/release.yml
name: release

on:
  push:
    branches: [main]
  workflow_dispatch:
    inputs:
      release-type:
        description: Tipo da release numa execução manual (no push, vem do título do PR)
        type: choice
        options: [patch, minor, major]
        default: patch

permissions: {}

jobs:
  release:
    permissions:
      contents: write
      pull-requests: read
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/module-release.yml@v2
    with:
      release-type: ${{ inputs.release-type }}
      qt: true

  deploy:
    needs: release
    if: needs.release.outputs.released == 'true'
    runs-on: ubuntu-latest
    environment:
      name: pypi
      url: https://pypi.org/project/mc-designsystem/${{ needs.release.outputs.version }}
    concurrency:
      group: pypi-deploy
      cancel-in-progress: false  # merges seguidos publicam em ordem; só um run pendente é mantido
    permissions:
      id-token: write
    steps:
      - uses: actions/download-artifact@v8
        with:
          name: python-dist
          path: dist
      - uses: pypa/gh-action-pypi-publish@7245906fb61fa33a13554f9d5fb856fe61758086  # v1.14.3
        with:
          skip-existing: true     # um re-run não pode falhar numa versão que já está no PyPI
```

### Dev release de módulo

Pra validar uma branch antes do merge, o `module-dev-release` gera um pre-release de qualquer branch.
A versão é `X.Y.Z-dev.N`: `X.Y.Z` é a **próxima** versão (última release + 1 patch) e `N` é o número
da execução. É um pre-release SemVer, que o PEP 440 normaliza para `X.Y.Z.devN`; fica sempre depois
da última release e antes da próxima, e o `module-release` ignora essas tags. A execução é manual
(`workflow_dispatch`), na branch escolhida. O pacote só sai se a versão do build bater com `X.Y.Z.devN`,
então a versão tem que vir da tag (hatch-vcs, setuptools-scm).

O input `bump` (`patch`, `minor` ou `major`; padrão `patch`) define como a próxima versão sai da última
release: `1.2.3` vira `1.2.4`, `1.3.0` ou `2.0.0`. Dev release de uma branch que vai virar major (uma
épica) usa `bump: major` → `2.0.0-dev.N`. O `app-dev-release` (e o apelido `app-snapshot`) aceita o mesmo input.

A opção `skip-ci` (padrão `false`) pula o CI e faz o pre-release mesmo assim, para um build que precisa chegar ao QA
antes dos testes ficarem prontos; as notas da release abrem com um aviso de que o CI foi pulado e por quem. O
consumidor a expõe no `workflow_dispatch` ([exemplo](#dev-release-de-módulo-sem-ci)).

Módulo versionado pelo hatch-vcs precisa **ignorar as tags de pre-release**; senão, depois do primeiro
dev release, todo build seguinte falha com `choosing custom numbers for the .devX distance is not supported`
(a tag `X.Y.Z-dev.N` vira a tag mais próxima). No `pyproject.toml` do módulo:

```toml
[tool.hatch.version]
source = "vcs"

[tool.hatch.version.raw-options]
git_describe_command = ["git", "describe", "--dirty", "--tags", "--long", "--match", "[0-9]*.[0-9]*.[0-9]*", "--exclude", "*-*"]
```

O build do próprio dev release fixa a versão com `SETUPTOOLS_SCM_PRETEND_VERSION`, então continua saindo
`X.Y.Z.devN`.

```yaml
# MC-DesignSystem/.github/workflows/dev-release.yml
name: dev-release

on:
  workflow_dispatch:

permissions: {}

jobs:
  dev-release:
    permissions:
      contents: write
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/module-dev-release.yml@v2
    with:
      qt: true

```

O dev release **não vai para o PyPI** (o índice fica só com as releases). O app instala direto da pré-release do GitHub, pelo wheel anexado ou pela tag:

```bash
pip install "mc-designsystem @ https://github.com/Maria-Cacau/MC-DesignSystem/releases/download/1.0.1-dev.17/mc_designsystem-1.0.1.dev17-py3-none-any.whl"
pip install "mc-designsystem @ git+https://github.com/Maria-Cacau/MC-DesignSystem@1.0.1-dev.17"
```

```yaml
# MC-DesignSystem/.github/workflows/workflow-audit.yml
name: workflow-audit

on:
  pull_request:

permissions:
  contents: read

jobs:
  workflow-audit:
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/workflow-audit.yml@v2
```

```yaml
# MC-DesignSystem/zizmor.yml
rules:
  unpinned-uses:
    config:
      policies:
        actions/*: ref-pin
        Kings-Platform/*: ref-pin
        Maria-Cacau/*: ref-pin
        "*": hash-pin
  # actionlint rejeita a sintaxe `$/`, então workflows do próprio repo mantêm o `./`.
  self-repository:
    disable: true
```

O `zizmor.yml` é necessário porque a política padrão do `workflow-audit` só aceita tag móvel
(`@v2`) para `actions/*` e `Kings-Platform/*`; sem ele, as chamadas a `Maria-Cacau/*` falham
a auditoria. Os demais repos da Maria Cacau usam o mesmo arquivo.

Antes da primeira release, crie o environment `pypi` no repositório do módulo e cadastre o
*pending trusted publisher* no PyPI (Account settings, Publishing, GitHub):

| Campo | Valor |
|---|---|
| PyPI project name | `mc-designsystem` |
| Owner | `Maria-Cacau` |
| Repository name | `MC-DesignSystem` |
| Workflow name | `release.yml` |
| Environment name | `pypi` |

> [!NOTE]
> O `pypa/gh-action-pypi-publish` é de terceiros: fica fixado por hash, como no
> [KingsActions](https://github.com/Kings-Platform/KingsActions#python-modules), e deve ser
> atualizado junto com ele.

## Módulo de assets

O `MC-Assets` (pacote `maria-cacau-assets`, import `maria_cacau_assets`) guarda as imagens e fontes da Maria Cacau em
`resources/` e expõe os enums `MCImage` e `MCFont`. Os enums **não são escritos à mão**: o
`src/maria_cacau_assets/_generated.py` (ignorado pelo git) é gerado a partir de `resources/` pelo
`scripts/generate.py` do próprio módulo (input `generator` muda o caminho). Assim o comando é o mesmo localmente e no CI.

```bash
pip install fonttools==4.69.1   # versão que o CI usa
python scripts/generate.py --language python   # escreve src/maria_cacau_assets/_generated.py
python scripts/generate.py --json              # imprime o catálogo, neutro de linguagem
```

Contrato do gerador: `--language <nome>` escreve o código gerado e sai com erro se o catálogo
for inválido; `--json` imprime o catálogo (opcional pra quem chama). Os workflows não conhecem as
regras de nome, só chamam o gerador.

| Regra do gerador | Detalhe |
|---|---|
| Nome do caso | nome do arquivo sem extensão, `kebab-case` → `UPPER_SNAKE` (`icon-home.svg` → `ICON_HOME`) |
| Colisão de nomes | se dois arquivos têm o mesmo nome e extensões diferentes, a extensão vira sufixo (`LOGO_PNG`, `LOGO_SVG`) |
| `MCImage` | um caso por arquivo de `resources/assets/` |
| `MCFont` | um caso por família em `resources/fonts/<família>/` (exatamente um arquivo de fonte por pasta); o nome da família vem do arquivo |
| Erro | nome que não vira identificador válido, ou dois arquivos no mesmo caso, falha a geração |

A geração é um passo explícito, a action [`assets-generate`](actions/assets-generate/action.yml):
instala o `fonttools` fixado, roda o gerador e, se ele tiver `--json`, grava o catálogo em
`$RUNNER_TEMP/assets.json` (output `catalog`). Roda a partir do checkout do módulo. Inputs:
`language` (padrão `python`), `command` (substitui `python <generator> --language <language>`), `generator` (padrão `scripts/generate.py`),
`python-version` (padrão `3.13`) e `requirements` (padrão `fonttools==4.69.1`; o módulo pode fixar
a sua). Cada linguagem é uma chamada própria, então uma geração Swift futura roda num job paralelo
com `language: swift`.

| Workflow | O que faz |
|---|---|
| `assets-ci` | Pra PR. `check` (`assets-check` em `resources`: SVG bem formado, nomes em kebab-case, tamanho) → `python` (gera o código, testes e build do pacote sem publicar) |
| `assets-release` | No push na `main`. `ci` (o `assets-ci`) → `release` (tipo do título do PR; tag sem prefixo e GitHub Release como Kings Actions Bot) → `generate-python` (gera o código da tag, builda o pacote, anexa à Release e envia o artefato `python-dist`). Expõe `released`, `version` e `tag` |

Inputs de ambos: `resources` (padrão `resources`), `python-version`, `install`, `tests-dir`, `qt` e
`requirements`. O `assets-release` aceita o secret opcional `actions-bot-private-key`.

Como no módulo Python, o `assets-release` não publica no PyPI: o *trusted publishing* não roda em
Reusable Workflow, então o `deploy` fica no `release.yml` do módulo. O restante (`pre-merge` com
`pr-title: true`, `workflow-audit`, `zizmor.yml`, environment `pypi` e o *pending trusted publisher*
com `maria-cacau-assets`, `MC-Assets` e `release.yml`) segue [Módulos Python](#módulos-python).

```yaml
# MC-Assets/.github/workflows/ci.yml
name: ci

on:
  pull_request:

permissions:
  contents: read

jobs:
  ci:
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/assets-ci.yml@v2
    # with:
    #   resources: resources
    #   tests-dir: tests
```

```yaml
# MC-Assets/.github/workflows/release.yml
name: release

on:
  push:
    branches: [main]

permissions: {}

jobs:
  release:
    permissions:
      contents: write
      pull-requests: read
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/assets-release.yml@v2
    secrets:
      actions-bot-private-key: ${{ secrets.KINGS_ACTIONS_BOT_PRIVATE_KEY }}

  deploy:
    needs: release
    if: needs.release.outputs.released == 'true'
    runs-on: ubuntu-latest
    environment:
      name: pypi
      url: https://pypi.org/project/maria-cacau-assets/${{ needs.release.outputs.version }}
    concurrency:
      group: pypi-deploy
      cancel-in-progress: false
    permissions:
      id-token: write
    steps:
      - uses: actions/download-artifact@v8
        with:
          name: python-dist
          path: dist
      - uses: pypa/gh-action-pypi-publish@7245906fb61fa33a13554f9d5fb856fe61758086  # v1.14.3
        with:
          skip-existing: true
```

## Repositório de docs

O `docs-ci` confere um repositório só de Markdown (sem código nem deploy), sem chamada de rede. Dois
jobs, cada um ligado por um input booleano:

| Job | Input | O que confere |
|---|---|---|
| `links` | `links` (padrão `true`) | Links relativos entre arquivos e âncoras de título (`#secao`), offline, com o lychee. Links `http(s)` não são consultados |
| `markdownlint` | `lint` (padrão `true`) | Estrutura (níveis de título, lista, bloco de código com linguagem, espaços no fim, tabela). Se o repo tem config própria (`.markdownlint-cli2.*` ou `.markdownlint.*`), só ela vale; senão, a padrão leve do KingsActions: sem `MD013` (tamanho de linha), `MD033` (HTML inline) e `MD041` (primeira linha ser título), e `MD024` só entre títulos irmãos |

Também aceita `paths` (padrão `**/*.md`) e `exclude` (padrão vazio), globs um por linha.

O repo de docs usa ainda o `pre-merge`, com `pr-title: true`, e o `workflow-audit` (mais o
`zizmor.yml`, como em [Módulos Python](#módulos-python)). A evidência não se aplica a docs: toda PR
leva a label `no-evidence`, que faz o job de evidência passar sem consultar o Notion. O `pre-merge`
ainda declara o secret `notion-token` como obrigatório, então o repo passa `NOTION_EVIDENCE_TOKEN`
mesmo sem usá-lo; `notion-sync-token` fica de fora. O título da PR segue o padrão do `pr-title`
(`[KTK-n][NONE] Docs - Área: texto` para PR sem release).

```yaml
# ex: Maria-Cacau-Docs/.github/workflows/docs-ci.yml
name: docs-ci

on:
  pull_request:

permissions:
  contents: read

jobs:
  docs-ci:
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/docs-ci.yml@v2
    with:
      exclude: |
        rascunhos/**
```

```yaml
# ex: Maria-Cacau-Docs/.github/workflows/pre-merge.yml
name: pre-merge

on:
  pull_request:
    types: [opened, edited, synchronize, reopened, labeled, unlabeled, ready_for_review, converted_to_draft]

permissions:
  actions: write
  pull-requests: read
  contents: read

jobs:
  pre-merge:
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/pre-merge.yml@v2
    with:
      pr-title: true
    secrets:
      notion-token: ${{ secrets.NOTION_EVIDENCE_TOKEN }}
```

### Eval de docs

O `docs-eval` confere se uma IA encontra e aplica as regras lendo só o repositório. Cada caso em
`evals/*.yaml` tem pergunta, pontos esperados e fontes (globs dos docs que devem bastar). A IA
responde com `Read`, `Grep` e `Glob`, e um modelo juiz confere os pontos.

| Input | Padrão | O que faz |
|---|---|---|
| `model` | `haiku` | Modelo que responde; `sonnet` é a opção mais forte e mais cara |
| `runs` / `min-pass` | `3` / `2` | Execuções por caso e quantas precisam passar |
| `changed-only` | `true` | No PR, só os casos cujas fontes ou arquivo de caso mudaram |
| `max-cost-usd` | `2` | Teto de custo da execução |
| `fail-on-error` | `false` | Reprova o job quando um caso falha; por padrão só reporta |

- Caso cujas fontes ainda não existem é pulado, não reprovado
- O resultado sai no resumo do job, com o custo por caso
- Usa o secret `CLAUDE_CODE_OAUTH_TOKEN` da org (consome o limite do plano)

```yaml
# ex: Maria-Cacau-Docs/.github/workflows/docs-eval.yml
name: docs-eval

on:
  pull_request:

permissions:
  contents: read

jobs:
  docs-eval:
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/docs-eval.yml@v2
    secrets:
      claude-code-oauth-token: ${{ secrets.CLAUDE_CODE_OAUTH_TOKEN }}
```

```yaml
# ex: Maria-Cacau-Docs/.github/workflows/workflow-audit.yml
name: workflow-audit

on:
  pull_request:

permissions:
  contents: read

jobs:
  workflow-audit:
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/workflow-audit.yml@v2
```

## Pipeline de PR: docs e assets

Um PR dispara **um** workflow, o `pr.yml` do consumidor, que chama o pipeline do tipo do repositório.
Substitui, nos repos de docs e de assets, os arquivos `docs-ci`, `docs-eval`, `assets-ci`, `workflow-audit` e
`pre-merge` de PR (o padrão está no
[README dos fluxos do KingsActions](https://github.com/Kings-Platform/KingsActions/blob/main/.github/workflows/README.md)).
O `pre-merge` e o `assets-ci` continuam como estão, para os repos que ainda não migraram.

```mermaid
flowchart LR
  V[Verify] --> E[Eval] --> R[Result]
  V --> D[Docs] --> R
  V --> EV[Evidence] --> R
```

```mermaid
flowchart LR
  V[Verify] --> A[Assets] --> R[Result]
  V --> P[Python] --> R
  V --> EV[Evidence] --> R
```

| Workflow | Para quê |
|---|---|
| [`docs-pipeline`](.github/workflows/docs-pipeline.yml) | Repo de docs: `Verify`, `Docs`, `Eval`, `Evidence` e `Result` |
| [`assets-pipeline`](.github/workflows/assets-pipeline.yml) | Módulo de assets: `Verify`, `Assets`, `Python`, `Evidence` e `Result` |
| [`recheck`](.github/workflows/recheck.yml) | Em `pull_request: edited`, reexecuta só o `Verify` (título) ou só o `Evidence` (descrição) quando a edição muda o veredito. Nunca é check obrigatório |
| [`evidence-sweep`](.github/workflows/evidence-sweep.yml) | Só `workflow_dispatch`: quando uma evidência muda no Notion, reexecuta o job `Evidence` dos PRs abertos, sem repetir o resto |
| [`evidence`](.github/workflows/evidence.yml) | Interno: único lugar dos valores de evidência (base, seção, status, label, sync). Quem chama é o pipeline e o sweep |

Os valores de evidência também estão no `recheck.yml`, porque o helper que ele embrulha os recebe como
inputs próprios: ao mudar um, mude os dois.

### O que cada job faz

| Job | Faz | Roda |
|---|---|---|
| `Verify` | Título do PR (só com `pr-title: true`), auditoria dos workflows (zizmor, falha em `high`) e, no assets, a checagem de dependência de pré-release. Todo passo roda depois do checkout, então uma execução lista todos os problemas | Sempre; título e dependência só em PR |
| `Docs` | Links relativos e âncoras (lychee, offline) e markdownlint, o `docs-ci` do KingsActions | Depois do `Verify` |
| `Eval` | O `docs-eval`, informativo por padrão (`fail-on-error: false`) | PR que não é rascunho nem fork, depois de um `Verify` verde |
| `Assets` | `assets-check` na pasta `resources` | Depois do `Verify` |
| `Python` | Gera o código (`scripts/generate.py`), testa e builda o pacote sem publicar | Depois do `Verify` |
| `Evidence` | Rascunho passa; label `no-evidence` passa; senão exige EVD `Aprovada` na seção `Evidências`, e preenche o PR na evidência | PR, depois do `Verify` |
| `Result` | Só verde se todos os anteriores passaram. Pulado só conta como verde quando é pulado de verdade (`Eval` e `Evidence` num push, rascunho ou fork); um `Verify` vermelho mantém o `Result` vermelho | Sempre |

O `Docs` é um job, e não um passo do `Verify`, porque o KingsActions só tem o `docs-ci` como
workflow (a action `docs-ci-config` só monta a configuração): copiar o lychee e o markdownlint para
passos duplicaria as versões fixadas. Pelo mesmo motivo o `Assets` e o `Python` são os dois jobs do
`assets-ci` lado a lado, e não uma chamada ao `assets-ci`: o grupo de `concurrency` dele cancelaria a
execução a cada evento do PR.

**Concorrência.** Eventos disparados juntos (abrir, sair de rascunho) esperam na fila; só um commit novo
(`synchronize`) cancela a execução do mesmo PR que ainda roda. Na `main` o grupo é a própria execução e
nada é cancelado.

**Permissões.** O job que chama o pipeline precisa da união do que os jobs pedem
(`actions: write`, `contents: read`, `pull-requests: read`); cada job de dentro recebe só o seu.

**Nomes dos checks.** Com o job do consumidor chamado `pipeline`: `pipeline / Verify`, `pipeline / Docs / links`,
`pipeline / Docs / markdownlint`, `pipeline / Eval / eval`, `pipeline / Assets`, `pipeline / Python`,
`pipeline / Evidence / evidence / evidence` e `pipeline / Result`. **O único a exigir é `pipeline / Result`.**

### Inputs

| Input | Pipeline | Padrão | O que faz |
|---|---|---|---|
| `pr-title` | ambos | `false` | `true` exige o tipo de release no título. O `check_pr.py` lê essa linha no `pr.yml` do consumidor |
| `links`, `lint` | docs | `true` | Liga o `links` e o `markdownlint` |
| `paths`, `exclude` | docs | `**/*.md`, vazio | Globs dos Markdown a conferir e a pular, um por linha |
| `model` | docs | `haiku` | Modelo do eval; `sonnet` é mais forte e mais caro |
| `runs`, `min-pass` | docs | `3`, `2` | Execuções por caso e quantas precisam passar |
| `changed-only` | docs | `true` | No PR, só os casos cujas fontes ou arquivo de caso mudaram |
| `max-cost-usd` | docs | `2` | Teto de custo do eval |
| `fail-on-error` | docs | `false` | `true` reprova o `Eval` quando um caso falha |
| `dev-dependency-check` | assets | `true` | Falha o PR para `main` ou `release/*` se o `pyproject.toml` fixa pré-release |
| `extra-patterns` | assets | vazio | Regexes extras de pré-release, uma por linha |
| `resources`, `python-version`, `install`, `tests-dir`, `qt`, `requirements` | assets | como no [`assets-ci`](#módulo-de-assets) | Idem |

Secrets: `notion-token` (obrigatório, leitura), `notion-sync-token` (opcional; sem ele o PR não é
preenchido na evidência) e, no docs, `claude-code-oauth-token` (obrigatório).

### Exemplo: repo de docs

```yaml
# Maria-Cacau-Docs/.github/workflows/pr.yml
name: pr

on:
  pull_request:
    types: [opened, synchronize, reopened, ready_for_review]

permissions: {}

jobs:
  pipeline:
    permissions:
      actions: write
      contents: read
      pull-requests: read
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/docs-pipeline.yml@v2
    with:
      pr-title: true
    secrets:
      notion-token: ${{ secrets.NOTION_EVIDENCE_TOKEN }}
      claude-code-oauth-token: ${{ secrets.CLAUDE_CODE_OAUTH_TOKEN }}
```

```yaml
# Maria-Cacau-Docs/.github/workflows/pre-merge.yml
# O nome do arquivo fica: é ele que o webhook dispara.
name: pre-merge

on:
  workflow_dispatch:

permissions: {}

jobs:
  evidence:
    permissions:
      actions: write
      pull-requests: read
      contents: read
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/evidence-sweep.yml@v2
    secrets:
      notion-token: ${{ secrets.NOTION_EVIDENCE_TOKEN }}
```

```yaml
# Maria-Cacau-Docs/.github/workflows/recheck.yml
name: recheck

on:
  pull_request:
    types: [edited]

permissions: {}

jobs:
  recheck:
    permissions:
      actions: write
      pull-requests: read
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/recheck.yml@v2
    secrets:
      notion-token: ${{ secrets.NOTION_EVIDENCE_TOKEN }}
```

### Exemplo: módulo de assets

O `pre-merge.yml` e o `recheck.yml` são iguais aos do docs. O `release.yml` não muda.

```yaml
# MC-Assets/.github/workflows/pr.yml
name: pr

on:
  pull_request:
    types: [opened, synchronize, reopened, ready_for_review]

permissions: {}

jobs:
  pipeline:
    permissions:
      actions: write
      contents: read
      pull-requests: read
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/assets-pipeline.yml@v2
    with:
      pr-title: true
    secrets:
      notion-token: ${{ secrets.NOTION_EVIDENCE_TOKEN }}
      notion-sync-token: ${{ secrets.NOTION_EVIDENCE_SYNC_TOKEN }}
```

### Limites

- Mudar a label `no-evidence` não dispara nada: reexecute o job `Evidence` ou edite a descrição (o `recheck` reavalia)
- Enquanto uma branch aberta ainda tem o `pre-merge.yml` antigo rodando em `pull_request`, o sweep e o `recheck` listam `pr.yml, pre-merge.yml`
- Os pipelines chamam `evidence.yml@v2` deste repo: só funcionam depois que a major `v2` se move para a versão que os traz

## Pipeline de PR: módulo Python

Um módulo Python com testes de UI (o `MC-DesignSystem`) tem **um** workflow por PR, o `pr.yml` do
consumidor, que chama o `module-pipeline`. Ele reúne o que hoje são quatro arquivos (`ci`,
`pre-merge`, `ui-snapshot`, `workflow-audit`); o `ui-snapshot-accept` continua separado, porque é uma
pessoa que o dispara. O padrão está no
[README dos fluxos do KingsActions](https://github.com/Kings-Platform/KingsActions/blob/main/.github/workflows/README.md).

```mermaid
flowchart LR
  V[Verify] --> L[Lint] --> T[Tests] --> R[Result]
  V --> S[Snapshot] --> R
  V --> D["Site (opcional)"] --> R
  V --> E[Evidence] --> R
```

| Workflow | Para quê |
|---|---|
| [`module-pipeline`](.github/workflows/module-pipeline.yml) | Módulo Python: `Verify`, `Lint`, `Tests`, `Snapshot`, `Site` (opcional), `Evidence` e `Result` |
| [`module-site-publish`](.github/workflows/module-site-publish.yml) | Publica o site de documentação do módulo no GitHub Pages, depois da release |

O `recheck`, o `evidence-sweep` e o `evidence` são os mesmos do [pipeline de docs e assets](#pipeline-de-pr-docs-e-assets).

### O que cada job faz

| Job | Faz | Roda |
|---|---|---|
| `Verify` | Título do PR (só com `pr-title: true`), dependência de pré-release no `pyproject.toml` (PR para `main` ou `release/*`), auditoria dos workflows (zizmor, falha em `high`). Só as regras do PR: o código é do `Lint`. Todo passo roda depois do checkout, então uma execução lista todos os problemas | Sempre; título e dependência só em PR |
| `Lint` | No `ubuntu-latest`: `ruff check .`, `ruff format --check .` e, se o repositório tem `pylintrc.toml` na raiz, `pylint --rcfile pylintrc.toml --recursive=y <pylint-target>`. Todos bloqueiam e todos sempre rodam, então uma execução lista os problemas de ambas as ferramentas. Sem o `pylintrc.toml` o pylint é pulado, com um aviso (o módulo ainda não adotou). As duas só leem o código: instala a ferramenta, não o projeto | Depois do `Verify`; roda também em rascunho |
| `Tests` | Em cada perna da matriz (`os` × `python-versions`): compila, roda os testes (`qt` opcional) e, só na primeira perna, builda o pacote sem publicar. É o que o `module-ci` rodava, menos o ruff | Depois do `Lint`: um `Lint` vermelho não gasta o runner dos testes |
| `Snapshot` | O wrapper [`ui-snapshot`](#testes-de-ui-snapshots) no runner Windows: compara as imagens com os baselines, commita as novas como bot e pede aceite para as alteradas | PR, depois do `Verify`; roda também em rascunho |
| `Site` | Monta o site de documentação (`python -m docs_site`) com os textos da wiki, usando a branch `pr-<n>` dela quando existe, e guarda o resultado como artefato. Roda no runner do snapshot (Windows), para as imagens que ele gera saírem com a mesma fonte. Não publica | PR, depois do `Verify`, só com `site: true` |
| `Evidence` | Rascunho passa; label `no-evidence` passa; senão exige EVD `Aprovada` na seção `Evidências`, e preenche o PR na evidência | PR, depois do `Verify` |
| `Result` | Só verde se todos os anteriores passaram. Pulado só conta como verde para `Snapshot`, `Site` e `Evidence`, e só quando é pulado de verdade (push, ou módulo sem site); um `Verify` ou `Lint` vermelho mantém o `Result` vermelho, mesmo com o `Tests` pulado por causa dele | Sempre |

O `Tests` é um job, e não uma chamada ao `module-ci`, pelo mesmo motivo do `Python` no
[`assets-pipeline`](#pipeline-de-pr-docs-e-assets): o grupo de `concurrency` do `python-module-ci` cancelaria a execução a
cada evento do PR. Por isso o ruff saiu do `Tests` e foi para o `Lint`: roda uma vez, em segundos, e
não precisa do projeto instalado.

**Nomes dos checks.** Com o job do consumidor chamado `pipeline`: `pipeline / Verify`, `pipeline / Lint`, `pipeline / Tests`
(uma entrada por perna da matriz), `pipeline / Snapshot / commands`, `pipeline / Snapshot / snapshot / snapshot`,
`pipeline / Evidence / evidence / evidence` e `pipeline / Result`. **O único a exigir é
`pipeline / Result`**: nenhum outro nome depende da matriz ou do snapshot existir.

### Snapshot: o que mudou de lugar e o que não mudou

O fluxo é o do [`ui-snapshot`](#testes-de-ui-snapshots), sem alteração; só muda quem o chama. O que
o comentário fixo, o checkbox, os labels e o aceite procuram, e por quê continuam valendo dentro do pipeline:

| Peça | Como é encontrada | No pipeline |
|---|---|---|
| Comentário fixo | Marcador `<!-- ui-snapshot -->` escrito pelo bot, no PR | Igual: não depende de run, job ou check |
| Checkbox de aceite | `issue_comment: edited` no arquivo `ui-snapshot-accept.yml` da `main` do consumidor | Igual: é outro workflow e lê o comentário, não o pipeline |
| Labels `snapshots:accept` e `snapshots:all` | Evento `pull_request: labeled`, lido pelo próprio aceite | Opcional: só vale se o `ui-snapshot-accept.yml` do consumidor escutar `labeled`, e aí cada label posta no PR vira uma execução extra. O `MC-DesignSystem` usa só o checkbox |
| Imagens do comentário | Branch órfã `snapshots-preview`, pasta `<pr>/<run>/<id>/` | O `<run>` agora é a execução do `pr.yml`; só muda o número |
| Link `Execução` do comentário | `GITHUB_RUN_ID` | Aponta para a execução do pipeline inteiro |
| Artefato `ui-snapshot` | Nome fixo, 7 dias | Reexecutar o `Snapshot` na mesma execução (o `Verify` reexecutado leva os jobs seguintes junto) substitui o artefato; o upload do KingsActions precisa de `overwrite`, senão o segundo falha |
| Commit de baselines | O bot (`snapshot-commit`) na branch do PR | O push é um `synchronize`: roda o pipeline inteiro de novo e cancela a execução em andamento |

Nada procura o `Snapshot` por nome de workflow, de job ou de check. Quem procura por nome são o
`recheck` e o sweep, e só pelos jobs `Verify` e `Evidence`.

| O que o `Snapshot` encontra | `Snapshot` | Depois |
|---|---|---|
| Tudo igual | Verde. Um comentário que ainda pedia aceite é reescrito como "sem diferenças" | |
| Só imagens novas | Gera, prova com uma segunda execução, commita como bot, põe o label `new-components` e comenta | O commit dispara o pipeline do commit novo; o `Result` que vale é o dele |
| Imagens alteradas ou com erro | Vermelho, comentário com antes, depois, diff e o checkbox | `Result` vermelho até alguém aceitar |
| Sem arquivos de teste de snapshot | O `commands` avisa e o `Snapshot` termina verde sem rodar | Verde |
| PR de fork | Só compara e escreve o resumo da execução; nada é commitado nem comentado, e imagem nova também reprova | |

**Aceitar.** O `ui-snapshot-accept` regenera, prova, commita como bot e reescreve o comentário. O commit
é um push novo, então o pipeline roda inteiro no commit novo e o `Result` vermelho que ficou é o do
commit antigo, que o PR já não mostra. Dois casos não passam por esse caminho:

- **Sem a chave do bot** (`actions-bot-private-key`), o commit sai com o token padrão do Actions, que
  não dispara workflow: o commit novo fica sem nenhum check e o PR espera um `Result` que não chega.
- **Aceite que não muda nenhum arquivo** (o comentário diz "Nenhuma alteração de referência pendente"):
  não há commit novo, então o `Result` vermelho continua o do commit atual. Use *Re-run failed jobs*: o
  `Snapshot` compara de novo e o `Result` é refeito.

O aceite não roda para PR de fork nem para PR cuja branch é `main`, `develop` ou `epic/**`: num PR de
`epic/**` o `Snapshot` vermelho não tem aceite pelo bot, e as imagens são aceitas nos PRs que alimentam a épica.

### Eventos, labels e reexecução

O `pr.yml` escuta só `opened`, `synchronize`, `reopened` e `ready_for_review`: abrir um PR com labels
dispara **uma** execução, não uma por label. O que um label ou a edição do PR muda é lido na hora, no
job que depende dele:

| Mudança | Quem lê | Como reavaliar |
|---|---|---|
| Título editado | `Verify`, passo `PR title` | O `recheck` reexecuta o `Verify` quando o veredito muda. **Reexecutar o `Verify` reexecuta os jobs depois dele** (`Lint`, `Tests`, `Snapshot`, `Evidence`, `Result`) |
| Descrição editada, EVD aprovada no Notion | `Evidence` | O `recheck` e o `evidence-sweep` reexecutam só o `Evidence` e o `Result` |
| Label `no-evidence` | `Evidence` | Não dispara nada: reexecute o job `Evidence` (*Re-run job*) ou edite a descrição |
| Label `snapshots:accept` ou `snapshots:all` | O `ui-snapshot-accept`, se o consumidor escutar labels | É o aceite; não precisa reexecutar nada |
| Saída de rascunho | `Evidence` | `ready_for_review` roda o pipeline de novo |

### Inputs

| Input | Padrão | O que faz |
|---|---|---|
| `pr-title` | `false` | `true` exige o tipo de release no título. O `check_pr.py` lê essa linha no `pr.yml` do consumidor |
| `dev-dependency-check` | `true` | Falha o PR para `main` ou `release/*` se o `pyproject.toml` fixa pré-release |
| `extra-patterns` | vazio | Regexes extras de pré-release, uma por linha |
| `ruff-version` | `0.17.7` | Versão do ruff do `Lint` |
| `pylint-version` | `4.2.0` | Versão do pylint. Roda só se o repositório tem `pylintrc.toml`; sem ele o passo é pulado, com um aviso. Não tem input para desligar |
| `pylint-target` | `src` | Pasta do código que o pylint lê, recursivamente |
| `qt` | `false` | `true` para testes Qt: bibliotecas do Qt no Linux e plataforma offscreen |
| `install` | `.[test]` | Alvo do `pip install` do `Tests` e do `Snapshot` (vazio = não instala) |
| `tests-dir` | `tests` | Pasta dos testes |
| `artifacts` | vazio | Glob de arquivos enviados quando os testes falham (diffs de imagem) |
| `python-versions`, `os` | `["3.13"]`, `["ubuntu-latest"]` | Matriz do `Tests`, listas JSON |
| `snapshot-runs-on` | `windows-2025` | Runner do `Snapshot` e do `Site`, fixado: os baselines dependem do sistema e das fontes |
| `snapshot-fonts-command` | `python -m tests.support.snapshot --fonts` | Confere as fontes antes dos testes (vazio = pula) |
| `snapshot-tests` | `tests/snapshots/test_snapshots.py` | Arquivos de teste de snapshot; se algum não existe, o `Snapshot` é pulado |
| `snapshot-marker` | `snapshot` | Marker do pytest |
| `snapshot-baselines` | `tests/snapshots` | Única pasta que vira commit |
| `snapshot-report` | `snapshot-report.json` | Relatório JSON dos testes de snapshot |
| `snapshot-qt-platform` | `offscreen` | Plataforma do Qt dos snapshots: `offscreen` (sem janela) ou `windows` (estilo nativo do Windows, que pega bugs de tamanho que o `offscreen` esconde) |
| `site` | `false` | `true` também monta o site de documentação, sem publicar |

Secrets: `notion-token` (obrigatório, leitura), `notion-sync-token` (opcional; sem ele o PR não é
preenchido na evidência) e `actions-bot-private-key` (sem ela o commit dos baselines não dispara o
pipeline de novo; ver [Snapshot](#snapshot-o-que-mudou-de-lugar-e-o-que-não-mudou)).

### Exemplo: MC-DesignSystem

O job `pipeline` precisa da união das permissões dos jobs de dentro: `contents: write`,
`pull-requests: write` e `issues: write` são do `Snapshot` (commit e comentário), `actions: write` é do `Evidence`.
Cada job de dentro recebe só a sua.

```yaml
# MC-DesignSystem/.github/workflows/pr.yml
name: pr

on:
  pull_request:
    types: [opened, synchronize, reopened, ready_for_review]

permissions: {}

jobs:
  pipeline:
    permissions:
      actions: write
      contents: write
      issues: write
      pull-requests: write
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/module-pipeline.yml@v2
    with:
      pr-title: true
      qt: true
      # install: '.[test]'
      # tests-dir: tests
      # artifacts: tests/**/diff_*.png   # enviado só se os testes falharem
      # python-versions: '["3.13"]'
      # os: '["ubuntu-latest", "macos-latest"]'
    secrets:
      notion-token: ${{ secrets.NOTION_EVIDENCE_TOKEN }}
      notion-sync-token: ${{ secrets.NOTION_EVIDENCE_SYNC_TOKEN }}
      actions-bot-private-key: ${{ secrets.KINGS_ACTIONS_BOT_PRIVATE_KEY }}
```

```yaml
# MC-DesignSystem/.github/workflows/pre-merge.yml
# O nome do arquivo fica: é ele que o webhook dispara.
name: pre-merge

on:
  workflow_dispatch:

permissions: {}

jobs:
  evidence:
    permissions:
      actions: write
      pull-requests: read
      contents: read
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/evidence-sweep.yml@v2
    secrets:
      notion-token: ${{ secrets.NOTION_EVIDENCE_TOKEN }}
      notion-sync-token: ${{ secrets.NOTION_EVIDENCE_SYNC_TOKEN }}
```

```yaml
# MC-DesignSystem/.github/workflows/recheck.yml
name: recheck

on:
  pull_request:
    types: [edited]

permissions: {}

jobs:
  recheck:
    permissions:
      actions: write
      pull-requests: read
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/recheck.yml@v2
    secrets:
      notion-token: ${{ secrets.NOTION_EVIDENCE_TOKEN }}
```

O `ui-snapshot-accept.yml`, o `release.yml`, o `dev-release.yml`, o `wiki-sync.yml`, o `code-standardize.yml` e o `zizmor.yml` ficam como estão.

### Site de documentação no GitHub Pages

No PR, `site: true` no `pr.yml` monta o site. Para publicar, o `release.yml` do módulo ganha um job
depois da release. O recomendado é o job no próprio `release.yml`, com a action `module-site-publish`:
o grafo mostra um card só, `deploy / site`, com o endereço publicado (ao lado do `deploy / package`,
do PyPI):

```yaml
  site:
    name: deploy / site
    needs: release
    if: needs.release.outputs.released == 'true'
    runs-on: windows-2025
    environment:
      name: github-pages
      url: ${{ steps.site.outputs.page-url }}
    concurrency:
      group: pages-deploy
      cancel-in-progress: false
    permissions:
      contents: read
      pull-requests: read
      pages: write
      id-token: write
    steps:
      - id: site
        uses: Maria-Cacau/Maria-Cacau-Actions/actions/module-site-publish@v2
        with:
          tag: ${{ needs.release.outputs.tag }}
```

Num job só, o build roda com as permissões do Pages e um deploy que falha refaz o build. O workflow
`module-site-publish.yml` continua existindo (um job só, com os mesmos valores) para quem aceita o nome
aninhado no grafo:

```yaml
  site:
    needs: release
    permissions:
      contents: read
      pull-requests: read
      pages: write
      id-token: write
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/module-site-publish.yml@v2
    with:
      released: ${{ needs.release.outputs.released }}
      tag: ${{ needs.release.outputs.tag }}
```

- Monta a partir da tag da release e espera o `wiki-sync` daquele merge, para os textos não saírem antigos
- Nunca liga o Pages. Antes do primeiro uso, o dono liga em Settings → Pages → Source: GitHub Actions;
  enquanto está desligado, o passo de checagem falha e diz isso

### O que o consumidor apaga

| Arquivo | Por quê |
|---|---|
| `.github/workflows/ci.yml` | O `Tests` e o ruff estão no pipeline. O gatilho de `push` na `main` também sai: o `release.yml` já roda o mesmo CI no merge, e os dois juntos rodavam os testes duas vezes |
| `.github/workflows/ui-snapshot.yml` | É o job `Snapshot` |
| `.github/workflows/workflow-audit.yml` | É um passo do `Verify` |
| `.github/workflows/pre-merge.yml` | Troca de conteúdo: deixa de ser o check de PR e vira só o sweep da evidência |

Fora dos workflows, o ruleset `required-checks` troca os quatro checks de hoje (`ci / module-ci / ...`,
`pre-merge / evidence / evidence`, `pre-merge / pr-title / pr-title`, `workflow-audit / audit / audit`)
por `pipeline / Result`, e a tabela de checks do `CONTRIBUTING.md` acompanha. O `ui-snapshot` não era
check obrigatório e passa a valer, porque o `Result` o inclui.

### Limites

- O módulo só migra depois que a major `v2` deste repo se move para a versão que traz o `module-pipeline`
- O `required-checks` do `MC-DesignSystem` vale também para `epic/**`: uma épica que ainda tem o layout antigo não
  produz `pipeline / Result`. Enquanto isso, o ruleset precisa de um conjunto de checks para a `main` e outro para
  as épicas antigas, ou a épica recebe a `main` antes
- O `Snapshot` roda no Windows em todo evento do PR, rascunho inclusive, como o `ui-snapshot` já fazia
- Um módulo sem `tests/snapshots/test_snapshots.py` passa pelo `Snapshot` sem rodar nada

## Pipeline de PR: app

O app PyQt (`Maria-Cacau-App`) tem **um** workflow por PR, o `pr.yml` do consumidor, que chama o
`app-pipeline`. Ele reúne o `app-ci` e o PR de `pre-merge` (evidência) e acrescenta a auditoria dos
workflows, a checagem de dependência de pré-release e o `Lint` (ruff e pylint). O `recheck` e o `evidence-sweep` são os mesmos do
[pipeline de docs e assets](#pipeline-de-pr-docs-e-assets). O padrão está no
[README dos fluxos do KingsActions](https://github.com/Kings-Platform/KingsActions/blob/main/.github/workflows/README.md).

```mermaid
flowchart LR
  V[Verify] --> L[Lint] --> T[Tests] --> R[Result]
  V --> D["Docs (PR para develop)"] --> R
  V --> E[Evidence] --> R
```

| Workflow | Para quê |
|---|---|
| [`app-pipeline`](.github/workflows/app-pipeline.yml) | App PyQt: `Verify`, `Lint`, `Tests`, `Docs`, `Evidence` e `Result` |

### O que cada job faz

| Job | Faz | Roda |
|---|---|---|
| `Verify` | Título do PR (só com `pr-title: true`), dependência de pré-release no `pyproject.toml` (PR para `main` ou `release/*`), auditoria dos workflows (zizmor, falha em `high`). Só as regras do PR: o código é do `Lint`. Todo passo roda depois do checkout, então uma execução lista todos os problemas | Sempre; título e dependência só em PR |
| `Lint` | No `ubuntu-latest`: `ruff check` no pacote (com `ruff: true`) e, se o repositório tem `pylintrc.toml` na raiz, `pylint --rcfile pylintrc.toml <pacote>`. Os dois bloqueiam e os dois sempre rodam, então uma execução lista os problemas de ambos. Sem o `pylintrc.toml` o pylint é pulado, com um aviso. As duas ferramentas só leem o código (as regras do pylint são `duplicate-code`, `unreachable` e `redefined-outer-name`, que não resolvem imports): instala a ferramenta, não o app nem as dependências dele | Depois do `Verify`; roda também em rascunho |
| `Tests` | No `windows-2025`, do mais barato ao mais caro, parando no primeiro que falha: instala o projeto, compila o pacote, importa todos os módulos, smoke tests e testes unitários, e então a [trava de cobertura](#trava-de-cobertura). É o `pyqt-app-ci` sem o ruff; smoke e testes são pulados, com aviso, enquanto a pasta não existe | Depois do `Lint`: um `Lint` vermelho não gasta o runner do Windows; roda também em rascunho |
| `Docs` | Ajuda do app, no `ubuntu-latest`: a [regra de labels](#ajuda-do-pr-docs) e o build do site de ajuda. Os dois rodam sempre, então uma execução lista os dois problemas | PR com base `develop`, depois do `Verify`; roda também em rascunho |
| `Evidence` | Rascunho passa; label `no-evidence` passa; senão exige EVD `Aprovada` na seção `Evidências`, e preenche o PR na evidência | PR, depois do `Verify` |
| `Result` | Só verde se todos os anteriores passaram. Pulado só conta como verde para `Docs` e `Evidence`, e só quando é pulado de verdade (push, ou base que não é `develop`); um `Verify` ou `Lint` vermelho (ou cancelado) mantém o `Result` vermelho, mesmo com o `Tests` pulado por causa dele | Sempre |

O `Tests` é um job, e não uma chamada ao `pyqt-app-ci`, por dois motivos: o grupo de `concurrency` dele
cancelaria a execução a cada evento do PR (e não só a cada commit novo), e o ruff dele rodaria uma segunda
vez, já que o `Lint` o roda. O `ruff check` é só no pacote, como o `app-ci`: não há `ruff format --check`.

**Nomes dos checks.** Com o job do consumidor chamado `pipeline`: `pipeline / Verify`, `pipeline / Lint`, `pipeline / Tests`,
`pipeline / Evidence / evidence / evidence` e `pipeline / Result`. **O único a exigir é `pipeline / Result`.**

### Ajuda do PR (Docs)

A ajuda do app mora na wiki do repositório (`<repo>.wiki.git`). A mudança de ajuda de um PR é a branch
`pr-<número>` dessa wiki (ver [Wiki publicada no merge](#wiki-publicada-no-merge)). O job lê as labels na
hora (não do evento) e aplica:

| Label do PR | Resultado |
|---|---|
| `no-docs` | Passa, junto com qualquer outra label. Nem lê a wiki |
| `enhancement` | Falha, dizendo o que falta e as duas saídas, se a wiki não tem a branch `pr-<número>`; passa se tem |
| `bug`, `tests`, `CI-CD`, `gitflow-sync` | Passam |
| `documentation` | Passa: não pede mudança de ajuda |
| Nenhuma label | Passa: a regra só exige ajuda de `enhancement` |
| Várias | `enhancement` ainda exige a ajuda, a menos que haja `no-docs` |
| Wiki inacessível | Falha com mensagem clara, nunca passa. Só quando a regra precisa ler a wiki (`enhancement` sem `no-docs`) |

**PR de épica** (branch de origem `epic/*`, no próprio repo): a ajuda chegou pelos PRs menores, então a
épica não tem branch `pr-<número>`. Ela passa quando a wiki publicada tem o commit `Merge wiki for #<n>`
(o que o `wiki-sync` escreve ao publicar) de ao menos um PR mergeado na épica. Os PRs mergeados vêm da API,
em até 3 páginas de 100 PRs fechados, os mais recentes primeiro. Uma branch `epic/*` de fork não conta como
épica.

**O site.** Qualquer que seja a label, o job monta o site de ajuda: clona a wiki (a branch `pr-<número>` se
existe, senão a publicada) na pasta `DOCS_WIKI`, instala `tools/docs_site/requirements.txt` e roda
`python -m tools.docs_site`. Saída diferente de zero falha o job, e as últimas 10 linhas da saída (já em
português) viram a anotação do erro. Sem `tools/docs_site` no checkout (a `develop` ainda não tem), o passo
é pulado com um aviso. O código do PR roda num passo sem token: a wiki é lida com o token só de leitura
em passos anteriores.

**Reexecução.** Uma label posta depois da execução não dispara o pipeline. O job `docs` do
[`recheck`](.github/workflows/recheck.yml) escuta `labeled` e `unlabeled` de `enhancement` e `no-docs`,
espera a execução terminar e reexecuta o job `Docs` (e o `Result`) com a action
[`job-rerun`](https://github.com/Kings-Platform/KingsActions#example-re-run-one-job) do KingsActions, sem
commit novo. Não calcula veredito: a regra relê as labels ao rodar de novo, então toda troca dessas duas
labels reexecuta o job, mesmo quando o resultado seria o mesmo. O consumidor precisa de `types: [edited, labeled,
unlabeled]` no `recheck.yml` (ver o exemplo abaixo), e da label `no-docs` criada no repo.
O PR de fork não é reexecutado: o token dele não reexecuta jobs.

### Trava de cobertura

O `Tests` mede a cobertura enquanto roda os mesmos testes de antes (os testes rodam **uma vez**) e, no fim, uma trava
confere dois números, os dois bloqueantes desde o início: **80% das linhas que o PR adiciona ou altera** e **80% no
total**. Quem trava é a action [`coverage-gate`](https://github.com/Kings-Platform/KingsActions#example-coverage-gate)
do KingsActions; os limites ficam fixos no `app-pipeline.yml`, e não são inputs: um PR do app não pode baixar o próprio limite, nem pelo `pr.yml` nem pelo `pyproject.toml` (o `fail_under` do coverage e uma tabela `[tool.diff_cover]` nunca são lidos).

- **Opt-in pelo repositório.** O passo `Coverage on` liga o `pytest-cov` só se o repositório configura cobertura (tabela
  `[tool.coverage]` no `pyproject.toml`, ou `.coveragerc`). Sem ela, os dois passos pulam com um aviso e nada muda. É por
  isso que a `main` do app (v5), sem essa configuração, não é afetada, e a `develop` (v6), com ela, é.
- **O que medir e omitir** fica no `pyproject.toml` do app (`source`, `omit`, `relative_files = true`, para os caminhos casarem
  com o diff). O resumo do job lista o que está omitido, então um `omit` ampliado aparece no review.
- **Linhas novas** são `git diff origin/<base>...HEAD`: o diff contra o ancestral comum com a base do PR. Um PR cuja branch
  está atrás da base não responde pelas linhas dos outros, e um PR sem código medido alterado (docs, CI) passa.
- **Saída:** o resumo do job traz os dois números e as linhas novas sem teste, e, quando reprova, as linhas são anotadas no
  PR. Não comenta no PR e não pede permissão de escrita. Reprovar a trava reprova o `Tests` e, portanto, o `Result`.
- Em `push` (sem base de PR) a trava é pulada.

### PRs de release e de sync

| PR | `Verify` | `Tests` | `Evidence` |
|---|---|---|---|
| `release/X.Y.Z` → `main` (aberto pelo `pr-release`, título `Release X.Y.Z`, sem label) | A dependência de pré-release é checada (a base é `main`): o `pyproject.toml` da release não pode fixar `-dev` nem `.devN`. O título não é checado (`pr-title: false`) | Roda, depois do `Lint` | Igual ao `pre-merge` de hoje: sem a label `no-evidence` e sem EVD na descrição, falha. O PR de release precisa de uma das duas |
| Sync (`gitflow-sync`, com `no-evidence`) → `develop` ou `epic/**` | A base não é guardada: a checagem de dependência é pulada pela própria action | Roda, depois do `Lint` | A label `no-evidence` passa |

`Docs` roda só nos PRs com base `develop`: o de release e o de épica pulam, sem falhar. O de sync para a
`develop` roda, e a label `gitflow-sync` passa.

### Eventos e reexecução

O `pr.yml` escuta só `opened`, `synchronize`, `reopened` e `ready_for_review`: abrir um PR com labels
dispara **uma** execução, não uma por label (o `pre-merge` de hoje também escuta `labeled`, `unlabeled`,
`edited` e `converted_to_draft`). Concorrência, permissões e reexecução são as do
[pipeline de módulo](#eventos-labels-e-reexecução): o `recheck` reexecuta o `Verify` (título) ou só o
`Evidence` (descrição) quando a edição muda o veredito (reexecutar o `Verify` reexecuta o `Lint`, o `Tests` e o
`Result`; o `Docs` e o `Evidence` também dependem dele), e uma label `no-evidence` posta depois pede
*Re-run job* no `Evidence`. Já as labels `enhancement` e `no-docs` fazem o `recheck` reexecutar o job
`Docs` (ver [Ajuda do PR](#ajuda-do-pr-docs)).

### Inputs

| Input | Padrão | O que faz |
|---|---|---|
| `pr-title` | `false` | `true` exige o tipo de release no título. O app deixa desligado: os títulos dele não têm tipo |
| `dev-dependency-check` | `true` | Falha o PR para `main` ou `release/*` se o `pyproject.toml` fixa pré-release |
| `extra-patterns` | vazio | Regexes extras de pré-release, uma por linha |
| `ruff` | `true` | Roda o `ruff check` no pacote, no `Lint` |
| `ruff-version` | `0.17.7` | Versão do ruff |
| `pylint-version` | `4.2.0` | Versão do pylint. Roda só se o repositório tem `pylintrc.toml`; sem ele o passo é pulado, com um aviso. Não tem input para desligar |
| `runs-on` | `windows-2025` | Runner do `Tests`, fixado porque o Qt tem a plataforma real no Windows |
| `timeout` | `15` | Timeout do `Tests`, em minutos |
| `package` | `maria_cacau` | Pacote do app: compilado, importado e lintado |
| `python-version` | vazio | Vazio = o do `.python-version`, senão 3.13 |
| `install` | `.[test]` | Alvo do `pip install`. Um extra que o projeto não declara só gera um aviso do pip |
| `import-exclude` | vazio | Globs de módulos que a checagem de import ignora, um por linha |
| `smoke-tests`, `smoke-timeout` | `tests/smoke`, `300` | Pasta dos smoke tests (pulada se não existir) e segundos até serem mortos |
| `tests` | `tests` | Pasta dos testes unitários, sem o smoke (pulada se não existir) |

Secrets: `notion-token` (obrigatório, leitura) e `notion-sync-token` (opcional; sem ele o PR não é
preenchido na evidência).

### Exemplo: Maria-Cacau-App

O job `pipeline` precisa da união das permissões dos jobs de dentro: `actions: write` é do `Evidence`,
`contents: read` e `pull-requests: read` são do `Verify` e do `Docs` (que lê a wiki); o `Lint` só usa `contents: read`.

```yaml
# Maria-Cacau-App/.github/workflows/pr.yml
name: pr

on:
  pull_request:
    types: [opened, synchronize, reopened, ready_for_review]

permissions: {}

jobs:
  pipeline:
    permissions:
      actions: write
      contents: read
      pull-requests: read
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/app-pipeline.yml@v2
    with:
      pr-title: false
      ruff: false   # só na main, que ainda tem achados do ruff; develop e épicas deixam o padrão
    secrets:
      notion-token: ${{ secrets.NOTION_EVIDENCE_TOKEN }}
      notion-sync-token: ${{ secrets.NOTION_EVIDENCE_SYNC_TOKEN }}
```

```yaml
# Maria-Cacau-App/.github/workflows/pre-merge.yml
# O nome do arquivo fica: é ele que o webhook dispara.
name: pre-merge

on:
  workflow_dispatch:

permissions: {}

jobs:
  evidence:
    permissions:
      actions: write
      pull-requests: read
      contents: read
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/evidence-sweep.yml@v2
    secrets:
      notion-token: ${{ secrets.NOTION_EVIDENCE_TOKEN }}
      notion-sync-token: ${{ secrets.NOTION_EVIDENCE_SYNC_TOKEN }}
```

```yaml
# Maria-Cacau-App/.github/workflows/recheck.yml
name: recheck

on:
  pull_request:
    types: [edited, labeled, unlabeled]

permissions: {}

jobs:
  recheck:
    permissions:
      actions: write
      pull-requests: read
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/recheck.yml@v2
    secrets:
      notion-token: ${{ secrets.NOTION_EVIDENCE_TOKEN }}
```

O `pr.yml` do app não muda: o `Docs` usa as permissões que o `pipeline` já tem. O `recheck.yml`
só roda o `Verify` e o `Evidence` em `edited`, e só o `Docs` em `labeled` e `unlabeled` de `enhancement` e
`no-docs`; as outras labels não fazem nada.

O `Verify` audita os workflows do app, que hoje não têm auditoria. A política padrão do zizmor só aceita tag
móvel (`@v2`) para `actions/*` e `Kings-Platform/*`; sem o arquivo abaixo na raiz, as chamadas a
`Maria-Cacau/*` do app viram 6 achados `high` e o `Verify` fica vermelho:

```yaml
# Maria-Cacau-App/zizmor.yml
rules:
  unpinned-uses:
    config:
      policies:
        actions/*: ref-pin
        Kings-Platform/*: ref-pin
        Maria-Cacau/*: ref-pin
        "*": hash-pin
  # actionlint rejeita a sintaxe `$/`, então workflows do próprio repo mantêm o `./`.
  self-repository:
    disable: true
```

### CI no dev release e na distribuição

Os wrappers `app-dev-release`, `app-snapshot` (o apelido) e `app-distribution` rodam o CI do app antes do
build, com os valores do app (`windows-2025`, pacote `maria_cacau`). Um CI vermelho nunca builda. O CI é o
`pyqt-app-ci` do KingsActions: tem o próprio `ruff check`, porque aqui não há `Verify`.

| Input | Padrão | Wrapper | O que faz |
|---|---|---|---|
| `ci` | `false` | Os três | `true` liga o CI. No `app-distribution` só roda quando a versão mudou, e não há como pular |
| `skip-ci` | `false` | `app-dev-release` e `app-snapshot` | Com `ci`: pula o CI e builda o pre-release mesmo assim, para um build que precisa chegar ao QA antes dos testes ficarem prontos. As notas da release abrem com um aviso de que o CI foi pulado e por quem |
| `skip-installer-test` | `false` | `app-dev-release` e `app-snapshot` | Com `installer`: pula o teste do instalador e publica mesmo assim. As notas da release abrem com um aviso. Independe do `skip-ci` |
| `install` | `.[test]` | Os três | Alvo do `pip install` do CI |
| `ruff` | `true` | Os três | Roda o `ruff check` no pacote |
| `import-exclude` | vazio | Os três | Globs de módulos que a checagem de import ignora |
| `include-package-data` | `tzdata` | Os três | Vale para o build, com ou sem CI: pacotes cujos arquivos de dados vão no `.exe`, separados por espaço. Faltando um, o build passa e o app quebra ao abrir. Com o design system como pacote (v6), use `tzdata mc_designsystem` |

Com `installer: true`, o instalador gerado é testado de verdade antes de publicar: instala, abre o app, atualiza a
partir da última release com instalador (quando existe) e desinstala. Se falhar, **nada é publicado**, e os logs e
prints ficam como artefato do run. Os wrappers já passam o que é do app: a pasta de dados (`~/.mariacacau`), o log e
como reconhecer uma janela de erro em português. Detalhes no
[KingsActions](https://github.com/Kings-Platform/KingsActions#installer-test).

O `ci` começa **desligado** porque nem toda branch do app passa com os padrões: a `main` tem achados do ruff
(sem configuração de ruff no `pyproject.toml`) e precisa de `ruff: false`; `develop` e épicas passam com os
padrões. Quem liga escolhe, por branch:

| Branch | `ci` | `ruff` | `install` |
|---|---|---|---|
| `main` | `true` | `false` | padrão (`main` não declara o extra `test`: o pip só avisa) |
| `develop`, `epic/**` | `true` | padrão | padrão |

```yaml
# Maria-Cacau-App/.github/workflows/app-dev-release.yml
name: app-dev-release

on:
  workflow_dispatch:
    inputs:
      bump:
        description: "Próxima versão a partir da última release (major para dev release de épica)"
        required: false
        type: choice
        options: [patch, minor, major]
        default: patch
      clear-cache:
        description: "Limpar o cache do Nuitka antes de rodar (rebuild limpo)"
        required: false
        type: boolean
        default: false
      skip-ci:
        description: "Pular o CI e gerar o pre-release mesmo assim (as notas da release avisam)"
        required: false
        type: boolean
        default: false

permissions:
  contents: write
  actions: write

jobs:
  app-dev-release:
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/app-dev-release.yml@v2
    with:
      bump: ${{ inputs.bump }}
      clear-cache: ${{ inputs.clear-cache }}
      ci: true
      skip-ci: ${{ inputs.skip-ci }}
      # ruff: false   # só na main
    secrets:
      actions-bot-private-key: ${{ secrets.KINGS_ACTIONS_BOT_PRIVATE_KEY }}
```

```yaml
# Maria-Cacau-App/.github/workflows/app-distribution.yml
name: app-distribution

on:
  push:
    branches: [main]
    paths: ['pyproject.toml']
  workflow_dispatch:
    inputs:
      clear-cache:
        description: "Limpar o cache do Nuitka antes de rodar (rebuild limpo)"
        required: false
        type: boolean
        default: false

permissions:
  contents: write
  pull-requests: read
  actions: write

jobs:
  app-distribution:
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/app-distribution.yml@v2
    with:
      clear-cache: ${{ inputs.clear-cache || false }}
      ci: true
      ruff: false   # a main ainda tem achados do ruff
    secrets:
      actions-bot-private-key: ${{ secrets.KINGS_ACTIONS_BOT_PRIVATE_KEY }}
```

### Depois da release do app

O `app-distribution` devolve dois outputs: `released` (`'true'` só quando esta execução publicou a release;
vazio se nada foi publicado, `'false'` se a release já existia) e `tag` (a tag criada). Um job que roda depois
só quando `released == 'true'` publica o site a partir dessa tag:

```yaml
jobs:
  app-distribution:
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/app-distribution.yml@v2
    secrets:
      actions-bot-private-key: ${{ secrets.KINGS_ACTIONS_BOT_PRIVATE_KEY }}

  site:
    needs: app-distribution
    if: needs.app-distribution.outputs.released == 'true'
    runs-on: ubuntu-latest
    environment:
      name: github-pages
      url: ${{ steps.site.outputs.page-url }}
    permissions:
      contents: read
      pull-requests: read
      pages: write
      id-token: write
    steps:
      - id: site
        uses: Kings-Platform/KingsActions/actions/site-publish@v2
        with:
          tag: ${{ needs.app-distribution.outputs.tag }}
          command: python -m docs_site
          site-dir: build/docs-site/site
```

### Dev release de módulo sem CI

O `module-dev-release` também aceita `skip-ci` (padrão `false`): o pre-release sai mesmo com o CI
vermelho ou por fazer, e as notas abrem com o aviso. O consumidor expõe a opção no `workflow_dispatch`:

```yaml
# MC-DesignSystem/.github/workflows/dev-release.yml
name: dev-release

on:
  workflow_dispatch:
    inputs:
      skip-ci:
        description: "Pular o CI e gerar o pre-release mesmo assim (as notas da release avisam)"
        required: false
        type: boolean
        default: false

permissions: {}

jobs:
  dev-release:
    permissions:
      contents: write
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/module-dev-release.yml@v2
    with:
      qt: true
      skip-ci: ${{ inputs.skip-ci }}
```

### O que o consumidor apaga

| Arquivo | Por quê |
|---|---|
| `.github/workflows/app-ci.yml` | O `Tests` e o ruff estão no pipeline |
| `.github/workflows/pre-merge.yml` | Troca de conteúdo: deixa de ser o check de PR e vira só o sweep da evidência |

Ficam como estão: `code-standardize.yml` e `pr-release.yml`. O `app-dev-release.yml` e o `app-distribution.yml`
ganham `ci` (e `skip-ci`, no primeiro). Nascem `pr.yml`, `recheck.yml` e `zizmor.yml`.

Fora dos workflows, o ruleset `required-checks` (`main`, `develop` e `epic/**`) troca os checks de hoje
(`pre-merge / evidence / evidence` e `app-ci / app-ci / pyqt-app-ci`) por `pipeline / Result`.

### Limites

- O app só migra depois que a major `v2` deste repo se move para a versão que traz o `app-pipeline`
- O `required-checks` vale para a `main`, `develop` e `epic/**`: uma branch que ainda tem o layout antigo não
  produz `pipeline / Result`. Migre `main`, `develop` e as épicas (nessa ordem, pelas sync) antes de trocar o
  ruleset, ou o PR da branch antiga espera um check que não chega
- O `workflow_dispatch` do sweep roda o `pre-merge.yml` da branch padrão; ele reexecuta o `Evidence` tanto do
  `pr.yml` quanto de um `pre-merge.yml` antigo, enquanto houver branch no layout antigo
- O `recheck` roda o arquivo da branch do PR: uma branch sem o `recheck.yml` não reavalia edições
- A auditoria de workflows é nova no app: ele só passa com o `zizmor.yml` acima

## Wiki publicada no merge

Mudança de wiki entra junto com o PR: ela é preparada na branch `pr-<número>` da wiki do repo
(`<repo>.wiki.git`), e o `wiki-sync` faz o merge dessa branch na wiki e apaga a branch quando o PR é
mergeado. PR sem branch na wiki não faz nada. Os documentos continuam na wiki; só a mudança fica
pendurada até o merge.

```yaml
# ex: MC-DesignSystem/.github/workflows/wiki-sync.yml
name: wiki-sync

on:
  pull_request:
    types: [closed]

permissions: {}

jobs:
  wiki-sync:
    # Só repassa o número do PR; nunca faz checkout do código do PR.
    if: github.event.pull_request.merged == true
    permissions:
      contents: write
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/wiki-sync.yml@v2
    with:
      pr-number: ${{ github.event.pull_request.number }}
    secrets:
      actions-bot-private-key: ${{ secrets.KINGS_ACTIONS_BOT_PRIVATE_KEY }}
```

## Regressão do app (release)

O `app-regression` é o workflow que ordena a regressão de um PR de release do app: dirige o app **instalado** pelos cenários
essenciais do Notion, valida a evidência e pede a aprovação de uma pessoa. Ele só ordena os jobs e guarda a aprovação. **O motor
(ler cenários, dirigir, evidência, comparar, relatório, veredito), os cenários, os dados de teste e os testes do motor ficam no
repo do app**, em `tests/regression/engine/`: cada passo roda o `cli.py` do checkout do repo chamador, então o PR que muda um
cenário muda o motor e o teste junto, no mesmo lugar.

```
Scenarios -> Build + Installer -> Regression -> Validate -> Approval -> Result
```

| Job | O que faz |
|---|---|
| `Scenarios` | Roda os testes do motor (`selftest`). Só a head `release/X.Y.Z` (ou `release/X.Y.Z-rótulo`) trabalha (as outras terminam com o `Result` verde de imediato). Espera o check `pipeline / Result` do SHA (limitado; falha dizendo o motivo), lê os cenários **ao vivo** do Notion (sem cópia: base não compartilhada com a integração falha com essa mensagem) e confere o registro |
| `Build + Installer` | O [`installer-check`](https://github.com/Kings-Platform/KingsActions) do KingsActions: compila, empacota e testa o instalador real (cobre o que seria um job `Installer` separado) e entrega o `.exe` como artefato `installer` |
| `Regression` | Windows: confere o sha256 do instalador, instala e dirige o app. Grava PNG por passo (sem marcas), um GIF por cenário e o `installer.json` com o sha256, a versão, o SHA da head e a **tree** do que foi compilado |
| `Validate` | Valores esperados × lidos, imagens × referências, diálogos inesperados; gera `results.json`, o relatório (`index.html` mais um `<id>.html` autocontido por cenário) e `SHA256SUMS`; sobe `evidencias-<versão>` e dá o veredito |
| `Approval` | Environment `release-evidence` do repo chamador; só roda se o `Validate` passou. Nada no código aprova: quem aprova é uma pessoa do environment |
| `Result` | O único check a exigir: verde se não é release ou se tudo passou. Um job que falhou, foi cancelado ou pulado deixa o `Result` vermelho |

Uma regressão por branch: um push novo cancela a anterior (inclusive uma esperando aprovação).

**A tree do que foi compilado.** No evento `pull_request` o `actions/checkout` sem `ref` compila o *merge ref* (head mais base no
instante da execução), não a head. O SHA da head, sozinho, não prova o que foi compilado; o `installer.json` guarda também
`git rev-parse HEAD^{tree}` do checkout. Nada compara essa tree com a do commit da `main` hoje: a `main` recompila em vez de publicar o instalador testado.

### Como o repo do app chama

```yaml
# Maria-Cacau-App/.github/workflows/regression.yml
name: regression

on:
  pull_request:
    branches: [main]

permissions: {}

jobs:
  regression:
    permissions:
      contents: read
      checks: read
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/app-regression.yml@v2
    with:
      app-id: D68E7972-373F-4899-9F20-06DF1460B5F2
      include-package-data: tzdata mc_designsystem
      # Enquanto os cenários essenciais não têm teste, os sem teste são listados no relatório mas não reprovam.
      allowed-missing: MCBDD-87 MCBDD-88 MCBDD-89 MCBDD-90 MCBDD-91 MCBDD-92 MCBDD-93 MCBDD-94 MCBDD-108
      references-dir: ''
    secrets:
      notion-token: ${{ secrets.NOTION_EVIDENCE_TOKEN }}
```

Inputs: `app-id` (obrigatório), `include-package-data`, `app-name`, `tests-dir` (`tests/regression`), `references-dir` (vazio =
`<tests-dir>/references`; um só lugar para trocar onde ficam as imagens aceitas), `allowed-missing` (vazio), `release-prefix`
(`release/`), `premerge-check` (`pipeline / Result`), `premerge-timeout-minutes` (45), `approval-environment`
(`release-evidence`), `notion-data-source`. O repo chamador precisa do environment com os revisores.

### O que o workflow espera do repo chamador

| Em `<tests-dir>/engine/` | Para quê |
|---|---|
| `cli.py <comando>` | `selftest`, `scenarios`, `resolution`, `run`, `validate`, `verdict` e `result`; as entradas chegam por variáveis de ambiente (`TESTS_DIR`, `HEAD_SHA`, `VERSION`, `REFERENCES_DIR`...) |
| `requirements-linux.txt`, `requirements-windows.txt` | Pacotes fixados dos jobs Linux e Windows |

O resto (cenários, registro, vocabulário, referências, o relatório, aceitar as imagens novas) está descrito no `tests/regression/README.md`
do [repo do app](https://github.com/Maria-Cacau/Maria-Cacau-App). O workflow que aceita as imagens de uma execução
(`regression-accept`) também mora lá, porque escreve nesse repo e usa o mesmo motor.

**Evidência:** o artefato `evidencias-<versão>` traz `index.html` e os `<id>.html` (abrem com duplo clique, imagens e GIF embutidos), `results.json`, os GIFs, as imagens, `installer.json`
(arquivo, versão, sha256, artefato, run, SHA da head e tree do instalador testado) e `SHA256SUMS`. A `main` não usa esse arquivo: o `app-distribution` compila o instalador de novo no merge.

### Contrato que o `installer-check` precisa cumprir

O `Build + Installer` usa o `installer-check` como está hoje mais o que ele ainda não expõe (sem isso o job `Build + Installer` não roda):

| | Nome | O que é |
|---|---|---|
| input | `installer-artifact` | Nome do artefato em que subir o `.exe` do instalador (`inno-setup.installer-path`); vazio = não sobe |
| output | `installer-sha256` | sha256 desse arquivo |
| output | `installer-name` | Nome do arquivo |

O artefato precisa durar até a `main` publicar (input `retention-days`, se o padrão de 90 dias não servir).

## Testes de UI (snapshots)

Dois wrappers comparam as imagens que os testes de UI renderizam com os baselines versionados no
repo consumidor. Eles montam os comandos do `pytest` a partir dos inputs e chamam os workflows de
mesmo nome do [KingsActions](https://github.com/Kings-Platform/KingsActions#ui-snapshot-tests),
onde estão o contrato do relatório e os detalhes do fluxo.

| Workflow | O que faz |
|---|---|
| [`ui-snapshot`](.github/workflows/ui-snapshot.yml) | Roda os testes no PR. Imagens novas viram baseline sozinhas (provadas por uma segunda execução, commit do bot, label `new-components`); imagens alteradas falham o job e vão para um comentário fixo com antes, depois, diff e um checkbox de aceite |
| [`ui-snapshot-accept`](.github/workflows/ui-snapshot-accept.yml) | Aceita as alterações: regenera os baselines, prova com uma segunda execução e commita como o bot. Só roda para quem tem permissão de escrita, em branch do próprio repo que não seja `main`, `develop` ou `epic/**` |

No módulo que migrou para o [pipeline de PR de módulo](#pipeline-de-pr-módulo-python), o `ui-snapshot` é o job `Snapshot` (o consumidor não tem mais o `ui-snapshot.yml`); o `ui-snapshot-accept.yml` continua um arquivo do consumidor.

O aceite acontece marcando o checkbox do comentário. Os labels abaixo só valem se o `ui-snapshot-accept.yml` do consumidor escutar `pull_request: labeled`; o `MC-DesignSystem` não escuta, então lá o label não faz nada.

| Label | Efeito |
|---|---|
| `snapshots:accept` | Aceita os ids listados no comentário |
| `snapshots:all` | Regenera todas as imagens |
| `new-components` | Colocado pelo bot quando o PR só trouxe imagens novas; não dispara aceite |

### Padrões

Valem para os dois workflows; o repo consumidor só passa o que difere.

| Input | Padrão | |
|---|---|---|
| `runs-on` | `windows-2025` | Runner fixado: os baselines dependem do sistema e das fontes |
| `install` | `.[test]` | Alvo do `pip install -e` (vazio = não instala) |
| `fonts-command` | `python -m tests.support.snapshot --fonts` | Confere as fontes antes dos testes (vazio = pula) |
| `tests` | `tests/snapshots/test_snapshots.py` | Arquivos de teste, separados por espaço |
| `marker` | `snapshot` | Marker do pytest |
| `baselines` | `tests/snapshots` | Única pasta que vira commit |
| `report` | `snapshot-report.json` | Relatório JSON escrito pelos testes |
| `qt-platform` | `offscreen` | `offscreen` desenha sem janela; `windows` usa o estilo nativo, com as margens que fazem um widget perder pixels numa célula de tabela. Trocar exige aceitar os baselines de novo |

Os comandos que o wrapper monta (o Python 3.13 vem do KingsActions):

```bash
# setup
export QT_QPA_PLATFORM=offscreen QT_SCALE_FACTOR=1 QT_ENABLE_HIGHDPI_SCALING=0 QT_FONT_DPI=96 PYTHONHASHSEED=0
pip install -e ".[test]"
python -m tests.support.snapshot --fonts

# test (com SNAPSHOT_IDS definido, em reexecução restrita, testa só esses ids)
pytest -m "snapshot" tests/snapshots/test_snapshots.py --basetemp=snapshot-tmp -p no:cacheprovider --snapshot-report=snapshot-report.json ${SNAPSHOT_IDS:+--snapshot-ids="$SNAPSHOT_IDS"}

# generate (SNAPSHOT_MODE=ids regenera só os ids; all regenera tudo)
pytest -m "snapshot" tests/snapshots/test_snapshots.py --snapshot-ids="$SNAPSHOT_IDS" --regen-all --basetemp=snapshot-tmp -p no:cacheprovider
```

Cada comando repete o `export` das variáveis do Qt, já que o KingsActions roda `setup`, `test` e
`generate` em passos separados. O repo consumidor precisa expor as opções `--snapshot-report`,
`--snapshot-ids` e `--regen-all` no pytest e o marker `snapshot`.

> [!WARNING]
> O KingsActions executa os comandos com `eval`. Por isso `install`, `fonts-command`, `tests`,
> `marker` e `report` são config confiável do repo chamador e passam por uma checagem de caracteres
> (letras, dígitos e `_ . / : = , -`; `install` também aceita `[ ] < > ~`, e `marker` e `tests`
> espaço). Qualquer outro caractere, como `; & | $ ` ' "` ou quebra de linha, falha o job antes de
> qualquer comando rodar.

### Exemplos

```yaml
# MC-DesignSystem/.github/workflows/ui-snapshot.yml
name: ui-snapshot
on:
  pull_request:
jobs:
  snapshot:
    permissions:
      contents: write
      pull-requests: write
      issues: write
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/ui-snapshot.yml@v2
    secrets:
      actions-bot-private-key: ${{ secrets.KINGS_ACTIONS_BOT_PRIVATE_KEY }}
```

```yaml
# MC-DesignSystem/.github/workflows/ui-snapshot-accept.yml
name: ui-snapshot-accept
on:
  issue_comment:
    types: [edited]
jobs:
  accept:
    if: ${{ github.event.issue.pull_request }}
    permissions:
      contents: write
      pull-requests: write
      issues: write
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/ui-snapshot-accept.yml@v2
    secrets:
      actions-bot-private-key: ${{ secrets.KINGS_ACTIONS_BOT_PRIVATE_KEY }}
```

> [!IMPORTANT]
> Um `issue_comment` sempre usa o arquivo de workflow da branch padrão: o `ui-snapshot-accept.yml`
> do repo consumidor precisa estar na `main` para o checkbox funcionar. O aceite roda o código de
> teste da branch do PR com o token do bot, por isso só quem tem permissão de escrita o dispara.

## Versionamento

Repositório **trunk-based** — sem branch `develop`, tudo flui direto pra `main` via PR. Releases
são marcadas por tag (`v2`, `2.4.0`), nunca referenciadas por `@main` em produção.

A versão deste repo vem do **título do PR**; não há arquivo de versão (o `pyproject.toml` não tem
`version`) e a fonte é a tag da última release. O título segue o formato

```
[KTK-n][MAJOR|MINOR|PATCH|NONE] Tipo - Área: texto
```

O colchete do card é opcional. `NONE`, ou a label `no-version` no PR, significa "sem release" (docs,
CI interno que não muda o consumo). O `pr.yml` bloqueia o PR cujo título não tem tipo nem label e
reavalia quando o título ou a label mudam.

O merge na `main` dispara o `main.yml` (`ci` → `release` → `deploy`): depois da auditoria dos
workflows, o `release` lê o tipo do assunto do commit do squash (o título do PR), calcula a próxima
versão sobre a última release (tags sem prefixo, `2.9.0`), cria a tag e a GitHub Release como Kings
Actions Bot, e o `deploy` move a tag de major (`v2`) para o mesmo commit — é por ela que os repos
consumidores referenciam os workflows (`@v2`). Tipo `NONE` ou label `no-version` termina verde, sem
release e sem mover a `v2`; um merge de PR sem tipo e sem label falha o `release`, para a omissão não
passar em silêncio.

> [!IMPORTANT]
> Use sempre **squash merge**, com a mensagem do squash igual ao título do PR: é o assunto do commit
> que carrega o tipo. Editar o assunto no botão de merge e apagar o tipo falha o `release`.

### Instalador do app

Os wrappers `app-distribution`, `app-dev-release` e `app-snapshot` aceitam, além dos inputs de build,
os inputs abaixo e repassam ao KingsActions. Por padrão nada muda: o `.exe` solto é publicado como antes.

| Input / secret | Tipo | Padrão | O que faz |
|---|---|---|---|
| `installer` | boolean | `false` | `true` gera o app em modo standalone, empacota com Inno Setup (instalador por usuário), zipa e publica o zip com um `latest.json` assinado ao lado |
| `app-id` | string | `''` | GUID estável que identifica o app no instalador (o mesmo em toda release); obrigatório com `installer: true` |
| `release-signing-key` | secret, opcional | — | Chave privada Ed25519 (PEM ou base64 dos 32 bytes) que assina o `latest.json`; obrigatória com `installer: true` |

```yaml
# ex: Maria-Cacau-App/.github/workflows/main.yml
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/app-distribution.yml@v2
    with:
      installer: true
      app-id: 00000000-0000-0000-0000-000000000000
    secrets:
      actions-bot-private-key: ${{ secrets.KINGS_ACTIONS_BOT_PRIVATE_KEY }}
      release-signing-key: ${{ secrets.RELEASE_SIGNING_KEY }}
```

### Escrita como Kings Actions Bot

As branches `main`, `develop` e `epic/**` têm rulesets que só o GitHub App **Kings Actions Bot** pode
contornar, e um push ou PR feito com o `GITHUB_TOKEN` não dispara outros workflows. Por isso os
wrappers que escrevem no repo (`app-distribution`, `app-dev-release`, `code-standardize`,
`module-release`, `pr-release` e `publish-release`) aceitam o secret opcional
`actions-bot-private-key` e o repassam ao KingsActions, que gera o token do App (o id vem da
variável da organização `KINGS_ACTIONS_BOT_CLIENT_ID`). Sem o secret, voltam ao token padrão e
funcionam como antes. O repo consumidor passa o secret da organização:

```yaml
# ex: Maria-Cacau-App/.github/workflows/pr-release.yml
jobs:
  pr-release:
    uses: Maria-Cacau/Maria-Cacau-Actions/.github/workflows/pr-release.yml@v2
    with:
      branch: ${{ inputs.branch }}
      bump: ${{ inputs.bump }}
    secrets:
      actions-bot-private-key: ${{ secrets.KINGS_ACTIONS_BOT_PRIVATE_KEY }}
```

O `main.yml` deste repo usa `secrets.KINGS_ACTIONS_BOT_PRIVATE_KEY` direto: no `release` e no
`deploy`, que gera o token antes do checkout para mover a tag de major.

## Validação

Todo PR pronto para review roda o [`pr.yml`](.github/workflows/pr.yml), que chama o [`pipeline.yml`](.github/workflows/pipeline.yml): auditoria de segurança dos workflows com
[zizmor](https://docs.zizmor.sh) (via `workflow-audit`, falha em severidade `high`). Localmente:

```bash
actionlint
zizmor --offline --min-severity high .
```

Fluxos que criam artefatos reais (release, tag, `.exe`) são arriscados de testar direto num repo
de produção — para esses, a validação acontece via
[`Maria-Cacau-App-Sandbox`](https://github.com/Maria-Cacau/Maria-Cacau-App-Sandbox), um fork do
`Maria-Cacau-App` isolado só pra esse propósito, apontando os workflows para a branch em teste.

## Testes

Os scripts shell das Composite Actions (`actions/`) têm testes em [bats](https://github.com/bats-core/bats-core)
na pasta `tests/`, que espelha `actions/`; o script Python da `docs-check` tem testes `unittest` (só a
biblioteca padrão) em `tests/docs-check/`, que o job `tests` do `pipeline.yml` roda com
`python3 -m unittest discover -s tests/docs-check -v`. Cada dependência (`python`, `pip`) é um fake que registra as
chamadas: nada é instalado. O job `tests` do `pipeline.yml` roda tudo com o `shell-unit-test` do KingsActions
(bats-core `v1.14.0`, bats-support `v0.3.0`, bats-assert `v2.2.4`, bats-file `v0.4.0`). Localmente:

```bash
mkdir -p /tmp/bats && cd /tmp/bats
git clone -q --depth 1 --branch v1.14.0 https://github.com/bats-core/bats-core.git
git clone -q --depth 1 --branch v0.3.0 https://github.com/bats-core/bats-support.git
git clone -q --depth 1 --branch v2.2.4 https://github.com/bats-core/bats-assert.git
git clone -q --depth 1 --branch v0.4.0 https://github.com/bats-core/bats-file.git
export BATS_LIB_PATH=/tmp/bats PATH="/tmp/bats/bats-core/bin:$PATH"
cd - && bats -r tests
```

## Workflows

Cada um chama o workflow do [KingsActions](https://github.com/Kings-Platform/KingsActions#workflows-and-actions), onde estão os detalhes.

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
    <td>Valida versão/branch, gera o <code>.exe</code> via Nuitka e publica a release com o asset. Com <code>installer: true</code> (e <code>app-id</code> + secret <code>release-signing-key</code>) gera um instalador Windows por usuário e publica o zip com um <code>latest.json</code> assinado. Ver <a href="#instalador-do-app">Instalador do app</a>. Com <code>ci: true</code> roda o CI do app antes do build, só quando a versão mudou, sem como pular. Ver <a href="#ci-no-dev-release-e-na-distribuição">CI no dev release e na distribuição</a>.</td>
  </tr>
  <tr>
    <td><a href=".github/workflows/app-ci.yml">app-ci</a></td>
    <td>CI rápida do app PyQt no Windows: instala, compila, importa todos os módulos, smoke tests, ruff e testes unitários. Smoke e unitários são pulados (com aviso) enquanto a pasta não existe. Ver <a href="#ci-do-app">CI do app</a>.</td>
  </tr>
  <tr>
    <td><a href=".github/workflows/app-dev-release.yml">app-dev-release</a></td>
    <td>Gera o <code>.exe</code> de qualquer branch e publica como pre-release <code>X.Y.Z-dev.&lt;run&gt;</code> (X.Y.Z = a próxima versão), para validação antes da release. Aceita os mesmos inputs de instalador do <code>app-distribution</code>. Com <code>ci: true</code> roda o CI do app antes do build; <code>skip-ci</code> pula o CI e avisa nas notas. Ver <a href="#ci-no-dev-release-e-na-distribuição">CI no dev release e na distribuição</a>.</td>
  </tr>
  <tr>
    <td><a href=".github/workflows/app-snapshot.yml">app-snapshot</a></td>
    <td>Nome antigo do <code>app-dev-release</code>: mesmos inputs e secret, só chama o novo. Apelido mantido até o próximo major.</td>
  </tr>
  <tr>
    <td><a href=".github/workflows/publish-release.yml">publish-release</a></td>
    <td>Valida a versão do `pyproject.toml` do repo chamador e publica a release — sem etapa de build, pra repos sem app distribuível. Este repo não o usa mais no próprio `main.yml`. Expõe <code>changed</code> e <code>version</code> pra quem chama.</td>
  </tr>
  <tr>
    <td><a href=".github/workflows/module-ci.yml">module-ci</a></td>
    <td>CI de módulo Python: ruff, testes (Qt opcional) e build do pacote sem publicar. Ver <a href="#módulos-python">Módulos Python</a>.</td>
  </tr>
  <tr>
    <td><a href=".github/workflows/module-release.yml">module-release</a></td>
    <td>Release de módulo Python: tag sem prefixo, GitHub Release e pacote gerado da tag (artefato <code>python-dist</code>). Não publica no PyPI; expõe <code>released</code>, <code>version</code> e <code>tag</code> pro job <code>publish</code> do módulo.</td>
  </tr>
  <tr>
    <td><a href=".github/workflows/module-dev-release.yml">module-dev-release</a></td>
    <td>Pre-release de módulo Python, numa execução manual em qualquer branch: roda o <code>ci</code>, cria a tag e a GitHub pre-release <code>X.Y.Z-dev.&lt;run&gt;</code> e gera o pacote da tag (artefato <code>python-dist</code>). <code>skip-ci</code> pula o CI e avisa nas notas. Não publica no PyPI; expõe <code>version</code> e <code>tag</code>. Ver <a href="#dev-release-de-módulo">Dev release de módulo</a>.</td>
  </tr>
  <tr>
    <td><a href=".github/workflows/docs-ci.yml">docs-ci</a></td>
    <td>CI de repositório só de Markdown, sem rede: links relativos e âncoras (lychee offline) e estrutura (markdownlint, com a config do repo ou a padrão leve). Ver <a href="#repositório-de-docs">Repositório de docs</a>.</td>
  </tr>
  <tr>
    <td><a href=".github/workflows/docs-eval.yml">docs-eval</a></td>
    <td>Eval de repositório de docs: uma IA (Haiku por padrão, Sonnet por input) responde os casos de <code>evals/</code> lendo só o repo, e um juiz confere os pontos esperados. Ver <a href="#eval-de-docs">Eval de docs</a>.</td>
  </tr>
  <tr>
    <td><a href=".github/workflows/wiki-sync.yml">wiki-sync</a></td>
    <td>Publica na wiki a branch <code>pr-&lt;número&gt;</code> do PR mergeado e apaga a branch. Ver <a href="#wiki-publicada-no-merge">Wiki publicada no merge</a>.</td>
  </tr>
  <tr>
    <td><a href=".github/workflows/assets-ci.yml">assets-ci</a></td>
    <td>CI de módulo de assets: confere os arquivos, gera o código com o <code>scripts/generate.py</code> do módulo, testa e builda o pacote. Ver <a href="#módulo-de-assets">Módulo de assets</a>.</td>
  </tr>
  <tr>
    <td><a href=".github/workflows/assets-release.yml">assets-release</a></td>
    <td>Release de módulo de assets: tag, GitHub Release e pacote Python gerado da tag (artefato <code>python-dist</code>). Não publica no PyPI; expõe <code>released</code>, <code>version</code> e <code>tag</code>.</td>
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
    <td><a href=".github/workflows/pre-merge.yml">pre-merge</a></td>
    <td>Verificações de PR num só workflow: exige evidência do Notion <code>Aprovada</code> na seção <code>Evidências</code> (label <code>no-evidence</code> dispensa), preenche o link do PR e a relação <code>GitHub</code> na evidência e, com <code>pr-title</code>, exige o tipo de release no título e, com <code>dev-dependency-check</code>, barra dependência de pré-release no <code>pyproject.toml</code> dos PRs para <code>main</code> e <code>release/*</code> (<code>extra-patterns</code> soma padrões).</td>
  </tr>
  <tr>
    <td><a href=".github/workflows/evidence-check.yml">evidence-check</a></td>
    <td>Substituído pelo <code>pre-merge</code>. Check de PR que só fica verde quando toda evidência do Notion linkada na seção <code>Evidências</code> da descrição está <code>Aprovada</code>. Label <code>no-evidence</code> dispensa o check; <code>base</code> (opcional) restringe a varredura agendada.</td>
  </tr>
  <tr>
    <td><a href=".github/workflows/docs-pipeline.yml">docs-pipeline</a></td>
    <td>Pipeline de PR de repositório de docs num workflow só: <code>Verify</code> (título, auditoria), <code>Docs</code> (links e markdownlint), <code>Eval</code> e <code>Evidence</code> em paralelo e <code>Result</code>, o único check a exigir. Ver <a href="#pipeline-de-pr-docs-e-assets">Pipeline de PR</a>.</td>
  </tr>
  <tr>
    <td><a href=".github/workflows/assets-pipeline.yml">assets-pipeline</a></td>
    <td>Pipeline de PR de módulo de assets num workflow só: <code>Verify</code> (título, dependência de pré-release, auditoria), <code>Assets</code>, <code>Python</code> e <code>Evidence</code> em paralelo e <code>Result</code>. Ver <a href="#pipeline-de-pr-docs-e-assets">Pipeline de PR</a>.</td>
  </tr>
  <tr>
    <td><a href=".github/workflows/module-pipeline.yml">module-pipeline</a></td>
    <td>Pipeline de PR de módulo Python com testes de UI num workflow só: <code>Verify</code> (título, dependência de pré-release, auditoria, ruff), <code>Tests</code>, <code>Snapshot</code>, <code>Site</code> (opcional) e <code>Evidence</code> em paralelo e <code>Result</code>, o único check a exigir. Ver <a href="#pipeline-de-pr-módulo-python">Pipeline de PR de módulo</a>.</td>
  </tr>
  <tr>
    <td><a href=".github/workflows/module-site-publish.yml">module-site-publish</a></td>
    <td>Publica o site de documentação de um módulo no GitHub Pages depois da release, a partir da tag e com a wiki já sincronizada, num job só (a action <a href="actions/module-site-publish/action.yml">module-site-publish</a> faz o mesmo nos passos do job do chamador). Nunca liga o Pages. Ver <a href="#site-de-documentação-no-github-pages">Site de documentação</a>.</td>
  </tr>
  <tr>
    <td><a href=".github/workflows/app-pipeline.yml">app-pipeline</a></td>
    <td>Pipeline de PR do app PyQt num workflow só: <code>Verify</code> (título, dependência de pré-release, auditoria, ruff), <code>Tests</code> (compila, importa, smoke e testes no Windows), <code>Docs</code> (ajuda e site de ajuda, só PR para <code>develop</code>) e <code>Evidence</code> em paralelo e <code>Result</code>, o único check a exigir. Ver <a href="#pipeline-de-pr-app">Pipeline de PR do app</a>.</td>
  </tr>
  <tr>
    <td><a href=".github/workflows/recheck.yml">recheck</a></td>
    <td>Ao editar o PR, reexecuta só o <code>Verify</code> (título) ou só o <code>Evidence</code> (descrição) quando o veredito muda, com os valores de evidência da Maria Cacau. Ao pôr ou tirar a label <code>enhancement</code> ou <code>no-docs</code>, reexecuta o <code>Docs</code>.</td>
  </tr>
  <tr>
    <td><a href=".github/workflows/evidence-sweep.yml">evidence-sweep</a></td>
    <td>Disparado por <code>workflow_dispatch</code> quando uma evidência muda no Notion: reexecuta o job <code>Evidence</code> dos PRs abertos, sem repetir o resto. O consumidor guarda o nome <code>pre-merge.yml</code> para ele.</td>
  </tr>
  <tr>
    <td><a href=".github/workflows/evidence.yml">evidence</a></td>
    <td>Interno: o job de evidência com os valores da Maria Cacau, chamado pelos pipelines e pelo sweep.</td>
  </tr>
  <tr>
    <td><a href=".github/workflows/ui-snapshot.yml">ui-snapshot</a></td>
    <td>Compara os snapshots dos testes de UI do PR com os baselines: imagens novas viram baseline, alteradas esperam o aceite. Ver <a href="#testes-de-ui-snapshots">Testes de UI</a>.</td>
  </tr>
  <tr>
    <td><a href=".github/workflows/ui-snapshot-accept.yml">ui-snapshot-accept</a></td>
    <td>Aceita as alterações de snapshot (checkbox do comentário; os labels <code>snapshots:accept</code> / <code>snapshots:all</code> só se o consumidor escutar <code>labeled</code>): regenera, prova com segunda execução e commita como o bot.</td>
  </tr>
</table>
