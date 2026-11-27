---
title: "Low-cost optical photoplethysmography simulator with a generative waveform source: design and preliminary validation"
lang: en-GB
---

[[Author 1 full name]]{custom-style="Placeholder"}^1^ · [[Author 2 full name]]{custom-style="Placeholder"}^1^ · [[Supervisor / further authors]]{custom-style="Placeholder"}^1^

^1^ [[Department, Faculty, University, City, Country]]{custom-style="Placeholder"}

Corresponding author: [[Name]]{custom-style="Placeholder"}, [[e-mail address]]{custom-style="Placeholder"}

ORCID: [[Author 1: 0000-0000-0000-0000]]{custom-style="Placeholder"}; [[Author 2: 0000-0000-0000-0000]]{custom-style="Placeholder"}

# Abstract {.unnumbered}

**Purpose** Bench simulators for photoplethysmography (PPG) devices emit a parametric pulse without the beat-to-beat variation of real recordings. This study presents a low-cost optical PPG simulator with a generative waveform source and evaluates the realism of the generated signal and its optical reproduction.

**Methods** The simulator (Raspberry Pi 4, component cost about USD 100) drives an infrared and a red LED through 12-bit converters and monitors the light with two OPT101 photodetectors. The generative source, APFT-GAN, is an autoregressive transformer with a flow-matching head (100.5 million parameters) trained on 2.18 million 30-s windows of MIMIC-III. It was compared with a three-Gaussian pulse model and a re-trained LSM-GAN on 22 waveform features of 180 held-out MIMIC-III records and 14 BIDMC subjects.

**Results** Mean feature similarity with real recordings was 95.3% for APFT-GAN, 50.4% for the three-Gaussian model and 49.1% for LSM-GAN; two groups of real records agreed at 95.8%. A classifier separated APFT-GAN windows from real ones with an accuracy of 0.57. The requested heart rate was followed poorly, so windows were selected by their measured rate (15–20 successes in 20 trials between 60 and 100 beats/min). Generating one window took 46 s on the Raspberry Pi. Received and commanded optical signals correlated at r ≥ 0.998 (infrared) and r ≥ 0.98 (red).

**Conclusion** A large generative model can serve as the waveform source of an optical PPG simulator and gives more realistic signals than a parametric pulse or a small adversarial network. Direct heart-rate control and validation with external instruments are required.

**Keywords** Photoplethysmography · Patient simulator · Generative model · Transformer · Raspberry Pi · Optical sensor

# Introduction {.unnumbered}

Photoplethysmography (PPG) is an optical measurement of blood volume changes in tissue and is the sensing principle of pulse oximeters, bedside monitors and wearable devices (Allen 2007; Charlton et al. 2022). Heart rate, oxygen saturation (SpO~2~) and respiratory rate are estimated from the PPG waveform (Elgendi 2012), and low-cost biomedical instruments based on this signal continue to be developed (de Lorena et al. 2022; Noveletto et al. 2026). Both the optical front end and the algorithms of such devices have to be tested with signals whose properties are known in advance.

Two kinds of test signal are available. Recorded databases contain real physiology, but a file cannot stimulate an optical sensor and its heart rate cannot be changed. Optical simulators remove the first restriction. Commercial testers emit a pulse with adjustable rate and amplitude (WhaleTeq 2025), and research prototypes replay database recordings (Pittella et al. 2024) or signals of an arrhythmia model (Sološenko et al. 2024). When the waveform is synthetic, it is normally built from Gaussian functions or from a stochastic pulse model (Martín-Martínez et al. 2013; Sološenko et al. 2017; Tang et al. 2020), and such signals are far more regular than real PPG (Mejía-Mejía et al. 2022). A simulator of this type checks the function of a device. The accuracy of SpO~2~ can only be established in studies with human subjects (International Organization for Standardization 2017).

Deep generative models learn the waveform directly from recordings. Generative adversarial networks (GANs) (Goodfellow et al. 2014) have been used to augment PPG training data, for example PlethAugment (Kiyasseh et al. 2020) and the log-spectral matching GAN (LSM-GAN) of Ding et al. (2023), which generates 30-s segments for training atrial fibrillation detectors. Diffusion models have been applied to the electrocardiogram (Lopez Alcaraz and Strodthoff 2023), and GPT-PPG, a transformer pretrained on intensive-care PPG, was recently proposed as a foundation model (Chen et al. 2025). These models were developed for data augmentation or representation learning, and their output is usually judged by the performance of a downstream classifier (Brophy et al. 2023). To our knowledge, none of them has been used as the signal source of an optical simulator. In that role the generated waveform has to resemble recordings of unseen patients, respond to the heart rate set by the operator, and be computed on the embedded computer that drives the LEDs.

In this context, the present study describes a low-cost optical PPG simulator built on a Raspberry Pi 4, in which the waveform is generated by an autoregressive patch flow transformer fine-tuned with a critic (APFT-GAN). The primary objective was to compare the realism of the generated waveform with that of a three-Gaussian pulse model and of LSM-GAN, using real recordings as the reference. Secondary objectives were to assess heart-rate control, to measure the generation time on the embedded computer, and to verify with the built-in receivers that the optical output follows the commanded waveform.

# Methods {.unnumbered}

## Study design {.unnumbered}

This is a design and preliminary engineering validation study. Only de-identified public recordings were used and no participants were recruited; no sample-size calculation was therefore performed. The three waveform sources were scored against the same real data with the same code, and the hardware was evaluated with its built-in optical receiver. No clinical validation was carried out.

## Simulator hardware {.unnumbered}

The simulator emits light whose intensity follows a PPG waveform, so that a sensor placed in front of the LEDs receives a pulsatile signal (Fig. 1). It was assembled from off-the-shelf parts, and the components of one unit cost approximately USD 100. A Raspberry Pi 4 Model B (4 GB) runs the application and communicates over one I²C bus with two MCP4725 12-bit digital-to-analogue converters (DAC; Microchip Technology), one for the infrared (IR) channel and one for the red channel, and with the 12-bit analogue-to-digital converter (ADC) of a Grove Base HAT (Seeed Studio). The DACs are powered from the 3.3 V rail (3.28 V measured), which gives a resolution of 0.80 mV per code.

![**Fig. 1** Block diagram of the simulator. The Raspberry Pi 4 runs the waveform sources, the signal thread and the receiver thread. Two MCP4725 converters and the analogue-to-digital converter of the Grove Base HAT share one I²C bus. The converters set the currents of an infrared and a red LED, and two OPT101 photodetectors in a dark chamber measure the emitted light](figures/Fig1.png){width=75%}

Each DAC controls one LED through a voltage-controlled current sink on the transmitter board (Fig. 2b, c). The DAC voltage is halved by a 10 kΩ/10 kΩ divider and applied to one half of an LM358 operational amplifier. The amplifier drives a 2N4401 transistor so that the voltage across the emitter resistor $R_s$ = 100 Ω equals the divided command. The LED current is therefore

$$I_{\mathrm{LED}} = \frac{V_{\mathrm{DAC}}}{2R_s} \qquad (1)$$

which corresponds to 5 mA per volt and 16.4 mA at full scale. The IR LED has a peak wavelength of 875 nm and the red LED a dominant wavelength of about 625 nm.

On the receiver board, each LED faces an OPT101 photodiode with integrated transimpedance amplifier (Texas Instruments), operated with its internal 1 MΩ feedback resistor and followed by a 1 kΩ/1 µF low-pass filter (cut-off 159 Hz). The two outputs are read by the ADC. The LEDs and photodiodes are enclosed in a dark chamber with a separate path for each wavelength. Both boards were designed in KiCad. The unit has a 7-inch touch display and a 3D-printed enclosure (Fig. 2a) and can also be controlled from an Android application over Bluetooth Low Energy.

![**Fig. 2** Prototype hardware. **a** Photograph of the assembled unit with the 7-inch display (background removed). **b** Component side of the receiver board (top, two OPT101 sockets) and of the transmitter board (bottom, LM358, two 2N4401 transistors and connectors for the MCP4725 modules), rendered in KiCad. **c** Solder side of the same boards](figures/Fig2.png){width=100%}

## Software and signal path {.unnumbered}

The application is written in Python 3.12. A signal thread computes the active waveform at 100 Hz, interpolates it linearly and updates both DACs at 200 Hz. At 500 Hz the Raspberry Pi lost about 44 updates per second, whereas none were lost at 200 Hz. A second thread samples the two receiver channels at 100 Hz each. Every source provides a waveform $x(t)$ normalised between 0 and 1, which is converted to the DAC voltages

$$v_{\mathrm{IR}}(t)=V_{\mathrm{DC}}+A\,x(t),\qquad v_{\mathrm{red}}(t)=V_{\mathrm{DC}}+0.48\,A\,x(t) \qquad (2)$$

where $V_{\mathrm{DC}}$ is the baseline level and $A$ the pulse amplitude. The same waveform is thus sent to both LEDs. The factor 0.48 is a nominal setting and not a calibrated optical ratio.

The neural models are too slow to run inside the signal thread. They are executed in a separate worker process, which produces a complete 30-s window (1,200 samples at 40 Hz) before playback. Outputs that are not finite, lie outside [0, 1] or are flat are rejected. The pulse rate of a window in beats per minute (bpm), whether generated or received, is measured with the beat detector of the application as 60 × (beats − 1) divided by the time between the first and the last detected beat.

## Waveform sources {.unnumbered}

Three sources were compared (Table 1), and real recordings served as the reference.

Table: **Table 1** Waveform sources compared in this study

| Source | Type | Parameters | Fitted or trained on | Heart-rate input |
|:---------------|:-------------------------------|:---------|:-------------------------|:---------------------|
| Three-Gaussian | Parametric pulse, repeated | 8 | Pulses of 32 BIDMC subjects | 40–180 bpm, exact |
| LSM-GAN^a^ | Convolutional GAN with spectral loss | 0.12 M | 624 windows of 32 BIDMC subjects | None |
| APFT-GAN | Autoregressive transformer with flow-matching head | 100.5 M | 2.18 M windows of MIMIC-III | Requested rate; 60–100 bpm enforced by measurement |

::: {custom-style="TableNote"}
^a^ Re-trained by the authors after the article and public code of Ding et al. (2023) (adversarial loss and block pairing of the public code); the original weights and data were not available.
:::

### Three-Gaussian pulse model {.unnumbered}

The parametric pulse combines a systolic and a diastolic Gaussian wave with a Gaussian notch between them, following earlier Gaussian decompositions of the PPG pulse (Martín-Martínez et al. 2013; Tang et al. 2020). With $G(\varphi;\mu,\sigma)=\exp[-(\varphi-\mu)^2/2\sigma^2]$ and the cardiac phase $\varphi\in[0,1)$, one pulse is

$$s(\varphi)=w(\varphi)\,\big[G(\varphi;\mu_s,\sigma_s)+a_d\,G(\varphi;\mu_d,\sigma_d)\big]\,\big[1-d\,G(\varphi;\mu_n,\sigma_n)\big] \qquad (3)$$

where $w$ tapers both ends of the cycle and $s$ is scaled to a peak of 1. The eight free parameters were fitted by bounded least squares to pulses of the 32 training subjects of the BIDMC PPG and Respiration Dataset (Pimentel et al. 2017). Three profiles were obtained: the mean template of 25,684 pulses, a typical pulse without a notch and a typical pulse with a notch. The root-mean-square error of the fits was 0.014–0.031 of the pulse height. The pulse is repeated at the requested heart rate.

### LSM-GAN {.unnumbered}

LSM-GAN (Ding et al. 2023) maps a noise vector with as many samples as the output (1,200) to a 30-s window at 40 Hz, without upsampling. The generator has three parallel convolution branches with kernel sizes of 5, 21 and 61 (convolution, batch normalisation, ReLU), whose outputs are merged and passed through three further convolutions. In addition to a least-squares adversarial loss, the generator loss contains two spectral terms: the squared distance between the magnitude spectra of corresponding blocks of real and generated windows, and the distance between the spectra of different blocks of one generated window. The original study trained separate models for atrial fibrillation and non-fibrillation signals on its own 240-Hz recordings. These recordings and the trained weights were not available. We therefore re-implemented the model after the article and the public code, which differs from the article in using a binary cross-entropy adversarial loss and all pairs of blocks; the public code was corrected for block reshaping across a batch. The version used here has 117,940 parameters in the generator, a convolutional discriminator, weights of 1 for both spectral terms, and was trained as one unconditional generator on 624 windows of the 32 BIDMC training subjects (40 Hz, 0.9–5 Hz as in the article; batch size 64, 1,500 updates). The checkpoint was chosen on seven validation subjects by the distance between the autocorrelation and the log-spectra of generated and real windows. The model has no heart-rate input. All LSM-GAN results in this paper refer to this re-trained version.

### APFT-GAN {.unnumbered}

APFT-GAN treats a 30-s window as a sequence of 30 patches of 1 s (40 samples) and generates them one after another (Fig. 3a). Its backbone is based on GPT-PPG (Chen et al. 2025), a decoder-only transformer (Vaswani et al. 2017) pretrained on intensive-care PPG. From GPT-PPG we adopted the input format (30-s windows at 40 Hz, min–max normalised and divided into 30 patches of 40 samples), the linear patch embedding, the learnable start vector placed before the first patch, root-mean-square normalisation before each attention and feed-forward block, rotary position embedding and causal self-attention. Our model differs in four respects. The feed-forward layers use SwiGLU, an activation that GPT-PPG does not specify. GPT-PPG predicts a logit-Laplace distribution for every sample of the next patch, which treats the 40 samples of a patch as independent given the preceding patches, an assumption its authors note as a limitation. Sampling from such a head adds uncorrelated noise within each patch. In APFT-GAN, the transformer output at position $k$, $h_k$, instead conditions a flow-matching head (Lipman et al. 2023) that generates the whole patch jointly, as in autoregressive image generation without vector quantisation (Li et al. 2024); the logit-Laplace head is kept only as an auxiliary loss. The model also accepts a requested heart rate and was fine-tuned adversarially, as described below. The network was implemented and trained by us on MIMIC-III and does not use the weights of GPT-PPG. With 12 layers of width 768 and 12 attention heads, the backbone has 85.6 million parameters, comparable to GPT-PPG-85M. The flow head is a residual multilayer perceptron with four blocks. It predicts the velocity $v_\theta$ that moves Gaussian noise $x_0$ to the real patch $x_1$ along the straight path $x_t=(1-t)x_0+t\,x_1$, and is trained with the loss

$$\mathcal{L}_{\mathrm{flow}}=\mathbb{E}\,\big\lVert v_\theta(x_t,t\mid h_k)-(x_1-x_0)\big\rVert^2 \qquad (4)$$

During generation, each patch is obtained by integrating the velocity with 16 steps of Heun's method, clipped to [0, 1] and appended to the input sequence. The finished window is min–max normalised. The requested heart rate is encoded with Fourier features of its logarithm and added to every input token. The complete model has 100.5 million parameters.

![**Fig. 3** APFT-GAN. **a** Generator: patches of 40 samples and the embedding of the requested heart rate pass through 12 causal transformer layers; the output of each position conditions a flow-matching head that converts Gaussian noise into the next patch, which is appended to the input. **b** Two training stages; the critic is used during training only. **c** Selection of a window whose measured pulse rate lies inside the range set by the user](figures/Fig3.png){width=66%}

Training had two stages (Fig. 3b) and was run on two NVIDIA T4 graphics processors with PyTorch. First, the model was pretrained without a heart-rate input for 25,000 updates (batch size 1,024; 8.6 h) with the loss of Eq. 4 and the auxiliary logit-Laplace loss. Second, it was fine-tuned adversarially together with a critic of 3.6 million parameters that judged random 25.6-s crops of generated windows in the time domain, in the spectrogram and in the autocorrelation (relativistic loss with adaptive augmentation). The adversarial term acted only while the critic separated generated from real windows, and its gradient reached only the flow head. The loss of Eq. 4 on real windows was kept for all parameters as an anchor, and a third term matched the batch distribution of 13 signal features to that of real windows. The heart-rate input was introduced in this stage, with the autocorrelation rate of each real window as its label. Fine-tuning ran for 3,250 updates (4.3 h), and the checkpoint with the highest feature similarity to training records (update 1,250) was kept. On the held-out records, the mean feature similarity (defined below) was 93.79% for the pretrained model and 95.28% after fine-tuning.

On the Raspberry Pi the weights are used unchanged in 32-bit floating point. To save computation, the terms of the flow head that depend only on $h_k$ and on the flow time are calculated once per patch and reused, which leaves the generated samples identical. Dynamic 8-bit quantisation was tested as an alternative.

Because the model followed the requested heart rate only partly (see Results), the rate is enforced by measurement (Fig. 3c). The user sets a range of at least 2 bpm between 60 and 100 bpm. The worker generates eight windows in one batch, with requests spread over the range, and measures the pulse rate of each. Windows in which more than 5% of the beat intervals differ from the median by more than 35% are discarded, and of the remaining windows inside the range the one closest to its centre is played. If no window qualifies, a new batch is generated, for at most 240 s; after that the measured rates are reported and nothing is played.

## Data sets and pre-processing {.unnumbered}

APFT-GAN was trained on the PPG channel of the MIMIC-III Waveform Database (Goldberger et al. 2000; Johnson et al. 2016; Moody et al. 2020), which contains bedside-monitor recordings of intensive-care patients sampled at 125 Hz. At most 300 windows of 30 s were taken from each record. Invalid, flat and clipped windows were rejected. Each window was resampled to 40 Hz, band-pass filtered between 0.5 and 8 Hz (fourth-order Butterworth, zero phase) and min–max normalised. The evaluation therefore concerns the shape of the pulsatile component and not its absolute amplitude. Two per cent of the records were held out before training. The training set contained 2,184,676 windows and the held-out set 47,252 windows.

The BIDMC dataset (intensive-care patients, 125 Hz) was processed in the same way. Its 46 subjects had been divided into 32 training, 7 validation and 7 test subjects before the two comparators were fitted. The 14 validation and test subjects (222 windows) were used as unseen data, and the 32 training subjects (619 windows) as the real reference.

## Evaluation of waveform realism {.unnumbered}

Realism was measured as the agreement between the feature distributions of generated windows and of real windows from held-out records. Twenty-two features were computed for every window. Fourteen describe the signal: the autocorrelation rate and peak, the standard deviation of the first and second differences, skewness, kurtosis, skewness of the first difference, mean level, spectral centroid, and the relative power in five bands (0.5–1.5, 1.5–3, 3–5, 5–8 and 8–20 Hz). Eight describe the detected beats: beat coverage, rise time, systolic peak position, width at half height, area fraction, correlation of the beats with their median template, and the coefficients of variation of beat amplitude and beat interval. For feature $j$, the similarity is

$$S_j = 100\,(1-D_j) \qquad (5)$$

where $D_j$ is the two-sample Kolmogorov–Smirnov statistic (Massey 1951) between generated and real windows. The score of a source is the mean of $S_j$ over the 22 features.

From the held-out MIMIC-III records, 2,000 windows of 180 records were drawn with equal weight per record. A second group of 2,000 real windows from 1,000 other records was scored in the same way; its similarity to the held-out group is the level that two sets of real recordings reach and serves as the reference. Each source supplied 2,000 windows. For the three-Gaussian model, one of the three profiles was chosen at random and the heart rate was sampled from the held-out windows, which is the most favourable setting for this model.

Three criteria had been fixed before the models were trained: a mean similarity of at least 95%, no feature below 90% (or below its value between the two real groups, if that is lower), and a classifier accuracy of at most 0.60. The classifier is a two-sample test (Lopez-Paz and Oquab 2017): a gradient-boosting classifier (scikit-learn, 200 iterations) is trained on the 22 features to separate generated from real windows. For each of 12 random splits, it was trained on half of the generated windows and an equal number of reference windows, and tested on the other half against held-out windows. An accuracy of 0.5 corresponds to chance. For APFT-GAN, a stricter test was also run, in which a neural network of 3.6 million parameters was trained on the raw waveforms and scored by the area under the receiver operating characteristic curve (AUC) on held-out records.

For the BIDMC cross-check, the same features and classifier were applied to 512 windows per source against the 14 unseen subjects. Because LSM-GAN was trained on 0.9–5 Hz signals, the comparison was repeated after filtering all real and generated windows to that band.

## Heart-rate control and generation time {.unnumbered}

Heart-rate following was measured on a laptop. For each of 12 requested rates between 50 and 150 bpm, 32 APFT-GAN windows and eight three-Gaussian windows were generated and their pulse rate was measured; for LSM-GAN, the rates of 256 windows were measured. The range selection was repeated 20 times for each of six ranges, with at most four batches of eight windows. Generation time and peak memory were measured on the Raspberry Pi 4 (PyTorch 2.5.1, one thread).

## Optical measurements {.unnumbered}

One window from each source was played through the LEDs: a three-Gaussian window at 75 bpm, an LSM-GAN window, an APFT-GAN window selected for 70–80 bpm, and a real MIMIC-III window. The two neural windows were generated on the Raspberry Pi. The windows were converted with Eq. 2 using $V_{\mathrm{DC}}$ = 450 mV and $A$ = 100 mV and written to the DACs at 200 Hz, while both receiver channels were sampled at 100 Hz for 30 s. The IR command was kept at or below 550 mV, because in earlier bench tests of the prototype the received IR level fell by about one third within 60 s at constant commands of 750 mV and above. For this measurement, a test script applied the waveform mapping of the application and wrote to the DACs directly while the application was stopped.

For each channel, the commanded and received signals were aligned at the delay with the highest correlation. Pearson's correlation coefficient, the gain of the linear fit between received and commanded voltage, and the standard deviation of the fit residual relative to the received signal span were then calculated from the unfiltered samples. The pulse rates of the commanded and received windows were also compared. All voltages were read by the simulator's own ADC; no oscilloscope or optical power meter was used.

## Statistical analysis {.unnumbered}

The uncertainty of the similarity scores was estimated with a bootstrap of 2,000 rounds (Efron and Tibshirani 1993) in which held-out and reference records were resampled with replacement together with all of their windows. Because resampling records lowers the similarity of every resample, differences between sources were calculated within each round and are reported with percentile 95% confidence intervals (CI). Classifier accuracy is given as mean ± standard deviation over the 12 splits. Heart-rate following is summarised by the median and interquartile range of the measured rate, the mean absolute error and Spearman's rank correlation. Each model was trained once, so variability between training runs is not included. Analyses were performed with NumPy, SciPy and scikit-learn.

## Use of large language models {.unnumbered}

[[To be confirmed by the authors: Large language model assistants (Claude, Anthropic; Codex, OpenAI; Gemini, Google) were used to support software development, data analysis scripts and language editing of this manuscript. The authors reviewed and verified all code, results and text and take full responsibility for the content.]]{custom-style="Placeholder"}

# Results {.unnumbered}

## Waveform realism {.unnumbered}

Examples of a real window and of one window from each source are shown in Fig. 4. Two groups of real records agreed with a mean similarity of 95.83% (Table 2). APFT-GAN reached 95.28%, which is 0.55 percentage points lower (95% CI of the difference −1.73 to 0.95), and all of its 22 features stayed above the 90% floor (Fig. 5). Its weakest feature was the autocorrelation rate (91.2%, compared with 96.7% between the real groups). The three-Gaussian model reached 50.41% and LSM-GAN 49.14%, and for both all 22 features were below the floor. APFT-GAN was better than the three-Gaussian model by 44.9 points (95% CI 41.4 to 45.4) and better than LSM-GAN by 46.1 points (41.9 to 47.3). The two comparators did not differ from each other (1.3 points; −1.5 to 3.9).

Table: **Table 2** Realism of the three sources against 180 held-out MIMIC-III records (2,000 windows per source) and against 14 unseen BIDMC subjects (512 windows per source). Similarity: mean over 22 features (Eq. 5). Below floor: number of the 22 features under the 90% criterion. Accuracy: feature classifier, mean ± standard deviation over 12 splits (0.5 is chance)

| Source | MIMIC-III similarity (%) | Below floor | Accuracy | BIDMC similarity (%) | Below floor | Accuracy |
|:-------------------|:---------|:------|:----------------|:---------|:------|:----------------|
| Real, other records | 95.83 | 0 | – | 81.12 | 0 | – |
| APFT-GAN | 95.28 | 0 | 0.571 ± 0.008^a^ | 75.29 | 15 | 0.573 ± 0.026 |
| Three-Gaussian | 50.41 | 22 | 1.000 ± 0.000 | 51.71 | 20 | 1.000 ± 0.000 |
| LSM-GAN | 49.14 | 22 | 0.999 ± 0.001 | 46.73 | 20 | 0.998 ± 0.002 |

::: {custom-style="TableNote"}
^a^ 0.613 on the split of the original evaluation run, in which the classifier was trained on windows of training records.
:::

![**Fig. 4** Examples of 30-s windows after pre-processing. **a** Real recording (MIMIC-III). **b** APFT-GAN, generated on the Raspberry Pi for a range of 70–80 bpm (measured 77.1 bpm). **c** Three-Gaussian model at 75 bpm. **d** LSM-GAN. The same four windows were played through the LEDs (Fig. 8)](figures/Fig4.png){width=80%}

The low scores of the two comparators have different causes (Fig. 6). The three-Gaussian signal repeats an identical pulse. Its beat-amplitude and beat-interval variability are therefore zero and its template correlation is one in every window, whereas the held-out recordings had medians of 0.18, 0.13 and 0.93, and the similarity of these three features is 0%. LSM-GAN does vary from beat to beat, but within a narrow band. Its median rate was 92 bpm compared with 65 bpm in real windows, and it had almost no power above 5 Hz (similarity 5.6% for the 5–8 Hz band), which reflects the band in which it was trained. APFT-GAN reproduced the real distributions over their whole range, including the long tails of the two variability features.

![**Fig. 5** Similarity to 180 held-out MIMIC-III records. **a** Similarity of each of the 22 features for real windows of other records (open circles), APFT-GAN (triangles), the three-Gaussian model (squares) and LSM-GAN (diamonds); dashed line, 90% floor. **b** Mean over the 22 features; dashed line, 95% criterion](figures/Fig5.png){width=75%}

![**Fig. 6** Cumulative distributions of six features in held-out real windows (thick grey line), real windows of other records (thin black line), APFT-GAN (solid blue line), the three-Gaussian model (dashed orange line) and LSM-GAN (dotted green line). **a** Beat-interval variability. **b** Beat-amplitude variability. **c** Template correlation. **d** Rise time. **e** Spectral centroid. **f** Relative power in the 5–8 Hz band](figures/Fig6.png){width=78%}

Similar feature distributions did not make APFT-GAN windows indistinguishable from recordings. The feature classifier identified them with an accuracy of 0.571 ± 0.008 on the balanced splits and of 0.613 on the split of the original evaluation run. The latter is slightly above the pre-specified limit of 0.60, so APFT-GAN met the criteria for the mean and for the floor but not the classifier criterion. The raw-waveform network separated its windows from real ones with an AUC of 1.0. Windows of the three-Gaussian model and of LSM-GAN were recognised almost without error (accuracy ≥ 0.999).

On the 14 unseen BIDMC subjects, the ranking was the same (Table 2). Real windows of the 32 training subjects agreed with the unseen subjects at 81.1%. This reference value is lower than on MIMIC-III because the groups are small. APFT-GAN, which had never been trained on BIDMC, reached 75.3% and exceeded the three-Gaussian model by 23.6 points (95% CI 15.7 to 28.7) and LSM-GAN by 28.6 points (23.6 to 30.6). In the 0.9–5 Hz band the comparators improved to 61.4% and 53.3% but stayed below APFT-GAN (74.5%). However, 15 features of APFT-GAN were below the floor on this database, so the model did not match BIDMC recordings as well as it matched MIMIC-III.

## Heart-rate control {.unnumbered}

APFT-GAN followed the requested heart rate only weakly (Fig. 7a). For requests between 50 and 150 bpm, the median measured rate stayed between 69 and 85 bpm, the rank correlation between requested and measured rate was 0.06 (383 windows) and the mean absolute error was 31.7 bpm. Between 60 and 100 bpm the correlation was 0.17 and the mean absolute error 15.5 bpm, and 16–44% of the windows were within 10% of the request. The three-Gaussian model reproduced every request with an error of at most 0.3 bpm. LSM-GAN windows had a median rate of 83.4 bpm (5th–95th percentile 68.1–91.0 bpm).

Selection by measured rate gave usable control between 60 and 100 bpm (Fig. 7b). A window inside the requested range was found in 15 of 20 runs for 60–65 bpm, 19 of 20 for 70–75 bpm, 20 of 20 for 70–80 bpm, 18 of 20 for 85–90 bpm and for 95–100 bpm, and 20 of 20 for 60–100 bpm. On average 1.0–2.3 batches were needed.

![**Fig. 7** Heart-rate control. **a** Measured pulse rate of generated windows against the requested heart rate for APFT-GAN (open triangles, single windows; filled triangles, median and interquartile range), the three-Gaussian model (squares) and LSM-GAN, which has no rate input (dotted line, median; band, 5th–95th percentile). **b** Measured rate of the window returned by the range selection of APFT-GAN in 20 runs per range (boxes, requested range; numbers, successful runs)](figures/Fig7.png){width=82%}

## Generation time {.unnumbered}

With the original sampling code, APFT-GAN needed 10.2 s to load and 94.8 s to generate one 30-s window on the Raspberry Pi 4, with a peak memory of 972 MB. Reusing the cached terms of the flow head reduced these values to 6.6 s and 45.7 s without changing a single sample, and a batch of eight windows took 57.4 s. A complete range request through the worker process, including start-up and model loading, took 69.2 s. Generation is therefore slower than real time, and windows are prepared before playback. For comparison, the LSM-GAN worker needed 15.2 s and the three-Gaussian model 0.04 s. Dynamic 8-bit quantisation shortened generation to 21.7 s but changed the output: the mean similarity between quantised and original windows was 0.82–0.86, compared with 0.91 between two sets of original windows. It was therefore not adopted.

## Optical output {.unnumbered}

During the four playbacks, all 6,000 DAC updates of each window were written on time and no bus error occurred. With both LEDs at a constant command of 450 mV, the receiver read 470 mV on the IR channel and 450 mV on the red channel, compared with 4 mV in the dark.

The received signal followed the commanded waveform closely for every source (Table 3, Fig. 8). On the IR channel the correlation was 0.9987–0.9992 and the residual was 1.1–1.2% of the signal span. On the red channel, which carries 48% of the amplitude, the correlation was 0.984–0.994 and the residual 3.0–4.4%. The gain was the same for all four windows (1.59–1.60 for IR and 1.14–1.15 for red), with an offset of about −250 mV on the IR channel and −66 mV on the red channel. The pulse rate measured on the received IR signal agreed with the commanded window within 0.04 bpm in all cases. On the red channel this was true for the three generated windows. For the real recording, which had the smallest pulses, the detector counted two additional beats and read 63.2 instead of 57.5 bpm.

Table: **Table 3** Commanded and received signals for one 30-s window of each source (3,000 samples per channel). r: Pearson correlation coefficient. Residual: standard deviation of the linear-fit residual relative to the received signal span. Pulse rate: commanded → received

| Window | Channel | r | Gain (mV/mV) | Residual (%) | Pulse rate (bpm) |
|:------------------------|:---------|:-------|:-------|:-------|:------------------|
| Real recording | Infrared | 0.9987 | 1.60 | 1.2 | 57.5 → 57.5 |
| | Red | 0.9835 | 1.15 | 4.4 | 57.5 → 63.2 |
| APFT-GAN | Infrared | 0.9990 | 1.60 | 1.1 | 77.1 → 77.1 |
| | Red | 0.9874 | 1.14 | 3.8 | 77.1 → 77.1 |
| Three-Gaussian | Infrared | 0.9992 | 1.59 | 1.2 | 75.0 → 75.0 |
| | Red | 0.9944 | 1.15 | 3.0 | 75.0 → 75.0 |
| LSM-GAN | Infrared | 0.9992 | 1.60 | 1.1 | 90.6 → 90.6 |
| | Red | 0.9923 | 1.14 | 3.5 | 90.6 → 90.6 |

![**Fig. 8** Received and commanded signals during optical playback (seconds 8–18 of each window). Thick grey line, voltage of the OPT101 channel; thin coloured line, commanded waveform scaled by the fitted gain and offset; r, Pearson correlation over the whole window. **a**, **b** Real recording. **c**, **d** APFT-GAN. **e**, **f** Three-Gaussian model. **g**, **h** LSM-GAN. Left column, infrared channel; right column, red channel](figures/Fig8.png){width=80%}

# Discussion {.unnumbered}

The main finding of this study is that a generative transformer trained on a large database reproduced the statistical properties of real PPG almost as well as a second group of real recordings did, whereas a fitted parametric pulse and a small GAN reached only about half of that level. Synthetic pulses are known to be more regular than recorded ones (Mejía-Mejía et al. 2022), and the present results quantify the difference. The three-Gaussian model scored about 50% even though its pulse shape had been fitted to real templates and its heart rates had been taken from the real distribution. What it lacks is the variation between consecutive beats. Stochastic pulse models add such variation to selected parameters (Martín-Martínez et al. 2013; Sološenko et al. 2017), but every source of variation has to be modelled explicitly. An autoregressive model learns it from the data, because each new second is generated conditional on the preceding ones.

The result for LSM-GAN has to be interpreted with caution. Ding et al. (2023) assessed their model by the improvement it brought to an atrial fibrillation classifier, and Kiyasseh et al. (2020) evaluated PlethAugment in a similar way, so their results cannot be compared directly with ours. The original models were also trained separately for atrial fibrillation and non-fibrillation signals on 126 in-hospital patients, whereas ours is a single unconditional generator. In addition, the version tested here was re-trained by us on 624 windows of 32 subjects, more than three thousand times less data than the transformer received, and in a narrower frequency band. The ranking did not change on BIDMC, where database and frequency band were matched, so the gap is most likely explained by the amount of training data and the model class. Our results show that a small GAN trained on a small database is not sufficient as a simulator source. They do not show that the method of Ding et al. is unsuitable for data augmentation, the purpose for which it was designed.

APFT-GAN windows were realistic but not indistinguishable from recordings. A classifier using the 22 features identified them in 57–61% of cases, and a network trained on the raw waveform identified all of them. The second result should not be over-interpreted, because the same network also detected real windows to which 1% noise had been added. Nevertheless, the two tests indicate that the joint distribution of the features, and waveform details not captured by them, still differ from real data, and the lower score on BIDMC shows that the model carries characteristics of its training database. Whether device algorithms respond to generated windows as they do to recordings was not tested and is the most relevant question for future work.

Heart-rate control was the weakest property of the generative source. The rate input was added only during fine-tuning, the checkpoint was selected by the feature score alone, and the rate labels came from the autocorrelation, which can lock onto twice the beat interval. This study did not determine which of these factors is responsible. Selecting windows by their measured rate does not correct the model, but it guarantees that the rate shown to the operator is the rate of the window that is played, at the cost of additional time and a range restricted to 60–100 bpm. Outside this range, and whenever an exact rate or rhythm is needed, the parametric source remains the better choice. A model of 100 million parameters is also close to the limit of the Raspberry Pi 4: 46 s per window is acceptable only because windows are generated before playback, and the failure of 8-bit quantisation shows that any faster variant has to be checked with the same realism measures.

The optical measurements indicate that the hardware does not limit the reproduction of waveform shape at the tested operating point. Both channels were linear, and the pulse rate was recovered from the received light for all generated windows. Two properties need attention. The red channel, with about half the amplitude, had a three times larger relative residual, and beat detection failed on it for the window with the smallest pulses. Each channel also has its own offset, so the ratio between pulsatile and constant level at the receiver differs from the commanded one, and a sensor under test would need its own calibration before any SpO~2~-related use.

## Study limitations {.unnumbered}

This study has several limitations. First, the generative model was trained and evaluated on intensive-care PPG, band-limited to 0.5–8 Hz and normalised; the results do not cover absolute amplitude, healthy subjects or wrist-worn sensors, and held-out records are not necessarily held-out patients. Second, each model was trained once, the comparators were fitted on a much smaller database, and LSM-GAN was re-trained by the authors. Third, the features and criteria were defined by the authors, and no downstream algorithm was tested. Fourth, the optical measurements used the simulator's own receiver, one window per source, one operating point and a single unit, with a test script instead of the signal thread of the application; no external instrument or commercial sensor was used. Fifth, both LEDs emit the same waveform with a fixed amplitude ratio, so wavelength-dependent differences of real PPG are not modelled, and the unexplained decline of the IR level at higher currents limits the usable drive range. Finally, the simulator has not been clinically validated and is not a calibrator for SpO~2~.

# Conclusion {.unnumbered}

This study presented a low-cost optical PPG simulator based on a Raspberry Pi 4 in which the waveform is generated by a transformer with 100 million parameters. On held-out intensive-care records, the generated windows matched the feature distributions of real PPG within 0.6 percentage points of the agreement between real recordings, while a three-Gaussian pulse model and a re-trained LSM-GAN reached about half of that value. The optical output reproduced the commanded waveform with a correlation above 0.998 on the infrared channel.

However, the generated windows could still be distinguished from recordings by a classifier, the requested heart rate had to be enforced by measuring each window, and generation took 46 s on the embedded computer. The findings are therefore preliminary. Measurements with external reference instruments, tests with commercial sensors and device algorithms, and a model with direct rate control are required before the simulator can be recommended as a test source.

**Acknowledgements** [[Persons and institutions to be acknowledged.]]{custom-style="Placeholder"}

**Author contributions** [[Contribution of each author (study design, hardware, software, data analysis, writing, review). All authors read and approved the final manuscript.]]{custom-style="Placeholder"}

**Funding** [[Funding source and grant number, or "This research received no external funding."]]{custom-style="Placeholder"}

**Data availability** The MIMIC-III Waveform Database and the BIDMC PPG and Respiration Dataset are available from PhysioNet. The source code, board designs, analysis scripts and the data behind all tables and figures are available at [[repository URL or DOI]]{custom-style="Placeholder"}.

# Declarations {.unnumbered}

**Ethics approval** This study used only de-identified, publicly available recordings and involved no human participants or animals. Ethics approval was therefore not required. [[Confirm with the institution.]]{custom-style="Placeholder"}

**Consent to participate** Not applicable.

**Competing interests** [[For example: "The authors declare no competing interests."]]{custom-style="Placeholder"}

# References {.unnumbered}

::: {custom-style="Reference"}
Allen J. Photoplethysmography and its application in clinical physiological measurement. Physiol Meas. 2007;28(3):R1–39. https://doi.org/10.1088/0967-3334/28/3/R01

Brophy E, Wang Z, She Q, Ward T. Generative adversarial networks in time series: a systematic literature review. ACM Comput Surv. 2023;55(10):199. https://doi.org/10.1145/3559540

Charlton PH, Kyriacou PA, Mant J, Marozas V, Chowienczyk P, Alastruey J. Wearable photoplethysmography for cardiovascular monitoring. Proc IEEE. 2022;110(3):355–81. https://doi.org/10.1109/JPROC.2022.3149785

Chen Z, Ding C, Kataria S, et al. GPT-PPG: a GPT-based foundation model for photoplethysmography signals. arXiv:2503.08015. 2025. https://doi.org/10.48550/arXiv.2503.08015

de Lorena AES, de Lima RA, Gómez Malagón LA. Low-cost noninvasive continuous blood pressure monitor. Res Biomed Eng. 2022;38:559–70. https://doi.org/10.1007/s42600-022-00207-1

Ding C, Xiao R, Do DH, et al. Log-spectral matching GAN: PPG-based atrial fibrillation detection can be enhanced by GAN-based data augmentation with integration of spectral loss. IEEE J Biomed Health Inform. 2023;27(3):1331–41. https://doi.org/10.1109/JBHI.2023.3234557

Efron B, Tibshirani RJ. An introduction to the bootstrap. New York: Chapman & Hall; 1993.

Elgendi M. On the analysis of fingertip photoplethysmogram signals. Curr Cardiol Rev. 2012;8(1):14–25. https://doi.org/10.2174/157340312801215782

Goldberger AL, Amaral LAN, Glass L, et al. PhysioBank, PhysioToolkit, and PhysioNet: components of a new research resource for complex physiologic signals. Circulation. 2000;101(23):e215–20. https://doi.org/10.1161/01.CIR.101.23.e215

Goodfellow I, Pouget-Abadie J, Mirza M, et al. Generative adversarial nets. In: Advances in Neural Information Processing Systems 27. 2014.

International Organization for Standardization. ISO 80601-2-61:2017 Medical electrical equipment – Part 2-61: Particular requirements for basic safety and essential performance of pulse oximeter equipment. Geneva: ISO; 2017.

Johnson AEW, Pollard TJ, Shen L, et al. MIMIC-III, a freely accessible critical care database. Sci Data. 2016;3:160035. https://doi.org/10.1038/sdata.2016.35

Kiyasseh D, Tadesse GA, Nhan LNT, et al. PlethAugment: GAN-based PPG augmentation for medical diagnosis in low-resource settings. IEEE J Biomed Health Inform. 2020;24(11):3226–35. https://doi.org/10.1109/JBHI.2020.2979608

Li T, Tian Y, Li H, Deng M, He K. Autoregressive image generation without vector quantization. In: Advances in Neural Information Processing Systems 37. 2024.

Lipman Y, Chen RTQ, Ben-Hamu H, Nickel M, Le M. Flow matching for generative modeling. In: International Conference on Learning Representations. 2023.

Lopez Alcaraz JM, Strodthoff N. Diffusion-based conditional ECG generation with structured state space models. Comput Biol Med. 2023;163:107115. https://doi.org/10.1016/j.compbiomed.2023.107115

Lopez-Paz D, Oquab M. Revisiting classifier two-sample tests. In: International Conference on Learning Representations. 2017.

Martín-Martínez D, Casaseca-de-la-Higuera P, Martín-Fernández M, Alberola-López C. Stochastic modeling of the PPG signal: a synthesis-by-analysis approach with applications. IEEE Trans Biomed Eng. 2013;60(9):2432–41. https://doi.org/10.1109/TBME.2013.2257770

Massey FJ. The Kolmogorov-Smirnov test for goodness of fit. J Am Stat Assoc. 1951;46(253):68–78. https://doi.org/10.1080/01621459.1951.10500769

Mejía-Mejía E, Allen J, Budidha K, El-Hajj C, Kyriacou PA, Charlton PH. Photoplethysmography signal processing and synthesis. In: Kyriacou PA, Allen J, editors. Photoplethysmography: technology, signal analysis and applications. London: Academic Press; 2022. pp. 69–146. https://doi.org/10.1016/B978-0-12-823374-0.00015-3

Moody B, Moody G, Villarroel M, Clifford GD, Silva I. MIMIC-III Waveform Database (version 1.0). PhysioNet. 2020. https://doi.org/10.13026/c2607m

Noveletto F, Barbosa NT, de Aquino APM, Ribas FD, Bertemes-Filho P, Soares AV. A portable biomedical device for post-stroke spasticity assessment: preliminary validation study. Res Biomed Eng. 2026;42:55. https://doi.org/10.1007/s42600-026-00501-2

Pimentel MAF, Johnson AEW, Charlton PH, et al. Toward a robust estimation of respiratory rate from pulse oximeters. IEEE Trans Biomed Eng. 2017;64(8):1914–23. https://doi.org/10.1109/TBME.2016.2613124

Pittella E, Testa O, Podestà L, Piuzzi E. An optical signal simulator for the characterization of photoplethysmographic devices. Sensors. 2024;24(3):1008. https://doi.org/10.3390/s24031008

Sološenko A, Daukantas S, Sokas D, Marozas V, Petrėnas A. Simulation of ventricular tachycardia in photoplethysmogram: hardware implementation. Comput Cardiol. 2024;51.

Sološenko A, Petrėnas A, Marozas V, Sörnmo L. Modeling of the photoplethysmogram during atrial fibrillation. Comput Biol Med. 2017;81:130–8. https://doi.org/10.1016/j.compbiomed.2016.12.016

Tang Q, Chen Z, Ward R, Elgendi M. Synthetic photoplethysmogram generation using two Gaussian functions. Sci Rep. 2020;10:13883. https://doi.org/10.1038/s41598-020-69076-x

Vaswani A, Shazeer N, Parmar N, et al. Attention is all you need. In: Advances in Neural Information Processing Systems 30. 2017.

WhaleTeq. AECG100 ECG, PPG and PWTT multifunction tester: user manual. Taipei: WhaleTeq Co., Ltd.; 2025.
:::
