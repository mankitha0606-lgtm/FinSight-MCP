# FinSight-MCP

![Tests](https://github.com/mankitha0606-lgtm/FinSight-MCP/actions/workflows/tests.yml/badge.svg)

A read-only, educational financial analysis assistant. A local language model decides which
tools to call; **all calculations are done in deterministic Python code**, and every answer is
checked against the tool results it was built from.

> Not financial advice. FinSight cannot place trades and has no brokerage access.

**Highlights**

- The model never does the maths: Python calculates, and the model picks tools and explains.
- Every chat answer is checked against the tool results (figures, quotations, page numbers, wording).
- 24 MCP tool servers and a dark web interface with a chat assistant, cards, charts and 15 dashboard
  pages, mainly for Indian stocks.
- Follow-up questions work, and each real tool call is shown as it happens.
- Runs on a laptop with a local 4B model. Failures found in testing are recorded in [EVALUATION.md](EVALUATION.md).

To install it and use your own data, follow [SETUP.md](SETUP.md).

## The idea

A plain chatbot asked about your portfolio can invent prices, make arithmetic errors, and give
no way to check its answer. FinSight splits the work by what each part is good at:

| Part | Does | Does not |
|---|---|---|
| Language model | Understands the question, picks tools, writes the answer | Calculate, or supply numbers |
| MCP tool servers (Python) | Fetch data, calculate, write comparison sentences | Decide what to ask |
| Report checks | Compare the answer with the tool results and flag problems | Prove an answer correct |

```
Question --> LangChain agent (Qwen3.5 4B via Ollama, temperature 0)
                |  tool calls (logged)
                v
        MCP servers (FastMCP, stdio) --> Yahoo Finance, FinBERT, PDF filings, portfolio.csv
                |
                v
   Answer --> checks: figures, quotations, pages, currency symbols, cause wording, verdict words
                |
                v
        Saved report with the evidence attached
```

## What it can do

| Question | Server and tool |
|---|---|
| Prices | `market`: `get_prices` |
| Return, volatility, 1-day VaR, correlation | `analytics`: `get_risk`, `get_correlation` |
| My portfolio: allocation, risk, risk drivers, stress test | `portfolio`: `get_allocation`, `get_risk`, `get_risk_drivers`, `stress_test` |
| Compare a stock with its peers | `peers`: `compare_peers` (peer groups are chosen by a person) |
| Recent news sentiment (FinBERT) | `news`: `get_news_sentiment` |
| Search an annual report with page numbers | `filings`: `search_filings`, `get_page`, `list_filings` |
| Check a claim such as "returned 40%" | `explain`: `check_return_claim` |
| What did a stock do on a day, against the market and its peers? | `explain`: `find_big_moves`, `explain_move` |
| Do news sentiment and price agree? | `signals`: `compare_news_and_price` |
| Where did my money go, and what looks unusual? | `expenses`: `summarize_expenses`, `find_unusual_expenses`, `project_month_end` |
| How likely is a savings goal? (simulation under your assumptions) | `goal`: `plan_goal` |
| Capital gains and indicative tax from a trade history (listed Indian shares) | `tax`: `summarize_capital_gains` |
| Is the market calm or turbulent? | `regime`: `current_regime`, `portfolio_by_regime` |
| How bumpy might prices be over the next few days? | `forecast`: `forecast_volatility` |
| How reliable is the data for a stock? | `reliability`: `check_data_quality` |
| Does a claim about revenue or profit match the reported figures? | `investigation`: `investigate_claim` |

A portfolio digest can also be written without the model: `uv run python src/finsight_mcp/digest.py`.

### The web interface

- The **Assistant** opens on a welcome panel with example questions. It remembers the last three
  exchanges, shows tool calls live, and puts cards and charts under answers where the tool results
  allow. Each answer has Checks, Evidence, Steps and Report tabs.
- **Overview** shows your allocation and risk, recent questions and recent tool calls.
- **Trust Center** shows check results, and **MCP activity** shows the calls recorded in the logs.

### Dashboard pages

These are grouped in the sidebar. In the chat you can also ask about data reliability and revenue or
profit claims (`reliability` and `investigation` servers); the other page servers are not connected to
the chat agent.

| Page | What it does |
|---|---|
| Data Reliability | Checks freshness, gaps, currency and consistency of the data |
| Thesis Monitor | Tests whether your reasons for holding a stock still hold |
| Hidden Exposure | Shows concentration, correlation and factor sensitivity |
| Event Simulator | Estimates the effect of hypothetical market events |
| Claim Investigation | Compares a claim with reported figures, headlines and filings |
| Earnings Surprise | Compares results with expectations and tracks guidance |
| Liquidity Risk | Estimates days to sell and likely slippage |
| Decision Journal | Compares your buy plans with what happened |
| Contagion | Shows how a fall in one company or index has related to your holdings |
| Analyst Debate | Five local-model analysts and a skeptic, with citations and numbers checked by code |
| Monitoring | Reports new price moves, news, results dates and RBI releases (`monitor.py daily` or `weekly`) |
| India Market | Sector rotation, company events, RBI releases and NSE files you import |

Your own records from these pages are saved in `src/finsight_mcp/data`, which Git ignores.

`expenses.sample.csv` and `trades.sample.csv` in `src/finsight_mcp` hold made-up data. Copy them to
`expenses.csv` and `trades.csv` to use the spending and tax tools; Git ignores your copies.
The tax tool is indicative only: its rates
were checked against secondary sources, it ignores surcharge, brokerage and earlier-year
losses, and its results should be checked with a Chartered Accountant.

## Setup

Full steps, including how to add your own data and companies, are in [SETUP.md](SETUP.md). In short,
with [uv](https://docs.astral.sh/uv/) and [Ollama](https://ollama.com) installed:

```powershell
uv sync
ollama pull qwen3.5:4b                # the language model
uv run python download_models.py      # FinBERT, about 440 MB, one time
```

Without uv, use Python 3.12 and `pip install -r requirements.txt` (add `requirements-dev.txt` to run
the tests). Set `FINSIGHT_MODEL` to use a different Ollama model. Node.js is needed only for the MCP
Inspector.

## Run

```powershell
uv run streamlit run src/finsight_mcp/app.py     # web interface
uv run python src/finsight_mcp/report.py         # one question, saved as a report
uv run python src/finsight_mcp/evaluate.py --label round1    # the fixed evaluation set, kept in its own folder
uv run python src/finsight_mcp/evaluate.py --only stress --clean   # a few cases; delete earlier runs
uv run pytest tests                              # unit tests
```

Inspect any one server on its own:

```powershell
uv run fastmcp dev inspector src/finsight_mcp/market_server.py
```

## Project layout

```
src/finsight_mcp/
  agent.py              LangChain agent, tool-call logging (tools.log)
  *_server.py           the MCP servers listed above
  report.py             answer checks and report writing
  evaluate.py           fixed question set, scores each answer
  app.py                Streamlit interface: chat page and sidebar
  ui.py, viz.py         theme, cards, charts and the evidence panel
  routing.py            picks which servers a question needs
  safety.py             removes links and images from outside text
  activity.py           reads the tool-call logs
  pages/                the other pages
  debate.py             the five-analyst debate and its checks
  monitor.py            daily and weekly change monitoring
tests/                  unit tests for the servers and the checks, run on every push
EVALUATION.md           what was tested, what failed, how each failure was handled
```

## How answers are checked

| Check | Catches |
|---|---|
| Figures | A number in the answer that is not in any tool result (rounding allowed) |
| Quotations | A longer quotation that is not in the evidence |
| Pages | A cited page number that was not returned by a tool |
| Currency symbols | $, euro or pound signs that the evidence does not contain |
| Cause wording | Phrases such as "driven by" and "suggesting", to be reviewed |
| Verdict words | Words such as "attractive" and "undervalued", to be reviewed |
| Amounts in the question | A rupee amount you typed that no tool received (chat and saved reports) |

The checks **do not** catch reversed comparisons, wrong table columns, or conclusions the
data does not support. See `EVALUATION.md` for real examples. Always read the answer against
the evidence.

## Security

FinSight is built for one person on their own computer. It has no login.

- The web app accepts connections from this computer only (`.streamlit/config.toml`; start it from
  the project folder).
- Links and images are removed from model answers, because headlines and PDF text could try to
  steer the model into sending data out.
- The chat agent's tools do not change your records or place trades.
- No API keys are needed. Do not commit real holdings in `portfolio.csv`.

Putting it on a public server would first need logins and separate data for each user.

## Known limits

- The chat remembers only the last three exchanges, shortened, and forgets them when the page is
  refreshed. Figures for a follow-up are fetched again.
- A 4B local model is cheap and private but makes mistakes a larger model might not.
- Yahoo Finance is unofficial. Its news covers only about a week or two, and its ticker tags
  were empty in our tests, so headlines are kept only if they name the company.
- Headline sentiment is not company impact: "Reliance to pay $1.8bn to end dispute" scored positive.
- PDF tables lose their column layout when read as text.
- Prices are cached for one hour; today's unfinished trading day is left out.
- The stress test and risk figures assume constant weights and past behaviour.