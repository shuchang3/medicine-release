// Explicit live-model smoke check. NOT included in automatic test discovery.
// Uses three synthetic prompts on the existing local service; never prints keys.
const fs = require('node:fs');
const path = require('node:path');
const { createRequire } = require('node:module');
const root = path.resolve(__dirname, '..');
const appRequire = createRequire(path.join(root, 'front-end-template-1-master/package.json'));
const { io } = appRequire('socket.io-client');
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));

(async () => {
  const source = fs.readFileSync(path.join(root, 'front-end-template-1-master/src/utils/aiChatClient.js'), 'utf8');
  const { ChatClient } = await import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}`);
  const store = new Map(), started = Date.now();
  const report = { source: 'existing local service', checks: [], status: 'failed' };
  const client = new ChatClient({ storage: { getItem: key => store.get(key) || null, setItem: (key, value) => store.set(key, value) },
    socketFactory: () => io('http://127.0.0.1:5001/ws/chat', { autoConnect: false, forceNew: true,
      transports: ['websocket'], retries: 0, reconnection: false, timeout: 8000 }) });
  async function until(check, timeout) {
    const end = Date.now() + timeout;
    while (!check()) {
      if (Date.now() > end) throw new Error('WAIT_TIMEOUT');
      await delay(30);
    }
  }
  async function ask(id, content) {
    if (!client.send(id, content)) throw new Error('SEND_REJECTED');
    const c = client.conversation(id), user = c.messages[c.messages.length - 1];
    await until(() => user.status !== 'pending', 68000);
    if (user.status !== 'succeeded') throw new Error('MODEL_REQUEST_FAILED_' + user.status.toUpperCase());
    return c.messages[c.messages.indexOf(user) + 1].content;
  }
  try {
    client.connect(); await until(() => client.ready(), 12000);
    report.transport = client.socket.io.engine.transport.name;
    report.model_ready = client.state.modelReady;
    if (!client.state.modelReady) throw new Error('MODEL_NOT_CONFIGURED');
    const id = client.state.currentConversationId;
    const token = '松柏' + Math.floor(Math.random() * 900000 + 100000);
    const first = await ask(id, `这是软件功能测试，不涉及医疗咨询。请记住本次测试代号为“${token}”，仅回复“已记住”。`);
    report.checks.push({ name: 'live_reply', passed: first.trim().length > 0 });
    const followup = await ask(id, '只输出我在上一条消息给出的测试代号，不要添加解释。');
    report.checks.push({ name: 'multi_turn_context', passed: followup.includes(token) });
    const other = client.createConversation();
    const separate = await ask(other, '请输出我在当前对话给出的测试代号；若未提供，仅回复“未提供”。');
    report.checks.push({ name: 'separate_conversation', passed: !separate.includes(token) && separate.includes('未提供') });
    report.status = report.checks.every(check => check.passed) ? 'passed' : 'failed';
  } catch (error) {
    report.error = /^[A-Z_]+$/.test(error.message) ? error.message : 'LIVE_CHECK_UNAVAILABLE';
  } finally {
    client.dispose(); report.elapsed_ms = Date.now() - started;
    console.log(JSON.stringify(report, null, 2)); process.exitCode = report.status === 'passed' ? 0 : 1;
  }
})().catch(() => { console.log('{"status":"failed","error":"CLIENT_STARTUP_FAILED"}'); process.exitCode = 1; });
