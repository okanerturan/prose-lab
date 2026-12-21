# AGENTS.md: prose-lab

Local runner that rewrites text with GGUF models through llama.cpp. See README.md for setup.

- Each call starts a temporary `llama-server` on a free localhost port, runs one completion, and stops the server in a `finally` block. Nothing stays loaded.
- Models live in `models/` (or `$PROSE_MODELS_DIR`, or `models_dir` in `models.json`). Register new ones in `models.json` with `file` and `repo`.
- Commands, run from the repo folder:
  - `python3 prose.py list`
  - `python3 prose.py rewrite -m <cadence|gemma|qwen27b|prose4b|all|every> "<text>"`
  - `python3 prose.py run -m <key> "<prompt>"`
- `all` and `every` skip models that aren't downloaded.
- These models don't check facts. Fix the claims in a draft before rewriting it.
