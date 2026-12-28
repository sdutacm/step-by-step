import zhCN from '../zh-CN/invites'

// Generated from zh-CN via OpenCC (s2twp) and reviewed; edit freely.
const zhTW: typeof zhCN = {
  title: '邀請碼',
  subtitle: '生成可開關的邀請碼或連結供成員自助加入組織',
  generate: '生成邀請碼',
  loadFailed: '載入邀請碼失敗',
  generated: '邀請碼已生成',
  generateFailed: '生成失敗',
  copied: '已複製邀請連結',
  empty: {
    title: '暫無邀請碼',
    description: '生成邀請碼後，成員登入後輸入邀請碼或開啟連結即可加入。',
  },
  table: {
    code: '邀請碼',
    joinMode: '加入方式',
    usage: '已使用 / 上限',
    enabled: '啟用',
  },
  mode: {
    approval: '需管理員審批',
    direct: '直接加入',
  },
  unlimited: '不限',
  copyLink: '複製連結',
  form: {
    requireApproval: '加入後需要管理員審批',
    maxUses: '最大使用次數（留空不限）',
    submit: '生成',
  },
}

export default zhTW
