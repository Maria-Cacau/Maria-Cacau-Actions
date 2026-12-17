# Maria-Cacau-Actions — instruções para IA

Wrappers finos dos workflows de CI da organização Maria Cacau. O que cada um faz está no [README.md](README.md).

## Regras do repo

- **Wrapper fino:** a lógica genérica (actions e workflows) vive no `Kings-Platform/KingsActions`; aqui ficam só os valores
  específicos da Maria Cacau (ids, nomes, bases do Notion). Lógica nova entra no KingsActions e é chamada daqui
  pelo caminho completo (`Kings-Platform/KingsActions/...@v2`).
- **Sem lógica de script no YAML:** `run:` só aceita uma linha de comando; `if`, laço ou montagem de string vai para um
  script.
- **Idioma:** README e `description` de input em português; comentários de workflow em inglês (o porquê técnico, sem
  citar card nem sessão).
- **CI de outro repositório se muda aqui**, em `callers/<repo>/`, nunca direto lá: o `ci-distribute` abre os PRs depois do
  merge. Seção "CI dos repositórios (callers)" do README.
- **Consumidor sempre `@vN`**, nunca `@main` nem versão exata.
- **`permissions` mínimo por job**; `permissions: {}` no topo do workflow.
- **Um PR dispara um workflow só** (`pr.yml` do consumidor); em rascunho nada roda. A exceção é o PR do app para a
  `main`, que também dispara a regressão (`regression.yml`).

## Versionamento

A versão sai do título do PR (`[KTK-n][MAJOR|MINOR|PATCH|NONE] Tipo: texto`, ou a label `no-version`) e o merge é
sempre squash, com o título do PR como assunto do commit. Depois do merge, o `main.yml` cria a tag e a release e move
a tag de major (`v2`). Detalhes na seção "Versionamento" do README.

## Autoria

Trabalho 100% IA sai como `kings-agent[bot]` (`GH_TOKEN="$(kings agent-token Maria-Cacau)"`); se o dono participou,
usa a conta dele. Git flow: skill `git-flow` do plugin `maria-cacau`.
