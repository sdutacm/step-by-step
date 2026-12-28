export default {
  title: '关于 Step-by-Step',
  subtitle: '面向多组织的做题进度追踪与远程评测平台',
  hero: {
    tagline: '一站式算法训练管理、多平台题单组织与实时远程评测',
    viewStats: '查看全站统计',
    signIn: '登录开始使用',
    enterSpace: '进入我的空间',
  },
  features: {
    title: '核心能力',
    orgMatrix: {
      title: '多组织与训练矩阵',
      desc: '支持按组织隔离成员、邀请码与训练计划，以矩阵视图实时跟踪每位成员的按时完成、补题与尝试状态。',
    },
    remoteJudge: {
      title: '跨平台远程评测与同步',
      desc: '内置多平台 OJ 适配器，支持在线直接提交代码并实时推送评测结果，或定时同步外部平台做题记录。',
    },
    curatedLists: {
      title: '阶梯题单与个人空间',
      desc: '内置经典阶梯训练题单，支持克隆自定义组织题单，也提供独立的个人空间随时刷题回顾。',
    },
    profile: {
      title: '成长档案与可视化',
      desc: '个人主页聚合刷题热力图、Codeforces Rating 曲线与近期提交记录，记录每一次进步。',
    },
  },
  platforms: {
    title: '支持的评测平台',
    colPlatform: '平台',
    colCapabilities: '支持能力',
    colAuth: '接入方式',
    sdut: {
      capabilities: '题面抓取、在线直接提交、SSE 实时判题、提交同步',
      auth: 'SDUTOJ 账号登录（自动绑定）',
    },
    codeforces: {
      capabilities: '提交记录同步、Rating 曲线同步、题目跳转',
      auth: 'Handle + API Key / Secret 绑定',
    },
    openjudge: {
      capabilities: '题面抓取、提交记录同步',
      auth: 'OpenJudge 账号绑定',
    },
  },
}
