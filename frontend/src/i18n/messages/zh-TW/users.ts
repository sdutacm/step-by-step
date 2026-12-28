import zhCN from '../zh-CN/users'

// Generated from zh-CN via OpenCC (s2twp) and reviewed; edit freely.
const zhTW: typeof zhCN = {
  title: '使用者主頁',
  loadFailed: '載入使用者主頁失敗',
  loading: '載入中...',
  notFound: {
    title: '無法檢視該使用者主頁',
    description: '使用者不存在，或你與該使用者不在同一組織中。',
  },
  boundHandleFallback: '已綁',
  stats: {
    solved: '累計 AC',
    submissions: '總提交',
    activeDays: '活躍天數',
    longestStreak: '最長連續',
  },
  heatmap: {
    title: '提交熱力圖',
    summary: '{range}共 {n} 次提交 · 活躍 {days} 天',
    rangeLastYear: '過去一年',
    rangeLastYearButton: '近一年',
    rangeYear: '{year} 年',
    currentStreak: '當前連續 {n} 天',
    platformColon: '：',
    solvedUnit: '題 AC',
    weekday: {
      1: '一',
      3: '三',
      5: '五',
    },
    month: {
      1: '1月',
      2: '2月',
      3: '3月',
      4: '4月',
      5: '5月',
      6: '6月',
      7: '7月',
      8: '8月',
      9: '9月',
      10: '10月',
      11: '11月',
      12: '12月',
    },
    cell: '{date}：{count} 次提交{ac}',
    cellAc: '（{n} 次 AC）',
    legendLess: '少',
    legendMore: '多',
  },
  recent: {
    title: '最近提交',
    empty: '暫無提交記錄',
  },
  rating: {
    title: 'Codeforces Rating',
    current: '當前：',
    max: '最高：',
    contestCount: '{n} 場計分賽',
    rank: 'Rank #{rank}',
    empty: '暫無計分比賽記錄',
  },
}

export default zhTW
