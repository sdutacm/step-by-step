export default {
  loadFailed: '加载题目失败',
  loading: '正在加载与抓取题面...',
  loadMore: '加载中...',
  timeLimit: '时间限制 {ms} ms',
  memoryLimit: '内存限制 {kb} KB',
  action: {
    refreshStatement: '刷新题面',
    sourceLink: '原题链接',
    bindFirst: '先绑定 {platform}',
    submit: '提交代码',
    goSubmit: '前往 {platform} 提交',
    syncSubmissions: '同步提交记录',
  },
  statement: {
    description: '题目描述',
    input: '输入格式',
    output: '输出格式',
    samples: '样例',
    sampleInput: '输入 #{n}',
    sampleOutput: '输出 #{n}',
    hint: '提示',
    unavailable: '未能自动抓取该题的站内题面',
    unavailableHint:
      '你可以直接点击右上角「原题链接」前往原 OJ 阅读题面，随后回到本站提交或同步结果。',
  },
  editor: {
    languagePlaceholder: '选择语言',
  },
  trackOnly: {
    title: '{platform} 需在原站提交',
    description:
      '在原 OJ 提交通过后，点击「同步提交记录」或等待定时同步，进度将自动计入计划大表格。',
  },
  submissions: {
    title: '我的提交记录（{count}）',
    empty: '暂无提交记录',
  },
  message: {
    refreshDone: '已刷新题面缓存',
    refreshFailed: '刷新题面失败',
    codeRequired: '请选择语言并输入代码',
    submitFailed: '提交失败',
    syncDone: '同步完成，更新 {count} 条记录',
    syncFailed: '同步失败',
    copied: '已复制',
  },
}
