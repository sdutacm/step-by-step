import zhCN from '../zh-CN/bindings'

const en: typeof zhCN = {
  title: 'Account Bindings',
  subtitle:
    'Configure remote OJ accounts to submit in-app and sync off-site solving progress',
  loadFailed: 'Failed to load bindings',
  status: {
    bound: 'Bound',
    expired: 'Session Expired',
    unbound: 'Not Bound',
  },
  syncOnly: 'Sync only',
  handle: 'Handle',
  lastSync: 'Last sync: {time}',
  neverSynced: 'Never synced',
  unboundHint: 'Bind this account to automatically sync AC records from this platform{extra}.',
  unboundHintSubmit: ' and submit in-app',
  action: {
    sync: 'Sync',
    full: 'Full Sync',
    check: 'Check',
    update: 'Update',
    unbind: 'Unbind',
    bind: 'Bind Account',
  },
  bind: {
    title: 'Bind {label}',
    tabPassword: 'Password',
    tabCookie: 'Cookie / cURL',
    username: 'Username',
    usernamePlaceholder: 'Remote OJ username',
    password: 'Password',
    persist: 'Encrypt and save credentials to re-login automatically when the session expires',
    curlLabel: 'cURL command copied from the browser',
    curlPlaceholder: 'In developer tools, choose Copy as cURL and paste it here',
    cfApiHint: 'Generate an API Key and Secret on the Codeforces Settings → API page:',
    cfHandle: 'Codeforces Handle',
    cfHandlePlaceholder: 'e.g. tourist',
    apiKey: 'API Key',
    apiSecret: 'API Secret',
    cancel: 'Cancel',
    submit: 'Verify & Save',
  },
  message: {
    bindSuccess: '{label} bound successfully',
    bindFailed: 'Failed to bind',
    checkValid: '{label} session is valid',
    checkExpired: '{label} session has expired, please rebind',
    checkFailed: 'Failed to check {label}',
    syncFull: 'full sync',
    syncIncremental: 'incremental sync',
    syncDone:
      '{label} {mode} complete, {n} record added or updated | '
      + '{label} {mode} complete, {n} records added or updated',
    syncFailed: '{label} sync failed',
    unbindSuccess: 'Unbound {label}',
    unbindFailed: 'Failed to unbind',
  },
}

export default en
