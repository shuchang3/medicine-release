// Run: node --test tests/test_ai_chat_client.cjs (no additional dependencies).
const { test, before } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { createRequire } = require('node:module');
const root = path.resolve(__dirname, '..');
const frontend = path.join(root, 'front-end-template-1-master');
const appRequire = createRequire(path.join(frontend, 'package.json'));
let api, markdown;

class Storage {
  constructor(values = {}) { this.values = { ...values }; }
  getItem(key) { return this.values[key] ?? null; }
  setItem(key, value) { this.values[key] = value; }
}
class Clock {
  constructor() { this.now = Date.parse('2026-12-08T06:00:00Z'); this.jobs = new Map(); this.id = 0; }
  set = (callback, delay) => { const id = ++this.id; this.jobs.set(id, { at: this.now + delay, callback }); return id; };
  clear = id => this.jobs.delete(id);
  tick(delay) {
    const target = this.now + delay;
    while (true) {
      const next = [...this.jobs.entries()].filter(([, job]) => job.at <= target).sort((a, b) => a[1].at - b[1].at)[0];
      if (!next) break;
      this.now = next[1].at; this.jobs.delete(next[0]); next[1].callback();
    }
    this.now = target;
  }
}
class Socket {
  constructor(id) { this.id = id; this.connected = false; this.handlers = new Map(); this.sent = []; this.disconnects = 0; }
  on(event, fn) { if (!this.handlers.has(event)) this.handlers.set(event, new Set()); this.handlers.get(event).add(fn); return this; }
  off(event, fn) { this.handlers.get(event)?.delete(fn); return this; }
  connect() { this.connected = true; this.server('connect'); }
  disconnect() { this.connected = false; this.disconnects += 1; this.server('disconnect'); }
  server(event, data) { for (const fn of [...(this.handlers.get(event) || [])]) fn(data); }
  emit(event, data) { this.sent.push({ event, data: JSON.parse(JSON.stringify(data)) }); }
  get volatile() { return { emit: (event, data) => { this.sent.push({ event, data: JSON.parse(JSON.stringify(data)) }); } }; }
}

function harness(storage = new Storage(), options = {}) {
  const clock = new Clock(), sockets = [], snapshots = [];
  let counter = 0;
  const client = new api.ChatClient({ storage, now: () => clock.now, makeId: prefix => `${prefix}_${++counter}`,
    setTimer: clock.set, clearTimer: clock.clear, onChange: state => snapshots.push(state),
    socketFactory: () => { const socket = new Socket(`socket_${sockets.length + 1}`); sockets.push(socket); return socket; }, ...options });
  const h = { client, clock, sockets, snapshots, storage,
    get socket() { return sockets[sockets.length - 1]; },
    get id() { return client.state.currentConversationId; },
    get conversation() { return client.conversation(client.state.currentConversationId); },
    open(modelReady = true) {
      client.connect(); this.socket.server('connected', { protocol_version: 1, status: 'connected', model_ready: modelReady }); return this;
    },
    packets(event = 'message') { return this.socket.sent.filter(packet => packet.event === event).map(packet => packet.data); },
    answer(request, extra = {}) {
      this.socket.server('response', { protocol_version: 1, type: 'response', conversation_id: request.conversation_id,
        request_id: request.request_id, content: '模拟答复', timestamp: '2026-12-08T06:00:01Z', ...extra });
    },
    fail(request, extra = {}) {
      this.answer(request, { type: 'error', code: 'MODEL_UNAVAILABLE', message: '稍后重试', retryable: true, affects_request: true, ...extra });
    }
  };
  return h;
}

function loadCommonJS(file, overrides = {}) {
  const babel = appRequire('@babel/core');
  const source = fs.readFileSync(file, 'utf8');
  const code = babel.transformSync(source, { babelrc: false, configFile: false,
    plugins: [appRequire.resolve('@babel/plugin-transform-modules-commonjs')] }).code;
  const module = { exports: {} };
  new Function('require', 'module', 'exports', code)(name => overrides[name] || appRequire(name), module, module.exports);
  return module.exports;
}

before(async () => {
  const source = fs.readFileSync(path.join(frontend, 'src/utils/aiChatClient.js'), 'utf8');
  api = await import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}`);
  markdown = loadCommonJS(path.join(frontend, 'src/utils/aiChatMarkdown.js'));
});

test('one socket, protocol handshake and object payload with full identifiers', () => {
  const h = harness().open();
  assert.equal(h.sockets.length, 1); assert.equal(h.client.ready(), true);
  assert.equal(h.client.send(h.id, '  问题  '), true);
  const packet = h.packets()[0];
  assert.equal(packet.protocol_version, 1); assert.equal(packet.content, '问题'); assert.deepEqual(packet.history, []);
  assert.equal(packet.conversation_id, h.id); assert.match(packet.request_id, /^req_/);
  assert.equal(h.client.hasPending(h.id), true);
  h.answer(packet); assert.equal(h.client.hasPending(h.id), false);
  assert.equal(h.conversation.messages.length, 2);
  h.client.dispose(); assert.equal(h.clock.jobs.size, 0);
});

test('accepted and nonterminal errors never end an active request', () => {
  const h = harness().open(); h.client.send(h.id, '问题'); const request = h.packets()[0];
  h.answer(request, { type: 'accepted' }); assert.equal(h.client.hasPending(h.id), true);
  h.fail(request, { affects_request: false, code: 'REQUEST_CONFLICT' });
  assert.equal(h.client.hasPending(h.id), true);
  h.answer(request); assert.equal(h.conversation.messages.length, 2);
  h.answer(request); assert.equal(h.conversation.messages.length, 2);
});

test('A and B can wait independently and replies always enter their source conversation', () => {
  const h = harness().open(), a = h.id;
  h.client.send(a, 'A 的问题'); const first = h.packets()[0];
  const b = h.client.createConversation(); h.client.send(b, 'B 的问题'); const second = h.packets()[1];
  h.answer(first, { content: 'A 的回答' });
  assert.equal(h.client.conversation(a).messages[1].content, 'A 的回答');
  assert.equal(h.client.conversation(b).messages.length, 1); assert.equal(h.client.hasPending(b), true);
  h.answer(second, { content: 'B 的回答' });
  assert.equal(h.client.conversation(b).messages[1].content, 'B 的回答');
  h.client.switchConversation(a); h.client.send(a, '继续 A');
  assert.deepEqual(h.packets()[2].history, [{ role: 'user', content: 'A 的问题' }, { role: 'assistant', content: 'A 的回答' }]);
});

test('same conversation cannot double submit and empty/unicode oversized questions are rejected', () => {
  const h = harness().open();
  for (const value of ['', '  ', '😀'.repeat(4001)]) assert.equal(h.client.send(h.id, value), false);
  assert.equal(h.packets().length, 0);
  assert.equal(h.client.send(h.id, '😀'.repeat(4000)), true);
  assert.equal(h.client.send(h.id, '重复'), false); assert.equal(h.packets().length, 1);
});

test('failed question retries with a new request ID and no duplicate user message', () => {
  const h = harness().open(); h.client.send(h.id, '问题'); const first = h.packets()[0];
  h.fail(first); const user = h.conversation.messages[0];
  assert.equal(user.status, 'failed'); assert.equal(h.client.send(h.id, '新问题'), false);
  assert.equal(h.client.retry(h.id, user.id), true); const second = h.packets()[1];
  assert.notEqual(second.request_id, first.request_id); assert.equal(second.content, first.content);
  assert.deepEqual(second.history, []); assert.equal(h.conversation.messages.length, 1);
  h.answer(first); assert.equal(h.client.hasPending(h.id), true);
  h.answer(second); assert.equal(h.conversation.messages.length, 2);
});

test('nonretryable model errors require abandoning before another question', () => {
  const h = harness().open(); h.client.send(h.id, '问题');
  h.fail(h.packets()[0], { code: 'MODEL_AUTH_ERROR', retryable: false });
  const m = h.conversation.messages[0]; assert.equal(h.client.retry(h.id, m.id), false);
  h.client.abandon(h.id, m.id); assert.equal(h.client.send(h.id, '新问题'), true);
  assert.deepEqual(h.packets()[1].history, []);
});

test('75 second local deadline sends cancellation and ignores a late success', () => {
  const h = harness().open(); h.client.send(h.id, '问题'); const packet = h.packets()[0];
  h.clock.tick(75000); const m = h.conversation.messages[0];
  assert.equal(m.status, 'timed_out'); assert.equal(h.client.hasPending(h.id), false);
  assert.equal(h.packets('cancel_request').length, 1); assert.equal(h.client.awaitingConfirmation(h.id), true);
  h.answer(packet); assert.equal(m.status, 'timed_out'); assert.equal(m.backendSettled, true);
  assert.equal(h.conversation.messages.length, 1); assert.equal(h.client.awaitingConfirmation(h.id), false);
});

test('retry intention waits for cancellation confirmation before a new model attempt', () => {
  const h = harness().open(); h.client.send(h.id, '问题'); const packet = h.packets()[0];
  h.clock.tick(75000); const user = h.conversation.messages[0];
  assert.equal(h.client.retry(h.id, user.id), true); assert.equal(h.packets().length, 1);
  h.answer(packet, { type: 'cancelled' }); assert.equal(h.packets().length, 2);
  assert.equal(h.conversation.messages.length, 1); assert.equal(user.status, 'pending');
  assert.notEqual(user.requestId, packet.request_id);
});

test('missing cancellation confirmation after 15 seconds requires reconnection and manual retry', () => {
  const h = harness().open(); h.client.send(h.id, '问题'); h.clock.tick(75000);
  const user = h.conversation.messages[0]; h.client.retry(h.id, user.id); h.clock.tick(15000);
  assert.equal(user.confirmationFailed, true); assert.equal(h.packets().length, 1);
  assert.equal(h.client.retry(h.id, user.id), false);
  h.open(); assert.equal(h.packets().length, 0); assert.equal(user.backendSettled, true);
  assert.equal(h.client.retry(h.id, user.id), true); assert.equal(h.packets().length, 1);
});

test('abandoning a cancelled question does not permit overlap until acknowledgement', () => {
  const h = harness().open(); h.client.send(h.id, '问题'); const packet = h.packets()[0];
  h.client.cancel(h.id); const m = h.conversation.messages[0];
  assert.equal(m.status, 'cancelled'); h.client.abandon(h.id, m.id);
  assert.equal(h.client.send(h.id, '新问题'), false);
  h.answer(packet, { type: 'cancelled' }); assert.equal(m.status, 'abandoned');
  assert.equal(h.client.send(h.id, '新问题'), true); assert.deepEqual(h.packets()[1].history, []);
});

test('disconnect restores input, clears timers and never resends a question on reconnect', () => {
  const h = harness().open(); h.client.send(h.id, '问题'); const old = h.packets()[0];
  h.socket.connected = false; h.socket.server('disconnect');
  const user = h.conversation.messages[0]; assert.equal(user.status, 'interrupted');
  assert.equal(h.clock.jobs.size, 0); h.open(); assert.equal(h.packets().length, 0);
  h.answer(old); assert.equal(user.status, 'interrupted'); assert.equal(h.conversation.messages.length, 1);
  h.client.retry(h.id, user.id); assert.equal(h.packets().length, 1);
});

test('callbacks captured from a replaced socket cannot modify the new connection', () => {
  const h = harness().open(); const callback = [...h.socket.handlers.get('response')][0]; const oldSocket = h.socket;
  h.open(); h.client.send(h.id, '新请求'); const request = h.packets()[0];
  callback({ protocol_version: 1, type: 'response', conversation_id: h.id, request_id: request.request_id, content: '旧连接伪回复' });
  assert.equal(h.conversation.messages.length, 1); assert.equal(h.client.hasPending(h.id), true);
  assert.equal(oldSocket.disconnects, 1); assert.equal([...oldSocket.handlers.values()].every(set => set.size === 0), true);
});

test('a packet buffered by the transport is removed and cannot replay after reconnect', () => {
  const h = harness().open(); h.socket.sendBuffer = [];
  h.socket.emit = (event, data) => h.socket.sendBuffer.push({ event, data });
  assert.equal(h.client.send(h.id, '问题'), false);
  assert.equal(h.socket.sendBuffer.length, 0);
  assert.equal(h.conversation.messages[0].status, 'interrupted');
  h.open(); assert.equal(h.packets().length, 0);
});

test('compatible handshake arriving before native connect is preserved', () => {
  const h = harness();
  h.client.socketFactory = () => {
    const s = new Socket('early'); h.sockets.push(s);
    s.connect = () => { s.connected = true; s.server('connected', { protocol_version: 1, status: 'connected', model_ready: true }); s.server('connect'); };
    return s;
  };
  h.client.connect(); assert.equal(h.client.ready(), true); assert.equal(h.clock.jobs.size, 0);
});

test('missing, incompatible, or unconfigured handshake prevents sending', () => {
  const h = harness(); h.client.connect(); assert.equal(h.client.send(h.id, '问题'), false);
  h.clock.tick(15000); assert.equal(h.client.ready(), false); assert.match(h.client.state.connectionMessage, /超时/);
  h.open(false); assert.equal(h.client.send(h.id, '问题'), false);
  h.socket.server('connected', { protocol_version: 2, status: 'connected', model_ready: true });
  assert.equal(h.client.ready(), false); assert.match(h.client.state.connectionMessage, /版本/);
});

test('delete is immediate, sends a correlated control and cannot be undone by a late reply', () => {
  const h = harness().open(), id = h.id; h.client.send(id, '问题'); const request = h.packets()[0];
  h.client.deleteConversation(id); assert.equal(h.client.conversation(id), undefined);
  const deletion = h.packets('delete_conversation')[0]; assert.equal(deletion.conversation_id, id);
  assert.notEqual(deletion.request_id, request.request_id);
  h.answer(request); assert.equal(h.client.conversation(id), undefined); assert.equal(h.conversation.messages.length, 0);
  h.answer(deletion, { type: 'deleted' }); assert.equal(h.client.deletions.size, 0);
});

test('delete failure is visible but never restores the deleted local conversation', () => {
  const h = harness().open(), id = h.id; h.client.deleteConversation(id);
  h.fail(h.packets('delete_conversation')[0], { message: '删除标记已达上限' });
  assert.equal(h.client.conversation(id), undefined); assert.match(h.client.state.notice, /本地已删除/);
});

test('offline deletion is local only and no delayed delete is sent after reconnect', () => {
  const h = harness(), id = h.id; h.client.deleteConversation(id); h.open();
  assert.equal(h.packets('delete_conversation').length, 0);
});

test('uncorrelated or malformed responses never end an unrelated request', () => {
  const h = harness().open(); h.client.send(h.id, '问题'); const request = h.packets()[0];
  for (const extra of [{ protocol_version: 2 }, { request_id: 'unknown' }, { conversation_id: 'unknown' },
    { type: 'other' }, { content: '' }, { type: 'error', code: 'X' }]) h.answer(request, extra);
  h.fail(request, { conversation_id: null, request_id: null, affects_request: false });
  assert.equal(h.client.hasPending(h.id), true); assert.equal(h.conversation.messages.length, 1);
});

test('legacy history migration retains completed pairs and marks unfinished questions interrupted', () => {
  const updatedAt = '2026-12-07T00:00:00Z';
  const storage = new Storage({ ai_chat_conversations: JSON.stringify([{ id: 'legacy', title: '旧对话', updatedAt,
    messages: [{ role: 'assistant', content: '孤立回复' }, { role: 'user', content: '旧问题' },
      { role: 'assistant', content: '旧回答' }, { role: 'user', content: '未完成' }] }]), ai_chat_current_id: 'legacy' });
  const h = harness(storage).open(), messages = h.conversation.messages;
  assert.equal(messages[0].status, 'orphaned'); assert.equal(messages[1].status, 'succeeded');
  assert.equal(messages[3].status, 'interrupted');
  h.client.retry(h.id, messages[3].id);
  assert.deepEqual(h.packets()[0].history, [{ role: 'user', content: '旧问题' }, { role: 'assistant', content: '旧回答' }]);
  assert.equal(JSON.parse(storage.getItem(api.STORAGE_KEY)).storage_version, 1);
});

test('pending versioned history reloads interrupted without automatic model requests', () => {
  const storage = new Storage(), first = harness(storage).open(); first.client.send(first.id, '未完成问题');
  const next = harness(storage).open(); const user = next.conversation.messages[0];
  assert.equal(user.status, 'interrupted'); assert.equal(user.backendSettled, true);
  assert.equal(next.packets().length, 0);
  assert.equal(next.client.retry(next.id, user.id), true);
});

test('successful versioned history retains IDs and supplies completed context after reload', () => {
  const storage = new Storage(), first = harness(storage).open(); first.client.send(first.id, '原问题'); first.answer(first.packets()[0]);
  const original = first.conversation.messages.map(m => m.id);
  const next = harness(storage).open(); assert.deepEqual(next.conversation.messages.map(m => m.id), original);
  next.client.send(next.id, '追问'); assert.equal(next.packets()[0].history.length, 2);
});

test('older unfinished legacy questions are abandoned if later questions already exist', () => {
  const storage = new Storage({ ai_chat_conversations: JSON.stringify([{ id: 'old', updatedAt: '2026-12-07',
    messages: [{ role: 'user', content: '旧失败问题' }, { role: 'user', content: '后来的问题' },
      { role: 'assistant', content: '后来的回答' }] }]) });
  const h = harness(storage).open(); assert.equal(h.conversation.messages[0].status, 'abandoned');
  assert.equal(h.client.send(h.id, '追问'), true); assert.equal(h.packets()[0].history[0].content, '后来的问题');
});

test('malformed storage is preserved and new changes are explicitly memory-only', () => {
  const storage = new Storage({ ai_chat_conversations: '{broken' }); const h = harness(storage).open();
  h.client.send(h.id, '问题'); assert.equal(storage.getItem(api.STORAGE_KEY), '{broken');
  assert.match(h.client.state.notice, /原记录未覆盖/);
});

test('saved identifiers containing trailing newlines are not uploaded as valid conversations', () => {
  const storage = new Storage({ ai_chat_conversations: JSON.stringify([
    { id: 'invalid\n', updatedAt: '2026-12-07', messages: [] },
    { id: 'valid', updatedAt: '2026-12-07', messages: [] }
  ]) });
  const h = harness(storage).open();
  assert.equal(h.client.conversation('invalid\n'), undefined);
  assert.equal(h.id, 'valid'); assert.equal(h.client.send(h.id, '问题'), true);
});

test('storage write failures keep the conversation in memory and show feedback', () => {
  const storage = new Storage(); storage.setItem = () => { throw new Error('quota'); };
  const h = harness(storage).open(); h.client.send(h.id, '问题'); h.answer(h.packets()[0]);
  assert.equal(h.conversation.messages.length, 2); assert.match(h.client.state.notice, /未能保存/);
});

test('twenty-conversation limit refuses creation instead of silently deleting active work', () => {
  const h = harness().open(), first = h.id;
  for (let i = 0; i < 19; i += 1) h.client.createConversation();
  assert.equal(h.client.createConversation(), null); assert.equal(h.client.state.conversations.length, 20);
  assert.ok(h.client.conversation(first)); assert.match(h.client.state.notice, /20/);
});

test('expiry while online sends deletion and updates the current conversation', () => {
  const h = harness().open(), expired = h.id; h.clock.now += 31 * 86400000;
  assert.equal(h.client.send(expired, '问题'), false);
  assert.equal(h.client.conversation(expired), undefined); assert.notEqual(h.id, expired);
  assert.equal(h.packets('delete_conversation')[0].conversation_id, expired);
});

test('history is limited to ten complete pairs and trims oldest pairs to fit total codepoints', () => {
  const messages = [];
  for (let i = 0; i < 12; i += 1) {
    messages.push({ id: `u${i}`, role: 'user', status: 'succeeded', requestId: `r${i}`, content: '😀'.repeat(2000) },
      { id: `a${i}`, role: 'assistant', status: 'succeeded', replyTo: `u${i}`, requestId: `r${i}`, content: '答'.repeat(2000) });
  }
  const history = api.buildHistory(messages, '新问题');
  assert.equal(history.length, 18);
  assert.ok(history.reduce((n, m) => n + api.codepoints(m.content), 3) <= 40000);
});

test('storage trimming never splits a completed question/answer pair', () => {
  const messages = [];
  for (let i = 0; i < 51; i += 1) messages.push({ id: `u${i}`, role: 'user' }, { id: `a${i}`, role: 'assistant', replyTo: `u${i}` });
  messages.push({ id: 'pending', role: 'user' }); const kept = api.trimMessages(messages);
  assert.equal(kept.length, 99); assert.equal(kept[0].role, 'user'); assert.equal(kept.at(-1).id, 'pending');
});

test('pause and dispose clear listeners and timers and persist interruption', () => {
  const h = harness().open(); h.client.send(h.id, '问题'); const socket = h.socket;
  h.client.dispose(); assert.equal(h.clock.jobs.size, 0); assert.equal(h.client.requests.size, 0);
  assert.equal([...socket.handlers.values()].every(set => set.size === 0), true);
  assert.equal(h.conversation.messages[0].status, 'interrupted');
  h.client.connect(); assert.equal(h.sockets.length, 1);
});

test('default browser timer wrappers never invoke host functions with ChatClient as this', () => {
  const oldSet = global.setTimeout, oldClear = global.clearTimeout;
  let scheduled = 0, cleared = 0;
  global.setTimeout = function(callback, delay) { 'use strict'; assert.equal(this, undefined); scheduled += 1; return scheduled; };
  global.clearTimeout = function(timer) { 'use strict'; assert.equal(this, undefined); cleared += 1; };
  let client;
  try {
    client = new api.ChatClient({ storage: new Storage(), socketFactory: () => new Socket('host-timers') });
    client.connect(); assert.ok(scheduled > 0); client.dispose(); assert.ok(cleared > 0);
  } finally {
    global.setTimeout = oldSet; global.clearTimeout = oldClear;
  }
});

test('Markdown preserves formatting while raw HTML and executable links remain inert', () => {
  const format = markdown.formatChatMessage;
  assert.match(format('**重要**\n\n- 项目'), /<strong>重要<\/strong>/);
  assert.match(format('[来源](https://example.com/path)'), /rel="noopener noreferrer"/);
  for (const source of ['<img src=x onerror=alert(1)>', '<script>alert(1)</script>',
    '[点击](javascript:alert(1))', '[点击](javascript&#58;alert(1))', '![图](https://example.com/image.png)']) {
    const html = format(source); assert.doesNotMatch(html, /<(script|img)\b|href="javascript:/i);
  }
});

test('Vue 2 template compiles and IME/Shift+Enter do not submit a question', () => {
  const compiler = appRequire('vue-template-compiler');
  const parsed = compiler.parseComponent(fs.readFileSync(path.join(frontend, 'src/views/AiChat.vue'), 'utf8'));
  assert.deepEqual(compiler.compile(parsed.template.content).errors, []);
  const babel = appRequire('@babel/core');
  const code = babel.transformSync(parsed.script.content, { babelrc: false, configFile: false,
    plugins: [appRequire.resolve('@babel/plugin-transform-modules-commonjs')] }).code;
  const module = { exports: {} };
  new Function('require', 'module', 'exports', code)(name => {
    if (name === '../utils/aiChatClient') return api;
    if (name === '../utils/aiChatMarkdown') return markdown;
    return appRequire(name);
  }, module, module.exports);
  const handler = module.exports.default.methods.handleInputKeydown;
  let sent = 0, prevented = 0;
  const context = { sendMessage() { sent += 1; } };
  for (const extra of [{ isComposing: true }, { keyCode: 229 }, { shiftKey: true }]) {
    handler.call(context, { key: 'Enter', preventDefault() { prevented += 1; }, ...extra });
  }
  assert.equal(sent, 0); assert.equal(prevented, 0);
  handler.call(context, { key: 'Enter', preventDefault() { prevented += 1; } });
  assert.equal(sent, 1); assert.equal(prevented, 1);
});

test('Vue 2 reactive snapshots keep drafts per conversation and expose the correct waiting state', () => {
  const Vue = appRequire('vue');
  const compiler = appRequire('vue-template-compiler'), babel = appRequire('@babel/core');
  const parsed = compiler.parseComponent(fs.readFileSync(path.join(frontend, 'src/views/AiChat.vue'), 'utf8'));
  const code = babel.transformSync(parsed.script.content, { babelrc: false, configFile: false,
    plugins: [appRequire.resolve('@babel/plugin-transform-modules-commonjs')] }).code;
  const sockets = [], module = { exports: {} };
  const fakeIO = () => { const s = new Socket(`view_${sockets.length}`); sockets.push(s); return s; };
  new Function('require', 'module', 'exports', code)(name => {
    if (name === '../utils/aiChatClient') return api;
    if (name === '../utils/aiChatMarkdown') return markdown;
    if (name === 'socket.io-client') return fakeIO;
    return appRequire(name);
  }, module, module.exports);
  const previousWindow = global.window, events = new Map();
  global.window = { innerWidth: 1280, localStorage: new Storage(), location: { protocol: 'http:', hostname: '127.0.0.1' },
    addEventListener: (name, fn) => events.set(name, fn), removeEventListener: name => events.delete(name) };
  const vm = new Vue(module.exports.default);
  try {
    vm.$options.mounted[0].call(vm);
    sockets[0].server('connected', { protocol_version: 1, status: 'connected', model_ready: true });
    const a = vm.currentConversationId;
    vm.inputMessage = 'A 草稿'; vm.createNewChat(); const b = vm.currentConversationId;
    assert.equal(vm.inputMessage, ''); vm.inputMessage = 'B 草稿'; vm.switchConversation(a);
    assert.equal(vm.inputMessage, 'A 草稿'); assert.equal(vm.canSend, true);
    vm.sendMessage(); assert.equal(vm.isLoading, true); assert.equal(vm.inputMessage, '');
    vm.switchConversation(b); assert.equal(vm.isLoading, false); assert.equal(vm.inputMessage, 'B 草稿');
    const packet = sockets[0].sent.find(item => item.event === 'message').data;
    sockets[0].server('response', { ...packet, type: 'response', content: 'A 的回答' });
    assert.equal(vm.currentMessages.length, 0);
    vm.switchConversation(a); assert.equal(vm.currentMessages[1].content, 'A 的回答'); assert.equal(vm.isLoading, false);
    global.window.innerWidth = 375; vm.sidebarVisible = true; vm.createNewChat();
    assert.equal(vm.sidebarVisible, false, 'new mobile conversation must reveal the input');
    vm.inputMessage = '尚未完成'; vm.sendMessage();
  } finally {
    vm.$destroy(); assert.equal(events.size, 0); global.window = previousWindow;
  }
  assert.equal(sockets[0].connected, false);
});
