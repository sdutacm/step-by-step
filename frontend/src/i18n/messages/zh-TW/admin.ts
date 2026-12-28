import zhCN from '../zh-CN/admin'

// Generated from zh-CN via OpenCC (s2twp) and reviewed; edit freely.
const zhTW: typeof zhCN = {
  title: '抓取日誌',
  subtitle: '僅超級管理員可見 · 共 {n} 條',
  loadFailed: '載入抓取日誌失敗',
  filter: {
    category: '型別',
    platform: '平台',
    status: '狀態',
    search: '搜尋目標 / 摘要 / 錯誤',
  },
  action: {
    clearOld: '清理舊日誌',
    detail: '詳情',
  },
  clear: {
    title: '清理 30 天前的抓取日誌？',
    content: '僅刪除 30 天前的歷史抓取日誌，不影響任何業務資料。',
    confirm: '清理日誌',
    cancel: '取消',
    done: '已清理 {n} 條日誌',
    failed: '清理失敗',
  },
  empty: {
    title: '暫無抓取日誌',
    description:
      '執行題面抓取、遠端提交、提交同步或題單同步後，記錄會自動出現在這裡。',
  },
  category: {
    problem_fetch: '題面抓取',
    remote_submit: '遠端提交',
    submission_sync: '提交同步',
    plan_sync: '計劃同步',
    steps_sync: '題單同步',
  },
  platform: {
    all: '全部平台',
    local: '本地',
  },
  status: {
    success: '成功',
    failed: '失敗',
  },
  table: {
    time: '時間',
    type: '型別',
    platform: '平台',
    target: '目標',
    status: '狀態',
    duration: '耗時',
    user: '使用者',
    summary: '摘要',
  },
  detail: {
    status: '狀態：',
    platform: '平台：',
    duration: '耗時：',
    user: '使用者：',
    summary: '摘要',
    error: '錯誤資訊',
    json: '結構化詳情',
  },
}

export default zhTW
