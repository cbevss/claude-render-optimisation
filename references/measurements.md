# Measurements

## Contents

- [Conditions](#conditions)
- [Cycles: samples, denoising, threshold](#cycles-samples-denoising-threshold)
- [Cycles: resolution against samples](#cycles-resolution-against-samples)
- [Cycles: bounces and persistent data](#cycles-bounces-and-persistent-data)
- [Estimate against actual](#estimate-against-actual)
- [Remotion](#remotion)
- [FFmpeg presets](#ffmpeg-presets)

These numbers show the shape of each trade-off and how to measure it. They are not
predictions for another scene or machine.

## Conditions

Windows 11, AMD Ryzen 7 9850X3D, Blender 5.3.1 Cycles on CPU with 4 threads at below
normal priority, other jobs running on the machine. Test shot
`examples/demo_scene.py`, 480x270, one frame (36) with glass, metal and a diffuse
object. SSIM is against a 4096-sample render without denoising, which still has a little
noise of its own, so no variant can reach 1. The scene has no fine texture, hair or
small type, which flatters both denoising and upscaling. Each variant's time is the fastest
of three (the persistent data test uses six consecutive frames). Raw data: `examples/advanced/tradeoffs-results.json`.

## Cycles: samples, denoising, threshold

| Setting | Seconds | SSIM |
|---|---:|---:|
| 16 samples, no denoise | 1.06 | 0.716 |
| 128 samples, no denoise | 8.30 | 0.846 |
| 16 samples, denoised | 1.35 | 0.975 |
| 64 samples, denoised | 4.60 | 0.980 |
| 128 samples, denoised | 8.92 | 0.981 |
| threshold 0.1 (max 512), denoised | 4.00 | 0.980 |
| threshold 0.02, denoised | 13.02 | 0.982 |
| threshold 0.01, denoised | 18.80 | 0.983 |

Reading: on this shot 16 denoised samples beat 128 without denoising. Going from
threshold 0.1 to 0.01 cost 4.7 times the time for 0.003 of SSIM. Whether that last step
is visible is a question for a moving clip and a human eye, not for SSIM.

**The reference must be far cleaner than anything it judges.** Repeating the comparison
against a 256-sample raw reference put 128 raw samples first (0.937) and every denoised
variant below 0.90: SSIM was rewarding shared noise. The table above uses 4096. As a rule
of thumb give the reference 16 times the samples of the best candidate, which leaves it a
quarter of the noise.

## Cycles: resolution against samples

All denoised, scaled back to 480x270 with Lanczos.

| Render | Seconds | SSIM |
|---|---:|---:|
| 100 %, 32 samples | 2.44 | 0.977 |
| 67 %, 72 samples | 2.30 | 0.969 |
| 50 %, 128 samples | 2.62 | 0.965 |
| 100 %, 16 samples | 1.35 | 0.975 |
| 75 %, 32 samples | 1.36 | 0.969 |
| 67 %, 32 samples | 1.11 | 0.966 |
| 50 %, 32 samples | 0.63 | 0.959 |

Reading: full resolution at 16 samples (1.35 s) scored above every reduced-resolution
render, including those that took 70 to 90 % longer. Timing noise is large: the same 100 %,
32-sample setting took 3.22 s elsewhere in this run against 2.44 s here, so differences
under about a third mean little. Reduce resolution for previews, or for finals only after the
sample and threshold levers are used up.

## Cycles: bounces and persistent data

| Change | Seconds per frame | SSIM |
|---|---:|---:|
| 12 bounces | 4.85 | 0.980 |
| 6 bounces | 4.53 | 0.980 |
| 3 bounces | 4.51 | 0.976 |

Six bounces matched twelve here; the 7 % time difference is within the timing noise of a
shared machine. Persistent data, averaged over six frames at 16 samples in off, on,
off, on order: 1.04, 1.09, 1.03, 0.97 s. **No measurable gain on this shot**, whose
preparation takes a few milliseconds. The setting pays in proportion to preparation
time, so test it on the production scene: large geometry, many instances or many
textures.

## Estimate against actual

48 frames, 48 samples maximum, threshold 0.02, denoised.

| | Seconds |
|---|---:|
| Point estimate from 8 warm frames | 195.9 |
| 95 % sampling interval | 169 to 223 |
| Planning figure ((upper bound + 1.0 s cold start) x 1.15) | 257.3 |
| Actual | 220.5 |

Five frames (13 to 17) took up to 9.8 s although sampled neighbours took 3.5 to 3.8 s.
Other work was running on the machine; the cause was not established. A later
kill-and-resume run of the same shot spent about half as long in the frames themselves.
Timings on a shared machine move by this much, which is why the estimate carries a
safety factor.

## Remotion

Remotion 4.0.551, Chrome headless on the same machine, 120 frames at 640x360, H.264,
fastest of three runs, wall time of the render command.
Data: `examples/advanced/remotion/results.json`.

| Composition | Concurrency | Image | x264 preset | Seconds |
|---|---:|---|---|---:|
| EndCard (blur and shadows) | 1 | jpeg | medium | 6.53 |
| EndCard | 2 | jpeg | medium | 11.21 |
| EndCard | 1 | png | medium | 7.78 |
| EndCard | 1 | jpeg | veryfast | 6.43 |
| Computed (80 ms of script per frame) | 1 | jpeg | medium | 14.54 |
| Computed | 2 | jpeg | medium | 11.98 |

Reading: a second tab made the paint-heavy composition 1.7 times slower and the
script-heavy one 18 % faster. A single repeat run on another occasion gave the same
pattern (2.1 times slower, 21 % faster). Benchmark the actual composition. PNG frames cost 19 %
over JPEG; a faster x264 preset changed almost nothing because frame rendering dominated.
Concurrency above 2 was not measured.

## FFmpeg presets

FFmpeg 9.1, the 48 rendered frames scaled to 1280x720 and stored losslessly, 4 threads,
faster of two runs. Data: `examples/advanced/encode-results.json`.

| Encoder | Preset | CRF | Seconds | KiB | SSIM |
|---|---|---:|---:|---:|---:|
| libx264 | ultrafast | 18 | 0.26 | 670 | 0.9952 |
| libx264 | veryfast | 18 | 0.44 | 324 | 0.9954 |
| libx264 | medium | 18 | 0.96 | 380 | 0.9954 |
| libx264 | slow | 18 | 1.22 | 339 | 0.9955 |
| libx264 | veryslow | 18 | 3.05 | 321 | 0.9955 |
| libx265 | ultrafast | 20 | 0.41 | 108 | 0.9939 |
| libx265 | medium | 20 | 0.76 | 143 | 0.9950 |
| libsvtav1 | 10 | 30 | 0.36 | 99 | 0.9939 |
| libsvtav1 | 8 | 30 | 0.48 | 92 | 0.9947 |
| libsvtav1 | 4 | 30 | 0.88 | 80 | 0.9952 |

CRF numbers of different encoders are not equivalent; compare rows by SSIM and size
together. On this clean, slow-moving material `veryfast` gave a smaller file than
`medium` at almost the same SSIM, so "slower is smaller" is a tendency to check, not a
rule. Two seconds of video is too short to rank presets for a long programme.
