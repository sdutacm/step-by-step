import zhCN from '../zh-CN/auth'

// Generated from zh-CN via OpenCC (s2twp) and reviewed; edit freely.
const zhTW: typeof zhCN = {
  login: {
    subtitle: '使用 SDUTOJ 帳號直接登入，首次登入將自動啟用並綁定你的 SDUTOJ 會話。',
    usernameLabel: 'SDUTOJ 使用者名稱',
    usernamePlaceholder: '輸入 SDUTOJ 使用者名稱',
    passwordLabel: '密碼',
    passwordPlaceholder: '輸入 SDUTOJ 密碼',
    submit: '登入',
    warning: '請輸入 SDUTOJ 使用者名稱和密碼',
    failed: '登入失敗，請稍後重試',
  },
  join: {
    title: '加入組織',
    subtitle: '輸入組織管理員提供的邀請碼加入對應組織',
    codeLabel: '邀請碼',
    codePlaceholder: '例如 A1B2C3D4',
    displayNameLabel: '真實姓名（選填）',
    displayNamePlaceholder: '在組織進度大表中展示的名稱',
    studentIdLabel: '學號 / 編號（選填）',
    studentIdPlaceholder: '便於管理員按學號排序與核對',
    submit: '加入組織',
    warning: '請輸入邀請碼',
    success: '已加入組織「{name}」',
    pending: '已提交加入「{name}」的申請，等待管理員審批',
    failed: '加入失敗',
  },
}

export default zhTW
