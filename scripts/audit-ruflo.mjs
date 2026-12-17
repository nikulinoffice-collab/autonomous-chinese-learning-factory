// Offline request-shape checks for @claude-flow/cli 3.88.0. No account needed.
import assert from 'node:assert/strict';
import { resolve, join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { readFileSync } from 'node:fs';

if (!process.argv[2]) throw Error('Pass the installed @claude-flow/cli package directory');
const root = resolve(process.argv[2]);
const pkg = JSON.parse(readFileSync(join(root, 'package.json'), 'utf8'));
assert.equal(pkg.name, '@claude-flow/cli');
assert.equal(pkg.version, '3.88.0');
for (const k of Object.keys(process.env)) {
  if (/^(ANTHROPIC|OPENROUTER|OLLAMA|GROQ|GEMINI|RUFLO)_/i.test(k)) delete process.env[k];
}
process.env.RUFLO_PROVIDER = 'openrouter';
process.env.OPENROUTER_API_KEY = 'offline-placeholder';
let requests = [];
let status = 200;
globalThis.fetch = async (url, opts) => {
  requests.push([String(url), JSON.parse(opts.body).model]);
  return Response.json(status === 200
    ? {choices: [{message: {content: 'ok'}}]}
    : {error: {message: 'quota'}}, {status});
};
const file = join(root, 'dist/src/mcp-tools/agent-execute-core.js');
process.on('uncaughtException', e => {console.error(e.message); process.exit(1)});
const { callAnthropicMessages } = await import(pathToFileURL(file));
async function check(base, model, expected, code = 200) {
  requests = [];
  status = code;
  if (base) process.env.OPENROUTER_BASE_URL = base;
  else delete process.env.OPENROUTER_BASE_URL;
  const result = await callAnthropicMessages({model, prompt: 'test', maxTokens: 32});
  assert.deepEqual(requests, [[(base || 'https://openrouter.ai/api') + '/v1/chat/completions', expected]]);
  if (code === 200) assert.equal(result.output, 'ok');
  else assert.equal(result.success, false);
  console.log(code, ...requests[0]);
}
await check('', undefined, 'anthropic/claude-sonnet-4-6');
process.env.OPENROUTER_DEFAULT_MODEL = 'openrouter/free';
await check('', 'haiku', 'anthropic/claude-haiku-4-5');
await check('', undefined, 'openrouter/free');
await check('', 'openrouter/free', 'openrouter/free');
await check('https://api.groq.com/openai', 'openai/gpt-oss-20b', 'openai/gpt-oss-20b');
await check('', 'openrouter/free', 'openrouter/free', 429);
