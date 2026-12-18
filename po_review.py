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
        raw = path.read_bytes()
        for enc in ("utf-8-sig", "utf-8", "utf-16", "cp1252"):
            try:
                return raw.decode(enc).strip()
            except UnicodeDecodeError:
                continue
        raise ValueError(f"Não foi possível decodificar o arquivo do card: {card_file}")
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

    return f"""Você é um Product Owner técnico revisando um Pull Request antes do push.
Responda **EXCLUSIVAMENTE em português do Brasil**, de forma **compacta, direta, completa e sem enrolação**.

REGRAS DE PRIORIDADE E FALLBACK:
1. Se o card tiver critérios de aceite explícitos, use-os como referência principal.
2. Se não tiver, ative o fallback por contexto (infira os critérios pelo card + diff e marque como `[INFERIDO]`).
3. Use as boas práticas do projeto apenas como complemento, sem conflitar com o card.

CARD / REQUISITOS:
{card_description}

BOAS PRÁTICAS DO PROJETO:
{project_practices}

GIT DIFF:
```diff
{diff}
```{truncated}

Responda EXATAMENTE neste formato enxuto em Markdown (use emojis com moderação e bullets curtos):

### Veredito: `PRONTO PARA PR` ou `AJUSTAR ANTES DO PR`
**Critérios:** Explícitos do card *(ou Fallback por contexto)*

#### ✅ Critérios de Aceitação
- `[OK]` / `[PARCIAL]` / `[FALTA]` — descrição curta do critério e evidência no diff

#### ⚠️ Escopo Extra & Riscos
- Até 4 bullets curtos com mudanças fora do escopo, edge cases, falhas de erro ou regressão (ou "Nenhum ponto relevante").

#### 🔧 Ajustes Antes do PR
- Ação objetiva e priorizada (ou "Nenhum ajuste necessário").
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
                "content": "Você é um P.O. técnico brasileiro. Responda sempre em português, de forma compacta, objetiva e acionável.",
            },
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
        "max_tokens": 4096,
    }
    if "gpt-oss" in model:
        payload["reasoning_effort"] = "low"

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    resp = requests.post(api_url, headers=headers, json=payload, timeout=90)
    resp.raise_for_status()
    data = resp.json()

    msg = (data.get("choices") or [{}])[0].get("message") or {}
    content = (msg.get("content") or "").strip()

    if not content:
        raise RuntimeError(
            f"O modelo '{model}' não retornou resposta final (content vazio). "
            "Verifique max_tokens ou teste outro modelo no .env."
        )

    return content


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

        is_ready = "PRONTO PARA PR" in review.upper() and "AJUSTAR ANTES DO PR" not in review.upper()
        border = "green" if is_ready else "yellow"
        title = (
            "[bold green]PO Review • Pronto para PR[/bold green]"
            if is_ready
            else "[bold yellow]PO Review • Ajustes Recomendados[/bold yellow]"
        )

        console.print()
        console.print(Panel(Markdown(review), title=title, border_style=border, padding=(1, 2)))

        if args.output:
            Path(args.output).write_text(review, encoding="utf-8")
            console.print(f"\n[dim]Relatório salvo em: {args.output}[/dim]")

        if "AJUSTAR ANTES DO PR" in review.upper():
            sys.exit(1)

    except Exception as e:
        console.print("[bold red]Erro:[/bold red]", str(e), markup=False)
        sys.exit(2)


if __name__ == "__main__":
    main()