// Actual loopback WebSocket tests using the frontend controller and mock model.
const { test, before, after } = require('node:test');
const assert = require('node:assert/strict');
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const { createRequire } = require('node:module');
const root = path.resolve(__dirname, '..');
const appRequire = createRequire(path.join(root, 'front-end-template-1-master/package.json'));
const { io } = appRequire('socket.io-client');
let ChatClient, child, url;
const clients = [];
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
async function waitFor(check, timeout = 5000) {
  const deadline = Date.now() + timeout;
  while (!check()) {
    if (Date.now() > deadline) throw new Error('Timed out waiting for protocol state');
    await sleep(10);
  }
}
function memory() {
  const data = new Map(); return { getItem: key => data.get(key) || null, setItem: (key, value) => data.set(key, value) };
}
async function connect(storage = memory()) {
  const client = new ChatClient({ storage, socketFactory: () => io(url, {
    autoConnect: false, forceNew: true, transports: ['websocket'], retries: 0, reconnection: false,
  }) });
  clients.push(client); client.connect(); await waitFor(() => client.ready()); return client;
}
function current(client) { return client.conversation(client.state.currentConversationId); }

before(async () => {
  const source = fs.readFileSync(path.join(root, 'front-end-template-1-master/src/utils/aiChatClient.js'), 'utf8');
  ({ ChatClient } = await import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}`));
  child = spawn('python', ['-u', 'tests/ai_chat_mock_server.py'], { cwd: root, stdio: ['ignore', 'pipe', 'pipe'] });
  child.stderr.on('data', () => {}); // No external model diagnostics; test failure reports the startup reason.
  url = await new Promise((resolve, reject) => {
    let output = '', errors = '';
    const timer = setTimeout(() => reject(new Error('Mock server startup timed out: ' + errors.slice(-1500))), 20000);
    child.stderr.on('data', chunk => { errors += chunk.toString(); });
    child.once('error', error => { clearTimeout(timer); reject(error); });
    child.once('exit', code => { clearTimeout(timer); reject(new Error(`Mock server exited ${code}: ${errors.slice(-1500)}`)); });
    child.stdout.on('data', chunk => {
      output += chunk.toString(); const match = output.match(/AI_CHAT_TEST_READY:(\{[^\r\n]+\})/);
      if (match) { clearTimeout(timer); resolve(`http://127.0.0.1:${JSON.parse(match[1]).port}/ws/chat`); }
    });
  });
});
after(async () => {
  clients.forEach(client => client.dispose());
  if (child && child.exitCode === null) {
    const stopped = new Promise(resolve => child.once('exit', resolve)); child.kill(); await stopped;
  }
});

test('frontend completes real WebSocket handshake, receives reply, and sends completed history', async () => {
  const client = await connect(), c = current(client);
  assert.equal(client.socket.io.engine.transport.name, 'websocket');
  assert.equal(client.send(c.id, '第一轮问题'), true);
  await waitFor(() => c.messages.length === 2);
  assert.equal(c.messages[1].content, '模拟回复：第一轮问题');
  client.send(c.id, '[inspect]追问'); await waitFor(() => c.messages.length === 4);
  const input = JSON.parse(c.messages[3].content);
  assert.equal(input[0].role, 'system'); assert.equal(input.length, 4);
  assert.equal(input[1].content, '第一轮问题'); assert.equal(input[2].content, '模拟回复：第一轮问题');
  client.dispose();
});

test('concurrent A/B replies from the actual backend stay in their original conversations', async () => {
  const client = await connect(), a = current(client);
  client.send(a.id, '[slow]A 的问题'); const bId = client.createConversation();
  const b = current(client); client.send(bId, 'B 的问题');
  await waitFor(() => b.messages.length === 2); assert.equal(a.messages.length, 1);
  await waitFor(() => a.messages.length === 2);
  assert.equal(a.messages[1].content, '模拟回复：[slow]A 的问题');
  assert.equal(b.messages[1].content, '模拟回复：B 的问题'); client.dispose();
});

test('real failure and manual retry keep one question and create a successful pair', async () => {
  const client = await connect(), c = current(client);
  client.send(c.id, '[fail-once]重试演示'); await waitFor(() => c.messages[0].status === 'failed');
  const originalId = c.messages[0].requestId;
  assert.equal(client.retry(c.id, c.messages[0].id), true);
  await waitFor(() => c.messages.length === 2);
  assert.notEqual(c.messages[0].requestId, originalId); assert.equal(c.messages[0].status, 'succeeded');
  assert.equal(c.messages.filter(m => m.role === 'user').length, 1); client.dispose();
});

test('cancel reaches the real backend and suppresses a late model result', async () => {
  const client = await connect(), c = current(client); let accepted = false;
  client.socket.on('response', data => { if (data.type === 'accepted') accepted = true; });
  client.send(c.id, '[slow]取消演示'); await waitFor(() => accepted);
  client.cancel(c.id); await waitFor(() => c.messages[0].backendSettled);
  await sleep(450); assert.equal(c.messages[0].status, 'cancelled'); assert.equal(c.messages.length, 1); client.dispose();
});

test('deletion is acknowledged over WebSocket and late computation never revives the conversation', async () => {
  const client = await connect(), c = current(client); let accepted = false;
  client.socket.on('response', data => { if (data.type === 'accepted') accepted = true; });
  client.send(c.id, '[slow]删除演示'); await waitFor(() => accepted);
  client.deleteConversation(c.id); await waitFor(() => client.deletions.size === 0);
  await sleep(450); assert.equal(client.conversation(c.id), undefined); assert.equal(current(client).messages.length, 0); client.dispose();
});

test('browser-storage reload restores context on a completely new backend connection', async () => {
  const storage = memory(), first = await connect(storage), c = current(first);
  first.send(c.id, '保留的历史问题'); await waitFor(() => c.messages.length === 2); first.dispose();
  const second = await connect(storage), restored = current(second);
  assert.equal(restored.id, c.id); second.send(restored.id, '[inspect]恢复历史');
  await waitFor(() => restored.messages.length === 4);
  const input = JSON.parse(restored.messages[3].content);
  assert.equal(input[1].content, '保留的历史问题'); assert.equal(input.length, 4); second.dispose();
});
