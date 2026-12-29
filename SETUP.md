# Set up and use FinSight-MCP

FinSight is a read-only, educational tool. It does not place trades or give financial advice.

## 1. What you need

- A laptop or PC with at least 8 GB of RAM (16 GB is more comfortable). No paid API keys.
- Several GB of free disk space and a good internet connection for the first setup.
- [Git](https://git-scm.com)
- [Ollama](https://ollama.com), installed and running (it runs the language model)
- [uv](https://docs.astral.sh/uv/) (recommended), or Python 3.12 with pip

The commands below are for Windows PowerShell. The project was developed on Windows.

## 2. Download the project

```powershell
git clone https://github.com/mankitha0606-lgtm/FinSight-MCP.git
cd FinSight-MCP
```

## 3. Install it (choose one way)

**With uv (recommended):**

```powershell
uv sync
ollama pull qwen3.5:4b
uv run python download_models.py
```

**With pip:**

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
ollama pull qwen3.5:4b
python download_models.py
```

With pip, leave out `uv run` in every command below. On macOS or Linux, create the environment with
`python3.12 -m venv .venv` and activate it with `source .venv/bin/activate`.

## 4. Make it yours

Unless a full path is given, these files are in `src/finsight_mcp`.

| To change | Edit |
|---|---|
| Your holdings | `portfolio.csv` |
| Your spending | `expenses.csv` |
| Your share trades | `trades.csv` |
| Annual reports to search | PDFs in the `filings` folder at the top of the project |
| Companies to compare | `PEER_GROUPS` in `peer_server.py` |
| Company names used to find news | `NAME_HINTS` in `news_server.py` |
| Language model | the `FINSIGHT_MODEL` setting (below) |

**Holdings.** Replace the sample rows. Use `.NS` for NSE shares and `.BO` for BSE shares.

```csv
ticker,quantity
INFY.NS,10
TCS.NS,5
```

**Spending and trades (optional).** Start from the made-up samples, then replace the rows.

```powershell
Copy-Item src/finsight_mcp/expenses.sample.csv src/finsight_mcp/expenses.csv
Copy-Item src/finsight_mcp/trades.sample.csv src/finsight_mcp/trades.csv
```

On macOS or Linux, use `cp` instead of `Copy-Item`.

- `expenses.csv` columns are `date,description,amount`. Dates are `YYYY-MM-DD`; spending is negative.
- `trades.csv` columns are `date,ticker,side,quantity,price`. `side` is `BUY` or `SELL`.

**Stocks outside the sample companies.** Peer comparison only works for stocks listed in
`PEER_GROUPS`, so add yours with a few similar companies:

```python
"Cement": ["ULTRACEMCO.NS", "SHREECEM.NS", "AMBUJACEM.NS", "ACC.NS"],
```

For news, add the names headlines use for the company:

```python
"ULTRACEMCO.NS": ["ultratech"],
```

**A different model.** It must be an Ollama model that can call tools.

```powershell
ollama pull qwen3.5:9b
$env:FINSIGHT_MODEL = "qwen3.5:9b"
```

The setting lasts for that PowerShell window. A larger model needs more memory and is slower.

## 5. Run it

Start it from the project folder, so that the theme and security settings are used:

```powershell
uv run streamlit run src/finsight_mcp/app.py
```

Your browser opens the app. Press Ctrl+C in PowerShell to stop it.

## 6. Use it

- **Assistant:** type a question or pick a card. Under each answer, check the **Checks** and
  **Evidence** tabs. Follow-ups such as "and TCS.NS?" work for the last three exchanges.
- **Overview:** press "Load my portfolio" for allocation and risk.
- **Portfolio, Research, Monitoring:** open these groups in the sidebar for the other tools.
- **Trust Center and MCP activity:** see check results and which tools really ran.

Answers can take a few minutes on a laptop without a powerful graphics card.

## Your privacy

- The model runs on your computer. Stock symbols and searches still go to outside services such as
  Yahoo Finance, and the page font is loaded from Google Fonts.
- Your journal, theses and logs stay on your computer. Git ignores them, `expenses.csv` and `trades.csv`.
- Git does **not** ignore `portfolio.csv`. Do not commit or push it with your real holdings.
- There is no login. Do not put the app on a public server as it is.

## If something fails

| Problem | Try |
|---|---|
| "Connection refused" | Start Ollama |
| "model not found" | Run `ollama pull` with the model name |
| "file not found" for spending or tax | Copy the sample files (section 4) |
| "is not in PEER_GROUPS" | Add the stock to `peer_server.py` (section 4) |
| PowerShell will not run `Activate.ps1` | Run `Set-ExecutionPolicy -Scope Process RemoteSigned`, then activate again |
| The app looks plain or unthemed | Start it from the project folder |

Check every figure against the evidence shown before relying on it.
