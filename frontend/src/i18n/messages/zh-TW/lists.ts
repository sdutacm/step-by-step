import zhCN from '../zh-CN/lists'

// Generated from zh-CN via OpenCC (s2twp) and reviewed; edit freely.
const zhTW: typeof zhCN = {
  title: '題單',
  subtitle: '全域性內建階梯題單與當前組織私有題單',
  action: {
    syncSteps: '同步內建 steps',
    create: '新建題單',
    view: '檢視',
    clone: '克隆到本組織',
  },
  orgSection: '組織私有題單（{count}）',
  globalSection: '全域性題單（{count}）',
  orgEmpty: '當前組織還沒有私有題單，可從下方全域性題單克隆或新建。',
  globalEmpty: {
    title: '暫無全域性題單',
    description: '超管可點選右上角「同步內建 steps」匯入內建 8 份經典題單。',
  },
  item: {
    itemCount: '{n} 題',
    builtin: '內建',
  },
  create: {
    title: '新建題單',
    nameLabel: '題單名稱',
    namePlaceholder: '例如 演算法入門第 1 周',
    descLabel: '簡介（選填）',
  },
  message: {
    loadFailed: '載入題單失敗',
    syncDone:
      '已同步 {lists} 份內建題單（{items} 題，新增 {created} 題）',
    syncFailed: '同步失敗',
    titleRequired: '請輸入題單名稱',
    createFailed: '建立失敗',
    orgRequired: '請先在左側選擇目標組織',
    cloneDone: '已克隆到當前組織',
    cloneFailed: '克隆失敗',
  },
  detail: {
    title: '題單詳情',
    subtitle: '共 {count} 題',
    filterSpecialty: '全部章節',
    searchPlaceholder: '搜尋題號 / 標題 / 知識點',
    edit: '編輯題目',
    delete: '刪除',
    empty: {
      title: '暫無題目',
      description: '點選「編輯題目」新增 SDUTOJ、OpenJudge 或 Codeforces/Gym 題目。',
    },
    groupCount: '{n} 題',
    original: '原題',
    editModal: {
      title: '編輯題單題目',
      idPlaceholder: '題號',
      titlePlaceholder: '標題（選填）',
      specialtyPlaceholder: '章節',
      topicPlaceholder: '知識點',
      removeRow: '刪',
      addRow: '新增一行',
      save: '儲存題單',
    },
    message: {
      loadFailed: '載入題單失敗',
      saved: '題單題目已儲存',
      saveFailed: '儲存失敗',
      deleteTitle: '刪除題單「{title}」？',
      deleteContent: '若該題單已被計劃綁定，需先從計劃中移除後才能刪除。',
      deleteConfirm: '刪除題單',
      deleteDone: '題單已刪除',
      deleteFailed: '刪除失敗',
    },
  },
}

export default zhTW
