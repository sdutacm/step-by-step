import zhCN from '../zh-CN/about'

const zhTW: typeof zhCN = {
  title: '關於 Step-by-Step',
  subtitle: '面向多組織的解題進度追蹤與遠端評測平台',
  hero: {
    tagline: '一站式演算法訓練管理、多平台題單組織與即時遠端評測',
    viewStats: '查看全站統計',
    signIn: '登入開始使用',
    enterSpace: '進入我的空間',
  },
  features: {
    title: '核心能力',
    orgMatrix: {
      title: '多組織與訓練矩陣',
      desc: '支援依組織隔離成員、邀請碼與訓練計劃，以矩陣檢視即時追蹤每位成員的按時完成、補題與嘗試狀態。',
    },
    remoteJudge: {
      title: '跨平台遠端評測與同步',
      desc: '內建多平台 OJ 適配器，支援線上直接提交程式碼並即時推送評測結果，或定時同步外部平台解題記錄。',
    },
    curatedLists: {
      title: '階梯題單與個人空間',
      desc: '內建經典階梯訓練題單，支援複製自訂組織題單，也提供獨立的個人空間隨時刷題回顧。',
    },
    profile: {
      title: '成長檔案與視覺化',
      desc: '個人主頁彙整刷題熱力圖、Codeforces Rating 曲線與近期提交記錄，記錄每一次進步。',
    },
  },
  platforms: {
    title: '支援的評測平台',
    colPlatform: '平台',
    colCapabilities: '支援能力',
    colAuth: '接入方式',
    sdut: {
      capabilities: '題面擷取、線上直接提交、SSE 即時判題、提交同步',
      auth: 'SDUTOJ 帳號登入（自動綁定）',
    },
    codeforces: {
      capabilities: '提交記錄同步、Rating 曲線同步、題目跳轉',
      auth: 'Handle + API Key / Secret 綁定',
    },
    openjudge: {
      capabilities: '題面擷取、提交記錄同步',
      auth: 'OpenJudge 帳號綁定',
    },
  },
}

export default zhTW
