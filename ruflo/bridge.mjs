// Use Ruflo's actual MCP handlers, but hand model I/O to the parent over pipes.
import { createInterface } from 'node:readline';
import { pathToFileURL } from 'node:url';
import { join } from 'node:path';
import { readFileSync } from 'node:fs';

const root = process.argv[2];
const pkg = JSON.parse(readFileSync(join(root, 'package.json')));
if (pkg.name !== '@claude-flow/cli' || pkg.version !== '3.88.0') process.exit(2);
const lines = createInterface({input: process.stdin})[Symbol.asyncIterator]();
const send = data => process.stdout.write('ACL ' + JSON.stringify(data) + '\n');
async function receive() {
  const next = await lines.next();
  if (next.done) process.exit(0);
  return JSON.parse(next.value);
}
process.env.RUFLO_PROVIDER = 'openrouter';
process.env.OPENROUTER_BASE_URL = 'https://gateway.invalid';
process.env.OPENROUTER_API_KEY = 'pipe-only';
let active = null;
globalThis.fetch = async (url, opts) => {
  if (!active || String(url) !== 'https://gateway.invalid/v1/chat/completions')
    throw Error('unapproved endpoint');
  const body = JSON.parse(opts.body);
  if (body.model !== active.model || active.called) throw Error('unapproved model or retry');
  active.called = true;
  send({type: 'request', body});
  const reply = await receive();
  return Response.json(reply.ok ? {model: body.model,
    choices: [{message: {content: reply.text}, finish_reason: 'stop'}]} :
    {error: {message: 'denied'}}, {status: reply.ok ? 200 : 403});
};
const load = name => import(pathToFileURL(join(root, 'dist/src/mcp-tools', name + '-tools.js')));
const {agentTools} = await load('agent');
const {swarmTools} = await load('swarm');
const invoke = async (name, args) => {
  const tool = [...swarmTools, ...agentTools].find(t => t.name === name);
  const result = await tool.handler(args);
  if (!result.success) throw Error(name);
  return result;
};
try {
  const registry = await receive();
  const size = Object.keys(registry).length;
  if (![3,21].includes(size)) throw Error('roles');
  const {swarmId} = await invoke('swarm_init', {topology:'hierarchical', maxAgents:size, strategy:'specialized'});
  const agents = new Map();
  for (const [name, {model, instructions}] of Object.entries(registry)) {
    const {agentId} = await invoke('agent_spawn', {agentType:'researcher', name, model, swarmId, domain:name, config:{instructions}});
    agents.set(name, {agentId, model});
  }
  if (agents.size !== size || new Set([...agents.values()].map(a => a.agentId)).size !== size) throw Error('roles');
  send({type:'ready', size});
  for (;;) {
    const {role, prompt, limit} = await receive();
    if (!role) process.exit(0);
    active = agents.get(role);
    if (active.model === 'python') throw Error('local role');
    active.called = false;
    const result = await invoke('agent_execute', {agentId:active.agentId, prompt, maxTokens:limit, temperature:0.1});
    if (!active.called) throw Error('missing call');
    send({type:'result', text:result.output});
  }
} catch (e) {
  send({type:'failed', stage:['agent_spawn','agent_execute','swarm_init'].includes(e.message) ? e.message : 'bridge'});
  process.exit(1);
}
