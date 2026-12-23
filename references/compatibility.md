# Compatibility

Statuses: `Tested` (run for this skill, version given), `Documented, not tested`,
`Conceptual`.

| Item | Status | Notes |
|---|---|---|
| Blender 5.3.1, Cycles CPU, Windows 11 | Tested | rendering, resume, hard kill, manifest refusal, persistent data, trade-off renders |
| Blender 5.3.1 Overwrite-off with damaged files | Tested | zero-byte and cut-off files were skipped, not re-rendered |
| `--cycles-device CPU` and `--cycles-print-stats` alongside the renderer's own arguments | Tested | Blender 5.3.1 |
| Cycles on OptiX, CUDA, HIP, oneAPI, Metal | Documented, not tested | select with `-- --cycles-device`; timings will differ entirely |
| Blender 4.2 LTS to 4.5 | Documented, not tested | `render_sequence.py` sets `media_type` only where it exists (5.0 and later); `render_stats` text may differ |
| Workbench, EEVEE with the renderer | Conceptual | only Cycles was run; sampling overrides refuse other engines |
| Python 3.13 (scripts and tests) | Tested | 3.10 or newer is expected, not run |
| PNG, OpenEXR (ZIP, DWAA, PIZ, single and multilayer), JPEG checks | Tested | on files written by Blender 5.3.1, cut at several points |
| Tiled, mipmapped or deep EXR | Conceptual | tiled single-level follows the file layout document; others report `unverified` |
| FFmpeg 9.1 with libx264, libx265, libsvtav1 | Tested | encode benchmark |
| Hardware encoders (NVENC, VideoToolbox) | Documented, not tested | |
| Remotion 4.0.551, Node.js 26, Chrome headless | Tested | concurrency 1 and 2 only |
| Remotion Lambda, concurrency above 2 | Documented, not tested | |
| `run_chunks.py --workers` above 1, `--stall-seconds` | Tested | with a stand-in renderer only, Python 3.13; the same goes for `--start-timeout` and Ctrl+C |
| The same against real parallel or hung Blender processes | Conceptual | not run |
| Linux, macOS | Documented, not tested | the CI workflow runs the tests that need no Blender on Ubuntu |
| Several machines sharing a folder | Documented, not tested | Blender manual method |
