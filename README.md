# README Auto Generator

A CLI tool that generates professional `README.md` files for any project using your preferred AI provider — OpenAI, Anthropic, Google Gemini, OpenRouter, Groq, or a local Ollama model.

## Features

- **Multi-provider support** — works with OpenAI, Anthropic, Gemini, OpenRouter, Groq, and Ollama
- **First-run setup wizard** — pick your provider, model, and paste your API key once; everything is saved automatically
- **Secure key storage** — API keys are stored in `.env` only, never passed on the command line
- **Auto-detection** — reads `pyproject.toml` or `package.json` to pre-fill project name, description, and stack
- **Flexible input** — pass flags for scripting, answer prompts interactively, or mix both
- **Section control** — toggle which sections to include (Installation, Usage, Roadmap, FAQ, and more)

## Requirements

- Python 3.11+
- An API key for your chosen provider (except Ollama — runs locally)

## Installation

```bash
git clone https://github.com/your-username/readme-auto-generator.git
cd readme-auto-generator
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -e .
```

## Usage

**First run** — launches the setup wizard to pick your provider and save your API key:

```bash
python main.py
```

**Auto-detect from your project file:**

```bash
python main.py --file pyproject.toml
python main.py --file package.json
```

**Pass everything via flags:**

```bash
python main.py --name "MyApp" --desc "A fast web scraper" --stack "Python, aiohttp" --tone friendly
```

**Switch provider or model anytime:**

```bash
python main.py --reconfigure
```

## Supported providers

| Provider | Free tier | Default model |
|---|---|---|
| OpenAI | No | `gpt-4o` |
| Anthropic | No | `claude-opus-4-6` |
| Google Gemini | Yes | `gemini-1.5-pro` |
| OpenRouter | Pay-per-use | `openai/gpt-4o` |
| Groq | Yes | `llama3-70b-8192` |
| Ollama | Free (local) | `llama3` |

## Configuration

On first run, two files are created:

- `.env` — stores your API key (auto-added to `.gitignore`)
- `.readme-gen-config.json` — stores your provider and model preference

To change either, run `python main.py --reconfigure`.

## Options

```
--file PATH       pyproject.toml or package.json to auto-detect from
--name            Project name
--desc            One-line description
--stack           Tech stack, comma-separated
--features        Key features, comma-separated
--license         License (default: MIT)
--tone            professional | friendly | minimal (default: professional)
--output          Output file path (default: README.md)
--reconfigure     Re-run the provider/model/key setup wizard
```

## License

MIT
