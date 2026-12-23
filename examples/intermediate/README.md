# Intermediate: chunked render with a real kill and resume

Demonstrates a 48-frame shot in three chunks, a hard kill of Blender part way through,
and the supervisor finishing the job without re-rendering finished frames.

From the repository root:

```bash
blender -b -t 4 --python-exit-code 1 --python examples/demo_scene.py -- --out out/demo.blend
python examples/intermediate/kill_and_resume.py --blend out/demo.blend --output out/resumed --threads 4
python scripts/find_bad_frames.py out/resumed --frames 1-48 --size 480x270
```

`--blender` or the `BLENDER` variable names the executable if `blender` is not on PATH.
The script kills only the process whose id its own render wrote to the pid file.

Result of the run recorded here (Blender 5.3.1, Windows 11):

| Launch | Frames asked | Exit code | What happened |
|---|---|---:|---|
| chunk 0 | 1-16 | 0 | completed |
| chunk 1 | 17-32 | 15 | killed after frame 21 |
| chunk 1 retry | 22-32 | 0 | only the unfinished frames |
| chunk 2 | 33-48 | 0 | completed |

48 frame records for 48 distinct frames, none rendered twice;
`find_bad_frames.py` reported 48 of 48 good; all 48 PNGs were pixel-identical to a
separate uninterrupted render of the same file. Wall times are not quoted because the
launches queued behind other Blender jobs on the machine.

Status: Tested on Windows. On Linux and macOS the same signal call sends SIGTERM rather
than ending the process outright; documented, not tested.
