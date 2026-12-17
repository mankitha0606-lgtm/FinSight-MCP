# FinSight-MCP
An MCP-based financial analysis assistant built with LangChain and a local model (Ollama).
Read-only and educational, not financial advice.

## Features
- Stock price lookup with caching
- Return, volatility, VaR and correlation, calculated in code
- Logging of agent tool calls

## Run
    ollama pull qwen3.5:4b
    uv sync
    uv run python src/finsight_mcp/agent.py

## Test
    uv run pytest tests