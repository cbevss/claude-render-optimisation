# Quality control

## Before committing machine time

- [ ] Final resolution, frame rate, frame range and output format confirmed in writing.
- [ ] Output is an image sequence, to a folder with free space of at least 1.5 x (bytes per sampled frame x frames).
- [ ] At least 6 warm sample frames at final settings, spread across the range; heavy sections sampled separately.
- [ ] Estimate's `planning_seconds` fits the deadline with a reserve of 30 % or more for re-renders.
- [ ] Simulations and geometry caches baked.
- [ ] One full frame of the sample viewed at 100 % by whoever approves the look.
- [ ] 12 consecutive frames viewed in motion for denoiser flicker.

## Any quality-for-speed change

- [ ] Compared with a reference of about 16x the samples on the same frame, not with memory; a noisy reference favours noisy candidates.
- [ ] One change at a time, time and difference recorded.
- [ ] Judged at 100 % and in motion; thin lines, small text, grain, soft shadows and reflections checked.
- [ ] Applied to whole shots only.

## During the render

- [ ] After the first chunk, live estimate within the safety factor of the plan.
- [ ] Every launch in the log exits 0, or its retry does.
- [ ] Nothing else heavy scheduled on the machine.

## Before encoding or handing over

- [ ] `find_bad_frames.py --frames ... --size ... --newer-than shot.blend` exits 0.
- [ ] Every `suspect` frame opened and explained.
- [ ] Frame count equals the edit's duration x frame rate.
- [ ] Manifest kept with the frames, so the look can be reproduced.

Picture defects (black frames, flicker, banding, fireflies) are the job of
`visual-quality-assurance`; this skill checks that the files are complete and present.

## Acceptance thresholds

| Measure | Pass |
|---|---|
| Missing, empty, truncated, corrupt or wrong-sized frames | 0 |
| Actual total against planning figure | at or below it; if above, find why before the next shot |
| Launch overhead share of compute time | 5 % or less |
| Stale frames (older than the scene file) | 0, or each one justified |
