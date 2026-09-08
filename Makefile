# SAS-Connect — cibles de développement local.
# Chaque cible a un équivalent direct documenté dans README.md (utile sans GNU Make).

.PHONY: init up down logs dev migrate migration migrate-check seed test lint gen-keys \
        create-superadmin dev-customer dev-otp check-push-receipts

BACKEND = cd backend && uv run
API_URL ?= http://localhost:8000

init:
	uv run --no-project python scripts/init_env.py

up:
	docker compose up -d db

down:
	docker compose down

logs:
	docker compose logs -f db

dev:
	$(BACKEND) uvicorn app.main:create_app --factory --reload --host 0.0.0.0 --port 8000

migrate:
	$(BACKEND) alembic upgrade head

migration:
	$(BACKEND) alembic revision --autogenerate -m "$(name)"

migrate-check:
	$(BACKEND) alembic check

seed:
	@echo "seed : livré en phase C (spec_BE_10)"

test:
	$(BACKEND) pytest -q

lint:
	$(BACKEND) ruff check .
	$(BACKEND) ruff format --check .
	$(BACKEND) mypy
	$(BACKEND) python ../scripts/check_no_float.py

gen-keys:
	$(BACKEND) python -m app.cli.gen_keys

create-superadmin:
	$(BACKEND) python -m app.cli.create_superadmin --username "$(username)" --full-name "$(full_name)"

dev-customer:
	$(BACKEND) python -m app.cli.create_customer --author "$(author)" --first-name "$(first_name)" --last-name "$(last_name)" --phone "$(phone)" --plate "$(plate)" --make "$(make)" --model "$(model)"

dev-otp:
	curl -s "$(API_URL)/api/v1/_dev/otp?phone=$(phone)"

check-push-receipts:
	@echo "check-push-receipts : livré en phase C (spec_BE_08)"
