import zhCN from '../zh-CN/shell'

const en: typeof zhCN = {
  nav: {
    plans: 'Plans',
    lists: 'Lists',
    submissions: 'Submissions',
    members: 'Members',
    invites: 'Invites',
    orgs: 'Orgs',
    jobs: 'Scheduled Jobs',
    logs: 'Scrape Logs',
    stats: 'Statistics',
    about: 'About',
  },
  bindings: 'Account Bindings',
  join: 'Join Organization',
  joinWithCode: 'Join with an invite code',
  login: 'Sign in',
  logout: 'Sign out',
  selectOrg: 'Select organization',
  personalSpace: 'Personal Space',
  orgNotFound: {
    title: 'Organization not found or inaccessible',
    description: 'You do not have access to organization "{slug}". Check the URL or contact an admin.',
    backAction: 'Back to my space',
  },
  notFound: {
    title: 'Page not found',
    description: 'The path "{path}" could not be found. It may have been moved or removed.',
    backAction: 'Go back',
    homeAction: 'Back to home',
  },
  theme: {
    label: 'Appearance',
    light: 'Light',
    dark: 'Dark',
    system: 'System',
  },
}

export default en
