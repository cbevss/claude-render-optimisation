# Sources

| Source | URL | Version or date of the source | Used for | Checked |
|---|---|---|---|---|
| Blender Manual: Cycles performance | https://docs.blender.org/manual/en/latest/render/cycles/render_settings/performance.html | latest (5.x) | threads, tiles, texture cache, persistent data | 2026-12-22 |
| Blender Manual: Cycles sampling | https://docs.blender.org/manual/en/latest/render/cycles/render_settings/sampling.html | latest (5.x) | noise threshold, time limit, denoisers, animated seed | 2026-12-22 |
| Blender Manual: reducing noise | https://docs.blender.org/manual/en/latest/render/cycles/optimizations/reducing_noise.html | latest (5.x) | bounces and noise | 2026-12-22 |
| Blender Manual: light paths | https://docs.blender.org/manual/en/latest/render/cycles/render_settings/light_paths.html | latest (5.x) | bounce settings | 2026-12-22 |
| Blender Manual: Simplify | https://docs.blender.org/manual/en/latest/render/cycles/render_settings/simplify.html | latest (5.x) | texture limit, culling | 2026-12-22 |
| Blender Manual: output properties | https://docs.blender.org/manual/en/latest/render/output/properties/output.html | latest (5.x) | overwrite, placeholders, frame numbering | 2026-12-22 |
| Blender Manual: command line rendering | https://docs.blender.org/manual/en/latest/advanced/command_line/render.html | latest (5.x) | argument order, Cycles options | 2026-12-22 |
| Blender Manual: command line arguments | https://docs.blender.org/manual/en/latest/advanced/command_line/arguments.html | latest (5.x) | flags including --python-exit-code and --cycles-device | 2026-12-22 |
| Blender Python API: RenderSettings | https://docs.blender.org/api/current/bpy.types.RenderSettings.html | current (5.x) | persistent data, overwrite, placeholder, percentage | 2026-12-22 |
| Blender Python API: application handlers | https://docs.blender.org/api/current/bpy.app.handlers.html | current (5.x) | render handlers | 2026-12-22 |
| OpenEXR file layout | https://openexr.com/en/latest/OpenEXRFileLayout.html | latest | header, offset tables, chunk layout | 2026-12-22 |
| OpenEXRCore compression.c | https://raw.githubusercontent.com/AcademySoftwareFoundation/openexr/main/src/lib/OpenEXRCore/compression.c | main branch | scan lines per chunk | 2026-12-22 |
| OpenEXRCore openexr_attr.h | https://raw.githubusercontent.com/AcademySoftwareFoundation/openexr/main/src/lib/OpenEXRCore/openexr_attr.h | main branch | compression codes | 2026-12-22 |
| PNG specification, third edition | https://www.w3.org/TR/png-3/ | W3C | chunk layout, CRC, IEND | 2026-12-22 |
| ITU-T T.81 (JPEG) | https://www.w3.org/Graphics/JPEG/itu-t81.pdf | 1992 | markers | 2026-12-22 |
| Open Image Denoise documentation | https://www.openimagedenoise.org/documentation.html | current | temporal stability, quality modes, auxiliary passes | 2026-12-22 |
| Remotion: performance | https://www.remotion.dev/docs/performance | 4.0 | concurrency, image format, GPU effects | 2026-12-22 |
| Remotion: render command | https://www.remotion.dev/docs/cli/render | 4.0 | render flags and defaults | 2026-12-22 |
| Remotion: benchmark command | https://www.remotion.dev/docs/cli/benchmark | 4.0 | benchmark flags | 2026-12-22 |
| Remotion: concurrency | https://www.remotion.dev/docs/terminology/concurrency | 4.0 | meaning of concurrency | 2026-12-22 |
| Remotion: renderMedia | https://www.remotion.dev/docs/renderer/render-media | 4.0 | default concurrency | 2026-12-22 |
| Remotion: GL options | https://www.remotion.dev/docs/gl-options | 4.0 | renderer backends, angle memory leak | 2026-12-22 |
| Flamenco | https://flamenco.blender.org/ | version 3 | render manager for several machines | 2026-12-22 |
| Remotion: hardware acceleration | https://www.remotion.dev/docs/hardware-acceleration | 4.0 | encoder acceleration | 2026-12-22 |
| Remotion: licence | https://www.remotion.dev/docs/license/faq | read 2026-12 | free licence eligibility | 2026-12-22 |
| FFmpeg wiki: H.264 encoding | https://trac.ffmpeg.org/wiki/Encode/H.264 | wiki | x264 presets and CRF | 2026-12-22 |
| FFmpeg wiki: AV1 encoding | https://trac.ffmpeg.org/wiki/Encode/AV1 | wiki | SVT-AV1 preset range | 2026-12-22 |
| x265 documentation: presets | https://x265.readthedocs.io/en/stable/presets.html | stable | x265 presets | 2026-12-22 |
| FFmpeg tool documentation | https://ffmpeg.org/ffmpeg.html | current | benchmark and command options | 2026-12-22 |

The estimator's interval is the standard finite-population form of the t interval, stated in `fundamentals.md`; its use on systematic samples is an approximation and is labelled as one there.
The Blender `render_stats` status strings, the behaviour of Overwrite-off on damaged files and all timings were observed by running Blender 5.3.1.
