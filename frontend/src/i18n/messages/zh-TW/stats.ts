import zhCN from '../zh-CN/stats'

const zhTW: typeof zhCN = {
  title: '全站統計',
  subtitle: '平台整體運行與解題數據概覽（公開可存取）',
  loadFailed: '載入統計數據失敗',
  updatedAt: '統計快照：{time}',
  kpi: {
    users: '註冊使用者',
    active7d: '近 7 天活躍 {n} 人',
    orgsAndPlans: '組織 / 訓練計劃',
    plansCount: '{n} 個訓練計劃',
    problemsAndLists: '收錄題目 / 題單',
    listsCount: '{n} 份題單',
    submissions: '累計提交',
    acAndRate: 'AC {ac} · 通過率 {rate}%',
    totalTime: '總運行時間',
    totalTimeSub: '所有提交耗時之和',
    totalMemory: '總記憶體',
    totalMemorySub: '所有提交記憶體之和',
    solvedPairs: '累計通過題次',
    solvedPairsSub: '使用者 × 題目去重 AC',
    recentSubmissions: '近 7 天 / 30 天提交',
    recent30d: '近 30 天共 {n} 次',
  },
  duration: {
    ms: '{v} 毫秒',
    s: '{v} 秒',
    min: '{v} 分鐘',
    h: '{v} 小時',
    d: '{v} 天',
    year: '{v} 年',
  },
  trend: {
    title: '近 30 天提交趨勢',
    subtitle: '依 UTC 日期統計每日總提交與通過次數',
    totalLegend: '總提交',
    acLegend: '通過 (AC)',
    tooltip: '{date}：總提交 {total}，通過 {ac}',
    empty: '近 30 天暫無提交數據',
  },
  platforms: {
    title: '各 OJ 平台分佈',
    empty: '暫無平台數據',
    problems: '{n} 題',
    submissions: '{n} 提交',
    passRate: '通過率 {rate}%',
  },
  verdicts: {
    title: '評測結果分佈',
    empty: '暫無提交記錄',
  },
}

export default zhTW
