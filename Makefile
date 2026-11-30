PY ?= python3
.PHONY: dev test e2e migrate seed lint
dev:
	docker compose up --build
test:
	cd backend && $(PY) -m pytest -q --cov=app
lint:
	cd backend && ruff check . && ruff format --check . && mypy app

e2e:
	cd frontend && npm run test:e2e
migrate:
	cd backend && alembic upgrade head
seed:
	cd backend && $(PY) -m app.seed
