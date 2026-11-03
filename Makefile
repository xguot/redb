# Synthetic-only checks and optional schema-diagram rendering.
.PHONY: check hooks er

check:
	python3 -B scripts/check_repository_data.py --staged
	python3 -B scripts/check_repository_data.py --history
	python3 -B scripts/build_synthetic_demo.py --check
	python3 -B -m unittest discover -s tests -p 'test_*.py'

hooks:
	git config core.hooksPath .githooks

# Render locally; generated PDFs are intentionally ignored/rejected by policy.
er:
	cd docs/er_diagram && pdflatex -interaction=nonstopmode -halt-on-error er_diagram.tex
	cd docs/er_diagram && pdflatex -interaction=nonstopmode -halt-on-error er_diagram.tex
