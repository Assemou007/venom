.PHONY: install install-voice test lint doctor run serve

install:
	uv sync --extra dev

install-voice:
	uv sync --extra voice --extra server

test:
	uv run pytest

lint:
	uv run ruff check .

doctor:
	uv run venom doctor

run:
	uv run venom chat

serve:
	uv run venom serve
