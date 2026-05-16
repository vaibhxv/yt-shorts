# All Python work happens inside backend/.venv so we never touch the system
# interpreter. Pin the interpreter with PYTHON=python3.11 (or any 3.10-3.12
# binary) on the very first install; once the venv exists it is reused.
#
#   make check-python          # confirm your interpreter is supported
#   PYTHON=python3.11 make install-backend-ml
#   make dev

PYTHON ?= python3

VENV         := backend/.venv
VENV_PY      := $(VENV)/bin/python
VENV_PIP     := $(VENV)/bin/pip
VENV_UVICORN := $(VENV)/bin/uvicorn
VENV_PYTEST  := $(VENV)/bin/pytest
VENV_RUFF    := $(VENV)/bin/ruff

.PHONY: help check-python venv install install-backend install-backend-ml install-frontend \
        dev dev-backend dev-frontend test test-backend lint clean nuke-venv

help:
	@echo "Targets:"
	@echo "  make check-python        Verify PYTHON= is supported (3.10 - 3.12)"
	@echo "  make venv                Create backend/.venv with upgraded pip/setuptools"
	@echo "  make install             Install backend (no ML) + frontend"
	@echo "  make install-backend     Install backend (core deps only)"
	@echo "  make install-backend-ml  Install backend with ML extras (torch, kokoro, whisperx)"
	@echo "  make install-frontend    npm install"
	@echo "  make dev                 Run backend (8000) + frontend (5173) concurrently"
	@echo "  make dev-backend         Run backend only"
	@echo "  make dev-frontend        Run frontend only"
	@echo "  make test                Run pytest suite"
	@echo "  make lint                Run ruff"
	@echo "  make clean               Remove generated MP4s and tmp work dirs"
	@echo "  make nuke-venv           Delete backend/.venv (use after Python upgrades)"
	@echo ""
	@echo "Pin the Python interpreter on first install:"
	@echo "  PYTHON=python3.11 make install-backend-ml"
	@echo ""
	@echo "Current PYTHON=$(PYTHON)"

check-python:
	@$(PYTHON) -c "import sys; v=sys.version_info; ok = (3,10) <= (v.major, v.minor) <= (3,12); print(f'OK: {sys.executable} (Python {v.major}.{v.minor}.{v.micro})') if ok else (print(f'FAIL: {sys.executable} is Python {v.major}.{v.minor}.{v.micro}; need 3.10 - 3.12'), sys.exit(1))" || ( \
		echo ""; \
		echo "ytshorts-gen needs Python 3.10, 3.11, or 3.12."; \
		echo ""; \
		echo "macOS:   brew install python@3.11 ffmpeg"; \
		echo "         PYTHON=python3.11 make install-backend-ml"; \
		echo ""; \
		echo "Ubuntu:  sudo apt install python3.11 python3.11-venv ffmpeg"; \
		echo "         PYTHON=python3.11 make install-backend-ml"; \
		exit 1; \
	)

$(VENV_PY):
	@$(MAKE) --no-print-directory check-python
	$(PYTHON) -m venv $(VENV)
	$(VENV_PY) -m pip install --upgrade pip setuptools wheel

venv: $(VENV_PY)

install: install-backend install-frontend

install-backend: $(VENV_PY)
	$(VENV_PIP) install -e './backend[dev]'

install-backend-ml: $(VENV_PY)
	$(VENV_PIP) install -e './backend[ml,dev]'

install-frontend:
	cd frontend && npm install

dev: $(VENV_PY)
	cd frontend && npx --yes concurrently -k -n backend,frontend -c blue,magenta \
		"cd .. && $(VENV_UVICORN) --app-dir backend app.main:app --reload --port 8000" \
		"npm run dev"

dev-backend: $(VENV_PY)
	$(VENV_UVICORN) --app-dir backend app.main:app --reload --port 8000

dev-frontend:
	cd frontend && npm run dev

test: test-backend

test-backend: $(VENV_PY)
	cd backend && ../$(VENV)/bin/pytest -q

lint: $(VENV_PY)
	cd backend && ../$(VENV)/bin/ruff check .

clean:
	rm -rf backend/build backend/dist backend/*.egg-info
	find backend/tmp -mindepth 1 ! -name '.gitignore' -exec rm -rf {} +
	find backend/outputs -mindepth 1 ! -name '.gitignore' -exec rm -rf {} +

nuke-venv:
	rm -rf $(VENV)
