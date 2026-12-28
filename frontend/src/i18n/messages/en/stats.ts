import zhCN from '../zh-CN/stats'

const en: typeof zhCN = {
  title: 'Platform Statistics',
  subtitle: 'Public overview of site-wide activity and problem-solving metrics',
  loadFailed: 'Failed to load statistics',
  updatedAt: 'Snapshot: {time}',
  kpi: {
    users: 'Registered Users',
    active7d: '{n} active in 7d',
    orgsAndPlans: 'Organizations / Plans',
    plansCount: '{n} training plans',
    problemsAndLists: 'Problems / Lists',
    listsCount: '{n} problem lists',
    submissions: 'Total Submissions',
    acAndRate: 'AC {ac} · {rate}% pass rate',
    totalTime: 'Total Runtime',
    totalTimeSub: 'Sum of all submission times',
    totalMemory: 'Total Memory',
    totalMemorySub: 'Sum of all submission memory',
    solvedPairs: 'Solved Pairs',
    solvedPairsSub: 'Unique user × problem ACs',
    recentSubmissions: '7d / 30d Submissions',
    recent30d: '{n} in last 30d',
  },
  duration: {
    ms: '{v} ms',
    s: '{v} s',
    min: '{v} min',
    h: '{v} h',
    d: '{v} d',
    year: '{v} yr',
  },
  trend: {
    title: '30-Day Submission Trend',
    subtitle: 'Daily total and accepted submissions (UTC)',
    totalLegend: 'Total',
    acLegend: 'Accepted (AC)',
    tooltip: '{date}: {total} total, {ac} AC',
    empty: 'No submissions in the last 30 days',
  },
  platforms: {
    title: 'Breakdown by OJ Platform',
    empty: 'No platform data yet',
    problems: '{n} problems',
    submissions: '{n} submissions',
    passRate: '{rate}% pass rate',
  },
  verdicts: {
    title: 'Verdict Distribution',
    empty: 'No submissions yet',
  },
}

export default en
