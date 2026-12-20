# FinSight-MCP

A read-only, educational financial analysis assistant. A local language model decides which
tools to call; **all calculations are done in deterministic Python code**, and every answer is
checked against the tool results it was built from.

> Not financial advice. FinSight cannot place trades and has no brokerage access.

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

Not built: market regimes, volatility forecasting, scheduled digest.

The spending and trade files in `src/finsight_mcp` (`expenses.csv`, `trades.csv`) are made-up
samples. If you use your own, keep them out of Git. The tax tool is indicative only: its rates
were checked against secondary sources, it ignores surcharge, brokerage and earlier-year
losses, and its results should be checked with a Chartered Accountant.

## Setup

Requirements: Python 3.12, [uv](https://docs.astral.sh/uv/), [Ollama](https://ollama.com), and
Node.js only if you want the MCP Inspector.

```powershell
uv sync
uv add streamlit                      # for the web interface
ollama pull qwen3.5:4b                # the language model
uv run python download_models.py      # FinBERT, about 440 MB, one time
```

Put a company annual report PDF in a `filings` folder at the project root. Edit
`src/finsight_mcp/portfolio.csv` (sample data) to describe a portfolio.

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
  app.py                Streamlit interface
tests/                  unit tests for every server and for the checks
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

The checks **do not** catch reversed comparisons, wrong table columns, or conclusions the
data does not support. See `EVALUATION.md` for real examples. Always read the answer against
the evidence.

## Known limits

- A 4B local model is cheap and private but makes mistakes a larger model might not.
- Yahoo Finance is unofficial. Its news covers only about a week or two, and its ticker tags
  were empty in our tests, so headlines are kept only if they name the company.
- Headline sentiment is not company impact: "Reliance to pay $1.8bn to end dispute" scored positive.
- PDF tables lose their column layout when read as text.
- Prices are cached for one hour; today's unfinished trading day is left out.
- The stress test and risk figures assume constant weights and past behaviour.