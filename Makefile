# Synthetic-only checks and optional schema-diagram rendering.
# Migration targets drive the mysql client; configure MYSQL and DB as needed.
# Credentials come from the client environment (for example MYSQL_PWD).
.PHONY: check hooks er migrate verify-db backfill setup-demo verify-app

MYSQL ?= mysql
DB ?= rareeart_demo

check:
	python3 -B scripts/check_repository_data.py --staged
	python3 -B scripts/check_repository_data.py --history
	python3 -B scripts/build_synthetic_demo.py --check
	python3 -B -m unittest discover -s tests -p 'test_*.py'

migrate:
	python3 -B scripts/run_migrations.py --mysql $(MYSQL) --database $(DB)

verify-db:
	python3 -B scripts/verify_manifest_sql.py --mysql $(MYSQL) --database $(DB)

backfill:
	python3 -B scripts/backfill_app_lookups.py --apply --mysql $(MYSQL) --database $(DB)

setup-demo:
	python3 -B scripts/setup_demo.py --mysql $(MYSQL) --database $(DB)

verify-app:
	python3 -B scripts/verify_application_db.py --mysql $(MYSQL) --database $(DB)

hooks:
	git config core.hooksPath .githooks

# Render locally; generated PDFs are intentionally ignored/rejected by policy.
er:
	cd docs/er_diagram && pdflatex -interaction=nonstopmode -halt-on-error er_diagram.tex
	cd docs/er_diagram && pdflatex -interaction=nonstopmode -halt-on-error er_diagram.tex
