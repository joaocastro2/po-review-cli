# PO Review CLI

Ferramenta CLI local que atua como **Product Owner técnico** antes do `git push` e da abertura de Pull Request.

Ela compara o seu `git diff` com os **critérios de aceite da descrição do card** — com **fallback automático por contexto** quando o card não traz critérios explícitos — e cruza com as **boas práticas complementares do projeto** (`.po-rules.md`).

## Funcionalidades

- **Prioridade ao card:** extrai e avalia cada critério de aceite descrito na tarefa (`[OK]`, `[PARCIAL]`, `[FALTA]`).
- **Fallback por contexto:** se o card não tiver critérios explícitos, infere o esperado a partir do contexto + `git diff` e marca os itens como `[INFERIDO]`.
- **Escopo extra e boas práticas:** aponta *scope creep*, edge cases, falhas de tratamento de erro e riscos de regressão.
- **Filtro inteligente de diff:** ignora lockfiles, minificados, imagens e pastas de build (`dist/`, `build/`).
- **Saída compacta e visual no terminal:** painel colorido em Markdown via `rich` — **verde** para `PRONTO PARA PR` e **amarelo** para `AJUSTAR ANTES DO PR`.
- **Leitura tolerante de encoding:** suporta arquivos de card em UTF-8, UTF-8 com BOM, UTF-16 e CP1252.
- **Exit code para automações:** retorna `0` quando aprovado e `1` quando recomenda ajustes (útil para hooks `pre-push`).

## Pré-requisitos

- **Python 3.10+**
- **Git** instalado e no `PATH`
- Chave de API compatível com OpenAI (ex.: Groq)

## Instalação

```bash
git clone [https://github.com/joaocastro2/po-review-cli.git](https://github.com/joaocastro2/po-review-cli.git)
cd po-review-cli
pip install -r requirements.txt
cp .env.example .env
```

No PowerShell (Windows):

```powershell
git clone [https://github.com/joaocastro2/po-review-cli.git](https://github.com/joaocastro2/po-review-cli.git)
cd po-review-cli
pip install -r requirements.txt
copy .env.example .env
```

Edite o `.env` e preencha sua `AI_API_KEY`:

```env
AI_API_URL=[https://api.groq.com/openai/v1/chat/completions](https://api.groq.com/openai/v1/chat/completions)
AI_API_KEY=sua_chave_aqui
AI_MODEL=openai/gpt-oss-20b
BASE_BRANCH=main
```

## Como usar (a partir de qualquer repositório)

Entre na pasta do projeto onde você fez as alterações e aponte para o caminho onde o `po_review.py` está salvo.

### 1. Alterações já commitadas na branch (antes do `git push`)

Compara tudo que foi commitado na sua branch em relação à `main` (ou outra branch base):

```powershell
@'
Contexto: descrição do card
Critérios de aceite:
- Critério 1
- Critério 2
'@ | Set-Content -Path "$env:TEMP\card.txt" -Encoding utf8

python "C:\caminho\para\po-review-cli\po_review.py" --base main --card-file "$env:TEMP\card.txt"
```

### 2. Alterações em *staged* (depois do `git add`, antes do `git commit`)

```powershell
python "C:\caminho\para\po-review-cli\po_review.py" --staged --card-file "$env:TEMP\card.txt"
```

### 3. Cards curtos (direto no comando)

```powershell
python "C:\caminho\para\po-review-cli\po_review.py" --base main --card "Adicionar validação de CPF no cadastro"
```

### 4. Salvar o parecer em Markdown

```powershell
python "C:\caminho\para\po-review-cli\po_review.py" --base main --card-file "$env:TEMP\card.txt" --output "$env:TEMP\po-report.md"
```

## Parâmetros disponíveis

| Flag | Descrição |
|---|---|
| `--card` | Texto curto com a descrição/critérios do card. |
| `--card-file` | Caminho para arquivo `.txt` ou `.md` com a descrição completa do card. |
| `--base` | Branch base para o `git diff` (padrão: `main` ou `BASE_BRANCH` do `.env`). |
| `--staged` | Revisa apenas alterações adicionadas via `git add`. |
| `--rules` | Caminho para arquivo de boas práticas do projeto (padrão: `.po-rules.md`). |
| `--output` | Exporta o parecer em formato Markdown para um arquivo. |

## Regras de boas práticas (`.po-rules.md`)

O script busca as regras nesta ordem:
1. `.po-rules.md` na raiz do repositório que você está revisando.
2. `~/.po-review/default-rules.md` (fallback global opcional na sua máquina).
3. Conjunto padrão embutido no script.

## Dicas para Windows / PowerShell

- Prefira `| Set-Content -Path "$env:TEMP\card.txt" -Encoding utf8` ao usar *here-strings* (`@' ... '@`) para evitar problemas de encoding.
- Certifique-se de rodar a partir da pasta do **repositório alvo**, passando o caminho completo até o `po_review.py`.

## Estrutura do projeto

- `po_review.py` — CLI principal
- `.po-rules.md` — boas práticas complementares de revisão
- `.env.example` — modelo das variáveis de ambiente
- `requirements.txt` — dependências Python (`requests`, `python-dotenv`, `rich`)