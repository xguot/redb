# Build tooling for the RareEarth repository.
#
# Usage:
#   make proposal   build docs/proposal/RareEarth_proposal.pdf (two passes)
#   make clean      remove LaTeX build artifacts

LATEX  := pdflatex
TEXDIR := docs/proposal
TEX    := $(TEXDIR)/RareEarth_proposal.tex
PDF    := $(TEXDIR)/RareEarth_proposal.pdf

.PHONY: proposal clean

proposal: $(PDF)

$(PDF): $(TEX) $(wildcard $(TEXDIR)/assets/*)
	cd $(TEXDIR) && $(LATEX) -interaction=nonstopmode -halt-on-error RareEarth_proposal.tex
	cd $(TEXDIR) && $(LATEX) -interaction=nonstopmode -halt-on-error RareEarth_proposal.tex

clean:
	rm -f $(TEXDIR)/*.aux $(TEXDIR)/*.log $(TEXDIR)/*.out
