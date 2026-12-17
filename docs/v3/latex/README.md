# KuryenTipid V3 research paper

The canonical, formatted six-page, self-contained LaTeX manuscript is `main.tex`. It includes the Introduction, dedicated Review of Related Literature (Section II), Methodology (Section III), Results and Discussion (Section IV), Conclusion (Section V), and 28 numbered references. References are embedded with `thebibliography` and `bibitem`; no separate BibTeX build or separate RRL file is needed. Edit the RRL within the section beginning `\section{REVIEW OF RELATED LITERATURE}`.

Keep the unchanged `figures/` directory next to the manuscript. Build from this directory:

```sh
latexmk -pdf main.tex
```

Or compile twice directly:

```sh
pdflatex -interaction=nonstopmode -halt-on-error main.tex
pdflatex -interaction=nonstopmode -halt-on-error main.tex
```

In LaTeX Workshop, select main.tex and run **Build LaTeX project**. Open main.pdf for the result; `latexmk -c` removes intermediate files and keeps the PDF. On Arch Linux:

```sh
sudo pacman -S --needed texlive-latex texlive-latexrecommended texlive-fontsrecommended texlive-binextra
```

The CSC 171 layout uses 9 pt body text, A4 paper, two columns, and the original margins. The paper is six pages including references. The build requires the LaTeX `extsizes` package and uses Nimbus Roman as a Times-compatible substitute. Detailed verification and duplicate result tabulations remain in repository evidence documents; five essential tables, four figures, and two algorithm summaries remain in the manuscript. The four figures use archived model comparisons, actual GA/control runs, sequential summaries (three mutually exclusive outcomes), and the supplementary budget sweep. The sequential figure excludes the nine catalog trajectories; it counts all 90 starts per core policy. These are synthetic results, not field-measured savings.

For audit evidence and defense preparation, see [final research audit](../FINAL_RESEARCH_AUDIT.md), [defense guide](../DEFENSE_GUIDE.md), [results interpretation](../RESULTS_INTERPRETATION.md), [external validity](../EXTERNAL_VALIDITY.md), and [reproducibility](../REPRODUCIBILITY.md). Changes here do not sync with Google Docs.
