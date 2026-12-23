# Fundamentals: where render time goes and how it scales

## Contents

- [The time model](#the-time-model)
- [What scales with what](#what-scales-with-what)
- [Estimating from a sample](#estimating-from-a-sample)
- [Chunk size](#chunk-size)
- [The budget](#the-budget)
- [Finding where the time goes](#finding-where-the-time-goes)

## The time model

```text
job     = sum over launches (process start + file load + first-frame extra)
        + sum over frames   (scene sync + sampling + denoise + compositing + save)
        + encode
wall    = job divided among workers, limited by the most loaded worker
```

Each term has a different lever. A project that only ever lowers samples leaves the
other terms untouched.

| Term | Grows with | Main lever |
|---|---|---|
| Process start, file load | number of launches, file and texture size | longer chunks, texture cache, lighter file |
| First-frame extra | kernel load, BVH build, texture load | persistent data, longer chunks |
| Scene sync per frame | geometry, instances, modifiers, simulations | persistent data, simplify, bake caches |
| Sampling | pixels x samples actually taken x cost per sample | noise threshold, max samples, resolution, bounces, materials |
| Denoise | pixels, denoiser quality and device | denoiser quality setting, GPU denoising |
| Compositing | pixels, node tree | move rework into compositing instead of re-rendering |
| Save | pixels, passes, format, codec | fewer passes, a faster EXR codec, local disk |

## What scales with what

- **Noise falls with the square root of samples.** Path tracing is Monte Carlo
  integration, so the standard error is proportional to 1/sqrt(N). Halving visible
  noise costs four times the samples. The last step of quality is the dearest.
- **Sampling time is close to linear in pixels and in samples taken.** 1920x1080 is
  2.07 Mpx, 3840x2160 is 8.29 Mpx (4x), 1280x720 is 0.92 Mpx (0.44x). Fixed costs
  (sync, save) mean small renders scale less than linearly; do not extrapolate from a
  thumbnail.
- **Resolution percentage applies to both axes.** 50 % is a quarter of the pixels,
  67 % is 45 %, 75 % is 56 %.
- **With adaptive sampling, "max samples" is a ceiling, not a cost.** Pixels stop when
  they meet the noise threshold, so raising the ceiling changes time only where pixels
  were hitting it. The Blender manual gives 0.1 to 0.001 as typical thresholds, lower
  meaning better and slower.
- **Cost per sample depends on the frame.** Glass, hair, volumes, subsurface and many
  transparent layers cost more per sample. A camera move toward a glass object makes
  later frames dearer than earlier ones, so one test frame predicts nothing.

Measured values for the bundled shot are in `references/measurements.md`.

## Estimating from a sample

Take k frames at the middle of k equal slices of the range (systematic sampling), in
one process, after one warm-up frame. With warm times y1..yk, N frames in the range:

```text
mean        m  = sum(yi) / k
stdev       s  = sqrt( sum((yi - m)^2) / (k - 1) )
95 % half-width of the total
              = t(0.975, k-1) * s / sqrt(k) * sqrt((N - k) / (N - 1)) * N
```

`sqrt((N - k)/(N - 1))` is the finite population correction: sampling 48 of 48 frames
leaves no uncertainty. `t` is 3.182 for k = 4, 2.571 for k = 6, 2.365 for k = 8.

`estimate_render.py` reports the point value by interpolating cost along the timeline
(better when cost changes smoothly) and takes the half-width from the formula above.
The interval treats systematic samples as if random and covers sampling error only. It
does not cover another program using the machine, thermal throttling, swapping, or a
frame unlike any sampled one (a flash, an explosion, a volume entering shot). Multiply
the upper bound by a safety factor (1.15 by default; 1.3 when the sample was taken on
a different machine state or fewer than 5 frames), and add known-heavy moments to the
sample by hand. The extra cost of a cold first frame is its time minus the time of the
same frame when warm, counted once per launch.

How many samples: 6 to 10 for a smooth shot, one extra inside every section that looks
different. If max/min of the sampled times exceeds 2, sample more.

## Chunk size

With per-frame files and resume, a crash loses only the frame in progress, so chunk
size is not about protecting work. It trades launch overhead against flexibility:

```text
overhead share of a chunk = O / (O + T)         O = launch overhead, T = frame time in chunk
minimum T for share f     = O * (1 - f) / f     O = 20 s, f = 5 %  ->  T >= 380 s
balance                   = at least about 4 chunks per worker
```

Also cap chunks (30 minutes is a sensible default) so that memory growth, a leak or a
driver reset is flushed by a fresh process. Measure O as the launch's wall time minus
the sum of its frame times (`run_chunks.py` logs `wall_seconds` for each launch), plus
the extra cost of its cold first frame; a queue or a licence wait inside that number is
not Blender's overhead.

## The budget

```text
usable seconds = days x render hours per day x 3600 x machines x (1 - reserve)
needed seconds = sum over shots of frames x seconds per frame x full renders (+ encodes)
```

**Full renders is the number most schedules get wrong.** A shot is rarely rendered
once: notes, a lighting fix, a client change. Budget 2 to 3 for hero shots and hold a
reserve of 30 % on top. If the job does not fit, the ceiling in seconds per frame tells
you what each shot may cost; agree the cut before rendering, not on the last night.

## Finding where the time goes

1. Time one representative frame twice in one process. The second is the warm cost;
   the difference is setup.
2. Read the status text. In Blender 5.3.1 a `render_stats` handler receives strings
   such as `Updating Scene BVH | Building`, `Sample 0/32`, `Sample 32/32`, `Finished`
   and `Time: 00:00.62 (Saving: 00:00.18)`. The time before the first `Sample ` string
   is preparation; after `Finished` is compositing and saving.
3. For a per-kernel breakdown pass `-- --cycles-print-stats` after the script
   arguments. It prints scene update times, memory by mesh and image, time by kernel
   (shade surface, intersect closest, shadow, volume) and relative shader and object
   cost. Read the shader and object tables first: one material or one object is often
   most of the frame.
4. Change one thing at a time and re-time the same frame with the same seed.
