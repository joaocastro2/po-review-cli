# PO Review CLI

Ferramenta CLI local que atua como **Product Owner técnico** antes do `git push` e da abertura de Pull Request.

Ela avalia o `git diff` priorizando os **critérios de aceite da descrição do card** — com **fallback automático por contexto** quando o card não traz critérios explícitos — e cruza com as **boas práticas complementares do projeto**.

## Como funciona

1. **Prioridade ao card:** extrai e avalia os critérios de aceite descritos no card.
2. **Fallback por contexto:** quando não há critérios explícitos, infere os critérios esperados a partir do contexto do card e do `git diff` (sinalizando os itens inferidos).
3. **Boas práticas & escopo:** verifica *scope creep*, edge cases, tratamento de erros e riscos antes de você abrir o PR para o time.

## Instalação local

```bash
git clone [https://github.com/joaocastro2/po-review-cli.git](https://github.com/joaocastro2/po-review-cli.git)
cd po-review-cli
pip install -r requirements.txt
cp .env.example .env
```

Preencha `AI_API_KEY` no arquivo `.env`.

## Uso

```bash
python po_review.py --card "Descrição ou critérios de aceite do card"
```

Com descrição em arquivo (ideal para cards maiores no PowerShell):

```powershell
@'
Contexto: ajuste de timeout no webhook
Critérios de aceite:
- Configurar timeout de 5s sem quebrar o fluxo atual
'@ > $env:TEMP\card.txt

python po_review.py --card-file "$env:TEMP\card.txt"
```