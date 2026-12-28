import zhCN from '../zh-CN/plans'

// Generated from zh-CN via OpenCC (s2twp) and reviewed; edit freely.
const zhTW: typeof zhCN = {
  title: '計劃',
  subtitle: '{name} · 訓練計劃與進度追蹤',
  noOrgSubtitle: '請先加入或選擇組織',
  loadFailed: '載入計劃失敗',
  loadOptionsFailed: '載入題單或成員失敗',
  createFailed: '建立計劃失敗',
  created: '計劃已建立',
  deleteFailed: '刪除失敗',
  deleted: '計劃已刪除',
  create: {
    button: '新建計劃',
    title: '新建計劃',
    submit: '建立計劃',
    validate: '請填寫計劃名稱並至少選擇一個題單',
    nameLabel: '計劃名稱',
    namePlaceholder: '例如 2026 春季演算法基礎訓練',
    descriptionLabel: '說明（選填）',
    listsLabel: '綁定題單（可多選）',
    listsPlaceholder: '選擇至少一個題單',
    listOption: '{title} ({count}題)',
    listGlobalSuffix: ' · 全域性',
    membersLabel: '參與成員（留空 = 動態包含本組織全部成員）',
    membersPlaceholder: '留空表示自動包含組織所有成員（含後續新加入）',
    startLabel: '開始時間（選填）',
    endLabel: '截止時間（選填，區分補題）',
    hideOthersLabel: '對普通成員隱藏其他人的進度行',
  },
  noOrg: {
    title: '尚未加入組織',
    description: '憑邀請碼加入組織後，即可檢視參與的訓練計劃與做題進度矩陣。',
    action: '加入組織',
  },
  empty: {
    title: '暫無訓練計劃',
    description: '組織管理員可建立計劃，綁定一個或多個題單與成員，即時追蹤完成矩陣。',
  },
  card: {
    archived: '已歸檔',
    problemCount: '{n} 題',
    memberCount: '{n} 人',
    dueDate: '截止 {date}',
    solved: '通過',
    submitted: '提交',
    passRate: '通過率',
    openMatrix: '開啟進度大表 →',
    delete: '刪除',
  },
  delete: {
    title: '刪除計劃「{title}」？',
    content: '將移除該計劃的配置與成員關聯，不會刪除成員已有的提交記錄。',
    confirm: '刪除計劃',
    cancel: '取消',
  },
  cancel: '取消',
}

export default zhTW
