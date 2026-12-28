import zhCN from '../zh-CN/invites'

const en: typeof zhCN = {
  title: 'Invite Codes',
  subtitle: 'Generate toggleable invite codes or links so members can join on their own',
  generate: 'Generate Code',
  loadFailed: 'Failed to load invite codes',
  generated: 'Invite code generated',
  generateFailed: 'Failed to generate',
  copied: 'Invite link copied',
  empty: {
    title: 'No invite codes yet',
    description:
      'Once you generate an invite code, members can join by entering the code or opening the link after signing in',
  },
  table: {
    code: 'Code',
    joinMode: 'Join mode',
    usage: 'Used / Limit',
    enabled: 'Enabled',
  },
  mode: {
    approval: 'Requires approval',
    direct: 'Direct join',
  },
  unlimited: 'Unlimited',
  copyLink: 'Copy Link',
  form: {
    requireApproval: 'Require admin approval to join',
    maxUses: 'Max uses (leave blank for unlimited)',
    submit: 'Generate',
  },
}

export default en
