import zhCN from '../zh-CN/orgs'

// Generated from zh-CN via OpenCC (s2twp) and reviewed; edit freely.
const zhTW: typeof zhCN = {
  title: '組織',
  subtitle: '超級管理員全域性組織管理',
  create: '新建組織',
  loadFailed: '載入組織失敗',
  createWarning: '請填寫組織標識與名稱',
  created: '組織已建立',
  createFailed: '建立失敗',
  enabled: '組織已啟用',
  disabled: '組織已停用',
  delete: {
    title: '刪除「{name}」？',
    content: '將永久刪除該組織及其成員關係、邀請碼與計劃配置，無法恢復。',
    confirm: '刪除組織',
  },
  deleted: '組織已刪除',
  deleteFailed: '刪除失敗',
  empty: {
    title: '暫無組織',
    description: '建立第一個組織以管理成員與訓練計劃。',
  },
  table: {
    name: '組織名稱',
    slug: '標識',
    members: '成員',
    plans: '計劃',
    status: '狀態',
  },
  statusInactive: '已停用',
  manageMembers: '管理成員',
  form: {
    slug: '組織標識（URL Slug）',
    slugPlaceholder: '例如 sdut-2026（僅小寫字母、數字、-）',
    name: '組織名稱',
    namePlaceholder: '例如 演算法訓練組',
    description: '簡介（選填）',
    submit: '建立組織',
  },
}

export default zhTW
