# Physics of time-domain OCT in OCT-UI

This document collects every formula the software relies on, with the assumptions behind it, the
symbols used in the code, and a pointer to the place in the Thorlabs manual where the derivation
lives. It covers the full-field **time-domain OCT (TD-OCT)** setup of the EDU-OCT1 kit: a white-light
Michelson interferometer whose sample is moved by a motorised stage while a camera records the
interference.

How the formulas are turned into measurement procedures is described in
[ALGORITHMS.md](ALGORITHMS.md); the software structure is in [ARCHITECTURE.md](ARCHITECTURE.md).

- [Physics of time-domain OCT in OCT-UI](#physics-of-time-domain-oct-in-oct-ui)
  - [0. Conventions and manual references](#0-conventions-and-manual-references)
  - [1. Light, phase and group velocity](#1-light-phase-and-group-velocity)
  - [2. Michelson interferometer, monochromatic light](#2-michelson-interferometer-monochromatic-light)
  - [3. Low-coherence interferometry](#3-low-coherence-interferometry)
    - [3.1 Coherence](#31-coherence)
    - [3.2 Intensity for a source spectrum and a layered sample](#32-intensity-for-a-source-spectrum-and-a-layered-sample)
    - [3.3 Time-domain detection](#33-time-domain-detection)
  - [4. Coherence length and axial resolution](#4-coherence-length-and-axial-resolution)
  - [5. Sampling a fringe burst](#5-sampling-a-fringe-burst)
    - [5.1 Fringe period, phase step, fringe frequency](#51-fringe-period-phase-step-fringe-frequency)
    - [5.2 Nyquist and phase steps](#52-nyquist-and-phase-steps)
    - [5.3 Exposure integration (motion blur of the fringes)](#53-exposure-integration-motion-blur-of-the-fringes)
  - [6. Envelope extraction](#6-envelope-extraction)
    - [6.1 Quadrature demodulation (lock-in)](#61-quadrature-demodulation-lock-in)
    - [6.2 Five-step formula (EDU-OCT compatibility)](#62-five-step-formula-edu-oct-compatibility)
    - [6.3 Position-aware least squares (default)](#63-position-aware-least-squares-default)
    - [6.4 Hilbert / analytic signal](#64-hilbert--analytic-signal)
    - [6.5 Logarithmic display](#65-logarithmic-display)
  - [7. Measurable quantities](#7-measurable-quantities)
    - [7.1 Distances and thickness](#71-distances-and-thickness)
    - [7.2 Wavelength from fringe counting](#72-wavelength-from-fringe-counting)
    - [7.3 Dispersion](#73-dispersion)
    - [7.4 Source spectrum from an interferogram](#74-source-spectrum-from-an-interferogram)
  - [8. Linking time, position and frame](#8-linking-time-position-and-frame)
    - [8.1 Timestamp method](#81-timestamp-method)
    - [8.2 Hardware-trigger method](#82-hardware-trigger-method)
    - [8.3 Nominal method](#83-nominal-method)
  - [9. Calibration physics](#9-calibration-physics)
  - [10. Imaging terminology](#10-imaging-terminology)
  - [11. Cross-reference](#11-cross-reference)
  - [12. Differences to the manual's software](#12-differences-to-the-manuals-software)


## 0. Conventions and manual references

**Manual.** _Thorlabs EDU-OCT1(/M) Optical Coherence Tomography Kit – User Guide_, Rev. A,
September 17, 2026, document DOC-105021, 306 pages. References have the form
**[M §3.5.1, Eq. (17), p. 20]**: section, equation number and the _printed_ page number (the
"Page N" in the footer, which is what the table of contents uses). The equation numbers below are
those of this revision; earlier revisions of the manual number equations and pages differently.

**Coordinates.** All lengths are in micrometres unless a name says otherwise (`_nm`, `_um`).

| Symbol                       | Meaning                                                  | Code                             |
| ---------------------------- | -------------------------------------------------------- | -------------------------------- |
| $z$                          | stage displacement (the sample moves with the stage)     | `z_um`                           |
| $\Delta$OPD                  | optical path difference between the arms, $= 2z$         | –                                |
| $\lambda_0, k_0$             | centre wavelength and wavenumber, $k_0 = 2\pi/\lambda_0$ | `center_wavelength_nm`           |
| $\Delta\lambda$              | spectral FWHM of the source                              | `bandwidth_fwhm_nm`              |
| $l_c$                        | coherence length = envelope FWHM in stage displacement   | `fwhm_um`, `coherence_length_um` |
| $n_g$                        | group refractive index                                   | `group_index`                    |
| $v$                          | stage velocity during the scan                           | `velocity_um_s`                  |
| $T$                          | camera exposure time                                     | `exposure_ms`                    |
| $\delta z$                   | stage step between consecutive frames                    | `step_nm`, `effective_step_nm`   |
| $I_0, b$ (or $I_\text{env}$) | fringe offset and fringe amplitude (envelope)            | `signal`, `envelope`             |

**One factor of two matters everywhere.** Light passes each arm twice, so moving the sample by $z$
changes the optical path difference by $2z$. Quantities measured as _stage displacement_ (fringe
period, envelope width, peak spacing) are therefore half of the corresponding optical-path values.
The manual uses this convention as well: it defines the coherence length "as the FWHM of the
envelope with respect to the mirror displacement" [M §3.3, p. 15], and "the fast oscillation within
the envelope has a period of half the centre wavelength, i.e. 300 nm" [M §3.5.1, p. 21].
`core/analysis.py` states the same convention in its module docstring.

## 1. Light, phase and group velocity

A monochromatic plane wave is $E = E_0\,e^{i(kz-\omega t)}$ with the wavenumber
$k = 2\pi/\lambda = \omega/v_p$ [M §3.1, Eq. (1)–(3), p. 6]. In a dispersive medium a wave packet
travels with the group velocity

$$
v_g = \frac{d\omega}{dk} = \frac{c}{n_g}, \qquad n_g = n + \omega\,\frac{dn}{d\omega}
\qquad \text{[M Eq. (5), (6), p. 8]}
$$

OCT measures the arrival of the _wave packet_, hence the **optical path length** is

$$
d_\text{opt} = n_g\, d \qquad \text{[M Eq. (7), p. 9]}
$$

with the physical length $d$. The fast fringes inside the envelope, in contrast, depend on the
phase velocity, i.e. on the vacuum wavenumber and the physical displacement of the stage. This
split is the basis for everything in section 6: the **envelope** carries $n_g\,d$, the **fringes**
carry the stage motion.

## 2. Michelson interferometer, monochromatic light

For a 50:50 beamsplitter and reflectivities $R_R$ (reference) and $R_S$ (sample) at the arm
positions $z_R$, $z_S$, the detector sees [M §3.2, Eq. (9), p. 11]

$$
I = \frac{1}{4}E_0^2\Big(R_R + R_S + 2\sqrt{R_R R_S}\,\cos\big(2k(z_R - z_S)\big)\Big)
$$

The relative phase is $\Delta\varphi = 2k(z_R - z_S)$. One full fringe corresponds to a
displacement of $\lambda/2$; the signal repeats forever, so monochromatic light cannot give an
absolute position, only changes smaller than a wavelength [M p. 11].

## 3. Low-coherence interferometry

### 3.1 Coherence

The temporal coherence of a source is its autocorrelation, which is the Fourier transform of the
spectrum (Wiener–Khinchin) [M Eq. (11), p. 14]. A broad spectrum dephases quickly, so the
coherence time and length are inversely proportional to the bandwidth [M §3.3, p. 14–15].

### 3.2 Intensity for a source spectrum and a layered sample

Weighting the monochromatic result with the source spectrum $S(k)$ and summing over the sample
interfaces $n$ with reflectivities $R_n$ gives [M §3.4, Eq. (13), p. 17]

$$
I(k) = \frac{S(k)}{4}\Big(R_R + \sum_n R_n
+ 2\sum_n \sqrt{R_R R_n}\cos\big(2k(z_R - z_n)\big)
+ \sum_{n\neq m}\sqrt{R_n R_m}\cos\big(2k(z_n - z_m)\big)\Big)
$$

The first terms are the **DC** background. The second sum is the **cross-correlation** (reference ↔
interface $n$) and contains the depth information. The last sum is the **autocorrelation** between
sample interfaces; it does not depend on the reference position and therefore only adds a constant
while the stage moves, as long as the interfaces are further apart than $l_c$ [M p. 20].

### 3.3 Time-domain detection

A camera pixel integrates over all wavenumbers at once: $I_\text{TD} = \int I(k)\,dk$. For the
cross-correlation of one interface this is the real part of the inverse Fourier transform of the
spectrum, evaluated at the optical path difference $2(z_R - z_n)$ [M Eq. (14), (15), p. 19]:

$$
I_{cc} = \frac{\sqrt{R_R R_n}\sqrt{2\pi}}{2}\;\mathrm{Re}\Big(\hat S\big(2(z_R-z_n)\big)\Big)
$$

For a Gaussian spectrum $S(k) = A\,e^{-(k-k_0)^2/2\sigma_k^2}$ [M Eq. (4), p. 7] the transform is
again a Gaussian [M Eq. (16), p. 19], and the TD-OCT signal becomes [M Eq. (17), p. 20]

$$
I_\text{TD}(z_R - z_n) = \frac{S_0}{4}\Big(R_R + \sum_n R_n
+ 2\sum_n \sqrt{R_R R_n}\;\cos\!\big(2k_0 (z_R - z_n)\big)\;
e^{-\frac{(z_R - z_n)^2\,\Delta k^2}{4\ln 2}}\Big)
$$

with $S_0 = \int S\,dk = A\sqrt{2\pi}\,\sigma_k$ and $\Delta k = 2\sqrt{2\ln 2}\,\sigma_k$ (FWHM
of the spectrum in $k$). Each interface produces a **fringe burst**: a carrier
$\cos(2k_0 z)$ of period $\lambda_0/2$ under a Gaussian envelope. This is exactly the
signal model of the simulation (`core/simulation.py`), which also multiplies the carrier with the
exposure factor of section 5.3.

For **non-Gaussian spectra** the envelope is still $|\hat S|$, the magnitude of the Fourier
transform of the measured spectrum; a flat-top spectrum gives a $|\mathrm{sinc}|$ envelope with
side lobes, and the LED's secondary peak near 450 nm (removed by the FGL495 long-pass) would do the
same [M §3.6, p. 34–35].

## 4. Coherence length and axial resolution

The Gaussian envelope of Eq. (17) has the FWHM [M Eq. (18)–(20), p. 20]

$$
l_c = \Delta z = \frac{4\ln 2}{\Delta k}, \qquad
\Delta k \approx 2\pi\,\frac{\Delta\lambda}{\lambda_0^2}
\;\;\Rightarrow\;\;
\boxed{\,l_c = \frac{2\ln 2}{\pi}\,\frac{\lambda_0^2}{\Delta\lambda}\,}
$$

(the same expression is Eq. (12) on p. 16). It is measured in stage displacement and is the
**axial resolution** of the system. The conversion $\Delta k \to \Delta\lambda$ is a first-order
approximation with an error of about 3 % for the kit's LED [M footnote 13, p. 20].
`analysis.theoretical_coherence_length_um` implements the boxed formula.

**Numbers for this kit.**

| Source                     | $\lambda_0$ | $\Delta\lambda$ | Theory (Gaussian)  | Measured [M]                      |
| -------------------------- | ----------- | --------------- | ------------------ | --------------------------------- |
| LED + FGL495 long-pass     | 600 nm      | 140 nm          | 1.1 µm [M p. 16]   | 1.3 ± 0.2 µm [M Table 3, p. 172]  |
| LED + FBH600-40 (flat top) | 600 nm      | 40 nm           | 4.0 µm, see below  | 5.6 ± 0.2 µm [M Table 3, p. 172]  |
| LED + FBH600-10 (flat top) | 600 nm      | 10 nm           | 15.9 µm, see below | 21.5 ± 0.2 µm [M Table 3, p. 172] |

The filtered spectra are flat-top, not Gaussian, so the Gaussian formula is only a rough guide for
the last two rows [M p. 173]. The measured LED value exceeds the theory mainly because of
**dispersion mismatch** between the two halves of the beamsplitter (section 7.3), a little because
of camera quantum efficiency and stage imperfections [M §4.1.1, p. 39]. The manual reports an
overall axial resolution of 1.5 µm.

**Source and sample matching.** With a shot-noise-limited detector the cross-correlation signal scales
with $\sqrt{R_R R_S}$ and the noise with the total power $R_R + R_S$, so the SNR is proportional to
$\sqrt{R_R R_S}/(R_R + R_S)$ and best when the reflectivities match [M footnote 23, p. 37]. This is
why the kit uses an uncoated mirror blank (≈ 4 %) as the reference.

## 5. Sampling a fringe burst

### 5.1 Fringe period, phase step, fringe frequency

Per unit of stage displacement the interferometric phase advances by $4\pi/\lambda_0$:

$$
\varphi(z) = 2k_0 z = \frac{4\pi}{\lambda_0}\,z, \qquad
\text{period } \frac{\lambda_0}{2}, \qquad
\Delta\varphi_\text{step} = \frac{4\pi\,\delta z}{\lambda_0}\;[\text{rad}] = 720^\circ\,\frac{\delta z}{\lambda_0}
$$

(`scan_planning.phase_step_deg`). When the stage moves with velocity $v$ the signal oscillates with

$$
f_\text{fringe} = \frac{2v}{\lambda_0} \quad (\texttt{fringe\_frequency\_hz}),
\qquad \delta z = \frac{v}{f_\text{frame}}
$$

where $f_\text{frame}$ is the camera frame rate. The velocity of a scan follows from the requested
step and the achievable frame rate: $v = \delta z\cdot f_\text{frame}$ (`plan_scan`).

### 5.2 Nyquist and phase steps

A fringe must be sampled at least twice per period:

$$
\delta z < \frac{\lambda_\text{min}}{4}, \qquad \lambda_\text{min} = 495\ \text{nm (FGL495 edge)}\;\Rightarrow\;\delta z < 123.75\ \text{nm}
$$

(`LAMBDA_MIN_NM`, warning `warn_undersampled`). The classic 5-step method requires a phase step of
exactly $\pi/2$, i.e. $\delta z = \lambda_0/8 = 75$ nm at 600 nm [M §4.1.1, p. 41–42].

The stage encoder has 34 304 counts/mm, so one count is **29.151 nm**. The hardware-trigger mode
can only place frames at integer counts:

| Counts | Step (nm) | Phase step at 600 nm              | Phase step at 532 nm  |
| ------ | --------- | --------------------------------- | --------------------- |
| 1      | 29.15     | 35.0°                             | 39.5°                 |
| 2      | 58.30     | 70.0°                             | 78.9°                 |
| 3      | 87.45     | 104.9°                            | 118.4°                |
| 4      | 116.60    | 139.9°                            | 157.8°                |
| 5      | 145.76    | 174.9° (> $\lambda_\text{min}/4$) | 197.3° (undersampled) |

A step of exactly 75 nm would be 2.57 counts; 3 counts (default step 87.45 nm) overshoots the
quarter-period by 15°, which is harmless for the position-aware least-squares envelope (section 6.3)
but is why the planner warns when the phase step leaves $90^\circ\pm20^\circ$
(`warn_phase_step_not_quarter`).

### 5.3 Exposure integration (motion blur of the fringes)

The stage keeps moving during the exposure, so each frame integrates over the phase interval
$\Delta\varphi = 4\pi v T/\lambda_0$. With a constant envelope this multiplies the fringe amplitude
by a sinc factor [M §11.6, p. 290]

$$
I_i = I_\text{inc} + I_\text{env}\cos(\varphi_i)\;\mathrm{sinc}\!\Big(\frac{\Delta\varphi}{2}\Big)
\;\;\Rightarrow\;\;
C = \mathrm{sinc}\!\Big(\frac{2\pi v T}{\lambda_0}\Big)
$$

(with $\mathrm{sinc}(x) = \sin x / x$; in NumPy `np.sinc(2*v*T/lambda0)`, function
`scan_planning.contrast_factor`). The envelope shape is not changed, only its height. A contrast
of 0.8 is reached at $2vT/\lambda_0 = 0.36$, i.e. the stage may move $0.18\,\lambda_0$ (≈ 108 nm at
600 nm) during one exposure (`CONTRAST_MIN = 0.8`, warning `warn_contrast_loss`). The manual's
conclusion: choose the shortest exposure the available light allows [M p. 291].

## 6. Envelope extraction

Let the background-free signal of one pixel be $I(z) = I_0 + b\cos\varphi(z)$ with a slowly varying
amplitude $b$ (the envelope) [M Eq. (35), p. 41]. Three unknowns need at least three samples per
estimate.

### 6.1 Quadrature demodulation (lock-in)

Multiplying with $\sin(2k_0z)$ and $\cos(2k_0z)$ and low-pass filtering gives
$A = \tfrac12\sin(2k_0z_R)\,b$ and $B = \tfrac12\cos(2k_0z_R)\,b$, hence

$$
b = 2\sqrt{A^2 + B^2} \qquad \text{[M Eq. (30)–(34), p. 39–40]}
$$

This requires the fringes to be well resolved (small ROI, high frame rate). It is the principle
behind both the Hilbert and the least-squares envelope below.

### 6.2 Five-step formula (EDU-OCT compatibility)

Five frames with the phase step $\delta = \pi/2$, $I_k = I_0 + b\cos(\varphi + (k-3)\delta)$
[M Eq. (36), p. 41], give [M Eq. (37), p. 41; Larkin 1996]

$$
I_\text{5-step} = \sqrt{(I_2 - I_4)^2 - (I_1 - I_3)(I_3 - I_5)}
$$

For $\delta = 90^\circ$ this equals $2b$ independent of $\varphi$: with
$I_2 - I_4 = 2b\sin\varphi$, $I_1 - I_3 = -2b\cos\varphi$ and $I_3 - I_5 = 2b\cos\varphi$ the radicand
is $4b^2(\sin^2\varphi + \cos^2\varphi)$. For any other constant step the formula returns
$2b\sin^2\delta$ (verified numerically; e.g. 0.905 of the ideal value at 72° or 108°), so a
mis-calibrated stage speed biases the _amplitude_ but not the _shape_, as long as the step stays
constant [M p. 41]. If the step fluctuates (velocity ripple) the result fluctuates as well, which
is the weakness the position-aware method below removes. `processing.envelope_five_step`
returns $b$ (factor 0.5) by default.

### 6.3 Position-aware least squares (default)

Because every frame carries its own measured position $z_i$ (section 8), the amplitude can be
fitted in a sliding window of $m$ frames without assuming equal steps:

$$
\min_{a,b,c}\sum_{i\in\text{window}}\Big(I_i - a - b\cos\tfrac{4\pi z_i}{\lambda_0} - c\sin\tfrac{4\pi z_i}{\lambda_0}\Big)^2,
\qquad \text{envelope} = \sqrt{b^2 + c^2}
$$

For $I = b_0\cos(\ldots)$ this returns $b_0$ exactly. It is valid for any step size (including
non-uniform spacing and the 87.45 nm hardware-trigger step), needs the window to span roughly one
fringe period, and is evaluated for all pixels with cumulative sums (`processing.envelope_lsq`).
It is the quadrature demodulation of 6.1 generalised to arbitrary sample positions.

### 6.4 Hilbert / analytic signal

On a uniformly resampled interferogram, the positive-frequency part around the carrier
$f_c = 2/\lambda_0$ (cycles per stage-µm) is band-passed and $|\text{analytic signal}|$ returned
(`processing.envelope_hilbert`). Equivalent to 6.1 in the frequency domain; needs resampling because
the Fourier transform assumes equidistant samples.

### 6.5 Logarithmic display

B-scans are shown linear or in decibels, $L = 20\log_{10}\max(b, \epsilon)$ (`processing.to_log`),
matching the "log" option of the original software [M Fig. 29, p. 44].

## 7. Measurable quantities

### 7.1 Distances and thickness

In stage displacement, the peak spacing between two interfaces equals the optical thickness
$n_g\,d$ (because of the double pass in the arm the OPD between the interfaces is $2n_gd$, and the
stage covers half of it). A 10 µm glass plate with $n_g = 1.5$ shows two bursts 15 µm apart
[M Fig. 15, p. 21].

- Group index from a known thickness: $n_G = z_G/d_G$ [M Eq. (66), p. 291]
  (`analysis.group_index_eq66`).
- Without knowing the thickness (cover glass on a slide with an air gap, edge in the field of view):
  $n_G \approx z_G/(z_1 - z_A)$ with $z_1 = d_G + d_A$ the distance between the outer interfaces and
  $z_A \approx d_A$ the optical thickness of the air gap [M Eq. (67), p. 292]
  (`analysis.group_index_eq67`).
- Geometric thickness from the optical thickness: $d = z/n_g$ (`analysis.optical_to_geometric_um`).

The _group_ index must be used, not the phase index, because the envelope travels at $v_g$.

### 7.2 Wavelength from fringe counting

Counting $N$ fringes over a stage travel $\Delta x$ gives $N\lambda = 2\Delta x$, i.e.
$\lambda = 2\Delta x/N$ [M Task 1, p. 162] (`analysis.wavelength_from_fringe_count`). The manual
notes that the result depends on the accuracy of the stage velocity. OCT-UI inverts this for
**calibration**: the laser wavelength is known (632.8 nm), so the measured fringe period determines
the stage's length scale (section 9).

### 7.3 Dispersion

A dispersive medium delays and broadens the wave packet. With the group velocity dispersion
$\mathrm{GVD} = d^2k/d\omega^2$ [M Eq. (63), p. 287] the coherence length after a thickness $d$ of
material is [M §11.4, Eq. (64), p. 288]

$$
l_c^\text{disp} = \sqrt{\,l_c^2 + \Big(\frac{c_0^2\,d\;\mathrm{GVD}\;4\ln 2}{l_c}\Big)^2\,}
$$

where $d$ is the thickness of the material, not twice that, because $l_c$ is defined in terms of
mirror displacement. Dispersion mismatch between the arms therefore lowers the axial resolution;
the demonstration is Task 10 [M p. 179]. The software does not correct dispersion in TD mode; the
effect is visible as a broader FWHM than the theoretical value.

### 7.4 Source spectrum from an interferogram

The interferogram is a Fourier-transform spectrometer: a fringe frequency $f$ (cycles per
stage-µm) belongs to the wavelength $\lambda = 2/f$ (the $\lambda/2$ period). The FFT magnitude is
linear in the source spectrum [M Eq. (14)/(15), p. 19] and is converted from a density per frequency
to a density per wavelength with the Jacobian $|df/d\lambda| = f^2/2$:

$$
S(\lambda) = |\mathcal{F}\{I\}|(f)\cdot\frac{f^2}{2}, \qquad f = \frac{2}{\lambda}
$$

(`analysis.spectrum_from_interferogram`, Hann window and zero padding). From the spectrum the
centroid wavelength and FWHM follow (`centroid_wavelength`, `spectral_bandwidth_fwhm`), and with
the formula of section 4 the theoretical coherence length for comparison.

## 8. Linking time, position and frame

The camera does not know where the stage is; the position of a frame is derived from timing (or
from hardware trigger pulses, section 8.2). The error propagation is simple: a timing error
$\delta t$ at stage velocity $v$ is a position error

$$
\delta z = v\,\delta t
$$

so 1 ms at 20 µm/s is 20 nm (smaller than one encoder count), but 1 ms at 160 µm/s is already 160 nm
– more than half a fringe period (150 nm at 600 nm). The speed at which the default scan runs
(`default_step_nm = 87.45`, 0.5 ms exposure ⇒ 159 µm/s) is why the timing model of
[ALGORITHMS.md §4](ALGORITHMS.md) matters.

### 8.1 Timestamp method

- **Clock mapping.** Host receive time is camera time plus a latency that is never negative, so
  $t_\text{host} = a\,t_\text{cam} + b + \ell$ with $\ell \ge 0$. A fit on the lower envelope of the
  arrival times estimates the clock rate $a$ (drift, in ppm) and the offset $b$.
- **Exposure centre.** The camera timestamps the exposure start; the position belongs to the
  middle: $t_i = \hat t_{\text{cam},i} + T/2 + t_\text{sync}$, where $\hat t$ is the camera
  timestamp mapped to the host clock and $t_\text{sync}$ the calibrated sync offset (section 9).
- **Trajectory.** A smoothing spline through the polled `(time, position)` pairs gives $z(t)$;
  each poll is stamped at the midpoint of request and reply.
- **Position.** $z_i = z(t_i)$.

### 8.2 Hardware-trigger method

The KDC101 emits a TTL pulse every $\delta z$ = integer counts of travel; each pulse starts one
exposure. Position and index are tied by the encoder: $z_i = z_0 \pm i\,\delta z$. The pulse marks the
exposure start, so the frame's effective position is displaced by half an exposure of travel,

$$
z_i' = z_0 \pm i\,\delta z \pm \tfrac12\, v\,T
$$

(stored as `exposure_shift_nm`). Missed pulses shift the indices of all later frames and are
detected from gaps in the camera timestamps or counters.

### 8.3 Nominal method

$z_i = z_\text{start} + i\,v/f_\text{frame}$: the assumption of the original software. Velocity
ripple, start-up transients and dropped frames distort the depth axis [CONCEPT §2]. Kept for
comparison and as a fallback.

## 9. Calibration physics

**Length scale (stage).** With the 632.8 nm alignment laser the fringe period in stage displacement is
$\lambda/2 = 316.4$ nm, independent of the sample. Measuring the period $p_\text{meas}$ in _reported_
stage micrometres gives the ratio of true to reported displacement

$$
s = \frac{\lambda/2}{p_\text{meas}}, \qquad z'_i = z_\text{start} + s\,(z_i - z_\text{start})
$$

(`calibration.measure_length_scale`, `correlation.apply_length_scale`). The period is the maximum of
the windowed periodogram $|\sum_i y_i w_i e^{-2\pi i f z_i}|^2$ in a ±25 % band around
$f = 2/\lambda$, refined by a bounded one-dimensional optimiser; local periods in sliding windows
show the uniformity of the travel.

**Sync offset (time).** A timing error $d$ (frame times too early by $d$) shifts a feature by
$-v\,d$ when scanning forward and by $+v\,d$ backward, so scanning the same feature in both
directions gives

$$
t_\text{sync} = \frac{z_\text{bwd} - z_\text{fwd}}{2\,v}
$$

(`correlation.estimate_sync_offset`), which is added to all frame times of the timestamp method.

## 10. Imaging terminology

| Term                 | Meaning                                                    | Reference       |
| -------------------- | ---------------------------------------------------------- | --------------- |
| Interferogram        | raw signal incl. fast fringes                              | [M §3.7, p. 35] |
| A-scan (A-line)      | depth profile (envelope) at one lateral point              | [M §3.7, p. 35] |
| B-scan               | depth profiles along a lateral line, an $x$–$z$ image      | [M §3.7, p. 35] |
| En-face image        | lateral image at one depth (what a full-field camera sees) | [M §3.7, p. 36] |
| Volume scan (C-scan) | stack of B-scans or en-face images                         | [M §3.7, p. 36] |

In this full-field setup each camera frame is an en-face image at one stage position, so an A-scan
is the time series of one pixel (or a small region), and a B-scan is a camera strip averaged across
its short axis, with all strip pixels processed in parallel along the stage axis.

## 11. Cross-reference

| Manual                                                | Page         | Used in                                                     |
| ----------------------------------------------------- | ------------ | ----------------------------------------------------------- |
| Eq. (5)–(7) group velocity, group index, optical path | 8–9          | `analysis.group_index_*`, `optical_to_geometric_um`         |
| Eq. (9) Michelson, monochromatic                      | 11           | fringe period, `core/simulation.py`                         |
| Eq. (11) Wiener–Khinchin                              | 14           | `analysis.spectrum_from_interferogram`                      |
| Eq. (12), (18)–(20) coherence length                  | 16, 20       | `analysis.theoretical_coherence_length_um`, `fit_gaussian`  |
| Eq. (13) general $I(k)$                               | 17           | background removal (DC), why autocorrelation is ignored     |
| Eq. (14)–(17) TD-OCT signal                           | 19–20        | `core/simulation.py`, `processing.envelope_*`               |
| Eq. (30)–(34) quadrature demodulation                 | 39–40        | `processing.envelope_lsq`, `envelope_hilbert`               |
| Eq. (35)–(37) five-step                               | 41           | `processing.envelope_five_step`                             |
| §4.1.1 minimum stage velocity 2 µm/s                  | 42           | `scan_planning.MIN_VELOCITY_UM_S`                           |
| Eq. (62)–(64) dispersion                              | 286–288      | not corrected; explains broadened FWHM                      |
| §11.6 exposure integration (sinc)                     | 290          | `scan_planning.contrast_factor`, `core/simulation.py`       |
| Eq. (66), (67) refractive index                       | 291–292      | `analysis.group_index_eq66`, `group_index_eq67`             |
| Task 1 wavelength from fringes                        | 162          | `analysis.wavelength_from_fringe_count`, length calibration |
| Task 2, Table 3 coherence length vs. filter           | 163–165, 172 | validation of the FWHM measurement                          |
| Task 10 dispersion                                    | 179          | dispersion discussion in 7.3                                |
| Task 11 refractive index                              | 181          | material analysis in the A-scan tab                         |
| §12.1 600-40 filter (≈ 4 µm) for finding the fringe   | 292          | fringe-search hint                                          |

## 12. Differences to the manual's software

These are deliberate and motivated in [CONCEPT.md §2](CONCEPT.md):

1. The original software assumes $z_i = z_\text{start} + i\,v/f_\text{frame}$; OCT-UI measures a position
   for every frame (sections 8.1/8.2) and stores the raw timing data, so a measurement can be
   re-evaluated with another method.
2. The envelope is fitted at the _measured_ positions (6.3) instead of requiring an exact
   quarter-period step.
3. Background (DC) removal and a window are applied before the envelope; analysis (FWHM, peaks, group
   index, spectrum) happens in the program.
4. The first-order conversion $\Delta k \leftrightarrow \Delta\lambda$ behind Eq. (12) is only valid for
   Gaussian spectra; for filtered (flat-top) sources use the measured FWHM instead.
