import zhCN from '../zh-CN/submissions'

// Generated from zh-CN via OpenCC (s2twp) and reviewed; edit freely.
const zhTW: typeof zhCN = {
  title: '提交記錄',
  subtitle: '{scope} · 第 {page} 頁',
  scope: {
    mine: '僅看自己',
    org: '{name} 成員',
    all: '全部可見記錄',
  },
  filter: {
    onlyMine: '只看自己',
    platform: '平台',
    verdict: '結果',
    source: '來源',
    searchPlaceholder: '搜尋成員 / 題目',
    sourceSite: '站內提交',
    sourceRemote: '遠端同步',
  },
  table: {
    time: '提交時間',
    member: '成員',
    problem: '題目',
    verdict: '結果',
    language: '語言',
    timeMemory: '耗時 / 記憶體',
    source: '來源',
    sourceSite: '站內',
    sourceRemote: '同步',
    code: '程式碼',
    viewRemote: '檢視原 OJ 提交',
  },
  empty: {
    title: '暫無提交記錄',
    description: '調整篩選條件，或在題目頁面提交程式碼、在帳號綁定頁同步遠端記錄。',
  },
  drawer: {
    title: '{name} · {problem}',
    loading: '載入提交詳情中...',
    copyCode: '複製程式碼',
    noCode: '該記錄無站內原始碼。',
  },
  pagination: {
    first: '首頁',
    prev: '上一頁',
    next: '下一頁',
    pageIndicator: '第 {page} 頁',
    perPage: '{n} 條 / 頁',
  },
  message: {
    loadFailed: '載入提交記錄失敗',
    codeLoadFailed: '載入程式碼失敗',
    copiedCode: '已複製程式碼',
  },
}

export default zhTW
