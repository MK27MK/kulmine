// node browser.mjs URL EXPRESSION: opens the page in Chrome and prints the JSON of the expression's result.
import { spawn } from 'node:child_process';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const [url, expression] = process.argv.slice(2);
const profile = mkdtempSync(join(tmpdir(), 'chrome-'));
const chrome = spawn('google-chrome', ['--headless=new', '--no-sandbox', '--disable-gpu', '--no-proxy-server', '--remote-debugging-port=0', `--user-data-dir=${profile}`, 'about:blank'], { stdio: ['ignore', 'ignore', 'pipe'] });
const quit = (status) => {
  chrome.kill('SIGKILL');
  try { rmSync(profile, { recursive: true, force: true }); } catch {}
  process.exit(status);
};
setTimeout(() => { console.error('the browser took too long'); quit(1); }, 25_000);

const address = await new Promise((resolve) => {
  let log = '';
  chrome.stderr.on('data', (text) => {
    log += text;
    const found = log.match(/ws:\/\/([^/\s]+)\//);
    if (found) resolve(found[1]);
  });
});
const target = (await (await fetch(`http://${address}/json`)).json()).find(({ type }) => type === 'page');
const socket = new WebSocket(target.webSocketDebuggerUrl);
await new Promise((resolve) => { socket.onopen = resolve; });
let lastId = 0;
const answers = new Map();
const events = new Map();
socket.onmessage = ({ data }) => {
  const message = JSON.parse(data);
  answers.get(message.id)?.(message.result);
  events.get(message.method)?.();
};
const call = (method, params = {}) => new Promise((resolve) => {
  answers.set(++lastId, resolve);
  socket.send(JSON.stringify({ id: lastId, method, params }));
});
await call('Page.enable');
const isLoaded = new Promise((resolve) => { events.set('Page.loadEventFired', resolve); });
await call('Page.navigate', { url });
await isLoaded;
const evaluated = await call('Runtime.evaluate', { expression: `(async () => { ${expression} })()`, awaitPromise: true, returnByValue: true });
if (evaluated.exceptionDetails) {
  console.error(JSON.stringify(evaluated.exceptionDetails));
  quit(1);
}
console.log(JSON.stringify(evaluated.result.value ?? null));
quit(0);
