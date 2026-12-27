# Use FinSight-MCP with your own data

FinSight is a read-only, educational tool. It does not place trades or give financial advice.

## 1. Install these first

- [Git](https://git-scm.com)
- [uv](https://docs.astral.sh/uv/) (it installs the right Python version for you)
- [Ollama](https://ollama.com), and keep it running

A laptop with at least 8 GB of RAM is recommended. Setup downloads several GB, so use a good connection.

## 2. Get the project

```powershell
git clone https://github.com/mankitha0606-lgtm/FinSight-MCP.git
cd FinSight-MCP
uv sync
ollama pull qwen3.5:4b
uv run python download_models.py
```

## 3. Add your own data

All these files are in `src/finsight_mcp`.

**Holdings.** Replace the sample rows in `portfolio.csv`:

```csv
ticker,quantity
INFY.NS,10
TCS.NS,5
```

Use `.NS` for NSE shares and `.BO` for BSE shares.

**Spending and trades (optional).** Start from the made-up samples, then replace the rows with yours.

```powershell
Copy-Item src/finsight_mcp/expenses.sample.csv src/finsight_mcp/expenses.csv
Copy-Item src/finsight_mcp/trades.sample.csv src/finsight_mcp/trades.csv
```

On macOS or Linux, use `cp` instead of `Copy-Item`.

- `expenses.csv` columns are `date,description,amount`. Dates are `YYYY-MM-DD` and spending is negative.
- `trades.csv` columns are `date,ticker,side,quantity,price`. `side` is `BUY` or `SELL`.

**Annual reports (optional).** Put PDFs in a `filings` folder at the top of the project.

## 4. Run it

```powershell
uv run streamlit run src/finsight_mcp/app.py
```

Your browser opens the app. Ask questions on the main page, or use the other pages in the sidebar. Answers can take a few minutes on a laptop without a powerful graphics card.

To use a different Ollama model, set it before running: `$env:FINSIGHT_MODEL = "qwen3.5:9b"`
(download it first with `ollama pull`).

## Your privacy

- The model runs on your computer. Stock symbols and searches still go to outside services such as Yahoo Finance.
- Git ignores `expenses.csv` and `trades.csv`.
- Git does **not** ignore `portfolio.csv`. Do not commit or push it with your real holdings.

## If something fails

- "Connection refused" usually means Ollama is not running.
- A "file not found" error for spending or tax questions means you skipped the copy step in section 3.
- Check every figure against the evidence shown before relying on it.
