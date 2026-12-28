import zhCN from '../zh-CN/submissions'

const en: typeof zhCN = {
  title: 'Submissions',
  subtitle: '{scope} · Page {page}',
  scope: {
    mine: 'Mine only',
    org: '{name} members',
    all: 'All visible',
  },
  filter: {
    onlyMine: 'Mine',
    platform: 'Platform',
    verdict: 'Result',
    source: 'Source',
    searchPlaceholder: 'Search member / problem',
    sourceSite: 'Site',
    sourceRemote: 'Remote sync',
  },
  table: {
    time: 'Submitted',
    member: 'Member',
    problem: 'Problem',
    verdict: 'Result',
    language: 'Language',
    timeMemory: 'Time / Memory',
    source: 'Source',
    sourceSite: 'Site',
    sourceRemote: 'Synced',
    code: 'Code',
    viewRemote: 'View on original OJ',
  },
  empty: {
    title: 'No submissions',
    description: 'Adjust the filters, or submit code on a problem page or sync remote records on the bindings page.',
  },
  drawer: {
    title: '{name} · {problem}',
    loading: 'Loading submission...',
    copyCode: 'Copy Code',
    noCode: 'No source code is stored for this record.',
  },
  pagination: {
    first: 'First',
    prev: 'Previous',
    next: 'Next',
    pageIndicator: 'Page {page}',
    perPage: '{n} / page',
  },
  message: {
    loadFailed: 'Failed to load submissions',
    codeLoadFailed: 'Failed to load code',
    copiedCode: 'Code copied',
  },
}

export default en
