// Time `remotion render` at several concurrency values and image formats.
//   node measure.mjs --concurrency 1,2 --runs 2 --out results.json
// Set CHROME to a Chrome or Edge executable to use it instead of downloading a browser.
import {spawnSync} from 'node:child_process';
import {mkdtempSync, rmSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {parseArgs} from 'node:util';

const {values} = parseArgs({
  options: {
    concurrency: {type: 'string', default: '1,2'},
    runs: {type: 'string', default: '2'},
    out: {type: 'string', default: 'results.json'},
  },
});
const scratch = mkdtempSync(join(tmpdir(), 'remotion-measure-'));
const cli = join('node_modules', '@remotion', 'cli', 'remotion-cli.js');
const browser = process.env.CHROME
  ? [`--browser-executable=${process.env.CHROME}`, '--chrome-mode=chrome-for-testing']
  : [];

function run(args) {
  const start = performance.now();
  const done = spawnSync(process.execPath, [cli, ...args, ...browser, '--log=error'], {
    encoding: 'utf8',
    windowsHide: true,
  });
  if (done.status !== 0) {
    console.error(done.stdout, done.stderr);
    process.exit(1);
  }
  return (performance.now() - start) / 1000;
}

run(['bundle', 'src/index.jsx', `--out-dir=${join(scratch, 'bundle')}`]);
const rows = [];
const counts = values.concurrency.split(',').map(Number);
const base = {composition: 'EndCard', image: 'jpeg', preset: 'medium'};
const variants = [
  ...counts.map((concurrency) => ({...base, concurrency})),
  {...base, concurrency: 1, image: 'png'},
  {...base, concurrency: 1, preset: 'veryfast'},
  ...counts.map((concurrency) => ({...base, composition: 'Computed', concurrency})),
];
for (const v of variants) {
  const times = [];
  for (let i = 0; i < Number(values.runs); i++) {
    times.push(
      run(['render', join(scratch, 'bundle'), v.composition, join(scratch, 'out.mp4'), `--concurrency=${v.concurrency}`,
        `--image-format=${v.image}`, `--x264-preset=${v.preset}`]),
    );
  }
  rows.push({...v, seconds: Math.round(Math.min(...times) * 100) / 100});
  console.log(rows.at(-1));
}
rmSync(scratch, {recursive: true, force: true});
writeFileSync(values.out, `${JSON.stringify({remotion: '4.0.551', frames: 120, size: '640x360', rows}, null, 2)}\n`);
