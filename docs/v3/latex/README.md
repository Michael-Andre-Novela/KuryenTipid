# KuryenTipid V3 paper (Draft)

Open this folder in Code-OSS. Build from this directory with pdfLaTeX via latexmk.

~~~sh
latexmk -pdf main.tex
~~~

Open main.pdf for the result. In LaTeX Workshop, select main.tex and run **Build LaTeX project**. Run latexmk -c to remove intermediate files while keeping the PDF.

On Arch Linux the following packages cover the engine, fonts and build tools.

~~~sh
sudo pacman -S --needed texlive-latex texlive-latexrecommended texlive-fontsrecommended texlive-binextra
~~~

Edit the title, authors, manuscript, and references directly in main.tex. The article class follows the supplied A4 two-column layout. The bibliography uses thebibliography and bibitem in citation order. No separate BibTeX file is required. Keep the figures/ directory beside main.tex. Changes here do not sync with Google Docs.

The three figures use the repository archives v3_results/core/model_comparison.csv, v3_results/core/actual_runs.csv and v3_results/sequential/summary.json, respectively. The last figure excludes the supplementary catalog runs. Over-budget completions are a subset of all completions.
