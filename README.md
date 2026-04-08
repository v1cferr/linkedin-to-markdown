# linkedin-to-markdown

Exporta um perfil do LinkedIn para Markdown usando automacao de navegador com Playwright.

## Como funciona

- O login no LinkedIn e manual e a sessao local e salva em `linkedin_state.json`.
- A exportacao reutiliza essa sessao para abrir a home do perfil, visitar as paginas de detalhe do LinkedIn e gerar um dump em Markdown.
- A saida principal vai para `output/linkedin_profile_complete.md`.
- A cada execucao tambem sao gerados logs, snapshots HTML e screenshots para auditoria da extração.

## Requisitos

- `uv`
- Dependencias do projeto instaladas com `uv sync`
- Browsers do Playwright instalados com `uv run playwright install`

## Estrutura

```text
linkedin/
├── linkedin_to_markdown.py
├── save_linkedin_session.py
├── output/
│   └── linkedin_profile_complete.md
├── main.py
└── pyproject.toml
```

## Uso

1. Salve a sessao do LinkedIn uma vez:

```bash
uv run linkedin-login
```

2. Exporte o perfil para Markdown:

```bash
uv run linkedin-export
```

3. Arquivo gerado:

```text
output/linkedin_profile_complete.md
```

## Artefatos de auditoria

Depois de `uv run linkedin-export`, o diretorio `output/` passa a ter:

```text
output/
├── linkedin_export.log
├── linkedin_export_report.json
├── linkedin_profile_complete.html
├── linkedin_profile_complete.md
├── linkedin_profile_main.html
├── pages/
└── screenshots/
```

- `linkedin_export.log`: etapas da execucao, scroll, cliques de expansao e resumo da extração.
- `linkedin_profile_complete.html`: HTML completo da pagina no momento da captura.
- `linkedin_profile_main.html`: HTML bruto do elemento `main`, que e a base real da extração.
- `linkedin_export_report.json`: contagem de secoes, cabecalho detectado, paginas visitadas e caminhos dos artefatos.
- `output/pages/`: HTML bruto por pagina visitada.
- `output/screenshots/`: screenshots por pagina visitada para validacao visual.

## Cobertura de secoes

O exportador tenta montar o Markdown completo do perfil com esta ordem:

1. About
2. Experience
3. Education
4. Certifications
5. Skills
6. Projects
7. Languages
8. Volunteering
9. Honors & Awards
10. Courses
11. Publications
12. Organizations
13. Recommendations
14. Activity

As secoes de detalhe sao acessadas diretamente por URLs do tipo `details/...`, o que melhora bastante a captura de experiencia, formacao e secoes semelhantes.

## Comandos equivalentes

```bash
uv run python save_linkedin_session.py
uv run python linkedin_to_markdown.py
```

## Observacoes

- O projeto usa browser automation, nao API oficial do LinkedIn.
- Mudancas na interface do LinkedIn podem exigir ajuste dos seletores, URLs `details/...` ou textos de expansao.
- Se precisar depurar a navegacao, troque `headless=True` por `headless=False` em `linkedin_to_markdown.py`.
- Mesmo com logs e snapshots, nao existe garantia de 100% de integridade se o LinkedIn ocultar blocos, lazy loadar secoes nao renderizadas ou alterar a estrutura da pagina.
