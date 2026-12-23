# Bina Pantun

**Transformer-Based Pantun Generation System Using Gemma**

Bina Pantun is an AI-powered Malay pantun generator that uses Gemma 3, Gemini API, and rule-based validation to generate, refine, and share traditional Malay pantun based on user-provided themes or meanings.

Use the Bahasa Melayu interface to start from a **tema** (theme) or **maksud** (intended meaning), edit the draft and export an illustrated card.

**Gemma** runs locally through Ollama and generates the first draft. **Gemini** is an optional online editor. Each person who wants Gemini must supply their own Google API key on their own machine. No credentials are included.

## Pantun editor

[Follow a sample pantun from the first idea to an illustrated card (PDF, 9 pages)](docs/BinaPantun-UI.pdf)

![Bina Pantun with Maksud selected and a prompt about long-distance friendship for a four-line pantun](docs/screenshots/pantun-editor.png)

## 1. What to install

| Software | When you need it |
| --- | --- |
| [Python 3.10 or newer](https://www.python.org/downloads/) | Required. On Windows, enable **Add Python to PATH**. Include Tcl/Tk if using the Windows key setup window. |
| [Ollama](https://ollama.com/download) | Required for the default local model. Install it and open the app. |
| [Gemma 3 4B](https://ollama.com/library/gemma3:4b) | Download once through Ollama using the command below. Allow several GB for the model. |
| [Git](https://git-scm.com/downloads) | Only needed for `git clone`. You can also use **Code -> Download ZIP** and extract it. |
| [Google AI Studio](https://aistudio.google.com/apikey) | Optional. Get your own key for **Perhalus dengan Gemini**. Internet access is required for this feature. |

For the default setup, Python's standard library is sufficient. You can skip Node.js, pip dependencies, dataset import, Hugging Face and training. The GitHub repository contains the code. Run the app locally on your own computer.

## 2. Get the project and start it

Run these commands in a terminal. If you downloaded the ZIP, extract it, open a terminal in the folder containing `backend.py` and run only the last command.

```sh
git clone https://github.com/Ziffcry/BinaPantun.git
cd BinaPantun
ollama pull gemma3:4b
```

**Windows** - Double-click **Start-BinaPantun.cmd** in the project folder. This creates a private Python environment on first launch. You can also use `python backend.py` from the project folder.

**macOS or Linux** - Start Ollama, then run `python3 backend.py` from the project folder.

Keep the server terminal open and visit **[http://127.0.0.1:5175](http://127.0.0.1:5175)**. Press Ctrl+C in the terminal to stop the app. On future runs, open Ollama and start Bina Pantun again. The first generation may take longer while the model loads.

## 3. Configure your own Gemini key (optional)

Skip this section to generate, edit and download pantun entirely locally. For AI-assisted editing, sign in to [Google AI Studio](https://aistudio.google.com/apikey), choose **Create API key**, select your own project and copy the key. Review the project's quota and billing settings. Use **one** of the following methods.

### Windows key setup

1. Double-click **Tukar-Kunci-Gemini.cmd**.
2. Paste your own key in the masked field and click **Simpan kunci**.
3. On a draft, expand **Perhalus dengan Gemini** and click **Perhalus Pantun**. When a suggestion appears, compare it with your draft before accepting.

The key is stored in Windows Credential Manager under `BinaPantun/Gemini/` followed by this project's folder path. It applies to this Windows account and folder. Run the same tool to replace it. To remove it, open **Credential Manager -> Windows Credentials -> Generic Credentials** and remove the matching entry. Set up the key again if you move the project.

### Local configuration file (all platforms)

Copy [.env.example](.env.example) to **.env** inside this project folder. If you already have a `.env` file, edit it directly. Leave the key field in .env.example empty.

```powershell
# Windows PowerShell
Copy-Item .env.example .env
notepad .env
```

```sh
# macOS / Linux
cp .env.example .env
nano .env
```

In **.env** find the line below. Paste your key immediately after the equals sign, save and restart the server.

```dotenv
BINA_PANTUN_GEMINI_API_KEY=
```

Leave the other lines unchanged unless you need a different model or port. The app checks the folder's Windows credential first, then the dedicated `BINA_PANTUN_GEMINI_API_KEY` environment variable, then the local file. An unrelated system-wide `GEMINI_API_KEY` is ignored.

**Privacy** - Never commit your key, paste it into an issue, or include `.env` in a shared ZIP. Git ignores `.env`. Choosing **Perhalus Pantun** sends the idea, draft, form and optional feedback to Google. The default drafting step uses local Ollama. The browser keeps your drafts locally. Run this app on loopback only. Anyone using the same running server can use that server's configured Gemini key.

## 4. Try it

Choose **Tema**, enter **Persahabatan**, leave **4 kerat** selected and press **Jana Pantun**. You can also select 2, 6 or 8 lines. The rhyme patterns are AA, ABAB, ABCABC and ABCDABCD respectively.

- **Jana Semula** requests another draft. **Sunting Pantun** lets you edit the text yourself.
- **Perhalus dengan Gemini** is optional. Compare the new suggestion with your draft before accepting it.
- **Selesai** shows your card. Choose a theme, save the PNG or use native sharing on supported devices.

## What a clone includes

The sample collection lives in [examples/pantun.json](examples/pantun.json). It contains short project examples for testing. The development installation also has a larger private corpus and a custom Ollama model called `bina-pantun:abab-pilot` from a 30-step LoRA experiment. Those files and model weights are excluded. The public setup uses `gemma3:4b`, so generation quality, available references and results can differ.

Bina Pantun retrieves up to two reference examples by BM25 keyword matching. Gemma drafts the poem. Checks cover line count, spelling-based end rhymes, wording, topic hints and exact repetition. The system can retry, or combine a new maksud with a matching attributed pembayang. Check meaning, syllables, language and originality yourself. The automatic checks apply to the generated text. Manual edits need a fresh review.

## Settings you can change

The default settings work without a `.env` file. Copy `.env.example` to `.env` only if you need to change settings. Existing environment variables take priority. Restart the server after changing the file.

| Variable | Default | Purpose |
| --- | --- | --- |
| MODEL_BACKEND | ollama | Local backend, or transformers for an advanced installation |
| GEMMA_MODEL | gemma3:4b | Local model name. Check with `ollama list` |
| OLLAMA_URL | http://127.0.0.1:11434 | Ollama service address |
| PORT | 5175 | Web app port |
| BINA_PANTUN_GEMINI_API_KEY | empty | Optional cloud editing with your own key |
| GEMINI_MODEL | gemini-3.5-flash-lite | Model used for cloud editing |

## Troubleshooting

| Symptom | What to try |
| --- | --- |
| Python is missing | Install Python and reopen the terminal. Check `python --version` or `python3 --version`. |
| Ollama is unavailable | Open Ollama or run `ollama serve` in a separate terminal. Check `ollama list`. |
| Model is missing | Run `ollama pull gemma3:4b`. Check that the model name matches your local settings. |
| Limited memory | Try `ollama pull gemma3:1b` and set `GEMMA_MODEL=gemma3:1b` in `.env`. Quality may vary. |
| Port in use | Set `PORT=5180` in `.env`, restart, and visit http://127.0.0.1:5180. |
| Draft fails rhyme or relevance checks | Try a specific idea or regenerate. Some combinations are harder to match with a small dataset. |
| Gemini is unavailable | Continue with the local draft or edit manually. Check your own key, model access and quota. A 503 may be temporary. Retry later. |

To check which model and dataset the app sees, open [the local status endpoint](http://127.0.0.1:5175/api/status). A default setup should report `gemma3:4b`, a ready model and 20 records.

## Tests and optional dependencies

From the project folder, use Python 3.10+ in a virtual environment. The tests use simulated model responses and require no keys or GPU. On macOS/Linux replace `python` with `python3` if needed.

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

Optional JavaScript syntax checks with Node.js and npm installed:

```sh
npm run check
```

## Import your own references

Install the optional dependencies with `python -m pip install -r requirements.txt`. Use only source material you have permission to process. Importing replaces your local index. Back up any existing `data/` folder first. Restart the app after importing. The server prefers `data/pantun.json` when present.

Place the source files in `DATA PANTUN CSC575`, then run `python corpus.py`. For another source location:

```powershell
python corpus.py --source "C:\path\to\data"
```

The importer prefers the `Pantun 4 Kerat` sheet and explicit `Baris 1` through `Baris 4` columns. Workbooks with only other explicit verse forms are excluded. If no line-based sheets exist, a `PANTUN` column is split only when it yields exactly four lines or punctuation-separated segments. Those inferred boundaries still require spot-checking against the source. Malformed and longer verses are excluded rather than truncated.

Normalized duplicates merge across books, retaining all source locations and theme labels. `Asal` is not treated as a theme. Files are processed locally and the original workbooks are unchanged.

Outputs (not served as public web files):

- `data/pantun.json`: unique four-line examples and provenance.
- `data/import-report.json`: accepted/excluded rows, duplicates and per-file status.
- `data/*.extracted.json`: extractable PDF text for review.

Scanned PDFs require OCR and review. Raw PDF text is never silently treated as four-line pantun because page columns, headers and line breaks can corrupt stanza boundaries. After OCR/manual verification, create a UTF-8 `.jsonl` file in the source folder, one reviewed record per line:

```json
{"lines":["Baris pertama,","Baris kedua;","Baris ketiga,","Baris keempat."],"theme":"Budi","source":"Book title, page 25; OCR manually reviewed"}
```

Run ingestion again. Keep full book/page provenance in `source`. This project does not bundle or automatically install OCR software.

## Optional training and alternative models

If you have a sufficiently large reviewed collection, import it first. Then run:

```sh
python training/prepare_finetune.py
python -m pip install -r training/requirements-finetuning.txt
python training/train_gemma3_qlora.py --pilot
```

Training uses labelled four-line ABAB examples and requires a suitable CUDA GPU and access to [Google Gemma 3 4B IT](https://huggingface.co/google/gemma-3-4b-it). The bundled examples are for demonstration and are not a training dataset. For the optional Colab notebooks, create a new ZIP with `train.jsonl`, `validation.jsonl` from `training/data/` and `training/train_gemma3_qlora.py` at the archive root. Upload only material you have permission to use.

For the Transformers backend install `requirements-transformers.txt`, set `MODEL_BACKEND=transformers` and use a model ID such as `GEMMA_MODEL=google/gemma-3-1b-it`. For a compatible local adapter, install the training dependencies too, set the matching base model ID and set `GEMMA_ADAPTER` to the adapter directory. Keep tokens and weights local.

## Project structure

- `backend.py` serves the local UI and API. `generation.py` and `rhyme.py` handle retrieval, model requests and validation.
- `templates/` and `static/` contain the interface, animated puppets and card renderer.
- `gemini_editor.py` and `gemini_key.py` handle optional cloud editing.
- `corpus.py`, `training/` and `tests/` cover data import, optional training and automated checks.
