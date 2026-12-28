import zhCN from '../zh-CN/lists'

const en: typeof zhCN = {
  title: 'Problem Lists',
  subtitle: 'Global built-in step lists and private lists for the current organization',
  action: {
    syncSteps: 'Sync built-in steps',
    create: 'New List',
    view: 'View',
    clone: 'Clone to org',
  },
  orgSection: 'Organization lists ({count})',
  globalSection: 'Global lists ({count})',
  orgEmpty: 'This organization has no private lists yet. Clone one from the global lists below or create a new one.',
  globalEmpty: {
    title: 'No global lists',
    description: 'A superadmin can click "Sync built-in steps" in the top right to import the 8 built-in classic lists.',
  },
  item: {
    itemCount: '{n} problem | {n} problems',
    builtin: 'Built-in',
  },
  create: {
    title: 'New List',
    nameLabel: 'List name',
    namePlaceholder: 'e.g. Algorithms Week 1',
    descLabel: 'Description (optional)',
  },
  message: {
    loadFailed: 'Failed to load lists',
    syncDone: 'Synced {lists} built-in lists ({items} problems, {created} new)',
    syncFailed: 'Sync failed',
    titleRequired: 'Please enter a list name',
    createFailed: 'Failed to create',
    orgRequired: 'Please select a target organization first',
    cloneDone: 'Cloned to current organization',
    cloneFailed: 'Clone failed',
  },
  detail: {
    title: 'List Detail',
    subtitle: '{count} problems in total',
    filterSpecialty: 'All chapters',
    searchPlaceholder: 'Search ID / title / topic',
    edit: 'Edit Problems',
    delete: 'Delete',
    empty: {
      title: 'No problems',
      description: 'Click "Edit Problems" to add problems from SDUTOJ, OpenJudge or Codeforces/Gym.',
    },
    groupCount: '{n} problem | {n} problems',
    original: 'Source',
    editModal: {
      title: 'Edit List Problems',
      idPlaceholder: 'Problem ID',
      titlePlaceholder: 'Title (optional)',
      specialtyPlaceholder: 'Chapter',
      topicPlaceholder: 'Topic',
      removeRow: 'Del',
      addRow: 'Add Row',
      save: 'Save List',
    },
    message: {
      loadFailed: 'Failed to load list',
      saved: 'List problems saved',
      saveFailed: 'Failed to save',
      deleteTitle: 'Delete list "{title}"?',
      deleteContent: 'If this list is bound to a plan, remove it from the plan before deleting.',
      deleteConfirm: 'Delete List',
      deleteDone: 'List deleted',
      deleteFailed: 'Failed to delete',
    },
  },
}

export default en
