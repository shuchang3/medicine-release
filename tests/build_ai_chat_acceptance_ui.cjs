// Build an isolated browser harness from the real Vue 2 component and helpers.
// Only the socket factory is redirected to this harness's own mock server.
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const { createRequire } = require('node:module');
const root = path.resolve(__dirname, '..');
const frontend = path.join(root, 'front-end-template-1-master');
const appRequire = createRequire(path.join(frontend, 'package.json'));
const compiler = appRequire('vue-template-compiler');
const babel = appRequire('@babel/core');
const { compileStyle } = appRequire('@vue/component-compiler-utils');
const dest = path.join(root, 'deploy/.run/ai-chat-acceptance-ui');
fs.mkdirSync(path.join(dest, 'assets'), { recursive: true });
const read = name => fs.readFileSync(path.join(frontend, name), 'utf8');
const parsed = compiler.parseComponent(read('src/views/AiChat.vue'));
const template = compiler.compile(parsed.template.content);
if (template.errors.length) throw new Error(template.errors.join('\n'));
const scoped = compileStyle({ source: read('src/views/AiChatModern.css'),
  filename: 'AiChatModern.css', id: 'data-v-ai-acceptance', scoped: true });
if (scoped.errors.length) throw new Error(scoped.errors.join('\n'));
const commonjs = source => babel.transformSync(source, { babelrc: false, configFile: false,
  plugins: [appRequire.resolve('@babel/plugin-transform-modules-commonjs')] }).code;
const bundle = `(() => {
  const modules = {};
  const ioFactory = (ignored, options) => window.io('/ws/chat', { ...options, transports: ['websocket'] });
  const require = name => {
    if (name === 'socket.io-client') return ioFactory;
    if (name === 'marked') return { marked: window.marked };
    if (modules[name]) return modules[name].exports;
    throw new Error('Unexpected harness dependency: ' + name);
  };
  const load = (name, factory) => { const module = { exports: {} }; modules[name] = module; factory(require, module, module.exports); };
  load('../utils/aiChatClient', (require, module, exports) => {${commonjs(read('src/utils/aiChatClient.js'))}\n});
  load('../utils/aiChatMarkdown', (require, module, exports) => {${commonjs(read('src/utils/aiChatMarkdown.js'))}\n});
  load('view', (require, module, exports) => {${commonjs(parsed.script.content)}\n});
  const component = modules.view.exports.default;
  component.render = new Function(${JSON.stringify(template.render)});
  component.staticRenderFns = ${JSON.stringify(template.staticRenderFns)}.map(code => new Function(code));
  component._scopeId = 'data-v-ai-acceptance';
  new Vue({ render: h => h(component) }).$mount('#app');
})();`;
fs.writeFileSync(path.join(dest, 'app.js'), bundle);
fs.writeFileSync(path.join(dest, 'chat.css'), scoped.code);
for (const [source, target] of [
  ['node_modules/vue/dist/vue.runtime.min.js', 'vue.js'],
  ['node_modules/socket.io-client/dist/socket.io.min.js', 'socket.io.js'],
  ['node_modules/marked/marked.min.js', 'marked.js'],
  ['src/assets/doctor-avatar.svg', 'assets/doctor-avatar.svg'],
]) fs.copyFileSync(path.join(frontend, source), path.join(dest, target));
fs.writeFileSync(path.join(dest, 'index.html'), `<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>AI 对话模拟验收</title>
<link rel="stylesheet" href="/chat.css"><style>body{margin:0;background:#051231;font-family:Arial,sans-serif}
.test-banner{padding:12px;color:#b6c8df;font-size:14px}#app{margin:0 12px}</style></head><body>
<div class="test-banner">AI 对话验收页 · 模拟模型（不调用 DeepSeek）</div><div id="app"></div>
<script src="/vue.js"></script><script src="/socket.io.js"></script><script src="/marked.js"></script><script src="/app.js"></script></body></html>`);
const manifest = {};
for (const file of ['src/views/AiChat.vue', 'src/views/AiChatModern.css', 'src/utils/aiChatClient.js', 'src/utils/aiChatMarkdown.js']) {
  manifest[file] = crypto.createHash('sha256').update(read(file)).digest('hex');
}
fs.writeFileSync(path.join(dest, 'source-manifest.json'), JSON.stringify(manifest, null, 2));
console.log('Built acceptance UI:', dest);
