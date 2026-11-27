# Manuscript for Research on Biomedical Engineering (Springer)

"Optical photoplethysmography simulator on a Raspberry Pi driven by an autoregressive patch flow transformer: design
and preliminary validation". Written for the journal's instructions
(<https://link.springer.com/journal/42600/submission-guidelines> and <https://rbejournal.org/authors/>, read
2026-11-15): Word file, structured abstract of 150–250 words (Purpose, Methods, Results, Conclusion), 4–6 keywords,
unnumbered sections Introduction, Methods, Results, Discussion, Conclusion in at most three heading levels, name–year
citations with an alphabetical reference list, figure captions starting "Fig." without a final full stop, figures in
the body of the text, "Statements and Declarations", use of large language models documented in Methods; from the
society's page also A4, 2 cm margins, Times New Roman 12 pt, double spacing and continuous line numbers.

> **Revision of 2026-11-15 (short version).** The manuscript was rewritten to about 5,000 words: PDF 19 pages, 8 figures,
> 3 tables, 29 references, 1.5 line spacing, no line numbers, model named "APFT-GAN". Fig. 9 and the tables of
> features, BIDMC and generation time were merged into the text or dropped; Fig. 2a is captioned as a photograph and the
> component cost is given as about USD 100, both as stated by the authors. Where the text below still mentions 9
> figures, 6 tables, double spacing, line numbers or a rendering in Fig. 2a, this note takes precedence. The DOI of
> Ding et al. 2023 and the pages of Mejía-Mejía et al. 2022 were checked against Crossref.

| File | Contents |
|---|---|
| `manuscript.md` | The source of the text (pandoc Markdown). Edit this, then rebuild |
| `manuscript.docx`, `manuscript.pdf` | Built files; fields to fill are highlighted in yellow |
| `build.py`, `filters.lua`, `header.tex` | Build of both files from `manuscript.md` |
| `make_figures.py` → `figures/Fig1–9.{png,pdf}` | All figures (600 dpi PNG and PDF) from `data/` and `evidence/` |
| `figures/source/` | Images supplied by the authors (enclosure rendering, board renderings, original block diagram) |
| `analysis/compare_sources.py` → `data/compare_sources.json`, `compare_features.npz` | Three-Gaussian model and LSM-GAN on the 22-feature protocol of APFT-GAN v3 (180 held-out MIMIC-III records) |
| `analysis/apft_local_windows.py` | APFT-GAN windows from the shipped weights on a laptop (needed by the next script; output not kept) |
| `analysis/compare_bidmc.py` → `data/compare_bidmc.json` | Cross-check on 14 BIDMC subjects, in the 0.5–8 Hz and the 0.9–5 Hz view |
| `analysis/rate_following.py` → `data/rate_following.json` | Measured beat rate against requested heart rate |
| `analysis/optical_loop.py` → `data/optical_loop.json` | Commanded against received waveform of the four strips played through the LEDs |
| `evidence/eval_apft/` | Records of the APFT-GAN v3 evaluation kernel (per-window features, summary) |
| `evidence/optical_loop/` | Raspberry Pi capture of 2026-11-15 (strips, all receiver samples, scripts, logs) |
| `evidence/hardware/` | Bench records used for Fig. 7b, Fig. 9a and Table 5, copied from `docs/hardware-validation/2026-11-14-ir-overload/` |

## Rebuild

```bash
python3 docs/paper_rbe/analysis/compare_sources.py
python3 docs/paper_rbe/analysis/apft_local_windows.py /tmp/apft_local.npz      # needs assets/apft/generator.pt
python3 docs/paper_rbe/analysis/compare_bidmc.py /tmp/apft_local.npz           # needs the BIDMC pack (windows.npz)
python3 docs/paper_rbe/analysis/rate_following.py
python3 docs/paper_rbe/analysis/optical_loop.py
python3 docs/paper_rbe/make_figures.py
python3 docs/paper_rbe/build.py --pandoc <pandoc> --tectonic <tectonic>        # needs python-docx
```

## What was measured for this manuscript and what was taken from earlier records

- New, laptop (2026-11-15): the 22-feature scores of the three-Gaussian model and of LSM-GAN, the balanced feature
  classifier for all three sources, the BIDMC cross-check, the rate-following sweep. The APFT-GAN scores on MIMIC-III
  are the evaluation kernel's; laptop windows of the shipped weights reproduce its mean (95.5 % against 95.3 %).
- New, Raspberry Pi 4 (2026-11-15): the optical playback of four strips (`evidence/optical_loop/`), the LSM-GAN and
  APFT range worker times and the three-Gaussian time. The optical run used `optloop_direct.py` (smbus2, one thread),
  not the application's SignalEngine: after a reboot the Pi was at the login screen and the engine's DAC back-end
  could not open the GPIO chip from an SSH session.
- Earlier records of this repository: APFT-GAN load and generation times, quantisation check, range-selection success
  (Fig. 7b), infrared hold test, SpO2 and respiratory-rate loop checks (Fig. 9b, c: the numbers are those of
  `docs/hardware-validation/2026-11-14-ir-overload/README.md` sections 13, 14 and 16).

## Before submission (yellow fields and checks for the authors)

- Authors, affiliations, corresponding e-mail, ORCID iDs, acknowledgments, funding, competing interests, author
  contributions, ethics statement, repository URL/DOI and where the APFT-GAN weights are archived.
- The statement on the use of large language models in Methods: confirm and complete it.
- Component cost of the prototype (Methods, "Simulator hardware"); the manuscript calls the device low-cost.
- Fig. 2a is the enclosure image supplied by the authors and is captioned as a rendering. Replace it with a photograph
  of the assembled unit if one exists; Springer does not accept images made with generative AI. The board renderings
  (Fig. 2b, c) carry the authors' names on the silkscreen.
- Part numbers and wavelengths of the LEDs, the transistor type and the display interface were taken from the
  repository's documents and the authors' block diagram; check them against the built unit.
- Ding et al. (2023) is listed without a DOI and the book chapter of Mejía-Mejía et al. (2022) without page numbers;
  add them from the publisher's pages.
- The journal's page on rbejournal.org (older rules) asks for an abstract headed Introduction/Methods/Results/
  Conclusion and for tables and figures after the reference list; the Springer page asks for Purpose/Methods/Results/
  Conclusion and figures in the text, which is what the two published articles used as models follow and what this
  manuscript does.

The earlier manuscripts (`docs/paper/`, and the untracked `docs/paper_rbe/` of another worktree) are not used here.
