import zhCN from '../zh-CN/plans'

const en: typeof zhCN = {
  title: 'Plans',
  subtitle: '{name} · Training plans & progress tracking',
  noOrgSubtitle: 'Join or select an organization first',
  loadFailed: 'Failed to load plans',
  loadOptionsFailed: 'Failed to load problem lists or members',
  createFailed: 'Failed to create plan',
  created: 'Plan created',
  deleteFailed: 'Failed to delete',
  deleted: 'Plan deleted',
  create: {
    button: 'New Plan',
    title: 'New Plan',
    submit: 'Create Plan',
    validate: 'Enter a plan title and select at least one problem list',
    nameLabel: 'Plan title',
    namePlaceholder: 'e.g. Spring 2026 Algorithm Fundamentals',
    descriptionLabel: 'Description (optional)',
    listsLabel: 'Problem lists (multiple allowed)',
    listsPlaceholder: 'Select at least one problem list',
    listOption: '{title} ({count} problems)',
    listGlobalSuffix: ' · Global',
    membersLabel:
      'Members (leave empty to include all org members dynamically)',
    membersPlaceholder:
      'Empty = automatically include all org members (including future joins)',
    startLabel: 'Start time (optional)',
    endLabel: 'Deadline (optional; used to flag late solves)',
    hideOthersLabel: "Hide other members' progress rows from regular members",
  },
  noOrg: {
    title: 'No organization joined yet',
    description:
      'Join an organization with an invite code to view your training plans and progress matrix.',
    action: 'Join Organization',
  },
  empty: {
    title: 'No training plans yet',
    description:
      'Organization admins can create plans bound to one or more problem lists and members, and track the completion matrix in real time.',
  },
  card: {
    archived: 'Archived',
    problemCount: '{n} problem | {n} problems',
    memberCount: '{n} member | {n} members',
    dueDate: 'Due {date}',
    solved: 'Solved',
    submitted: 'Submissions',
    passRate: 'Pass rate',
    openMatrix: 'Open progress matrix →',
    delete: 'Delete',
  },
  delete: {
    title: 'Delete plan "{title}"?',
    content:
      "This removes the plan's configuration and member associations, but keeps members' existing submissions.",
    confirm: 'Delete Plan',
    cancel: 'Cancel',
  },
  cancel: 'Cancel',
}

export default en
