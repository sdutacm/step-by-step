export default {
  title: '抓取日志',
  subtitle: '仅超级管理员可见 · 共 {n} 条',
  loadFailed: '加载抓取日志失败',
  filter: {
    category: '类型',
    platform: '平台',
    status: '状态',
    search: '搜索目标 / 摘要 / 错误',
  },
  action: {
    clearOld: '清理旧日志',
    detail: '详情',
  },
  clear: {
    title: '清理 30 天前的抓取日志？',
    content: '仅删除 30 天前的历史抓取日志，不影响任何业务数据。',
    confirm: '清理日志',
    cancel: '取消',
    done: '已清理 {n} 条日志',
    failed: '清理失败',
  },
  empty: {
    title: '暂无抓取日志',
    description:
      '执行题面抓取、远程提交、提交同步或题单同步后，记录会自动出现在这里。',
  },
  category: {
    problem_fetch: '题面抓取',
    remote_submit: '远程提交',
    submission_sync: '提交同步',
    plan_sync: '计划同步',
    steps_sync: '题单同步',
  },
  platform: {
    all: '全部平台',
    local: '本地',
  },
  status: {
    success: '成功',
    failed: '失败',
  },
  table: {
    time: '时间',
    type: '类型',
    platform: '平台',
    target: '目标',
    status: '状态',
    duration: '耗时',
    user: '用户',
    summary: '摘要',
  },
  detail: {
    status: '状态：',
    platform: '平台：',
    duration: '耗时：',
    user: '用户：',
    summary: '摘要',
    error: '错误信息',
    json: '结构化详情',
  },
}
