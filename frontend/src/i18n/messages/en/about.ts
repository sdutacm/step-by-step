import zhCN from '../zh-CN/about'

const en: typeof zhCN = {
  title: 'About Step-by-Step',
  subtitle: 'Multi-organization problem progress tracking and remote judging platform',
  hero: {
    tagline: 'Unified algorithm training plans, curated lists, and cross-OJ remote judging',
    viewStats: 'View Platform Stats',
    signIn: 'Sign in to get started',
    enterSpace: 'Go to my space',
  },
  features: {
    title: 'Core Features',
    orgMatrix: {
      title: 'Multi-Org & Training Matrix',
      desc: 'Isolate members, invite codes, and training plans per organization, tracking on-time ACs, upsolves, and attempts in a unified matrix.',
    },
    remoteJudge: {
      title: 'Remote Judging & Sync',
      desc: 'Submit code directly with live SSE verdict streaming, or automatically sync historical submissions across external online judges.',
    },
    curatedLists: {
      title: 'Curated Lists & Personal Space',
      desc: 'Start with built-in step-by-step lists, clone them for your organization, or switch to your personal space anytime.',
    },
    profile: {
      title: 'Activity & Growth Profile',
      desc: 'Every user profile aggregates a GitHub-style activity heatmap, Codeforces rating chart, and recent submissions.',
    },
  },
  platforms: {
    title: 'Supported Online Judges',
    colPlatform: 'Platform',
    colCapabilities: 'Capabilities',
    colAuth: 'Integration',
    sdut: {
      capabilities: 'Statement fetch, direct submit, live SSE judging, submission sync',
      auth: 'SDUTOJ account login (auto-bound)',
    },
    codeforces: {
      capabilities: 'Submission sync, rating history chart, external problem link',
      auth: 'Handle + API Key / Secret binding',
    },
    openjudge: {
      capabilities: 'Statement fetch, submission sync',
      auth: 'OpenJudge account binding',
    },
  },
}

export default en
