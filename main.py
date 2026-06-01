#!/usr/bin/env python3
"""
readme_generator.py — Generate a README.md with any AI provider.

API keys live in .env only — never passed on the command line.

First run: wizard picks provider + model, asks for your key once,
           saves everything to .env (key hidden while typing)
Subsequent runs: .env is loaded automatically, just run and go

Usage:
  python readme_generator.py                          # uses saved config
  python readme_generator.py --file pyproject.toml   # auto-detect from file
  python readme_generator.py --name MyApp --desc "A fast scraper"
  python readme_generator.py --reconfigure            # change provider/model/key
"""

import argparse
import getpass
import json
import os
import sys
import tomllib
import urllib.request
import urllib.error
from pathlib import Path


# ── Provider registry ─────────────────────────────────────────────────────────

PROVIDERS = [
    {
        "id":     "openai",
        "label":  "OpenAI",
        "env":    "OPENAI_API_KEY",
        "url":    "https://api.openai.com/v1/chat/completions",
        "type":   "openai",
        "models": ["gpt-4o", "gpt-4o-mini", "gpt-4-turbo", "gpt-3.5-turbo"],
        "key_url": "https://platform.openai.com/api-keys",
    },
    {
        "id":     "anthropic",
        "label":  "Anthropic (Claude)",
        "env":    "ANTHROPIC_API_KEY",
        "url":    "https://api.anthropic.com/v1/messages",
        "type":   "anthropic",
        "models": ["claude-opus-4-6", "claude-sonnet-4-6", "claude-haiku-4-5-20251001"],
        "key_url": "https://console.anthropic.com/keys",
    },
    {
        "id":     "gemini",
        "label":  "Google Gemini",
        "env":    "GEMINI_API_KEY",
        "url":    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        "type":   "gemini",
        "models": ["gemini-1.5-pro", "gemini-1.5-flash", "gemini-2.0-flash"],
        "key_url": "https://aistudio.google.com/app/apikey",
    },
    {
        "id":     "openrouter",
        "label":  "OpenRouter  (100+ models via one key)",
        "env":    "OPENROUTER_API_KEY",
        "url":    "https://openrouter.ai/api/v1/chat/completions",
        "type":   "openai",
        "models": [
            "openai/gpt-4o",
            "anthropic/claude-3.5-sonnet",
            "google/gemini-pro-1.5",
            "mistralai/mistral-7b-instruct",
            "meta-llama/llama-3-8b-instruct",
        ],
        "key_url": "https://openrouter.ai/keys",
    },
    {
        "id":     "groq",
        "label":  "Groq  (fast open-source models)",
        "env":    "GROQ_API_KEY",
        "url":    "https://api.groq.com/openai/v1/chat/completions",
        "type":   "openai",
        "models": ["llama3-8b-8192", "llama3-70b-8192", "mixtral-8x7b-32768"],
        "key_url": "https://console.groq.com/keys",
    },
    {
        "id":     "ollama",
        "label":  "Ollama  (local, no key needed)",
        "env":    "",
        "url":    "http://localhost:11434/v1/chat/completions",
        "type":   "openai",
        "models": ["llama3", "mistral", "phi3", "gemma"],
        "key_url": "",
    },
]

PROVIDER_BY_ID  = {p["id"]: p for p in PROVIDERS}
ENV_FILE        = Path(".env")
GITIGNORE_FILE  = Path(".gitignore")
CONFIG_FILE     = Path(".readme-gen-config.json")


# ── .env helpers ──────────────────────────────────────────────────────────────

def load_dotenv():
    """Load key=value pairs from .env into os.environ (skips already-set vars)."""
    if not ENV_FILE.exists():
        return
    for line in ENV_FILE.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


def save_to_dotenv(env_key: str, value: str):
    """Write or update a single key in .env. Never shown on screen."""
    lines = ENV_FILE.read_text().splitlines() if ENV_FILE.exists() else []
    updated = False
    for i, line in enumerate(lines):
        if line.startswith(f"{env_key}=") or line.startswith(f"{env_key} ="):
            lines[i] = f'{env_key}="{value}"'
            updated = True
            break
    if not updated:
        lines.append(f'{env_key}="{value}"')
    ENV_FILE.write_text("\n".join(lines) + "\n")
    ensure_gitignore()


def ensure_gitignore():
    """Make sure .env is in .gitignore so the key is never committed."""
    if GITIGNORE_FILE.exists():
        content = GITIGNORE_FILE.read_text()
        if ".env" not in content:
            GITIGNORE_FILE.write_text(content.rstrip() + "\n.env\n")
    else:
        GITIGNORE_FILE.write_text(".env\n")


# ── Config save/load ──────────────────────────────────────────────────────────

def load_config() -> dict:
    if CONFIG_FILE.exists():
        try:
            return json.loads(CONFIG_FILE.read_text())
        except Exception:
            pass
    return {}


def save_config(cfg: dict):
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2))


# ── Setup wizard ──────────────────────────────────────────────────────────────

def run_setup() -> tuple[str, str, str]:
    """
    Interactive setup wizard.
    Returns (provider_id, model, api_key).
    API key is collected via getpass (hidden input) and saved to .env only.
    """
    print("\n╔════════════════════════════════════════╗")
    print("║   README Generator — Provider setup    ║")
    print("╚════════════════════════════════════════╝\n")
    print("Which AI provider do you want to use?\n")

    for i, p in enumerate(PROVIDERS, 1):
        note = ""
        if not p["env"]:
            note = "  (no key needed)"
        elif os.environ.get(p["env"]):
            note = "  ✓ key already in .env"
        print(f"  {i}. {p['label']}{note}")

    while True:
        raw = input("\nEnter number: ").strip()
        try:
            provider = PROVIDERS[int(raw) - 1]
            break
        except (ValueError, IndexError):
            print("  Please enter a valid number.")

    print(f"\n✓ Provider: {provider['label']}")

    # ── Model ─────────────────────────────────────────────────────────────────
    print(f"\nPick a model:\n")
    for i, m in enumerate(provider["models"], 1):
        default_mark = "  (default)" if i == 1 else ""
        print(f"  {i}. {m}{default_mark}")
    print(f"  {len(provider['models']) + 1}. Other — type a custom model name")

    while True:
        raw = input("\nEnter number [1]: ").strip()
        if not raw:
            model = provider["models"][0]
            break
        try:
            idx = int(raw) - 1
            if idx == len(provider["models"]):
                model = input("Custom model name: ").strip()
            else:
                model = provider["models"][idx]
            break
        except (ValueError, IndexError):
            model = raw  # treat as a direct model string
            break

    print(f"✓ Model: {model}")

    # ── API key ───────────────────────────────────────────────────────────────
    api_key = ""
    if provider["env"]:
        existing = os.environ.get(provider["env"], "")
        if existing:
            print(f"\n✓ Key already set in .env ({provider['env']}) — keeping it.")
            api_key = existing
        else:
            print(f"\nPaste your {provider['label']} API key.")
            if provider["key_url"]:
                print(f"  Get one at: {provider['key_url']}")
            print(f"  It will be saved to .env as {provider['env']} and never shown again.\n")

            while not api_key:
                api_key = getpass.getpass("  API key (hidden): ").strip()
                if not api_key:
                    print("  Key cannot be empty. Try again.")

            save_to_dotenv(provider["env"], api_key)
            os.environ[provider["env"]] = api_key
            print(f"\n  ✓ Saved to .env  (.env is in .gitignore — safe to commit)")
    else:
        print("\n  No key needed — Ollama runs locally.")

    # ── Persist provider + model choice ──────────────────────────────────────
    save_config({"provider": provider["id"], "model": model})
    print(f"\n✓ Config saved to {CONFIG_FILE}")
    print("  Run --reconfigure anytime to switch providers or models.\n")

    return provider["id"], model, api_key


# ── Helpers ───────────────────────────────────────────────────────────────────

def ask(prompt: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    try:
        val = input(f"{prompt}{suffix}: ").strip()
        return val if val else default
    except (EOFError, KeyboardInterrupt):
        print()
        sys.exit(0)


def ask_multiline(prompt: str) -> str:
    print(f"{prompt} (one per line, blank line to finish):")
    lines = []
    try:
        while True:
            line = input("  > ").strip()
            if not line:
                break
            lines.append(line)
    except (EOFError, KeyboardInterrupt):
        print()
    return "\n".join(lines)


def ask_sections() -> list[str]:
    defaults = ["Installation", "Usage", "Contributing"]
    optional = ["Roadmap", "FAQ", "Acknowledgements", "Badges", "Screenshots placeholder"]
    all_sections = defaults + optional

    print("\nSections to include (Enter = keep defaults, or toggle by number):")
    for i, s in enumerate(all_sections, 1):
        marker = "✓" if s in defaults else " "
        print(f"  [{marker}] {i}. {s}")

    raw = input("Toggle (e.g. 4 5) or Enter to accept: ").strip()
    selected = set(defaults)
    if raw:
        for part in raw.split():
            try:
                sec = all_sections[int(part) - 1]
                selected.discard(sec) if sec in selected else selected.add(sec)
            except (ValueError, IndexError):
                pass
    return [s for s in all_sections if s in selected]


# ── File detection ────────────────────────────────────────────────────────────

def detect_from_file(filepath: str) -> dict:
    path = Path(filepath)
    if not path.exists():
        print(f"[warn] File not found: {filepath}")
        return {}

    info = {}
    if path.name == "pyproject.toml":
        with open(path, "rb") as f:
            data = tomllib.load(f)
        proj = data.get("project", data.get("tool", {}).get("poetry", {}))
        info["name"] = proj.get("name", "")
        info["desc"] = proj.get("description", "")
        deps = proj.get("dependencies", {})
        if isinstance(deps, dict):
            info["stack"] = "Python, " + ", ".join(list(deps.keys())[:6])
        elif isinstance(deps, list):
            info["stack"] = "Python, " + ", ".join(d.split(">")[0].split("=")[0].strip() for d in deps[:6])
        else:
            info["stack"] = "Python"
        lic = proj.get("license", {})
        info["license"] = lic.get("text", "MIT") if isinstance(lic, dict) else lic

    elif path.name == "package.json":
        with open(path) as f:
            data = json.load(f)
        info["name"] = data.get("name", "")
        info["desc"] = data.get("description", "")
        deps = list(data.get("dependencies", {}).keys())[:6]
        dev_deps = list(data.get("devDependencies", {}).keys())[:3]
        info["stack"] = "Node.js" + (", " + ", ".join(deps + dev_deps) if deps or dev_deps else "")
        info["license"] = data.get("license", "MIT")

    return {k: v for k, v in info.items() if v}


# ── API callers ───────────────────────────────────────────────────────────────

def _post(url: str, headers: dict, payload: dict) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        print(f"\n[error] HTTP {e.code}: {e.read().decode()}")
        sys.exit(1)


def call_openai_compat(prompt: str, api_key: str, model: str, url: str) -> str:
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    data = _post(url, headers, {
        "model": model,
        "max_tokens": 2048,
        "messages": [{"role": "user", "content": prompt}],
    })
    return data["choices"][0]["message"]["content"]


def call_anthropic(prompt: str, api_key: str, model: str) -> str:
    data = _post(
        "https://api.anthropic.com/v1/messages",
        {"x-api-key": api_key, "anthropic-version": "2023-06-01"},
        {"model": model, "max_tokens": 2048, "messages": [{"role": "user", "content": prompt}]},
    )
    return "".join(b.get("text", "") for b in data.get("content", []))


def call_gemini(prompt: str, api_key: str, model: str) -> str:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    data = _post(url, {}, {"contents": [{"parts": [{"text": prompt}]}]})
    return data["candidates"][0]["content"]["parts"][0]["text"]


def call_provider(provider_id: str, prompt: str, api_key: str, model: str) -> str:
    p = PROVIDER_BY_ID[provider_id]
    if p["type"] == "anthropic":
        return call_anthropic(prompt, api_key, model)
    elif p["type"] == "gemini":
        return call_gemini(prompt, api_key, model)
    else:
        return call_openai_compat(prompt, api_key, model, p["url"])


# ── Prompt builder ────────────────────────────────────────────────────────────

def build_prompt(info: dict) -> str:
    sections_str = ", ".join(["Overview"] + info["sections"])
    return f"""Generate a complete, well-structured README.md in Markdown for a software project.

Project name: {info['name']}
Description: {info['desc']}
Tech stack: {info.get('stack', 'not specified')}
Features:
{info.get('features', 'not specified')}
License: {info['license']}
Tone: {info['tone']}
Sections to include: {sections_str}

Rules:
- Output ONLY the Markdown. No preamble, no explanation, no code fences.
- Start directly with the # heading.
- Use real placeholder commands that match the tech stack.
- Keep it concise but complete.
"""


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    load_dotenv()

    parser = argparse.ArgumentParser(
        description="Generate a README.md with AI  (API key stored in .env)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--reconfigure", action="store_true",
                        help="Re-run the provider/model/key setup wizard")
    parser.add_argument("--file",     metavar="PATH",
                        help="pyproject.toml or package.json to auto-detect project info from")
    parser.add_argument("--name",     help="Project name")
    parser.add_argument("--desc",     help="One-line description")
    parser.add_argument("--stack",    help="Tech stack, comma-separated")
    parser.add_argument("--features", help="Key features, comma-separated")
    parser.add_argument("--license",  default="MIT")
    parser.add_argument("--tone",     choices=["professional", "friendly", "minimal"],
                        default="professional")
    parser.add_argument("--output",   default="README.md",
                        help="Output file path (default: README.md)")
    args = parser.parse_args()

    # ── Resolve provider / model / key ────────────────────────────────────────
    saved = load_config()

    if args.reconfigure or not saved:
        provider_id, model, api_key = run_setup()
    else:
        provider_id = saved["provider"]
        model       = saved["model"]
        p           = PROVIDER_BY_ID[provider_id]
        api_key     = os.environ.get(p["env"], "") if p["env"] else ""

        if not api_key and p["env"]:
            print(f"\n[!] API key not found for {p['label']}.")
            print(f"    Add {p['env']}=<your-key> to your .env file,")
            print(f"    or run --reconfigure to go through setup again.\n")
            sys.exit(1)

        print(f"✓ Using {p['label']} — {model}  (--reconfigure to change)\n")

    # ── Project info ──────────────────────────────────────────────────────────
    detected = detect_from_file(args.file) if args.file else {}
    if detected:
        print(f"✓ Detected from {args.file}:")
        for k, v in detected.items():
            print(f"  {k}: {v}")
        print()

    print("── Project info ─────────────────────────────────────────")
    name     = args.name    or detected.get("name")    or ask("Project name")
    desc     = args.desc    or detected.get("desc")    or ask("One-line description")
    stack    = args.stack   or detected.get("stack")   or ask("Tech stack (comma-separated)", "Python")
    license_ = args.license or detected.get("license") or ask("License", "MIT")
    features = args.features.replace(",", "\n") if args.features else ask_multiline("\nKey features")
    sections = ask_sections()

    info = {
        "name": name, "desc": desc, "stack": stack,
        "features": features or "not specified",
        "license": license_, "tone": args.tone, "sections": sections,
    }

    print("\n⏳ Generating README…")
    readme = call_provider(provider_id, build_prompt(info), api_key, model)

    output_path = Path(args.output)
    output_path.write_text(readme, encoding="utf-8")
    print(f"✓ Saved to {output_path.resolve()}")


if __name__ == "__main__":
    main()