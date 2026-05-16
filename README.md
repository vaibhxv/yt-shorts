# ytshorts-gen

Local YouTube Shorts generator tuned for modest GPUs (RTX 2060 6 GB and up). You paste a structured JSON script; the pipeline produces a 1080x1920 MP4 with Kokoro TTS voiceover, a randomized gameplay-loop background, optional Pexels stock b-roll cutaways per beat, and CapCut-style word-by-word captions burned in with ffmpeg.

```
JSON script  ->  Kokoro TTS  ->  WhisperX align  ->  Pexels b-roll (opt)  ->  ffmpeg compose  ->  short.mp4
                                                            +
                                                gameplay loop (assets/backgrounds/<theme>)
```

No local text-to-video model is needed — the original plan called for LTX-2.3 but that is impractical on 6 GB VRAM. Stock footage from Pexels gives you the same "b-roll cutaway" effect for $0 and zero GPU pressure.

## Requirements

- Python 3.10, 3.11, or 3.12 (the macOS-shipped 3.9 will NOT work)
- Node 20+ for the frontend
- ffmpeg 6+ on `PATH` (or set `FFMPEG_BIN` in `backend/.env`). Built with `--enable-libass` and (recommended) `--enable-nvenc` on NVIDIA hosts.
- NVIDIA GPU with at least 6 GB VRAM (RTX 2060 confirmed). CPU-only works too, just slower for WhisperX.
- An OFL copy of `Inter-Black.ttf` placed at `backend/assets/fonts/Inter-Black.ttf` (see [backend/assets/fonts/README.md](backend/assets/fonts/README.md))
- Optional: a free Pexels API key from <https://www.pexels.com/api/> (200 req/hr) if you want b-roll cutaways. Without it the pipeline silently skips b-roll.

## Step 1: install a supported Python

The Python that ships with macOS is 3.9 and pip 21.x — too old. The `Makefile` will refuse to continue until you give it a 3.10-3.12 interpreter.

**macOS:**

```bash
brew install python@3.11 ffmpeg node
```

Verify:

```bash
make check-python PYTHON=python3.11
# OK: /opt/homebrew/bin/python3.11 (Python 3.11.x)
```

**Ubuntu / Debian:**

```bash
sudo apt install python3.11 python3.11-venv ffmpeg
make check-python PYTHON=python3.11
```

**Windows:** use WSL and follow the Ubuntu instructions, or install Python 3.11 from <https://www.python.org/downloads/> and run the same `make` commands from a Git Bash / WSL shell.

## Step 2: background clips and font

Drop your own gameplay MP4s into `backend/assets/backgrounds/{minecraft,subway,gta}/` and an `Inter-Black.ttf` into `backend/assets/fonts/`. See the READMEs in each folder. Nothing is bundled to avoid copyright issues.

## Step 3: install dependencies

The Makefile creates a virtualenv at `backend/.venv` and installs everything into it; your system Python is never touched. Always pass `PYTHON=python3.11` (or whichever interpreter you confirmed in step 1) the first time so the venv is built against the right version.

```bash
# Backend with ML deps (torch + kokoro + whisperx)
PYTHON=python3.11 make install-backend-ml

# Frontend
make install-frontend
```

After the venv exists you can drop `PYTHON=` on subsequent commands:

```bash
make install-backend-ml   # re-installs / updates
```

**CUDA torch wheels:** on Linux/Windows with an NVIDIA GPU, install torch from the matching CUDA index *before* the `make install-backend-ml` step so pip picks up the CUDA-enabled wheel instead of the CPU one:

```bash
backend/.venv/bin/pip install torch==2.4.1 torchaudio==2.4.1 --index-url https://download.pytorch.org/whl/cu121
make install-backend-ml
```

On Apple Silicon Macs there is no CUDA; torch installs the MPS-capable wheel from PyPI by default and the pipeline runs on the Metal backend.

## Step 4: configure environment

```bash
cp backend/.env.example backend/.env
# - Paste your PEXELS_API_KEY (or leave blank to skip b-roll)
# - On an NVIDIA box: set USE_NVENC=1 to offload H.264 encoding to the GPU
```

## Step 5: run

```bash
make dev
# Backend: http://localhost:8000  (OpenAPI at /docs)
# Frontend: http://localhost:5173
```

If something goes wrong:

```bash
make nuke-venv                          # delete backend/.venv to start clean
PYTHON=python3.11 make install-backend-ml
```

## How it works

1. UI submits a `ScriptRequest` JSON (validated by pydantic) to `POST /api/jobs`.
2. A single in-process worker picks the job up:
   1. **Kokoro TTS** synthesizes one WAV per beat and concatenates them.
   2. **WhisperX (`small`)** forced-aligns the words against the concatenated audio to get word-level timestamps.
   3. For each beat that has a `broll_prompt`, the **Pexels Videos API** is searched and the best 720p portrait clip is downloaded (capped at 60 MiB).
   4. A random clip from the chosen background theme is looped to the voiceover length and center-cropped to 1080x1920.
   5. Captions are emitted as an `.ass` subtitle file (1–3 words per cue, active word highlighted yellow).
   6. **ffmpeg** composes everything in one filtergraph and writes `outputs/{job_id}.mp4`. Uses `h264_nvenc` when `USE_NVENC=1`, otherwise `libx264`.
3. UI polls `GET /api/jobs/{id}` for progress, then plays `GET /api/jobs/{id}/video`.

## VRAM budget on RTX 2060 6 GB

| Component | VRAM | Notes |
| --- | --- | --- |
| Kokoro-82M | ~0.4 GB | CPU also fine |
| WhisperX `small` | ~2 GB | Set `WHISPER_MODEL=base` or `tiny` if tight |
| ffmpeg + NVENC | ~0.5 GB | Free up by closing other apps |
| **Headroom** | ~3 GB | Plenty for browser etc. |

## JSON contract

See [backend/examples/explainer.json](backend/examples/explainer.json) and [backend/examples/clipping.json](backend/examples/clipping.json) for ready-to-paste samples. The full JSON Schema is served at `GET /api/schema` and is wired into the in-UI Monaco editor for live validation.

`broll_prompt` is interpreted as a Pexels search query. Keep it short and noun-y ("colosseum", "medieval ruins", "money", "street at night"). Omit it on beats that should show only the gameplay background.

## Project layout

```
backend/
  app/
    main.py                 FastAPI app + lifespan worker
    api/jobs.py             POST/GET /api/jobs, video download
    api/schema.py           GET /api/schema
    core/schemas.py         pydantic models (ScriptRequest, JobStatus, ...)
    core/jobs.py            SQLite job store
    core/config.py          env-driven settings
    core/worker.py          asyncio queue + worker
    pipeline/orchestrator.py  the 7-step pipeline
    pipeline/tts.py         Kokoro wrapper
    pipeline/align.py       WhisperX wrapper
    pipeline/stock.py       Pexels b-roll fetcher
    pipeline/background.py  random gameplay-clip picker
    pipeline/captions.py    ASS subtitle generator
    pipeline/compose.py     ffmpeg compose
    pipeline/encoding.py    libx264 / h264_nvenc selector
  assets/
    backgrounds/{minecraft,subway,gta}/  (user-provided)
    fonts/Inter-Black.ttf                (user-provided)
  outputs/                 generated MP4s (gitignored)
  tmp/                     per-job working dirs (gitignored)
  tests/                   pytest suite
  examples/                sample JSON scripts
frontend/
  src/App.tsx              single-page flow
  src/components/          ScriptForm, JsonEditor, JobProgress, TypePicker
```

## Security baseline

Fully local apart from the optional Pexels API. The backend:

- Validates all input with pydantic (length caps, enum allow-lists)
- Invokes ffmpeg with list-arg `subprocess.run`, never via a shell
- Derives every file path from a UUIDv4 job id (never from user input)
- Restricts CORS to `http://localhost:5173`
- Serves generated MP4s only through the job endpoint, with the path resolved and checked to live under `outputs/`
- Pexels API key is read only from process env (never logged, never returned by the API)
- Stock downloads are bounded by `BROLL_MAX_BYTES` and a per-request timeout

## Troubleshooting

### `SSL: CERTIFICATE_VERIFY_FAILED` when downloading Kokoro / WhisperX

Symptom: starting the first job fails with

```
SSLError: ... [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed:
unable to get local issuer certificate (_ssl.c:1016)
... HTTPSConnectionPool(host='huggingface.co', port=443) ...
```

#### 1. Diagnose: are you behind a TLS-inspecting proxy?

Run:

```bash
echo | openssl s_client -connect huggingface.co:443 -servername huggingface.co 2>/dev/null \
  | openssl x509 -noout -issuer -subject
```

If the issuer says anything like `Cisco Secure Access`, `Zscaler`,
`Netskope`, `Bluecoat`, `Forcepoint`, `Palo Alto`, or your company name,
your network is re-signing TLS with a private root. `requests` and
`huggingface_hub` always trust the public-only `certifi` bundle, which
**never** contains private roots, so the verification correctly fails.

(If you see `Let's Encrypt`, `DigiCert`, `Cloudflare`, or `Google Trust
Services`, you're on the real HF chain — skip to step 3 below.)

#### 2. Fix for corporate / inspected networks

Get the bundle that **does** trust the corporate root. On macOS that's
usually `/opt/homebrew/etc/openssl@3/cert.pem` (Homebrew syncs system
certs, and IT-deployed roots typically land there via MDM). On Linux
it's `/etc/ssl/certs/ca-certificates.bundle` or similar; ask IT for the
explicit PEM if neither exists.

Either point our backend at it via `.env`:

```bash
# backend/.env
EXTRA_CA_BUNDLE=/opt/homebrew/etc/openssl@3/cert.pem
```

…or export it in the shell that runs `make dev`:

```bash
export EXTRA_CA_BUNDLE=/opt/homebrew/etc/openssl@3/cert.pem
make dev
```

`app/main.py` propagates `EXTRA_CA_BUNDLE` to `SSL_CERT_FILE`,
`REQUESTS_CA_BUNDLE`, and `CURL_CA_BUNDLE` at startup so urllib,
`requests`, `httpx`, and `huggingface_hub` all agree on the same trust
store. Do **not** disable verification.

#### 3. Fix for plain macOS (python.org Python, no corporate proxy)

Run the bundled installer script once — it wires Python up to certifi:

```bash
/Applications/Python\ 3.11/Install\ Certificates.command
```

Homebrew Python doesn't need this and usually works out of the box.

## License

MIT for the code. Bring your own assets and stock footage.
