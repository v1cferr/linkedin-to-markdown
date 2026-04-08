# linkedin-to-markdown

Exporta um perfil do LinkedIn para Markdown usando automacao de navegador com Playwright.

## Como funciona

- O login no LinkedIn e manual e a sessao local e salva em `linkedin_state.json`.
- A exportacao reutiliza essa sessao para abrir o perfil, expandir secoes visiveis e gerar um dump em Markdown.
- A saida principal vai para `output/linkedin_profile_complete.md`.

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

## Comandos equivalentes

```bash
uv run python save_linkedin_session.py
uv run python linkedin_to_markdown.py
```

## Observacoes

- O projeto usa browser automation, nao API oficial do LinkedIn.
- Mudancas na interface do LinkedIn podem exigir ajuste dos seletores/textos de expansao.
- Se precisar depurar a navegacao, troque `headless=True` por `headless=False` em `linkedin_to_markdown.py`.
