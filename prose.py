#!/usr/bin/env python3
"""prose-lab: rewrite AI-sounding text with a local GGUF model via llama.cpp."""

import argparse
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "models.json"


def load_config():
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def models_dir(cfg):
    # PROSE_MODELS_DIR wins; a relative path is taken from the repo folder.
    d = Path(os.environ.get("PROSE_MODELS_DIR") or cfg["models_dir"]).expanduser()
    return d if d.is_absolute() else BASE_DIR / d


def model_path(cfg, key):
    return models_dir(cfg) / cfg["models"][key]["file"]


def download_hint(cfg, key):
    m = cfg["models"][key]
    return f"hf download {m['repo']} {m['file']} --local-dir {models_dir(cfg)}"


def find_free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def resolve_models(cfg, spec):
    if not spec:
        return [cfg["default_model"]]
    if spec in ("all", "every"):
        wanted = cfg["shootout_models"] if spec == "all" else list(cfg["models"].keys())
        keys = [k for k in wanted if model_path(cfg, k).exists()]
        skipped = [k for k in wanted if k not in keys]
        if skipped:
            print(f"Skipping models not downloaded: {', '.join(skipped)}", file=sys.stderr)
        if not keys:
            sys.exit(f"No models found in {models_dir(cfg)}. Run `python3 prose.py list` to see what to download.")
        return keys
    keys = [k.strip() for k in spec.split(",") if k.strip()]
    for k in keys:
        if k not in cfg["models"]:
            sys.exit(f"Unknown model '{k}'. Available: {', '.join(cfg['models'].keys())}, all, every")
    return keys


def read_input_text(args_text):
    if args_text:
        return " ".join(args_text).strip()
    if not sys.stdin.isatty():
        return sys.stdin.read().strip()
    sys.exit("No input text provided. Pass text as arguments or pipe via stdin (e.g., pbpaste | prose rewrite).")


def build_messages(mcfg, mode, text, system_override=None, style_hint=None):
    if mode == "rewrite":
        rmode = mcfg["rewrite_mode"]
        hint = style_hint or "a real, grounded human posting naturally (no hype, no emojis, no em-dashes, no AI clichés)"
        if rmode == "raw":
            return [{"role": "user", "content": text}]
        if rmode == "cadence":
            return [{
                "role": "user",
                "content": f"Rewrite this so it sounds like {hint}. Keep the core facts accurate:\n\n{text}",
            }]
        return [
            {
                "role": "system",
                "content": f"Rewrite the user's text so it sounds like {hint}. Keep all technical facts and numbers accurate. Output ONLY the rewritten text—no preamble, no quotes, no options.",
            },
            {"role": "user", "content": text},
        ]

    msgs = []
    if system_override:
        msgs.append({"role": "system", "content": system_override})
    msgs.append({"role": "user", "content": text})
    return msgs


def run_one_model(cfg, key, mode, text, temp=None, max_tokens=260, system_override=None, style_hint=None, ctx=4096):
    mcfg = cfg["models"][key]
    mpath = model_path(cfg, key)
    if not mpath.exists():
        sys.exit(f"Model file not found: {mpath}\nDownload it with:\n  {download_hint(cfg, key)}")

    port = find_free_port()
    use_temp = temp if temp is not None else (mcfg["rewrite_temp"] if mode == "rewrite" else mcfg["temp"])

    cmd = [
        "llama-server",
        "-m", str(mpath),
        "--host", "127.0.0.1",
        "--port", str(port),
        "-c", str(ctx),
        "-ngl", "99",
        "--reasoning", "off",
        "--temp", str(use_temp),
        "--top-p", str(mcfg["top_p"]),
        "--min-p", str(mcfg["min_p"]),
        "--repeat-penalty", str(mcfg["repeat_penalty"]),
    ] + mcfg.get("extra_args", [])

    srv = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        healthy = False
        for _ in range(240):
            if srv.poll() is not None:
                sys.exit(f"llama-server exited early for {key} (code {srv.returncode}). Is llama.cpp recent enough? Try `brew upgrade llama.cpp`.")
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as r:
                    if r.status == 200:
                        healthy = True
                        break
            except Exception:
                time.sleep(0.5)
        if not healthy:
            sys.exit(f"Timed out waiting for {key} to load from {mpath}")

        msgs = build_messages(mcfg, mode, text, system_override=system_override, style_hint=style_hint)
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/v1/chat/completions",
            data=json.dumps({
                "model": key,
                "messages": msgs,
                "temperature": use_temp,
                "top_p": mcfg["top_p"],
                "min_p": mcfg["min_p"],
                "repeat_penalty": mcfg["repeat_penalty"],
                "max_tokens": max_tokens,
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=180) as r:
            res = json.loads(r.read().decode("utf-8"))
        out = res["choices"][0]["message"]["content"].strip()
        tps = res.get("timings", {}).get("predicted_per_second", 0.0)
        return out, tps
    finally:
        srv.terminate()
        try:
            srv.wait(timeout=5)
        except Exception:
            srv.kill()


def cmd_list(cfg, _args):
    mdir = models_dir(cfg)
    print(f"Models dir: {mdir}{'' if mdir.exists() else ' (does not exist yet)'}")
    print(f"Default: {cfg['default_model']} | Shootout ('all'): {', '.join(cfg['shootout_models'])}\n")
    for key, m in cfg["models"].items():
        p = mdir / m["file"]
        status = "OK" if p.exists() else "MISSING"
        print(f"  {key:10s} [{status:7s}] {m['size_gb']:4.1f} GB  {m['name']}")
        print(f"             {m['notes']}")
        if status == "MISSING":
            print(f"             {download_hint(cfg, key)}")


def cmd_generate(cfg, args, mode):
    text = read_input_text(args.text)
    keys = resolve_models(cfg, args.model)
    multi = len(keys) > 1
    for key in keys:
        out, tps = run_one_model(
            cfg, key, mode, text,
            temp=args.temp,
            max_tokens=args.max_tokens,
            system_override=getattr(args, "system", None),
            style_hint=getattr(args, "style", None),
            ctx=args.ctx,
        )
        if multi or args.verbose:
            print(f"=== {cfg['models'][key]['name']} ({tps:.1f} tok/s) ===")
        print(out)
        if multi:
            print()


def cmd_chat(cfg, args):
    key = args.model or cfg["default_model"]
    if key not in cfg["models"]:
        sys.exit(f"Unknown model '{key}'. Available: {', '.join(cfg['models'].keys())}")
    mcfg = cfg["models"][key]
    mpath = model_path(cfg, key)
    if not mpath.exists():
        sys.exit(f"Model file not found: {mpath}\nDownload it with:\n  {download_hint(cfg, key)}")
    cmd = [
        "llama-cli",
        "-m", str(mpath),
        "-c", str(args.ctx),
        "-ngl", "99",
        "--reasoning", "off",
        "--temp", str(args.temp if args.temp is not None else mcfg["temp"]),
        "--top-p", str(mcfg["top_p"]),
        "--min-p", str(mcfg["min_p"]),
        "--repeat-penalty", str(mcfg["repeat_penalty"]),
    ] + mcfg.get("extra_args", [])
    os.execvp("llama-cli", cmd)


def main():
    cfg = load_config()
    p = argparse.ArgumentParser(prog="prose", description="Rewrite AI-sounding text with a local model.")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list", help="List models and which ones are downloaded")

    for name, help_text in [
        ("run", "Run a direct prompt on one or more models"),
        ("rewrite", "De-AI / humanize a draft on one or more models"),
    ]:
        sp = sub.add_parser(name, help=help_text)
        sp.add_argument("-m", "--model", default=None, help="Model key (cadence, gemma, qwen27b, prose4b, comma-list, 'all', or 'every')")
        sp.add_argument("-t", "--temp", type=float, default=None, help="Temperature override")
        sp.add_argument("--max-tokens", type=int, default=260, help="Max tokens to generate (default: 260)")
        sp.add_argument("-c", "--ctx", type=int, default=4096, help="Context size (default: 4096)")
        sp.add_argument("-v", "--verbose", action="store_true", help="Print model header & tok/s even for single model")
        if name == "run":
            sp.add_argument("-s", "--system", default=None, help="Optional system prompt")
        else:
            sp.add_argument("--style", default=None, help="Target voice hint (e.g. 'a casual ML engineer on X')")
        sp.add_argument("text", nargs="*", help="Prompt or draft text (omit to read from stdin)")

    sp_chat = sub.add_parser("chat", help="Start interactive llama-cli chat with a model")
    sp_chat.add_argument("-m", "--model", default=None, help="Model key (default: cadence)")
    sp_chat.add_argument("-t", "--temp", type=float, default=None, help="Temperature override")
    sp_chat.add_argument("-c", "--ctx", type=int, default=8192, help="Context size (default: 8192)")

    args = p.parse_args()
    if args.cmd == "list":
        cmd_list(cfg, args)
    elif args.cmd == "run":
        cmd_generate(cfg, args, "run")
    elif args.cmd == "rewrite":
        cmd_generate(cfg, args, "rewrite")
    elif args.cmd == "chat":
        cmd_chat(cfg, args)


if __name__ == "__main__":
    main()
