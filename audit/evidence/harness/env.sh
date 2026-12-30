# source this before running anything. Fake credentials only; tracing off.
export OPENROUTER_API_KEY=fake-test-key-000000000000
export LLM_PROVIDER=openrouter
export LANGCHAIN_TRACING_V2=false LANGSMITH_TRACING=false
export LANGCHAIN_API_KEY= TAVILY_API_KEY= BRAVE_API_KEY= OPENAI_API_KEY= GEMINI_API_KEY= ANTHROPIC_API_KEY=
export LOG_TO_FILE=false
export ANONYMIZED_TELEMETRY=false
export CHROMA_PERSIST_DIR=./chroma_db
export PYTHONDONTWRITEBYTECODE=1
export VENV=/tmp/claude-1000/s/196745769850/scratchpad/venv
export HARNESS=/tmp/claude-1000/s/196745769850/scratchpad/harness
