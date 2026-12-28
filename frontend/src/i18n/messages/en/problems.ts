import zhCN from '../zh-CN/problems'

const en: typeof zhCN = {
  loadFailed: 'Failed to load problem',
  loading: 'Loading and fetching statement...',
  loadMore: 'Loading...',
  timeLimit: 'Time limit {ms} ms',
  memoryLimit: 'Memory limit {kb} KB',
  action: {
    refreshStatement: 'Refresh Statement',
    sourceLink: 'Original Problem',
    bindFirst: 'Bind {platform} first',
    submit: 'Submit',
    goSubmit: 'Submit on {platform}',
    syncSubmissions: 'Sync Submissions',
  },
  statement: {
    description: 'Description',
    input: 'Input Format',
    output: 'Output Format',
    samples: 'Samples',
    sampleInput: 'Input #{n}',
    sampleOutput: 'Output #{n}',
    hint: 'Hint',
    unavailable: 'Could not fetch the statement for this problem',
    unavailableHint:
      'Click "Original Problem" in the top right to read it on the source OJ, then come back to submit or sync results.',
  },
  editor: {
    languagePlaceholder: 'Select language',
  },
  trackOnly: {
    title: '{platform} problems must be submitted on the original site',
    description:
      'After an accepted submission on the original OJ, click "Sync Submissions" or wait for the scheduled sync; progress is counted automatically.',
  },
  submissions: {
    title: 'My Submissions ({count})',
    empty: 'No submissions yet',
  },
  message: {
    refreshDone: 'Statement cache refreshed',
    refreshFailed: 'Failed to refresh statement',
    codeRequired: 'Please select a language and enter your code',
    submitFailed: 'Submit failed',
    syncDone: 'Sync finished, {count} records updated',
    syncFailed: 'Sync failed',
    copied: 'Copied',
  },
}

export default en
