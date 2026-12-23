# Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| Estimate was far too low | sampled one frame, or the first frame only; heavy section not sampled | sample 6 to 10 warm frames across the range; add a separate sample for heavy sections |
| Estimate was low by a steady percentage | machine busier or throttling during the real run | re-estimate from the live log; raise `--safety`; stop competing work |
| First frame of each chunk much slower | kernel load, BVH build, texture load | longer chunks; persistent data; texture cache |
| GPU's very first render takes minutes | render kernels being compiled or loaded for the first time (Blender's own status says it may take a few minutes) | render one throwaway frame after installing or updating, before timing |
| `refusing to resume: cycles differ` | settings changed since the folder was started | render to a new folder; override only if the change cannot alter pixels |
| `refusing to resume: blend differ` | the file was saved again | decide whether the edit changes the picture; if it does, new folder |
| `output format FFMPEG is not a still image` | the file is set to render video | pass `--format PNG` or `--format OPEN_EXR`, encode afterwards |
| `was saved again after these frames were started` | `run_chunks.py` compared the file with the folder's manifest | as above; add `-- --accept-settings-change` only for edits that cannot alter pixels |
| Launch hangs while loading the file | add-on, network path or damaged asset; the stall limit starts only once the file has loaded | `--start-timeout` above the longest load time |
| Command exits 0 although Python raised | missing `--python-exit-code 1` | add it before `--python`; `run_chunks.py` does |
| Arguments seem ignored | Blender runs arguments in order | put `-b file.blend` first, script arguments after `--`; with `-a` or `-f`, put them last |
| `-t` or `--cycles-device` ignored | placed after `-a`, or device flag before `--` | settings before the action; `--cycles-device` goes after `--` |
| Frames skipped on rerun but broken | Blender's own Overwrite-off skips any existing file | run `find_bad_frames.py`, delete or re-render what it lists |
| Chunk killed as stalled although working | `--stall-seconds` below the slowest frame | raise it to four times the slowest sampled frame |
| Memory climbs over a long run | accumulation in a long process or a leak | shorter chunks (lower `--max-chunk-seconds`) |
| Out of memory on large frames | passes and textures | smaller tile size, texture cache, Simplify texture size limit, fewer passes |
| Simulation looks different after resume | unbaked simulation evaluated from the wrong start | bake to disk before chunked rendering |
| Visible noise change at a chunk boundary | settings, device or version differ between workers | same build and settings everywhere; re-render the whole shot |
| Boiling texture in flat areas | denoiser is not temporally stable | more samples or lower threshold; review in motion |
| Remotion higher concurrency is slower | tabs contend for CPU and memory, heavy GPU effects without a GPU | benchmark and use the fastest value; pre-render effects |
| `find_bad_frames` lists EXR as `unverified` | tiled mipmap, deep data or unknown compression | open in the compositor to check |
