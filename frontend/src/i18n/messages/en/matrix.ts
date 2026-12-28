import zhCN from '../zh-CN/matrix'

const en: typeof zhCN = {
  title: 'Plan Progress',
  loadFailed: 'Failed to load plan progress',
  syncFailed: 'Sync failed',
  syncDone: 'Sync complete: {users} members and {records} records updated',
  header: {
    dueDate: 'Due {date}',
    hiddenProgress: "Others' progress hidden",
    stats: '{members} members · {problems} problems',
    lastSync: '· Last sync {time}',
  },
  toolbar: {
    listPlaceholder: 'All lists',
    specialtyPlaceholder: 'All sections',
    memberPlaceholder: 'Filter members',
    byMember: 'By member',
    byProblem: 'By problem',
    sync: 'Sync',
  },
  menu: {
    collapseAll: 'Collapse All Sections',
    expandAll: 'Expand All Sections',
    exportCsv: 'Export CSV',
    exportXlsx: 'Export Excel (.xlsx)',
  },
  empty: {
    title: 'No data to display',
    description:
      'Check your filters, or confirm the plan is bound to a problem list that contains problems.',
  },
  table: {
    member: 'Member',
    solved: 'Solved',
    onTime: 'On time',
    subtotal: 'Subtotal',
    passRateSummary: 'Solvers (pass rate)',
    specialty: 'Specialty',
    topic: 'Topic',
    problem: 'Problem',
    passRate: 'Pass rate',
  },
  group: {
    uncategorized: 'Uncategorized',
    otherTopic: 'Other',
    problemCount: '{n} problem | {n} problems',
    subtotalCollapsed: 'Subtotal ({count} problems collapsed)',
  },
  drawer: {
    openProblem: 'Open Problem',
    loading: 'Loading submissions...',
    emptyTitle: 'No submissions yet',
    emptyDescription:
      'This member has not submitted this problem on the site or in synced remote OJ records.',
    sourceSite: 'Site',
    sourceSynced: 'Synced',
    remoteRecord: 'Remote record',
    viewCode: 'View code',
    hideCode: 'Hide code',
    sourceCode: 'Source code',
    copy: 'Copy',
    loadSubmissionsFailed: 'Failed to load submissions',
    codeCopied: 'Code copied',
  },
}

export default en
