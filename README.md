# prose-lab

A small Python script that rewrites text that sounds like AI wrote it, using a model on your own machine. You give it a draft, it starts `llama-server`, runs one rewrite, and shuts the server down again. Nothing stays in memory between runs.

No Python packages to install. You need llama.cpp and one model file.

## Quickest start

Paste this into Claude Code, Codex, Cursor or whatever coding agent you use, with your own paragraph at the bottom:

```
Use the prose-lab CLI (https://github.com/okanerturan/prose-lab) to rewrite
the paragraph below so it sounds like a person wrote it. If it isn't set up
yet, clone it, install llama.cpp and hf with Homebrew, and download a
model with the hf download command that `python3 prose.py list` prints.
Pick the model by my RAM: Cadence needs 16 GB, so use it if I have that.
With only 8 GB, use prose4b instead and pass `-m prose4b`. Gemma and
qwen27b need 24 GB. Check my free disk space covers the download first.
Then run `python3 prose.py rewrite` on the paragraph and show me the
result next to my original. Don't add claims I didn't make.

<your paragraph>
```

The first run downloads 7.3 GB for Cadence or 3.4 GB for prose4b. After that, every rewrite runs on your machine.

## Setup

**1. Get the code and the tools**

```bash
git clone https://github.com/okanerturan/prose-lab.git
cd prose-lab
brew install llama.cpp hf
```

`hf` is the Hugging Face command line tool, used below to download a model. Use a recent llama.cpp. The script passes `--reasoning off`, which older builds don't understand, and the server's own error output is hidden, so all you'd see is `llama-server exited early`. Tested with llama.cpp 1.1.1.

**2. Download one model**

Start with Cadence. It's the default, so nothing needs configuring.

```bash
hf download bartowski/abhisheke203_cadence-9b-GGUF abhisheke203_cadence-9b-Q6_K.gguf --local-dir models
```

That's 7.3 GB, saved into `models/` inside the repo.

**3. Run it**

```bash
python3 prose.py rewrite "We're thrilled to announce a seamless, powerful new way to..."
```

`python3 prose.py list` shows which models you have and prints the download command for the ones you don't.

## More prompts for your agent

Once it's set up:

**Rewrite a draft**

```
Rewrite the draft below with prose-lab (read its AGENTS.md first). Fix any
factual mistakes in my draft before you run it, and don't let the rewrite
add claims I didn't make. Show me the rewrite next to my original.

<paste draft here>
```

**Make it a habit**

```
Add a note to my agent instructions (CLAUDE.md, AGENTS.md or equivalent):
when I ask to humanize text or make it sound less like AI, run it through
prose-lab at <path to prose-lab> with `python3 prose.py rewrite`, and
show me the result before using it anywhere.
```

## The models

| Key | Size | RAM | Good for |
|---|---|---|---|
| `cadence` | 7.3 GB | 16 GB | Tweets, replies, personal writing. Sounds the most like a person. The default. |
| `gemma` | 13 GB | 24 GB | Launch posts and technical tweets. Fastest, and best at sticking to "output only the rewrite". |
| `qwen27b` | 14 GB | 24 GB | Blog and HN paragraphs. Never uses emoji or em dashes. Slow. |
| `prose4b` | 3.4 GB | 8 GB | Small machines. Takes raw text only and ignores `--style`. |

The RAM figures are estimates from file size. On a Mac the GPU can use about two thirds of total memory, so a 7.3 GB model needs a 16 GB machine. Only the 24 GB setup has been tested.

To get another one, run `python3 prose.py list` and copy the `hf download` line it prints. Use it with `-m`:

```bash
python3 prose.py rewrite -m gemma "draft"
```

To make it the default, change `default_model` in `models.json`.

Source repos on Hugging Face: [Cadence](https://huggingface.co/bartowski/abhisheke203_cadence-9b-GGUF), [Gemma](https://huggingface.co/mradermacher/gemma-4-26b-a4b-no-slop-i1-GGUF), [Qwen](https://huggingface.co/mradermacher/Qwen3.8-27B-antislop-i1-GGUF), [prose4b](https://huggingface.co/mradermacher/prose-rewriter-4b-v2.6-i1-GGUF).

## Usage

```bash
# rewrite a draft
python3 prose.py rewrite "your draft here"

# pipe it in
pbpaste | python3 prose.py rewrite

# steer the voice
python3 prose.py rewrite --style "a tired backend engineer on X" "your draft"

# longer drafts: output stops at 260 tokens unless you raise it
python3 prose.py rewrite --max-tokens 800 "a few paragraphs..."

# a plain prompt instead of a rewrite
python3 prose.py run "Reply to this in two casual sentences: ..."

# interactive chat (llama-cli comes with llama.cpp)
python3 prose.py chat

# same draft through every model you've downloaded
python3 prose.py rewrite -m every "draft"
```

`-v` prints the model name and tokens per second. `-t` overrides the temperature. `-m cadence,gemma` runs both, one after the other.

Each run loads the model from disk, so there's a wait before anything comes back. Cadence took about 30 seconds to rewrite one sentence.

## Keeping models somewhere else

Models are big. To keep them on another drive, point `PROSE_MODELS_DIR` at that folder:

```bash
export PROSE_MODELS_DIR=/Volumes/External/llm-models
```

Or set `models_dir` in `models.json`. A symlink named `models` in the repo also works.

## Speed

Measured on an M5 MacBook with 24 GB of RAM. I haven't tried other machines.

| Model | Tokens/sec |
|---|---|
| gemma | 28 to 41 |
| prose4b | 26 to 33 |
| cadence | 12 to 17 |
| qwen27b | 6 to 7 |

Gemma is a mixture of experts model with only 4B parameters active at a time, which is why it beats the smaller Cadence.

## Known quirks

- Cadence sometimes keeps the cliché it was meant to remove, and sometimes invents a sentence. In one test it added "will be available soon to all users" to a draft that never said that. Read the output before you post it.
- If you paste a post several paragraphs long into `run -m cadence`, it rewrites it instead of replying. For replies, ask a short question.
- Cadence occasionally adds an unrelated paragraph after a blank line. Cut it.
- None of these models check facts. Get the claims right first, then use this for the wording.
