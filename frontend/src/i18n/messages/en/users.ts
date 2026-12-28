import zhCN from '../zh-CN/users'

const en: typeof zhCN = {
  title: 'User Profile',
  loadFailed: 'Failed to load user profile',
  loading: 'Loading...',
  notFound: {
    title: 'Cannot view this profile',
    description: 'This user does not exist, or is not in the same organization as you.',
  },
  boundHandleFallback: 'Bound',
  stats: {
    solved: 'Total AC',
    submissions: 'Submissions',
    activeDays: 'Active Days',
    longestStreak: 'Longest Streak',
  },
  heatmap: {
    title: 'Submission Heatmap',
    summary: '{range}: {n} submissions · {days} active days',
    rangeLastYear: 'Past year',
    rangeLastYearButton: 'Past Year',
    rangeYear: '{year}',
    currentStreak: 'Current streak: {n} days',
    platformColon: ': ',
    solvedUnit: 'problems solved',
    weekday: {
      1: 'Mon',
      3: 'Wed',
      5: 'Fri',
    },
    month: {
      1: 'Jan',
      2: 'Feb',
      3: 'Mar',
      4: 'Apr',
      5: 'May',
      6: 'Jun',
      7: 'Jul',
      8: 'Aug',
      9: 'Sep',
      10: 'Oct',
      11: 'Nov',
      12: 'Dec',
    },
    cell: '{date}: {count} submissions{ac}',
    cellAc: ' ({n} AC)',
    legendLess: 'Less',
    legendMore: 'More',
  },
  recent: {
    title: 'Recent Submissions',
    empty: 'No submissions yet',
  },
  rating: {
    title: 'Codeforces Rating',
    current: 'Current: ',
    max: 'Max: ',
    contestCount: '{n} rated contest | {n} rated contests',
    rank: 'Rank #{rank}',
    empty: 'No rated contests yet',
  },
}

export default en
