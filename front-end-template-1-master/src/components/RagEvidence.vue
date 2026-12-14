<template>
  <div v-if="evidenceItems.length || message.disclaimer || message.ragStatus" class="rag-evidence">
    <div v-if="evidenceItems.length" class="evidence-heading">参考证据（{{ evidenceItems.length }}）</div>
    <details v-for="item in evidenceItems" :key="item.citation_id" class="evidence-item">
      <summary>[{{ item.citation_id }}] {{ item.doc_id }}</summary>
      <div class="evidence-text">{{ item.text }}</div>
      <div class="evidence-source">来源：{{ item.source_ref }}</div>
    </details>
    <div v-if="message.disclaimer" class="evidence-source">{{ message.disclaimer }}</div>
    <div v-if="timing" class="evidence-source">{{ timing }}</div>
  </div>
</template>

<script>
export default {
  name: 'RagEvidence',
  props: { message: { type: Object, default: () => ({}) },
           citations: { type: Array, default: null } },
  computed: {
    // Preserve compatibility with the previously proposed citations-only API.
    evidenceItems() { return this.citations || this.message.citations || []; },
    timing() {
      const result = [];
      if (Number.isFinite(this.message.retrievalSeconds))
        result.push('检索 ' + this.message.retrievalSeconds.toFixed(2) + 's');
      if (Number.isFinite(this.message.totalSeconds))
        result.push('总耗时 ' + this.message.totalSeconds.toFixed(2) + 's');
      return result.join(' · ');
    }
  }
};
</script>

<style scoped>
.rag-evidence { margin-top: 10px; padding-top: 10px; border-top: 1px solid rgba(82,162,228,.2); }
.evidence-heading { color: #82c4f4; font-size: 13px; margin-bottom: 8px; }
.evidence-item { margin-bottom: 8px; padding: 10px 12px; background: rgba(82,162,228,.05); border: 1px solid rgba(82,162,228,.25); border-radius: 8px; }
.evidence-item summary { color: #82c4f4; cursor: pointer; font-size: 13px; overflow-wrap: anywhere; }
.evidence-text { color: #e0e0e0; font-size: 13px; line-height: 1.8; white-space: pre-wrap; overflow-wrap: anywhere; margin-top: 10px; }
.evidence-source { color: #b6c8df; font-size: 12px; margin-top: 8px; overflow-wrap: anywhere; }
</style>
