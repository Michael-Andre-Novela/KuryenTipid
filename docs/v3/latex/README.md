# KuryenTipid V3 paper (Draft)

Open this folder in Code-OSS. Build from this directory with pdfLaTeX and BibTeX via latexmk.

~~~sh
latexmk -pdf main.tex
~~~

Open main.pdf for the result. In LaTeX Workshop, select main.tex and run **Build LaTeX project**. Run latexmk -c to remove intermediate files while keeping the PDF.

On Arch Linux the following packages cover the engine, fonts and build tools.

~~~sh
sudo pacman -S --needed texlive-latex texlive-latexrecommended texlive-fontsrecommended texlive-binextra
~~~

Edit the title and author placeholders in main.tex, the manuscript in body.tex, and Introduction C–G in related_work.tex. The article class follows the supplied A4 two-column layout. BibTeX uses unsrt to number references.bib in citation order. Changes here do not sync with Google Docs.

The three figures use the repository archives v3_results/core/model_comparison.csv, v3_results/core/actual_runs.csv and v3_results/sequential/summary.json, respectively. The last figure excludes the supplementary catalog runs. Over-budget completions are a subset of all completions.
