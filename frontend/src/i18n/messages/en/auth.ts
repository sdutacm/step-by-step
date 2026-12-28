import zhCN from '../zh-CN/auth'

const en: typeof zhCN = {
  login: {
    subtitle:
      'Sign in with your SDUTOJ account. Your account is activated and bound to your SDUTOJ session on first sign in',
    usernameLabel: 'SDUTOJ username',
    usernamePlaceholder: 'Enter SDUTOJ username',
    passwordLabel: 'Password',
    passwordPlaceholder: 'Enter SDUTOJ password',
    submit: 'Sign In',
    warning: 'Enter your SDUTOJ username and password',
    failed: 'Sign-in failed, please try again later',
  },
  join: {
    title: 'Join Organization',
    subtitle: 'Enter the invite code from an organization admin to join it',
    codeLabel: 'Invite code',
    codePlaceholder: 'e.g. A1B2C3D4',
    displayNameLabel: 'Full name (optional)',
    displayNamePlaceholder: 'Name shown in the organization progress table',
    studentIdLabel: 'Student ID / number (optional)',
    studentIdPlaceholder: 'Helps admins sort and verify members by student ID',
    submit: 'Join Organization',
    warning: 'Enter an invite code',
    success: 'Joined organization "{name}"',
    pending: 'Your request to join "{name}" has been submitted and awaits admin approval',
    failed: 'Failed to join',
  },
}

export default en
