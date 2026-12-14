// Protocol v1 client. Transport, storage and timers are injectable for tests.
export const PROTOCOL_VERSION = 1;
export const STORAGE_KEY = 'ai_chat_conversations';
export const CURRENT_KEY = 'ai_chat_current_id';
export const RAG_STORAGE_KEY = 'ai_rag_conversations_v1';
export const RAG_CURRENT_KEY = 'ai_rag_current_id_v1';
export const RAG_INPUT_LIMIT = 1000;
export const FAILED_STATES = ['failed', 'timed_out', 'interrupted', 'cancelled'];
// Unlike $, this end assertion also rejects a final newline.
const ID = /^[A-Za-z0-9_-]{1,80}(?![\s\S])/;
const DAY = 86400000;
const TERMINALS = ['response', 'error', 'cancelled'];

export const codepoints = value => Array.from(value).length;
const validId = value => typeof value === 'string' && ID.test(value);
const text = value => typeof value === 'string' && value.trim().length > 0;
const nowISO = now => new Date(now()).toISOString();

// Only copy fields used by the evidence UI. Vue renders them as text.
function ragFields(data) {
  const citations = Array.isArray(data.citations) ? data.citations.slice(0, 5)
    .filter(c => c && typeof c.citation_id === 'string' && /^S[1-9][0-9]*$/.test(c.citation_id)
      && typeof c.doc_id === 'string' && typeof c.text === 'string'
      && typeof c.source_ref === 'string')
    .map(c => ({ citation_id: c.citation_id, doc_id: c.doc_id,
      text: c.text, source_ref: c.source_ref,
      chunk_id: typeof c.chunk_id === 'string' ? c.chunk_id : '' })) : [];
  return {
    citations,
    ragStatus: typeof data.rag_status === 'string' ? data.rag_status : '',
    disclaimer: typeof data.disclaimer === 'string' ? data.disclaimer : '',
    retrievalSeconds: Number.isFinite(data.retrieval_seconds) ? data.retrieval_seconds : null,
    totalSeconds: Number.isFinite(data.total_seconds) ? data.total_seconds : null
  };
}

function storedRagFields(data) {
  return ragFields({ citations: data.citations, rag_status: data.ragStatus,
    disclaimer: data.disclaimer, retrieval_seconds: data.retrievalSeconds,
    total_seconds: data.totalSeconds });
}

export function emptyChatState() {
  return { conversations: [], currentConversationId: null, connectionStatus: 'disconnected',
    connectionMessage: '尚未连接', modelReady: false, notice: '', noticeType: 'info' };
}

export function completedPairs(messages) {
  const pairs = [];
  for (let i = 0; i < messages.length - 1; i += 1) {
    const user = messages[i], assistant = messages[i + 1];
    if (user.role === 'user' && user.status === 'succeeded' && assistant.role === 'assistant'
        && assistant.status === 'succeeded' && assistant.replyTo === user.id
        && assistant.requestId === user.requestId) {
      pairs.push([user, assistant]);
      i += 1;
    }
  }
  return pairs;
}

export function buildHistory(messages, content, beforeId = null) {
  const stop = beforeId === null ? messages.length : messages.findIndex(m => m.id === beforeId);
  if (stop < 0 || !text(content) || codepoints(content.trim()) > 4000) {
    throw new Error('问题不能为空，且不能超过 4000 个字符。');
  }
  const pairs = completedPairs(messages.slice(0, stop)).slice(-10);
  let size = codepoints(content.trim()) + pairs.reduce((n, pair) =>
    n + codepoints(pair[0].content) + codepoints(pair[1].content), 0);
  while (size > 40000 && pairs.length) {
    const pair = pairs.shift();
    size -= codepoints(pair[0].content) + codepoints(pair[1].content);
  }
  return pairs.flat().map(m => ({ role: m.role, content: m.content }));
}

export function trimMessages(messages, limit = 100) {
  const groups = [];
  for (let i = 0; i < messages.length; i += 1) {
    const m = messages[i], next = messages[i + 1];
    if (m.role === 'user' && next && next.role === 'assistant' && next.replyTo === m.id) {
      groups.push([m, next]); i += 1;
    } else groups.push([m]);
  }
  const kept = [];
  let size = 0;
  for (let i = groups.length - 1; i >= 0; i -= 1) {
    if (size + groups[i].length > limit) break;
    kept.unshift(groups[i]); size += groups[i].length;
  }
  return kept.flat();
}

function browserStorage() {
  try { return typeof window === 'undefined' ? null : window.localStorage; }
  catch (_) { return null; }
}

function defaultId(prefix) {
  const uuid = typeof crypto !== 'undefined' && crypto.randomUUID
    ? crypto.randomUUID() : `${Date.now().toString(36)}_${Math.random().toString(36).slice(2)}`;
  return `${prefix}_${uuid}`;
}

export class ChatClient {
  constructor({ socketFactory, storage = browserStorage(), onChange = () => {},
    now = Date.now, makeId = defaultId, setTimer = (callback, delay) => setTimeout(callback, delay),
    clearTimer = timer => clearTimeout(timer), ragMode = false } = {}) {
    this.ragMode = ragMode;
    this.storageKey = ragMode ? RAG_STORAGE_KEY : STORAGE_KEY;
    this.currentKey = ragMode ? RAG_CURRENT_KEY : CURRENT_KEY;
    this.socketFactory = socketFactory;
    this.storage = storage;
    this.onChange = onChange;
    this.now = now;
    this.makeId = makeId;
    this.setTimer = setTimer;
    this.clearTimer = clearTimer;
    this.state = emptyChatState();
    this.requests = new Map();
    this.deletions = new Map();
    this.issuedIds = new Set();
    this.socket = null;
    this.socketToken = 0;
    this.epoch = 0;
    this.transportId = null;
    this.handshakeTimer = null;
    this.earlyHandshake = null;
    this.disposed = false;
    this.persistBlocked = false;
    this.handlers = {};
    this._load();
    if (!this.state.conversations.length) this._newConversation();
    this._publish();
  }

  _id(prefix) {
    for (let i = 0; i < 10; i += 1) {
      const id = this.makeId(prefix);
      if (validId(id) && !this.issuedIds.has(id)) { this.issuedIds.add(id); return id; }
    }
    throw new Error('无法生成唯一的消息标识，请刷新后重试。');
  }

  snapshot() {
    return { ...this.state, conversations: this.state.conversations.map(c =>
      ({ ...c, messages: c.messages.map(m => ({ ...m,
        ...(Array.isArray(m.citations) ? { citations: m.citations.map(item => ({ ...item })) } : {})
      })) })) };
  }

  _notice(message, type = 'warning') {
    this.state.notice = message;
    this.state.noticeType = type;
  }

  dismissNotice() { this.state.notice = ''; this._publish(false); }

  _publish(persist = true) {
    if (persist && this.storage && !this.persistBlocked) {
      try {
        for (const c of this.state.conversations) c.messages = trimMessages(c.messages);
        this.storage.setItem(this.storageKey, JSON.stringify({ storage_version: 1,
          protocol_version: 1, conversations: this.state.conversations }));
        this.storage.setItem(this.currentKey, this.state.currentConversationId || '');
      } catch (_) { this._notice('历史记录未能保存，本次变更仅保留在当前页面。'); }
    } else if (persist && !this.storage) {
      this._notice('浏览器存储不可用，本次对话仅保留在当前页面。');
    }
    this.onChange(this.snapshot());
  }

  _load() {
    if (!this.storage) return;
    try {
      const saved = this.storage.getItem(this.storageKey);
      if (!saved) return;
      const parsed = JSON.parse(saved);
      const legacy = Array.isArray(parsed);
      if (!legacy && (!parsed || parsed.storage_version !== 1 || parsed.protocol_version !== 1
          || !Array.isArray(parsed.conversations))) throw new Error('unsupported storage');
      const records = legacy ? parsed : parsed.conversations;
      let skipped = false;
      for (const raw of records) {
        if (!raw || !validId(raw.id) || this.issuedIds.has(raw.id) || !Array.isArray(raw.messages)
            || !Number.isFinite(Date.parse(raw.updatedAt))) { skipped = true; continue; }
        if (Date.parse(raw.updatedAt) < this.now() - 30 * DAY) continue;
        if (this.state.conversations.length === 20) { skipped = true; continue; }
        this.issuedIds.add(raw.id);
        const c = { id: raw.id, title: text(raw.title) ? raw.title.slice(0, 80) : '历史对话',
          createdAt: raw.createdAt || raw.updatedAt, updatedAt: raw.updatedAt, messages: [] };
        for (const original of raw.messages) {
          if (!original || !['user', 'assistant'].includes(original.role) || !text(original.content)) {
            skipped = true; continue;
          }
          const m = { id: this._id('msg'), role: original.role, content: original.content,
            createdAt: original.createdAt || raw.updatedAt, time: original.time || '',
            requestId: null, replyTo: null, status: 'orphaned', error: '', retryable: false,
            backendSettled: true, confirmationFailed: false };
          if (!legacy) {
            if (validId(original.id) && !this.issuedIds.has(original.id)) {
              this.issuedIds.add(original.id); m.id = original.id;
            }
            m.requestId = validId(original.requestId) ? original.requestId : null;
            if (m.requestId) this.issuedIds.add(m.requestId);
            m.status = original.status;
            m.replyTo = original.replyTo || null;
            m.error = typeof original.error === 'string' ? original.error : '';
            m.retryable = original.retryable === true;
          }
          if (m.role === 'user') {
            if (legacy || ['pending', 'cancelling'].includes(m.status)) {
              m.status = 'interrupted'; m.retryable = true; m.error = '上次等待已中断，可重试或放弃。';
            }
            if (!['succeeded', 'abandoned', ...FAILED_STATES].includes(m.status)) {
              m.status = 'interrupted'; m.retryable = true;
            }
          } else {
            const user = c.messages[c.messages.length - 1];
            const matches = user && user.role === 'user' && (legacy || (
              original.replyTo === user.id && original.requestId === user.requestId
              && user.status === 'succeeded' && original.status === 'succeeded'));
            if (matches) {
              const requestId = user.requestId || this._id('req');
              user.status = 'succeeded'; user.requestId = requestId; user.error = ''; user.retryable = false;
              m.status = 'succeeded'; m.replyTo = user.id; m.requestId = requestId;
            } else { m.status = 'orphaned'; m.replyTo = null; }
          }
          if (this.ragMode && m.role === 'assistant' && m.status === 'succeeded') {
            Object.assign(m, storedRagFields(original));
          }
          c.messages.push(m);
        }
        // A successful user turn without its matching answer is not context.
        for (let i = 0; i < c.messages.length; i += 1) {
          const m = c.messages[i], next = c.messages[i + 1];
          if (m.role === 'user' && m.status === 'succeeded'
              && (!next || next.replyTo !== m.id || next.status !== 'succeeded')) {
            m.status = 'interrupted'; m.retryable = true; m.error = '历史回答不完整，可重试或放弃。';
          }
          if (m.role === 'user' && FAILED_STATES.includes(m.status)
              && c.messages.slice(i + 1).some(later => later.role === 'user')) {
            m.status = 'abandoned'; m.retryable = false; m.error = '旧的未完成问题已跳过，不用于上下文。';
          }
        }
        c.messages = trimMessages(c.messages);
        this.state.conversations.push(c);
      }
      const current = this.storage.getItem(this.currentKey);
      this.state.currentConversationId = this.conversation(current) ? current
        : (this.state.conversations[0] || {}).id || null;
      if (skipped) this._notice('部分历史记录格式不完整，已跳过无效内容。');
    } catch (_) {
      this.persistBlocked = true;
      this._notice('历史记录无法读取，原记录未覆盖；本次对话暂不保存。');
    }
  }

  conversation(id) { return this.state.conversations.find(c => c.id === id); }
  _message(c, id) { return c && c.messages.find(m => m.id === id); }

  _newConversation() {
    const c = { id: this._id('conv'), title: '新对话', messages: [],
      createdAt: nowISO(this.now), updatedAt: nowISO(this.now) };
    this.state.conversations.unshift(c);
    this.state.currentConversationId = c.id;
    return c;
  }

  _expire() {
    for (const c of [...this.state.conversations]) {
      if (Date.parse(c.updatedAt) < this.now() - 30 * DAY) this._remove(c.id);
    }
  }

  createConversation() {
    this._expire();
    if (this.state.conversations.length >= 20) {
      this._notice('最多保留 20 个对话，请删除不需要的对话后再新建。'); this._publish(); return null;
    }
    const c = this._newConversation(); this._publish(); return c.id;
  }

  switchConversation(id) {
    if (!this.conversation(id)) return;
    this.state.currentConversationId = id; this._publish();
  }

  renameConversation(id, title) {
    const c = this.conversation(id);
    if (c && text(title)) { c.title = title.trim().slice(0, 80); c.updatedAt = nowISO(this.now); }
    this._publish();
  }

  deleteConversation(id) {
    this._remove(id);
    if (!this.state.conversations.length) this._newConversation();
    this._publish();
  }

  _remove(id) {
    if (!this.conversation(id)) return;
    for (const [key, r] of this.requests) {
      if (r.conversationId === id) { this._clearRequestTimers(r); this.requests.delete(key); }
    }
    this.state.conversations = this.state.conversations.filter(c => c.id !== id);
    if (this.state.currentConversationId === id) {
      this.state.currentConversationId = (this.state.conversations[0] || {}).id || null;
    }
    if (this.ready()) {
      const requestId = this._id('del');
      const record = { conversationId: id, epoch: this.epoch, timer: this.setTimer(() => {
        this.deletions.delete(requestId);
        this._notice('本地已删除；服务端尚未确认，旧调用可能仍在运行。'); this._publish(false);
      }, 15000) };
      this.deletions.set(requestId, record);
      this._emit('delete_conversation', { protocol_version: 1, conversation_id: id, request_id: requestId });
    }
  }

  ready() { return !!(this.socket && this.socket.connected && this.state.connectionStatus === 'ready'); }

  hasPending(id) { return [...this.requests.values()].some(r => r.conversationId === id && r.status === 'pending'); }
  awaitingConfirmation(id) {
    return [...this.requests.values()].some(r => r.conversationId === id && !r.settled && r.status !== 'pending');
  }
  unresolved(id) {
    const c = this.conversation(id);
    return c ? c.messages.find(m => m.role === 'user' && FAILED_STATES.includes(m.status)) : null;
  }

  _history(messages, content, beforeId = null) {
    if (!this.ragMode) return buildHistory(messages, content, beforeId);
    if (!text(content) || codepoints(content.trim()) > RAG_INPUT_LIMIT) {
      throw new Error('问题不能为空，且不能超过 1000 个字符。');
    }
    // Single-turn M4: history is retained for display, never sent to RAG.
    return [];
  }

  send(id, content) {
    this._expire();
    const c = this.conversation(id);
    if (!c) {
      if (!this.state.conversations.length) this._newConversation();
      this._notice('原对话已过期，请在新对话中提问。'); this._publish(); return false;
    }
    if (!this._canStart(c)) return false;
    let history;
    try { history = this._history(c.messages, content); }
    catch (error) { this._notice(error.message); this._publish(false); return false; }
    if (this.unresolved(id)) {
      this._notice('请先重试或放弃未完成的问题，再发送新问题。'); this._publish(false); return false;
    }
    const m = { id: this._id('msg'), role: 'user', content: content.trim(),
      createdAt: nowISO(this.now), time: '', requestId: null, replyTo: null,
      status: 'pending', error: '', retryable: true, backendSettled: false, confirmationFailed: false };
    c.messages.push(m);
    if (c.messages.length === 1 && c.title === '新对话') {
      c.title = Array.from(m.content).slice(0, 30).join('') + (codepoints(m.content) > 30 ? '…' : '');
    }
    return this._startAttempt(c, m, history);
  }

  _canStart(c) {
    if (!this.ready() || !this.state.modelReady) {
      this._notice(this.ready() ? '模型服务尚未配置，请联系维护者。' : '连接尚未就绪，请连接后再发送。');
      this._publish(false); return false;
    }
    if (this.hasPending(c.id) || this.awaitingConfirmation(c.id)) {
      this._notice('此对话仍在等待处理或取消确认，请稍后再试。'); this._publish(false); return false;
    }
    return true;
  }

  _startAttempt(c, m, history) {
    const requestId = this._id('req');
    m.requestId = requestId; m.status = 'pending'; m.error = ''; m.retryable = true;
    m.backendSettled = false; m.confirmationFailed = false;
    if (this.ragMode) m.progress = '正在等待服务接收…';
    c.updatedAt = nowISO(this.now);
    const r = { requestId, conversationId: c.id, messageId: m.id, epoch: this.epoch,
      status: 'pending', settled: false, timer: null, settleTimer: null, retryRequested: false };
    this.requests.set(requestId, r);
    r.timer = this.setTimer(() => this._localFinish(r, 'timed_out', '等待回复超时，可重试或放弃。'), 75000);
    this._publish();
    if (!this._emit('message', { protocol_version: 1, type: 'message', conversation_id: c.id,
      request_id: requestId, content: m.content, history })) {
      this._dropConnection('发送失败，请重新连接后手动重试。');
      return false;
    }
    return true;
  }

  retry(id, messageId) {
    const c = this.conversation(id), m = this._message(c, messageId);
    if (!m || !FAILED_STATES.includes(m.status) || !m.retryable || !this.ready() || !this.state.modelReady) return false;
    const r = this.requests.get(m.requestId);
    if (!m.backendSettled && r && r.epoch === this.epoch) {
      if (m.confirmationFailed) {
        this._notice('尚未确认上次请求已结束，请重新连接后再手动重试。'); this._publish(false); return false;
      }
      r.retryRequested = true;
      m.error = '正在确认上次请求已结束，确认后将重试。';
      this._requestCancellation(r); this._publish(); return true;
    }
    if (!this._canStart(c)) return false;
    try { return this._startAttempt(c, m, this._history(c.messages, m.content, m.id)); }
    catch (error) { this._notice(error.message); this._publish(false); return false; }
  }

  abandon(id, messageId) {
    const m = this._message(this.conversation(id), messageId);
    if (!m || !FAILED_STATES.includes(m.status)) return;
    m.status = 'abandoned'; m.error = '已放弃，此问题不会用于后续上下文。'; m.retryable = false;
    const r = this.requests.get(m.requestId);
    if (r) { r.retryRequested = false; this._requestCancellation(r); }
    this._publish();
  }

  cancel(id) {
    const r = [...this.requests.values()].find(item => item.conversationId === id && item.status === 'pending');
    if (r) this._localFinish(r, 'cancelled', '已取消等待，可重试或放弃。');
  }

  _localFinish(r, status, error) {
    const c = this.conversation(r.conversationId), m = this._message(c, r.messageId);
    if (!m || r.epoch !== this.epoch || r.status !== 'pending') return;
    if (r.timer !== null) this.clearTimer(r.timer);
    r.timer = null; r.status = status;
    m.status = status; m.error = error; m.retryable = true;
    this._requestCancellation(r); this._publish();
  }

  _requestCancellation(r) {
    if (r.settled || r.epoch !== this.epoch) return;
    if (r.settleTimer === null) {
      r.settleTimer = this.setTimer(() => {
        r.settleTimer = null; r.retryRequested = false;
        const m = this._message(this.conversation(r.conversationId), r.messageId);
        if (!m || r.settled || r.epoch !== this.epoch) return;
        m.confirmationFailed = true;
        m.error = '尚未确认旧请求已结束，请重新连接后再重试或继续提问。';
        this._publish();
      }, 15000);
    }
    this._emit('cancel_request', { protocol_version: 1,
      conversation_id: r.conversationId, request_id: r.requestId });
  }

  _clearRequestTimers(r) {
    if (r.timer !== null) this.clearTimer(r.timer);
    if (r.settleTimer !== null) this.clearTimer(r.settleTimer);
    r.timer = null; r.settleTimer = null;
  }

  _emit(event, payload) {
    if (!this.ready()) return false;
    try {
      // Normal emit handles backpressure on this live transport. Volatile emit
      // silently drops a second conversation's packet while the first drains.
      const buffered = this.socket.sendBuffer ? this.socket.sendBuffer.length : 0;
      this.socket.emit(event, payload);
      if (this.socket.sendBuffer && this.socket.sendBuffer.length > buffered) {
        this.socket.sendBuffer.length = 0; // Never retain offline model requests.
        return false;
      }
      return true;
    } catch (_) { return false; }
  }

  handleResponse(data) {
    if (!data || data.protocol_version !== 1) {
      this._notice('收到不兼容的服务端响应，请检查前后端版本。'); this._publish(false); return;
    }
    if (!['accepted', 'deleted', 'progress', ...TERMINALS].includes(data.type)) return;
    if (data.type === 'progress' && !this.ragMode) return;
    if (data.type === 'error' && (typeof data.affects_request !== 'boolean'
        || typeof data.retryable !== 'boolean' || typeof data.code !== 'string')) return;
    const deletion = this.deletions.get(data.request_id);
    if (deletion && deletion.conversationId === data.conversation_id && deletion.epoch === this.epoch) {
      if (data.type !== 'deleted' && data.type !== 'error') return;
      this.clearTimer(deletion.timer); this.deletions.delete(data.request_id);
      if (data.type === 'error') this._notice(`本地已删除；${data.message || '服务端删除未确认。'}`);
      this._publish(false); return;
    }
    if (data.type === 'error' && (!validId(data.conversation_id) || !validId(data.request_id))) {
      this._notice(data.message || '服务端无法识别消息，请重新连接后重试。'); this._publish(false); return;
    }
    const r = this.requests.get(data.request_id);
    const c = r && this.conversation(r.conversationId), m = r && this._message(c, r.messageId);
    if (!r || !m || r.epoch !== this.epoch || data.conversation_id !== r.conversationId
        || m.requestId !== data.request_id) return;
    if (data.type === 'error' && !data.affects_request) {
      this._notice(data.message || '请求状态异常，请检查连接。'); this._publish(false); return;
    }
    if (data.type === 'accepted' || data.type === 'progress') {
      if (this.ragMode && r.status === 'pending' && !r.settled) {
        m.progress = data.type === 'accepted' ? '请求已接收…' :
          (typeof data.message === 'string' ? data.message.slice(0, 200) : '正在处理…');
        this._publish(false);
      }
      return;
    }
    if (!TERMINALS.includes(data.type)) return;
    if (data.type === 'response' && !text(data.content)) {
      this._notice('服务端返回了空回答，请取消等待后重试。'); this._publish(false); return;
    }
    this._clearRequestTimers(r); r.settled = true;
    m.backendSettled = true; m.confirmationFailed = false;
    if (r.status === 'pending') {
      if (data.type === 'response') {
        m.status = 'succeeded'; m.error = ''; m.retryable = false;
        c.messages.splice(c.messages.indexOf(m) + 1, 0, { id: this._id('msg'), role: 'assistant', content: data.content,
          createdAt: data.timestamp || nowISO(this.now), time: '', requestId: r.requestId,
          replyTo: m.id, status: 'succeeded', error: '', retryable: false,
          backendSettled: true, confirmationFailed: false,
           ...(this.ragMode ? ragFields(data) : {}) });
      } else {
        m.status = data.type === 'cancelled' ? 'cancelled' : 'failed';
        m.error = data.message || '请求已取消，可重试或放弃。';
        m.retryable = data.type === 'cancelled' || data.retryable;
      }
      c.updatedAt = nowISO(this.now);
    }
    this.requests.delete(r.requestId);
    const retry = r.retryRequested && FAILED_STATES.includes(m.status);
    this._publish();
    if (retry) this.retry(c.id, m.id);
  }

  connect() {
    if (this.disposed) return;
    this.pause('正在重新连接，请等待握手完成。');
    let socket;
    try { socket = this.socketFactory(); }
    catch (_) { this._dropConnection('无法创建聊天连接，请重新连接。'); return; }
    this.socket = socket;
    const token = ++this.socketToken;
    const current = () => !this.disposed && this.socket === socket && this.socketToken === token;
    const begin = () => {
      if (this.transportId === socket.id) return;
      this.transportId = socket.id; this.epoch += 1;
      this.state.connectionStatus = 'handshaking'; this.state.modelReady = false;
      this.state.connectionMessage = '正在确认服务连接…';
      this._armHandshake();
    };
    this.handlers = {
      connect: () => {
        if (!current()) return;
        begin();
        if (this.earlyHandshake) { const data = this.earlyHandshake; this.earlyHandshake = null; this._handshake(data); }
        this._publish(false);
      },
      connected: data => {
        if (!current()) return;
        if (!socket.connected) { this.earlyHandshake = data; return; }
        begin(); this._handshake(data);
      },
      response: data => { if (current() && this.ready()) this.handleResponse(data); },
      disconnect: () => { if (current()) this._dropConnection('连接已断开，未完成的问题可在重连后手动重试。'); },
      connect_error: () => { if (current()) this._dropConnection('无法连接聊天服务，请确认服务已启动后重新连接。'); },
    };
    Object.entries(this.handlers).forEach(([event, handler]) => socket.on(event, handler));
    this.state.connectionStatus = 'connecting'; this.state.connectionMessage = '正在连接聊天服务…';
    this._armHandshake(); this._publish(false);
    try { socket.connect(); }
    catch (_) { this.pause('无法建立聊天连接，请稍后重新连接。'); }
  }

  _armHandshake() {
    if (this.handshakeTimer !== null) this.clearTimer(this.handshakeTimer);
    this.handshakeTimer = this.setTimer(() => this.pause('服务握手超时，请重新连接。'), 15000);
  }

  _handshake(data) {
    if (!data || data.protocol_version !== 1 || data.status !== 'connected' || typeof data.model_ready !== 'boolean') {
      this.pause('聊天服务版本不兼容，请使用配套的前后端。'); return;
    }
    if (this.handshakeTimer !== null) this.clearTimer(this.handshakeTimer);
    this.handshakeTimer = null;
    this.state.connectionStatus = 'ready'; this.state.modelReady = data.model_ready;
    this.state.connectionMessage = data.model_ready ? '已连接' : '已连接，模型尚未配置';
    this._publish(false);
  }

  _dropConnection(message) {
    this.epoch += 1; this.transportId = null; this.earlyHandshake = null;
    if (this.handshakeTimer !== null) this.clearTimer(this.handshakeTimer);
    this.handshakeTimer = null;
    if (this.socket && this.socket.sendBuffer) this.socket.sendBuffer.length = 0;
    for (const r of this.requests.values()) {
      this._clearRequestTimers(r);
      const m = this._message(this.conversation(r.conversationId), r.messageId);
      if (m) {
        if (r.status === 'pending') { m.status = 'interrupted'; m.error = '连接已中断，可重试或放弃。'; m.retryable = true; }
        m.backendSettled = true; m.confirmationFailed = false;
      }
    }
    this.requests.clear();
    for (const d of this.deletions.values()) this.clearTimer(d.timer);
    this.deletions.clear();
    this.state.connectionStatus = 'disconnected'; this.state.modelReady = false;
    this.state.connectionMessage = message;
    this._publish();
  }

  pause(message = '连接已暂停，未完成的问题可手动重试。') {
    this.socketToken += 1;
    const socket = this.socket;
    this.socket = null;
    if (socket) {
      Object.entries(this.handlers).forEach(([event, handler]) => socket.off(event, handler));
      if (socket.sendBuffer) socket.sendBuffer.length = 0;
      socket.disconnect();
    }
    this.handlers = {};
    this._dropConnection(message);
  }

  dispose() { this.pause(); this.disposed = true; this.onChange = () => {}; }
}
