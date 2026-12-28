import zhCN from '../zh-CN/orgs'

const en: typeof zhCN = {
  title: 'Orgs',
  subtitle: 'Global organization management for superadmins',
  create: 'New Organization',
  loadFailed: 'Failed to load organizations',
  createWarning: 'Enter an organization slug and name',
  created: 'Organization created',
  createFailed: 'Failed to create',
  enabled: 'Organization enabled',
  disabled: 'Organization disabled',
  delete: {
    title: 'Delete "{name}"?',
    content:
      'This permanently deletes the organization with its memberships, invite codes and plan settings. This cannot be undone',
    confirm: 'Delete Organization',
  },
  deleted: 'Organization deleted',
  deleteFailed: 'Failed to delete',
  empty: {
    title: 'No organizations yet',
    description: 'Create your first organization to manage members and training plans',
  },
  table: {
    name: 'Name',
    slug: 'Slug',
    members: 'Members',
    plans: 'Plans',
    status: 'Status',
  },
  statusInactive: 'Disabled',
  manageMembers: 'Members',
  form: {
    slug: 'Organization slug (URL)',
    slugPlaceholder: 'e.g. sdut-2026 (lowercase letters, digits and - only)',
    name: 'Organization name',
    namePlaceholder: 'e.g. Algorithm Training Group',
    description: 'Description (optional)',
    submit: 'Create Organization',
  },
}

export default en
