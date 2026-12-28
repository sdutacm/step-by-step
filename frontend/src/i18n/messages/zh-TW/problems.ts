import zhCN from '../zh-CN/problems'

// Generated from zh-CN via OpenCC (s2twp) and reviewed; edit freely.
const zhTW: typeof zhCN = {
  loadFailed: '載入題目失敗',
  loading: '正在載入與抓取題面...',
  loadMore: '載入中...',
  timeLimit: '時間限制 {ms} ms',
  memoryLimit: '記憶體限制 {kb} KB',
  action: {
    refreshStatement: '重新整理題面',
    sourceLink: '原題連結',
    bindFirst: '先綁定 {platform}',
    submit: '提交程式碼',
    goSubmit: '前往 {platform} 提交',
    syncSubmissions: '同步提交記錄',
  },
  statement: {
    description: '題目描述',
    input: '輸入格式',
    output: '輸出格式',
    samples: '樣例',
    sampleInput: '輸入 #{n}',
    sampleOutput: '輸出 #{n}',
    hint: '提示',
    unavailable: '未能自動抓取該題的站內題面',
    unavailableHint:
      '你可以直接點選右上角「原題連結」前往原 OJ 閱讀題面，隨後回到本站提交或同步結果。',
  },
  editor: {
    languagePlaceholder: '選擇語言',
  },
  trackOnly: {
    title: '{platform} 需在原站提交',
    description:
      '在原 OJ 提交通過後，點選「同步提交記錄」或等待定時同步，進度將自動計入計劃大表格。',
  },
  submissions: {
    title: '我的提交記錄（{count}）',
    empty: '暫無提交記錄',
  },
  message: {
    refreshDone: '已重新整理題面快取',
    refreshFailed: '重新整理題面失敗',
    codeRequired: '請選擇語言並輸入程式碼',
    submitFailed: '提交失敗',
    syncDone: '同步完成，更新 {count} 條記錄',
    syncFailed: '同步失敗',
    copied: '已複製',
  },
}

export default zhTW
