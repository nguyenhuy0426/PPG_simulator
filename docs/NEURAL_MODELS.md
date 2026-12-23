# Neural waveform models

The app's Neural page offers the Real reference (a processed training pulse, retimed and repeated) and two 30 s, 40 Hz sequence generators: LSM-GAN
(BIDMC, no rate control; `assets/neural/`) and APFT-GAN v3 HR v1 (checkpoint 1250, 100.5 M parameters,
`assets/apft/`, weights in Git LFS). PSF-GAN was removed from the app, the phone and the Pi on 2026-11-27; its
training code stays in `ml/kaggle_physigpt/` and its history in `docs/physigpt/`. APFT takes an HR min–max range inside 60–100 bpm: the
worker measures each generated window's beat rate and keeps only one inside the range (`core/apft_range.py`). None has paired
IR/RED or calibrated SpO₂; SpO₂ and respiration are not model inputs. Each window is made in a separate worker process
with one BLAS thread. APFT runs in float32 with the same weights as released; `core/apft_fast.py` skips the random
initialisation on load and computes the flow head's time-only terms once per patch, which gives bit-identical windows.
Measured on the Pi 4 with the GUI running: load 10.2 → 6.6 s, one window 94.8 → 45.7 s at ~100 % of one core, a batch of 8
windows 57 s; an HR-range request usually finishes in one or two batches (about 1–2.5 min), and the page allows 300 s.
Dynamic int8 was faster (21.7 s) but changed the generated waveforms, so it is not used. Measurements:
[§18–20](hardware-validation/2026-11-14-ir-overload/README.md).

PhysioMix (round 9) and PhysioFlow (round 10) were removed from the app with every research generator that did not
improve on them. A strict real-vs-generated judge retrained per source on unseen people (C2ST, validation AUC; 0.5 =
indistinguishable, the real-vs-real control is about 0.45) still separated them at 0.99–1.00, as it did PhysioMix with
the strict critic, LSM-GAN-S, the flow-GANs G1–G3, BeatGen and the spectral-finish variants (0.95–1.00). Kept for
further work: PhysioFlow-R (R1, mean 0.759 over seeds 0.745–0.785 at 16 Heun steps, the only clear gain), its fine-tune R1F and PhysioGAN-R
(P5, in training), and the LSM-GAN author topology as the unchanged baseline. The removed models' results stay in
`ml/runs`, [docs/model-report](model-report/README.md) and [docs/physioflow/REPORT_VI.md](physioflow/REPORT_VI.md);
their code is in git history. These are engineering evaluations of normalized waveform shape, not clinical
validation, and they were not measured on the Pi/DAC/OPT101.

PPG-physiGPT (`ml/kaggle_physigpt/`) is an unconditional GPT-PPG-style patch
transformer with a flow-matching head, pretrained on MIMIC-III WDB on Kaggle 2 x T4. The strict judge still separates
every variant (AUC 1.0). On a second, feature-level tier (1 - KS over 14 waveform features against unseen people),
the 99.9M large model reaches 0.941 against 0.933 for the best 30.7M base, where real people score 0.960. It is the
V1 release: V1 asks for 95% of the real-vs-real similarity (large: 98.1%). The V2 target, absolute 0.95 with a
feature-only tree classifier at most 0.60 accurate (large: 0.618), is not met; the gap left is 5-8 Hz detail. Results and run records: [docs/physigpt](physigpt/README.md).
Its heart-rate-conditioned adversarial fine-tune, APFT-GAN v3 HR v1 (checkpoint 1250, verdict still "fail" with strict judge
AUC 1.0), is the APFT-GAN mode of the Neural page described above.

## Earlier models (history)

The **04 PPG morphology** page keeps the original three-Gaussian
generator and offers the LSM-GAN sequence as an experimental model. The
cWGAN-GP checkpoint below is retained for research comparison; it is not the
current sequence source. Both neural models were trained from BIDMC 1.0.0 PPG
records using subject-separated train/validation/test groups. They do not learn
separate IR and RED optical channels.

| Model | What goes in → what comes out | Network idea | Current role |
|---|---|---|---|
| cWGAN-GP pilot | 32-value random latent vector + 7 measured morphology conditions → one 256-point, phase-normalized pulse | Dense layers followed by three linear-upsample/Conv1D stages; strided-convolution critic; Wasserstein loss with gradient penalty | Research artifact only; the pilot export contains G but not its trained critic. The app's older preview repeated this one pulse to form a longer trace. |
| LSM-GAN v2 | A random 1,200-point noise strip → 1,200 PPG samples, 30 s at 40 Hz | Generator has parallel Conv1D branches (kernels 5/21/61) and a spectral-matching objective; its discriminator is a CNN with two real/fake scores | Experimental long-sequence option in page 04; no HR/notch control. |

For LSM-GAN, training used 624 non-overlapping 30-second windows from 32
patients; validation and test each used 112 windows from 7 separate patients.
BIDMC's 125 Hz signals were resampled to 40 Hz, filtered at 0.9–5 Hz and
normalized per window. This is not raw, full-band PPG or a healthy-population
dataset. The model produces a normalized shape; the app maps that shape to
nominal IR/RED voltage levels, so it does not predict two independently learned
optical signals or calibrated SpO₂.

These experiments are **exploratory** because the test set had already been
viewed. cWGAN makes a single pulse while LSM-GAN makes a long sequence, so
their scores are not a fully like-for-like ranking. Selection considers the
pre-agreed spectrum similarity, autocorrelation and high-frequency energy;
loss and discriminator scores alone are not evidence of realistic PPG.
See the [detailed LSM/GAN report](ppg_lsm_gan_report_2026-09-26.md),
[cWGAN and LSM integration audit](ppg_neural_preview_report_2026-09-28.md)
and [current sequence and hardware validation](ppg_touch_sequence_output_2026-09-30.md).
