// Bundle the viewer into one HTML file that opens from disk (no server, no network needed).
import { build } from 'esbuild';
import { readFile, writeFile, stat } from 'node:fs/promises';

const result = await build({
  entryPoints: ['src/main.js'], bundle: true, format: 'iife', minify: true, write: false, target: 'es2022', legalComments: 'inline',
});
const script = result.outputFiles[0].text.replace(/<\/script/gi, '<\\/script');
const model = (await readFile('../out/k2_web.glb')).toString('base64');
const strip = (await readFile('../out/web_strip.json', 'utf8')).replace(/</g, '\\u003c');
const template = await readFile('src/template.html', 'utf8');
const html = template.replace('__MODEL__', () => model).replace('__STRIP__', () => strip).replace('__SCRIPT__', () => script);
await writeFile('../docs/index.html', html);
console.log('WROTE docs/index.html', ((await stat('../docs/index.html')).size / 1e6).toFixed(2), 'MB, script', (script.length / 1e3).toFixed(0), 'kB');
