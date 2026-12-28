import zhCN from '../zh-CN/admin'

const en: typeof zhCN = {
  title: 'Scrape Logs',
  subtitle: 'Super admins only · {n} in total',
  loadFailed: 'Failed to load scrape logs',
  filter: {
    category: 'Type',
    platform: 'Platform',
    status: 'Status',
    search: 'Search target / summary / error',
  },
  action: {
    clearOld: 'Clear Old Logs',
    detail: 'Details',
  },
  clear: {
    title: 'Clear scrape logs older than 30 days?',
    content:
      'Only historical scrape logs older than 30 days are deleted; no business data is affected',
    confirm: 'Clear Logs',
    cancel: 'Cancel',
    done: 'Cleared {n} log | Cleared {n} logs',
    failed: 'Failed to clear logs',
  },
  empty: {
    title: 'No scrape logs yet',
    description:
      'Records appear here automatically after problem fetches, remote submits, '
      + 'submission syncs or list syncs',
  },
  category: {
    problem_fetch: 'Problem Fetch',
    remote_submit: 'Remote Submit',
    submission_sync: 'Submission Sync',
    plan_sync: 'Plan Sync',
    steps_sync: 'List Sync',
    sdut_global_sync: 'SDUTOJ Global Sync',
  },
  platform: {
    all: 'All Platforms',
    local: 'Local',
  },
  status: {
    success: 'Success',
    failed: 'Failed',
  },
  table: {
    time: 'Time',
    type: 'Type',
    platform: 'Platform',
    target: 'Target',
    status: 'Status',
    duration: 'Duration',
    user: 'User',
    summary: 'Summary',
  },
  detail: {
    status: 'Status: ',
    platform: 'Platform: ',
    duration: 'Duration: ',
    user: 'User: ',
    summary: 'Summary',
    error: 'Error',
    json: 'Structured Details',
  },
  jobs: {
    title: 'Scheduled Jobs',
    subtitle: 'Manage crawler schedules, pause/resume, and trigger immediate runs',
    loadFailed: 'Failed to load scheduled jobs',
    updateFailed: 'Failed to update job',
    updated: 'Job configuration saved',
    triggerDone: 'Manual run requested; worker will pick it up shortly',
    triggerFailed: 'Failed to trigger job',
    statusIdle: 'Idle',
    statusRunning: 'Running',
    statusQueued: 'Queued',
    lastSuccess: 'Last succeeded',
    lastFailed: 'Last failed',
    neverRun: 'Never run',
    intervalLabel: 'Interval (minutes)',
    saveInterval: 'Save',
    triggerNow: 'Run Now',
    lastRun: 'Last Run',
    nextRun: 'Next Run',
    duration: '{ms} ms',
    enabled: 'Enabled',
    disabled: 'Paused',
    viewLogs: 'View Scrape Logs',
  },
}

export default en
