import zhCN from '../zh-CN/matrix'

// Generated from zh-CN via OpenCC (s2twp) and reviewed; edit freely.
const zhTW: typeof zhCN = {
  title: '計劃進度',
  loadFailed: '載入計劃進度失敗',
  syncFailed: '同步失敗',
  syncDone: '同步完成：更新 {users} 人、{records} 條記錄',
  header: {
    dueDate: '截止 {date}',
    hiddenProgress: '僅本人可見他人隱藏',
    stats: '{members} 人 · {problems} 題',
    lastSync: '· 上次同步 {time}',
  },
  toolbar: {
    listPlaceholder: '全部題單',
    specialtyPlaceholder: '全部章節',
    memberPlaceholder: '篩選成員',
    byMember: '按成員',
    byProblem: '按題目',
    sync: '同步',
  },
  menu: {
    collapseAll: '摺疊全部章節',
    expandAll: '展開全部章節',
    exportCsv: '匯出 CSV',
    exportXlsx: '匯出 Excel (.xlsx)',
  },
  empty: {
    title: '暫無可展示的資料',
    description: '請檢查篩選條件，或確認該計劃已綁定包含題目的題單。',
  },
  table: {
    member: '成員',
    solved: '完成',
    onTime: '按時',
    subtotal: '小計',
    passRateSummary: '題目通過人數（通過率）',
    specialty: '一級分類',
    topic: '二級標籤',
    problem: '題目',
    passRate: '通過率',
  },
  group: {
    uncategorized: '未分類',
    otherTopic: '其他',
    problemCount: '{n} 題',
    subtotalCollapsed: '小計（已摺疊 {count} 題）',
  },
  drawer: {
    openProblem: '開啟題目',
    loading: '載入提交記錄中...',
    emptyTitle: '暫無提交記錄',
    emptyDescription: '該成員尚未在站內或已同步的遠端 OJ 記錄中提交此題。',
    sourceSite: '站內',
    sourceSynced: '同步',
    remoteRecord: '原站記錄',
    viewCode: '檢視程式碼',
    hideCode: '收起程式碼',
    sourceCode: '原始碼',
    copy: '複製',
    loadSubmissionsFailed: '載入提交記錄失敗',
    codeCopied: '已複製程式碼',
  },
}

export default zhTW
