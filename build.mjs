// Compiles Tailwind v4, then inlines CSS, JS and logos into one deployable file.
import { execSync } from 'node:child_process';
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';

mkdirSync('dist', { recursive: true });
execSync('npx @tailwindcss/cli -i src/styles.css -o dist/app.css --minify', { stdio: 'inherit' });

const read = (p) => readFileSync(p, 'utf8');
const dataUri = (p, mime = 'image/png') => `data:${mime};base64,` + readFileSync(p).toString('base64');

const html = read('src/index.html')
  .replace('<!-- build:css -->', () => `<style>${read('dist/app.css')}</style>`)
  .replace('<!-- build:js -->', () => `<script>\n${read('src/staff.js') + read('src/app.js')}</script>`)
  // Each logo file is embedded once; app.js assigns it to every <img data-logo>.
  .replace('__LOGO_LIGHT_TEXT__', () => dataUri('assets/9one-logo.png'))
  .replace('__LOGO_DARK_TEXT__', () => dataUri('assets/9one-logo-dark.png'))
  .replace('__FAVICON_WEBP__', () => dataUri('assets/favicon-128.webp', 'image/webp'))
  .replace('__FAVICON_PNG__', () => dataUri('assets/favicon.png'));

writeFileSync('dist/9one-cafe.html', html);
console.log('dist/9one-cafe.html', (html.length / 1024).toFixed(0) + ' KB');
