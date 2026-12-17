import argparse
import os
import subprocess
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel

console = Console()

IGNORED_PATHSPECS = [
    ":(exclude)*.lock",
    ":(exclude)package-lock.json",
    ":(exclude)yarn.lock",
    ":(exclude)pnpm-lock.yaml",
    ":(exclude)*.min.js",
    ":(exclude)*.min.css",
    ":(exclude)*.map",
    ":(exclude)*.svg",
    ":(exclude)*.png",
    ":(exclude)*.jpg",
    ":(exclude)dist/**",
    ":(exclude)build/**",
]


def get_git_diff(base_branch: str, staged: bool = False) -> str:
    cmd = ["git", "diff", "--staged"] if staged else ["git", "diff", f"{base_branch}...HEAD"]
    cmd.extend(["--", "."])
    cmd.extend(IGNORED_PATHSPECS)

    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise RuntimeError(f"Erro ao executar git diff: {result.stderr.strip()}")
    return result.stdout.strip()


def load_card(card_text: str | None, card_file: str | None) -> str:
    if card_text:
        return card_text.strip()
    if card_file:
        path = Path(card_file)
        if not path.exists():
            raise FileNotFoundError(f"Arquivo do card não encontrado: {card_file}")
        return path.read_text(encoding="utf-8").strip()
    raise ValueError("Informe a descrição do card com --card ou --card-file.")


def load_project_practices(rules_path: str) -> str:
    local_rules = Path(rules_path)
    if local_rules.exists():
        return local_rules.read_text(encoding="utf-8").strip()

    global_rules = Path.home() / ".po-review" / "default-rules.md"
    if global_rules.exists():
        return global_rules.read_text(encoding="utf-8").strip()

    return (
        "Manter código legível e coeso, tratar erros e edge cases relevantes, "
        "evitar código morto/debug e garantir testes ou validação coerente com a mudança."
    )


def build_prompt(card_description: str, project_practices: str, diff: str, max_chars: int = 24000) -> str:
    truncated = ""
    if len(diff) > max_chars:
        diff = diff[:max_chars]
        truncated = "\n\n[AVISO: diff truncado por tamanho. Avalie o que está visível e avise se houver cortes.]"

    return f"""Você é um Product Owner técnico revisando alterações ANTES de abrir o Pull Request.

REGRAS DE PRIORIDADE E FALLBACK:
1. Se a DESCRIÇÃO DO CARD contiver critérios de aceite explícitos, use-os como referência principal.
2. Se a DESCRIÇÃO DO CARD NÃO contiver critérios de aceite explícitos (tiver apenas contexto, título ou descrição livre), ATIVE O MODO FALLBACK:
   - Entenda o contexto e o objetivo do card e analise o GIT DIFF para inferir quais critérios de aceite são esperados para essa entrega.
   - Marque claramente os itens inferidos no status (ex.: `[ATENDIDO - INFERIDO]`, `[PARCIAL - INFERIDO]`, `[NÃO ATENDIDO - INFERIDO]`).
   - Se a descrição do card for vaga ou ambígua, aponte o risco de interpretação diferente pelo P.O. do time.
3. Use as BOAS PRÁTICAS COMPLEMENTARES DO PROJETO para avaliar qualidade, edge cases, erros e riscos, sem conflitar com o escopo do card.

DESCRIÇÃO DO CARD / CONTEXTO:
{card_description}

BOAS PRÁTICAS COMPLEMENTARES DO PROJETO:
{project_practices}

GIT DIFF DAS ALTERAÇÕES:
```diff
{diff}
```{truncated}

Responda de forma direta, objetiva e prática, EXATAMENTE neste formato Markdown:

## Veredito
`PRONTO PARA PR` ou `AJUSTAR ANTES DO PR`

## Modo de Critérios
Informe se usou **Critérios explícitos do card** ou **Fallback por contexto (inferidos pelo card + diff)**.

## 1. Critérios de Aceitação (Explícitos ou Inferidos)
- Liste cada critério e classifique como:
  - `[ATENDIDO]` / `[ATENDIDO - INFERIDO]`
  - `[PARCIAL]` / `[PARCIAL - INFERIDO]`
  - `[NÃO ATENDIDO]` / `[NÃO ATENDIDO - INFERIDO]`

## 2. Escopo Extra / Ambiguidades
- Aponte mudanças fora do contexto do card ou ambiguidades relevantes.

## 3. Boas Práticas & Riscos
- Aponte problemas concretos de qualidade, edge cases, tratamento de erro ou regressão citando arquivo/trecho.

## 4. Ajustes Antes de Abrir o PR
- Lista priorizada do que ajustar agora (ou "Nenhum ajuste necessário").
"""


def call_llm(prompt: str) -> str:
    api_url = os.getenv("AI_API_URL", "https://api.groq.com/openai/v1/chat/completions")
    api_key = os.getenv("AI_API_KEY")
    model = os.getenv("AI_MODEL", "openai/gpt-oss-20b")

    if not api_key:
        raise EnvironmentError("Variável AI_API_KEY não configurada. Copie .env.example para .env e preencha sua chave.")

    payload = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": "Você é um P.O. técnico rigoroso e prático que valida PRs contra os critérios de aceite do card e boas práticas.",
            },
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    resp = requests.post(api_url, headers=headers, json=payload, timeout=90)
    resp.raise_for_status()
    data = resp.json()
    return data["choices"][0]["message"]["content"]


def main():
    load_dotenv()

    parser = argparse.ArgumentParser(
        description="Revisor local de PR guiado pela descrição do card (com fallback por contexto) e boas práticas."
    )
    parser.add_argument("--card", help="Texto completo da descrição do card e critérios de aceite.")
    parser.add_argument("--card-file", help="Caminho para arquivo (.txt/.md) com a descrição do card.")
    parser.add_argument("--base", default=os.getenv("BASE_BRANCH", "main"), help="Branch base para o diff (padrão: main).")
    parser.add_argument("--staged", action="store_true", help="Revisa apenas alterações em staged (git diff --staged).")
    parser.add_argument("--rules", default=".po-rules.md", help="Arquivo de boas práticas do projeto (padrão: .po-rules.md).")
    parser.add_argument("--output", help="Salva o relatório em um arquivo Markdown.")
    args = parser.parse_args()

    try:
        card_description = load_card(args.card, args.card_file)
        project_practices = load_project_practices(args.rules)

        with console.status("[bold cyan]Coletando git diff..."):
            diff = get_git_diff(args.base, staged=args.staged)

        if not diff:
            console.print(Panel("Nenhuma alteração encontrada no git diff para revisar.", title="PO Review CLI", border_style="yellow"))
            sys.exit(0)

        prompt = build_prompt(card_description, project_practices, diff)

        with console.status("[bold cyan]Analisando PR como P.O. técnico..."):
            review = call_llm(prompt)

        console.print()
        console.print(Panel(Markdown(review), title="Parecer do P.O. Técnico", border_style="green"))

        if args.output:
            Path(args.output).write_text(review, encoding="utf-8")
            console.print(f"\n[dim]Relatório salvo em: {args.output}[/dim]")

        if "AJUSTAR ANTES DO PR" in review.upper():
            sys.exit(1)

    except Exception as e:
        console.print(f"[bold red]Erro:[/bold red] {e}")
        sys.exit(2)


if __name__ == "__main__":
    main()