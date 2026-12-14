<template>
  <div class="ai-chat-modern">
    <button v-if="sidebarVisible" class="sidebar-backdrop" aria-label="关闭对话列表" @click="sidebarVisible = false"></button>
    <!-- 左侧对话列表 -->
    <div class="sidebar-conversations" :class="{ hidden: !sidebarVisible }">
      <div class="sidebar-header">
        <div class="sidebar-heading"><h3>对话历史</h3><button class="chat-secondary" @click="sidebarVisible = false">收起</button></div>
        <button @click="createNewChat" class="new-chat-btn">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor">
            <path d="M12 5v14M5 12h14" stroke-width="2" stroke-linecap="round"/>
          </svg>
          新建对话
        </button>
      </div>
      
      <div class="conversations-list">
        <div v-for="conv in conversations" 
             :key="conv.id"
             :class="['conversation-item', { active: currentConversationId === conv.id }]"
              role="button" tabindex="0" :aria-current="currentConversationId === conv.id ? 'true' : null"
              @keydown.enter.self="switchConversation(conv.id)"
              @keydown.space.self.prevent="switchConversation(conv.id)"
              @click="switchConversation(conv.id)">
          
          <div class="conv-info">
            <div v-if="editingId === conv.id" class="conv-edit">
              <input v-model="editingTitle" 
                     @keyup.enter="saveTitle(conv.id)"
                     @keyup.esc="cancelEdit"
                     @blur="saveTitle(conv.id)"
                     class="edit-input"
                     ref="editInput"/>
            </div>
            <div v-else class="conv-title">{{ conv.title }}<span v-if="conversationPending(conv)" class="conv-pending"> · 等待中</span></div>
            <div class="conv-time">{{ formatDate(conv.updatedAt) }}</div>
          </div>
          
          <div class="conv-actions">
            <button @click.stop="startEdit(conv)" class="action-btn" title="重命名" :aria-label="'重命名对话：' + conv.title">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor">
                <path d="M11 4H4a2 2 0 00-2 2v14a2 2 0 002 2h14a2 2 0 002-2v-7" stroke-width="2"/>
                <path d="M18.5 2.5a2.121 2.121 0 013 3L12 15l-4 1 1-4 9.5-9.5z" stroke-width="2"/>
              </svg>
            </button>
            <button @click.stop="deleteConversation(conv.id)" class="action-btn delete" title="删除" :aria-label="'删除对话：' + conv.title">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor">
                <path d="M3 6h18M8 6V4a2 2 0 012-2h4a2 2 0 012 2v2m3 0v14a2 2 0 01-2 2H7a2 2 0 01-2-2V6h14z" stroke-width="2"/>
              </svg>
            </button>
          </div>
        </div>
        
        <div v-if="conversations.length === 0" class="no-conversations">
          暂无对话记录
        </div>
      </div>
    </div>

    <!-- 主聊天区域 -->
    <div class="main-chat-area">
      <div class="chat-header">
        <button @click="toggleSidebar" class="sidebar-toggle" aria-label="切换对话列表" :aria-expanded="String(sidebarVisible)">
          <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor">
            <path d="M3 12h18M3 6h18M3 18h18" stroke-width="2" stroke-linecap="round"/>
          </svg>
        </button>
        <div class="header-info">
          <h2>{{ currentConversation ? currentConversation.title : 'AI医疗助手' }}</h2>
          <span class="header-subtitle">基于DeepSeek与RAG知识库的医学知识问答</span>
        </div>
        <div class="header-actions">
          <span role="status" :class="['connection-status', wsConnected ? 'connected' : 'disconnected']">
            <span class="status-dot"></span>
            {{ connectionLabel }}
          </span>
          <button class="chat-secondary" @click="reconnect">重新连接</button>
        </div>
      </div>

      <div v-if="chatState.connectionStatus !== 'ready' || !chatState.modelReady" class="chat-banner" role="status">
        {{ chatState.connectionMessage }}
      </div>
      <div v-if="chatState.notice" class="chat-banner chat-notice" role="status" aria-live="polite">
        <span>{{ chatState.notice }}</span><button class="chat-secondary" aria-label="关闭提示" @click="dismissNotice">关闭</button>
      </div>

      <div class="chat-content" ref="chatContent" :aria-busy="String(isLoading)">
        <!-- 欢迎界面 -->
        <div v-if="!currentMessages.length" class="welcome-screen">
          <div class="welcome-icon">
            <img src="../assets/doctor-avatar.svg" alt="AI助手" @error="handleImageError">
          </div>
          <h3>您好，我是AI医疗助手</h3>
          <p>我可以依据公开医学知识库提供参考回答，不用于临床诊断或处方。</p>
          
          <div class="quick-prompts">
            <h4>快速开始</h4>
            <div class="prompt-grid">
              <button class="prompt-card" @click="quickStart('普通感冒一般会有哪些症状？')">
                <span class="prompt-icon">🤧</span>
                <span>感冒症状</span>
              </button>
              <button class="prompt-card" @click="quickStart('如果身体没有不舒服，是不是就说明没有高血压？')">
                <span class="prompt-icon">🩺</span>
                <span>高血压知识</span>
              </button>
              <button class="prompt-card" @click="quickStart('抑郁症的核心情绪表现有哪些？')">
                <span class="prompt-icon">📋</span>
                <span>抑郁症知识</span>
              </button>
              <button class="prompt-card" @click="quickStart('普通感冒有哪些常见症状？')">
                <span class="prompt-icon">📚</span>
                <span>感冒知识</span>
              </button>
            </div>
          </div>
        </div>

        <!-- 消息列表 -->
        <div v-else class="messages-container" ref="messagesContainer">
          <div v-for="message in currentMessages" :key="message.id" class="message-wrapper">
            <div :class="['message-row', message.role]">
              <div class="message-avatar">
                <img v-if="message.role === 'assistant'" src="../assets/doctor-avatar.svg" alt="助手" @error="handleImageError">
                <div v-else class="user-icon">用</div>
              </div>
              <div class="message-body">
                <div class="message-header">
                  <span class="message-author">{{ message.role === 'assistant' ? 'AI医疗助手' : '您' }}</span>
                  <span class="message-time">{{ messageTime(message) }}</span>
                </div>
                <div class="message-content" v-html="formatMessage(message.content)"></div>
                <RagEvidence v-if="message.role === 'assistant'" :message="message" />
                <div v-if="message.role === 'user' && message.error" class="message-feedback" role="status">
                  <p>{{ message.error }}</p>
                  <div v-if="isUnfinished(message)" class="message-actions">
                    <button v-if="message.retryable && !message.confirmationFailed" class="chat-secondary"
                            :disabled="!canRetry(message)" @click="retryMessage(message)">重试</button>
                    <button v-if="message.confirmationFailed" class="chat-secondary" @click="reconnect">重新连接</button>
                    <button class="chat-secondary" @click="abandonMessage(message)">放弃此问题</button>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <!-- 加载中 -->
          <div v-if="isLoading" class="message-wrapper">
            <div class="message-row assistant">
              <div class="message-avatar">
                <img src="../assets/doctor-avatar.svg" alt="助手" @error="handleImageError">
              </div>
              <div class="message-body">
                <div class="message-header">
                  <span class="message-author">AI医疗助手</span>
                </div>
                <div class="typing-animation">
                  <span></span>
                  <span></span>
                  <span></span>
                </div>
                <div class="waiting-actions" role="status"><span>{{ currentProgress }}</span><button class="chat-secondary" @click="cancelCurrent">取消等待</button></div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- 输入区域 -->
      <div class="chat-input-area">
        <label class="rag-public-confirm">
          <input type="checkbox" v-model="publicOnly" @change="handlePublicOnlyChange">
          确认仅使用公开医学知识或模拟数据，不输入真实患者隐私（本机保留对话记录）。
        </label>
        <div class="input-container">
          <label class="visually-hidden" for="ai-question">输入医疗健康问题</label>
          <textarea 
            id="ai-question"
            v-model="inputMessage"
            @keydown="handleInputKeydown"
            placeholder="输入您的问题..."
            class="chat-input"
            :disabled="isLoading || awaitingConfirmation"
            aria-describedby="ai-input-help"
            :aria-invalid="String(inputLength > 1000)"
            rows="2"
            ref="chatInput"
          ></textarea>
          <button @click="sendMessage" 
                  :disabled="!canSend"
                  aria-label="发送问题"
                  class="send-btn">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor">
              <path d="M22 2L11 13M22 2L15 22L11 13L2 9L22 2Z" stroke-width="2" stroke-linecap="round"/>
            </svg>
          </button>
        </div>
        <div id="ai-input-help" class="input-tips" role="status">
          <span v-if="awaitingConfirmation">正在确认旧请求已结束；若长时间无响应，请重新连接。</span>
          <span v-else-if="hasUnresolved">请先重试或放弃未完成的问题，再发送新问题。</span>
          <span v-else>Shift + Enter 换行 | Enter 发送</span>
          <span :class="{ 'input-too-long': inputLength > 1000 }"> · {{ inputLength }}/1000</span>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import io from 'socket.io-client';
import { ChatClient, emptyChatState, FAILED_STATES, codepoints } from '../utils/aiChatClient';
import { formatChatMessage } from '../utils/aiChatMarkdown';
import RagEvidence from '../components/RagEvidence.vue';

export default {
  name: 'AiChat',
  components: { RagEvidence },
  data() {
    return {
      publicOnly: false, chatState: emptyChatState(), drafts: {}, editingId: null, editingTitle: '',
      sidebarVisible: typeof window === 'undefined' || window.innerWidth > 768
    };
  },
  computed: {
    conversations() { return this.chatState.conversations; },
    currentConversationId() { return this.chatState.currentConversationId; },
    currentConversation() { return this.conversations.find(c => c.id === this.currentConversationId); },
    currentMessages() { return this.currentConversation ? this.currentConversation.messages : []; },
    inputMessage: {
      get() { return this.drafts[this.currentConversationId] || ''; },
      set(value) { if (this.currentConversationId) this.$set(this.drafts, this.currentConversationId, value); }
    },
    inputLength() { return codepoints(this.inputMessage); },
    currentProgress() {
      const pending = this.currentMessages.find(m => m.role === 'user' && m.status === 'pending');
      return pending && pending.progress ? pending.progress : '正在等待回复…';
    },
    isLoading() { return this.currentMessages.some(m => m.role === 'user' && m.status === 'pending'); },
    awaitingConfirmation() { return this.currentMessages.some(m => m.role === 'user' && !m.backendSettled && m.status !== 'pending'); },
    hasUnresolved() { return this.currentMessages.some(m => this.isUnfinished(m)); },
    wsConnected() { return this.chatState.connectionStatus === 'ready'; },
    connectionLabel() {
      if (this.wsConnected) return this.chatState.modelReady ? '已连接' : '模型未配置';
      return ['connecting', 'handshaking'].includes(this.chatState.connectionStatus) ? '连接中…' : '未连接';
    },
    canSend() {
      return this.publicOnly && this.wsConnected && this.chatState.modelReady && !!this.inputMessage.trim()
        && this.inputLength <= 1000 && !this.isLoading && !this.awaitingConfirmation && !this.hasUnresolved;
    }
  },
  mounted() {
    this._chatClient = new ChatClient({
      ragMode: true,
      socketFactory: () => io(`${window.location.protocol}//${window.location.hostname}:5001/ws/rag`, {
        auth: { public_only: this.publicOnly },
        autoConnect: false, forceNew: true, path: '/socket.io/',
        transports: ['websocket', 'polling'], reconnectionAttempts: 5, timeout: 15000, retries: 0
      }),
      onChange: state => {
        const before = this.currentConversation;
        const after = state.conversations.find(c => c.id === state.currentConversationId);
        const previousLast = before && before.messages[before.messages.length - 1];
        const nextLast = after && after.messages[after.messages.length - 1];
        const scroll = !before || !after || before.id !== after.id || before.messages.length !== after.messages.length
          || (previousLast && nextLast && (previousLast.status !== nextLast.status || previousLast.error !== nextLast.error));
        this.chatState = state;
        if (scroll) this.$nextTick(() => this.scrollToBottom());
      }
    });
    window.addEventListener('pagehide', this.handlePageHide);
    window.addEventListener('pageshow', this.handlePageShow);
  },
  beforeDestroy() {
    window.removeEventListener('pagehide', this.handlePageHide);
    window.removeEventListener('pageshow', this.handlePageShow);
    if (this._chatClient) this._chatClient.dispose();
  },
  methods: {
    createNewChat() {
      if (this._chatClient.createConversation()) {
        if (window.innerWidth <= 768) this.sidebarVisible = false;
        this.focusInput();
      }
    },
    switchConversation(id) {
      this._chatClient.switchConversation(id);
      if (window.innerWidth <= 768) this.sidebarVisible = false;
      this.focusInput();
    },
    deleteConversation(id) {
      if (window.confirm('确定要删除这个对话吗？')) {
        this._chatClient.deleteConversation(id);
        this.$delete(this.drafts, id);
        if (this.editingId === id) this.cancelEdit();
      }
    },
    startEdit(conversation) {
      this.editingId = conversation.id; this.editingTitle = conversation.title;
      this.$nextTick(() => {
        const refs = this.$refs.editInput;
        const input = Array.isArray(refs) ? refs[0] : refs;
        if (input) { input.focus(); input.select(); }
      });
    },
    saveTitle(id) {
      if (this.editingId !== id) return;
      this._chatClient.renameConversation(id, this.editingTitle); this.cancelEdit();
    },
    cancelEdit() { this.editingId = null; this.editingTitle = ''; },
    toggleSidebar() { this.sidebarVisible = !this.sidebarVisible; },
    reconnect() {
      if (!this.publicOnly) {
        this._chatClient.pause('请先勾选公开数据确认框。');
        return;
      }
      this._chatClient.connect();
    },
    handlePublicOnlyChange() {
      if (this.publicOnly) this.reconnect();
      else this._chatClient.pause('已撤销确认，连接已暂停。');
    },
    dismissNotice() { this._chatClient.dismissNotice(); },
    sendMessage() {
      if (!this.canSend) return;
      const id = this.currentConversationId;
      if (this._chatClient.send(id, this.inputMessage)) this.$set(this.drafts, id, '');
    },
    quickStart(prompt) { this.inputMessage = prompt; this.sendMessage(); },
    handleInputKeydown(event) {
      if (event.key !== 'Enter' || event.shiftKey || event.isComposing || event.keyCode === 229) return;
      event.preventDefault(); this.sendMessage();
    },
    retryMessage(message) { if (this.publicOnly) this._chatClient.retry(this.currentConversationId, message.id); },
    abandonMessage(message) { this._chatClient.abandon(this.currentConversationId, message.id); this.focusInput(); },
    cancelCurrent() { this._chatClient.cancel(this.currentConversationId); },
    canRetry(message) { return this.publicOnly && message.retryable && this.wsConnected && this.chatState.modelReady && !this.isLoading; },
    isUnfinished(message) { return message.role === 'user' && FAILED_STATES.includes(message.status); },
    conversationPending(conversation) { return conversation.messages.some(m => m.role === 'user' && m.status === 'pending'); },
    formatMessage: formatChatMessage,
    messageTime(message) {
      if (message.time) return message.time;
      const date = new Date(message.createdAt);
      return Number.isNaN(date.getTime()) ? '' : date.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', hour12: false });
    },
    formatDate(value) {
      const date = new Date(value);
      if (Number.isNaN(date.getTime())) return '';
      return date.toLocaleString('zh-CN', { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false });
    },
    scrollToBottom() {
      const container = this.$refs.chatContent;
      if (container) container.scrollTop = this.currentMessages.length ? container.scrollHeight : 0;
    },
    focusInput() { this.$nextTick(() => { if (this.$refs.chatInput) this.$refs.chatInput.focus(); }); },
    handlePageHide() { this._chatClient.pause(); },
    handlePageShow(event) { if (event.persisted && this.publicOnly) this.reconnect(); },
    handleImageError(event) {
      event.target.onerror = null;
      event.target.src = 'data:image/svg+xml,' + encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40"><circle cx="20" cy="20" r="20" fill="#2c5aa0"/><text x="20" y="26" text-anchor="middle" fill="white" font-size="18">医</text></svg>');
    }
  }
};
</script>

<style scoped>
@import './AiChatModern.css';
.rag-public-confirm {
  display: flex; align-items: flex-start; gap: 7px;
  max-width: 1000px; margin: 0 auto 8px;
  font-size: 12px; color: #b6c8df; line-height: 1.6;
}
.rag-public-confirm input { margin-top: 4px; accent-color: #52a2e4; }
</style>
