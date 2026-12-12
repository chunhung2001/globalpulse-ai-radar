/* ============================================================
   GlobalPulse AI — 前端即時互動邏輯（支援本機動態伺服器 & 雲端靜態手機版）
   ============================================================ */

const state = {
  staticMode: false,
  staticData: null,
  country: "ALL",
  sentiment: "ALL",
  minProb: 0,
  vipOnly: false,
  sector: "ALL",
  stockMarketTab: "ALL", // ALL | US | TW
  latestRadar: [],
  query: "",
  countriesMeta: {},
  trackedSectors: [],
  settings: null,
  status: null,
  searchTimer: null,
};

// 10 大產業完整連動個股與 ETF 清單（依 美股 US / 台股 TW 分類）
const SECTOR_STOCK_CATALOG = {
  "半導體與晶片": {
    US: [
      { code: "NVDA", name: "輝達 NVIDIA", role: "AI GPU 與加速運算絕對龍頭", type: "個股", search: "Nvidia" },
      { code: "TSM", name: "台積電 ADR", role: "全球先進製程晶圓代工霸主", type: "個股", search: "TSMC" },
      { code: "AMD", name: "超微 AMD", role: "AI 加速器與資料中心 CPU", type: "個股", search: "AMD" },
      { code: "AVGO", name: "博通 Broadcom", role: "客製化 AI 晶片 (ASIC) 與高速網通", type: "個股", search: "Broadcom" },
      { code: "ASML", name: "艾司摩爾 ASML", role: "EUV 先進曝光機獨家設備商", type: "個股", search: "ASML" },
      { code: "SOXX", name: "iShares 費半 ETF", role: "追蹤美國半導體產業核心成分股", type: "ETF", search: "semiconductor" },
    ],
    TW: [
      { code: "2330", name: "台積電", role: "全球先進製程與 CoWoS 核心龍頭", type: "個股", search: "台積電" },
      { code: "2454", name: "聯發科", role: "手機旗艦晶片與邊緣 AI 設計龍頭", type: "個股", search: "聯發科" },
      { code: "3711", name: "日月光投控", role: "全球最大半導體封裝測試廠", type: "個股", search: "封測" },
      { code: "3034", name: "聯詠", role: "顯示驅動 IC 與 SoC 設計領導廠", type: "個股", search: "晶片" },
      { code: "2303", name: "聯電", role: "成熟與特殊製程晶圓代工大廠", type: "個股", search: "晶圓" },
      { code: "00891", name: "中信關鍵半導體", role: "一籃子布局台灣半導體上中下游", type: "ETF", search: "半導體" },
    ],
  },
  "AI與雲端運算": {
    US: [
      { code: "MSFT", name: "微軟 Microsoft", role: "Azure 雲端與企業 AI Copilot 龍頭", type: "個股", search: "Microsoft" },
      { code: "GOOGL", name: "Alphabet (Google)", role: "Google Cloud、搜尋與 Gemini AI", type: "個股", search: "Google" },
      { code: "AMZN", name: "亞馬遜 Amazon", role: "全球市占第一 AWS 雲端平台", type: "個股", search: "Amazon" },
      { code: "META", name: "Meta Platforms", role: "AI 廣告精準投放與開源大模型", type: "個股", search: "Meta" },
      { code: "PLTR", name: "Palantir", role: "政府與企業級 AI 決策軟體平台", type: "個股", search: "AI" },
      { code: "QQQ", name: "Invesco 納斯達克 100", role: "涵蓋美國頂尖 AI 與雲端科技巨頭", type: "ETF", search: "cloud" },
    ],
    TW: [
      { code: "2382", name: "廣達", role: "美系雲端巨頭 AI 伺服器主力代工", type: "個股", search: "廣達" },
      { code: "3231", name: "緯創", role: "輝達 GPU 基板與 AI 伺服器供應商", type: "個股", search: "伺服器" },
      { code: "6669", name: "緯穎", role: "純度最高的超大型資料中心伺服器廠", type: "個股", search: "資料中心" },
      { code: "2356", name: "英業達", role: "伺服器與筆電代工大廠", type: "個股", search: "伺服器" },
      { code: "2345", name: "智邦", role: "AI 資料中心高速 800G 交換器龍頭", type: "個股", search: "雲端" },
      { code: "00757", name: "統一 FANG+", role: "精選美國十大頂尖 AI 科技巨頭", type: "ETF", search: "AI" },
    ],
  },
  "能源與石油": {
    US: [
      { code: "XOM", name: "埃克森美孚", role: "美國最大綜合石油與天然氣巨頭", type: "個股", search: "oil" },
      { code: "CVX", name: "雪佛龍 Chevron", role: "全球油氣開採與煉油能源龍頭", type: "個股", search: "oil" },
      { code: "OXY", name: "西方石油", role: "美國頁岩油與碳捕捉技術代表股", type: "個股", search: "crude" },
      { code: "SLB", name: "斯倫貝謝 SLB", role: "全球最大油田開採技術與設備商", type: "個股", search: "energy" },
      { code: "CEG", name: "Constellation Energy", role: "美國最大核電與 AI 資料中心電力商", type: "個股", search: "nuclear" },
      { code: "XLE", name: "美國能源精選 ETF", role: "直接追蹤標普 500 能源板塊走勢", type: "ETF", search: "oil" },
    ],
    TW: [
      { code: "6505", name: "台塑化", role: "台灣民間最大煉油與石化原料廠", type: "個股", search: "油價" },
      { code: "1519", name: "華城", role: "重電變壓器外銷美國電網龍頭", type: "個股", search: "電力" },
      { code: "1513", name: "中興電", role: "GIS 電力開關、電網與氫能儲能", type: "個股", search: "電力" },
      { code: "1503", name: "士電", role: "重電設備與綠能變壓器大廠", type: "個股", search: "能源" },
      { code: "6806", name: "森崴能源", role: "離岸風電、太陽能與綠電交易", type: "個股", search: "能源" },
      { code: "00715L", name: "期街口布蘭特正2", role: "追蹤國際布蘭特原油期貨報價", type: "ETF", search: "原油" },
    ],
  },
  "金融與銀行": {
    US: [
      { code: "JPM", name: "摩根大通 JPMorgan", role: "美國資產規模最大全能商業銀行", type: "個股", search: "bank" },
      { code: "GS", name: "高盛 Goldman Sachs", role: "全球頂尖投資銀行與資本市場巨頭", type: "個股", search: "bank" },
      { code: "BAC", name: "美國銀行 BofA", role: "美國消費金融與利率敏感度代表", type: "個股", search: "Fed" },
      { code: "BLK", name: "貝萊德 BlackRock", role: "全球最大資產管理與 ETF 發行商", type: "個股", search: "bond" },
      { code: "V", name: "Visa", role: "全球最大信用卡與電子支付網路", type: "個股", search: "bank" },
      { code: "XLF", name: "美國金融精選 ETF", role: "一籃子涵蓋美國銀行、券商與保險", type: "ETF", search: "rate" },
    ],
    TW: [
      { code: "2881", name: "富邦金", role: "台灣金控獲利王與壽險投資指標", type: "個股", search: "金融" },
      { code: "2882", name: "國泰金", role: "壽險、銀行與資產管理雙引擎", type: "個股", search: "金融" },
      { code: "2891", name: "中信金", role: "消金、信用卡與海外放款龍頭", type: "個股", search: "銀行" },
      { code: "2886", name: "兆豐金", role: "公股外匯銀行與美元利差受惠股", type: "個股", search: "利率" },
      { code: "2884", name: "玉山金", role: "數位金融與財富管理成長代表", type: "個股", search: "銀行" },
      { code: "0055", name: "元大 MSCI 金融", role: "涵蓋台灣主要金控與銀行權值股", type: "ETF", search: "金融" },
    ],
  },
  "電動車與汽車": {
    US: [
      { code: "TSLA", name: "特斯拉 Tesla", role: "全球電動車、FSD 自駕與儲能龍頭", type: "個股", search: "Tesla" },
      { code: "TM", name: "豐田汽車 Toyota", role: "全球銷量冠軍與油電混合車領導者", type: "個股", search: "Toyota" },
      { code: "GM", name: "通用汽車 GM", role: "北美大型車廠與電動化轉型代表", type: "個股", search: "auto" },
      { code: "RIVN", name: "Rivian", role: "美國純電皮卡與商用物流車品牌", type: "個股", search: "EV" },
      { code: "UBER", name: "Uber", role: "全球叫車平台與 Robotaxi 生態夥伴", type: "個股", search: "auto" },
      { code: "DRIV", name: "Global X 自駕電動車", role: "布局全球電動車、電池與自駕鏈", type: "ETF", search: "EV" },
    ],
    TW: [
      { code: "2317", name: "鴻海", role: "MIH 電動車平台與整車代工布局", type: "個股", search: "電動車" },
      { code: "2308", name: "台達電", role: "全球車用電源與充電樁關鍵大廠", type: "個股", search: "電動車" },
      { code: "1536", name: "和大", role: "電動車減速齒輪箱供應鏈大廠", type: "個股", search: "汽車" },
      { code: "2207", name: "和泰車", role: "台灣豐田/Lexus 汽車銷售龍頭", type: "個股", search: "汽車" },
      { code: "3665", name: "貿聯-KY", role: "特斯拉與電動車高壓線束供應商", type: "個股", search: "電動車" },
      { code: "00895", name: "富邦未來車", role: "聚焦全球電動車與智慧駕駛核心股", type: "ETF", search: "電動車" },
    ],
  },
  "航運與物流": {
    US: [
      { code: "ZIM", name: "以星航運 ZIM", role: "高運價彈性的純貨櫃海運指標股", type: "個股", search: "shipping" },
      { code: "FDX", name: "聯邦快遞 FedEx", role: "全球航空快遞與跨境供應鏈風向球", type: "個股", search: "logistics" },
      { code: "UPS", name: "優比速 UPS", role: "北美與全球包裹物流配送巨頭", type: "個股", search: "freight" },
      { code: "DAL", name: "達美航空 Delta", role: "美國獲利與國際航線代表航空公司", type: "個股", search: "airline" },
      { code: "BA", name: "波音 Boeing", role: "全球兩大商用客機製造商之一", type: "個股", search: "Boeing" },
      { code: "JETS", name: "US Global 航空 ETF", role: "追蹤全球主要航空與機場運輸股", type: "ETF", search: "airline" },
    ],
    TW: [
      { code: "2603", name: "長榮", role: "台灣貨櫃海運龍頭、高毛利船隊", type: "個股", search: "長榮" },
      { code: "2609", name: "陽明", role: "貨櫃海運三雄、歐美航線比重高", type: "個股", search: "航運" },
      { code: "2615", name: "萬海", role: "亞洲近洋線與美洲線貨櫃航運", type: "個股", search: "貨櫃" },
      { code: "2618", name: "長榮航", role: "跨境客運與 AI 伺服器航空貨運", type: "個股", search: "航空" },
      { code: "2606", name: "裕民", role: "散裝航運龍頭、受惠 BDI 運價", type: "個股", search: "航運" },
      { code: "2610", name: "華航", role: "台灣大型客貨運航空公司", type: "個股", search: "航空" },
    ],
  },
  "生技與醫療": {
    US: [
      { code: "LLY", name: "禮來 Eli Lilly", role: "減肥藥 GLP-1 與阿茲海默新藥霸主", type: "個股", search: "pharma" },
      { code: "NVO", name: "諾和諾德 Novo Nordisk", role: "全球糖尿病與減重針劑雙雄", type: "個股", search: "drug" },
      { code: "UNH", name: "聯合健康集團", role: "美國最大醫療保險與健康管理龍頭", type: "個股", search: "healthcare" },
      { code: "JNJ", name: "嬌生 Johnson & Johnson", role: "創新製藥與高階醫療器材巨頭", type: "個股", search: "medical" },
      { code: "ISRG", name: "直覺外科 Intuitive", role: "達文西微創手術機器人領導者", type: "個股", search: "medical" },
      { code: "XLV", name: "美國醫療保健 ETF", role: "涵蓋美國大型製藥、生技與醫保", type: "ETF", search: "biotech" },
    ],
    TW: [
      { code: "6446", name: "藥華藥", role: "真性紅血球增多症新藥外銷歐美", type: "個股", search: "生技" },
      { code: "6472", name: "保瑞", role: "台灣 CDMO 國際委託製藥龍頭", type: "個股", search: "製藥" },
      { code: "1795", name: "美時", role: "高毛利特殊學名藥外銷美國市場", type: "個股", search: "新藥" },
      { code: "4743", name: "合一", role: "糖尿病足潰瘍新藥研發指標廠", type: "個股", search: "生技" },
      { code: "4147", name: "中裕", role: "抗愛滋病單株抗體新藥開發商", type: "個股", search: "醫療" },
      { code: "00678", name: "群益 NBI 生技", role: "追蹤美國那斯達克生技指數", type: "ETF", search: "生技" },
    ],
  },
  "消費與零售": {
    US: [
      { code: "AAPL", name: "蘋果 Apple", role: "iPhone 生態系與全球消費電子霸主", type: "個股", search: "Apple" },
      { code: "WMT", name: "沃爾瑪 Walmart", role: "美國消費景氣與零售量販龍頭", type: "個股", search: "retail" },
      { code: "COST", name: "好市多 Costco", role: "全球會員制倉儲量販成長指標", type: "個股", search: "consumer" },
      { code: "NKE", name: "耐吉 Nike", role: "全球運動鞋與服飾品牌龍頭", type: "個股", search: "retail" },
      { code: "SBUX", name: "星巴克 Starbucks", role: "全球連鎖咖啡餐飲消費風向球", type: "個股", search: "consumer" },
      { code: "XLY", name: "美國非必需消費 ETF", role: "追蹤美國零售、電商與餐飲板塊", type: "ETF", search: "sales" },
    ],
    TW: [
      { code: "2912", name: "統一超", role: "台灣 7-ELEVEN 內需通路龍頭", type: "個股", search: "零售" },
      { code: "1216", name: "統一", role: "食品飲料與泛亞洲零售消費集團", type: "個股", search: "消費" },
      { code: "9910", name: "豐泰", role: "Nike 運動鞋核心代工供應商", type: "個股", search: "消費" },
      { code: "1476", name: "儒鴻", role: "全球高階機能布料與成衣代工龍頭", type: "個股", search: "零售" },
      { code: "2727", name: "王品", role: "台灣多品牌連鎖餐飲內需代表", type: "個股", search: "餐飲" },
      { code: "5904", name: "寶雅", role: "美妝日用品連鎖零售通路指標", type: "個股", search: "內需" },
    ],
  },
  "軍工與航太": {
    US: [
      { code: "LMT", name: "洛克希德馬丁", role: "F-35 戰機、海馬士火箭與飛彈龍頭", type: "個股", search: "defense" },
      { code: "RTX", name: "雷神技術 RTX", role: "愛國者防空飛彈與軍民用航太引擎", type: "個股", search: "defense" },
      { code: "NOC", name: "諾斯洛普格魯曼", role: "B-21 隱形轟炸機與高階無人機", type: "個股", search: "military" },
      { code: "GD", name: "通用動力", role: "核動力潛艦、裝甲車與灣流商務機", type: "個股", search: "defense" },
      { code: "RKLB", name: "Rocket Lab", role: "商業火箭發射與低軌衛星太空股", type: "個股", search: "satellite" },
      { code: "ITA", name: "iShares 美國航太國防", role: "一籃子涵蓋美國主要軍工與航太商", type: "ETF", search: "war" },
    ],
    TW: [
      { code: "2634", name: "漢翔", role: "台灣高教機製造與航太引擎供應鏈", type: "個股", search: "軍工" },
      { code: "8033", name: "雷虎", role: "軍用商規無人機與無人載具代表", type: "個股", search: "無人機" },
      { code: "5222", name: "全訊", role: "軍用雷達與飛彈固態功率放大器", type: "個股", search: "國防" },
      { code: "2208", name: "台船", role: "潛艦國造與海軍艦艇建造主力", type: "個股", search: "國防" },
      { code: "3004", name: "豐達科", role: "航太引擎扣件與國際大廠供應商", type: "個股", search: "航太" },
      { code: "00965", name: "元大航太防衛科技", role: "布局全球美歐亞太軍工防衛產業", type: "ETF", search: "軍工" },
    ],
  },
  "原物料與貴金屬": {
    US: [
      { code: "GLD", name: "SPDR 黃金現貨 ETF", role: "直接追蹤國際黃金現貨避險價格", type: "ETF", search: "gold" },
      { code: "NEM", name: "紐蒙特 Newmont", role: "全球最大黃金開採礦業龍頭", type: "個股", search: "gold" },
      { code: "FCX", name: "自由港麥克莫蘭", role: "全球銅礦龍頭、受惠 AI 電力銅需求", type: "個股", search: "copper" },
      { code: "NUE", name: "紐柯鋼鐵 Nucor", role: "美國最大電爐鋼與關稅受惠指標", type: "個股", search: "steel" },
      { code: "ALB", name: "雅保 Albemarle", role: "全球電動車電池上游鋰礦龍頭", type: "個股", search: "lithium" },
      { code: "XLB", name: "美國原物料精選 ETF", role: "涵蓋美國化工、礦業與金屬板塊", type: "ETF", search: "commodity" },
    ],
    TW: [
      { code: "2002", name: "中鋼", role: "台灣鋼鐵產業龍頭與景氣指標", type: "個股", search: "鋼鐵" },
      { code: "1605", name: "華新", role: "不鏽鋼、電力電纜與印尼鎳資源", type: "個股", search: "銅價" },
      { code: "2027", name: "大成鋼", role: "美國最大不鏽鋼與鋁捲板通路商", type: "個股", search: "關稅" },
      { code: "1101", name: "台泥", role: "水泥原物料與歐亞綠能儲能布局", type: "個股", search: "原物料" },
      { code: "9955", name: "佳龍", role: "貴金屬回收精煉與金價連動概念", type: "個股", search: "黃金" },
      { code: "00635U", name: "期元大 S&P 黃金", role: "追蹤國際黃金期貨報價走勢", type: "ETF", search: "金價" },
    ],
  },
};

// ---------------- 工具函式 ----------------

async function apiFetch(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.message || `請求失敗 (${res.status})`);
  }
  return data;
}

function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function formatRelativeTime(isoStr) {
  if (!isoStr) return "剛剛";
  const dt = new Date(isoStr);
  if (Number.isNaN(dt.getTime())) return "";
  const diffSec = Math.floor((Date.now() - dt.getTime()) / 1000);
  if (diffSec < 60) return "剛剛";
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin} 分鐘前`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr} 小時前`;
  return dt.toLocaleString("zh-TW", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
}

function showToast(message, type = "info") {
  const container = document.getElementById("toastContainer");
  const el = document.createElement("div");
  el.className = `toast toast-${type}`;
  el.textContent = message;
  container.appendChild(el);
  setTimeout(() => {
    el.style.opacity = "0";
    el.style.transform = "translateX(16px)";
    el.style.transition = "all 0.25s ease";
    setTimeout(() => el.remove(), 260);
  }, 3800);
}

function renderTickerChips(tickers) {
  if (!tickers) return "";
  const us = (tickers.US || []).slice(0, 3);
  const tw = (tickers.TW || []).slice(0, 3);
  if (!us.length && !tw.length) return "";
  const chips = [
    ...us.map((t) => `<span class="ticker-chip">🇺🇸 ${escapeHtml(t)}</span>`),
    ...tw.map((t) => `<span class="ticker-chip tw">🇹🇼 ${escapeHtml(t)}</span>`),
  ];
  return `<div class="ticker-row">${chips.join("")}</div>`;
}

// ---------------- 雲端靜態模式初始化（GitHub Pages） ----------------

async function tryLoadStaticData() {
  const res = await fetch(`./data.json?t=${Date.now()}`);
  if (!res.ok) throw new Error("無法載入雲端戰情資料");
  state.staticData = await res.json();
  state.staticMode = true;

  // 隱藏僅限本機伺服器的操作按鈕
  document.querySelectorAll(".local-only").forEach((el) => el.classList.add("hidden"));

  const meta = state.staticData.meta || {};
  document.getElementById("liveStatusText").textContent = "☁️ 雲端 24H 自動同步";
  document.getElementById("aiStatusLabel").textContent =
    meta.ai_provider === "gemini" ? `Gemini (${meta.ai_model || "3.5-flash-lite"})` : "雲端量化引擎";
  document.getElementById("lineDot").classList.add("online");
  document.getElementById("lineStatusLabel").textContent = "24H 雲端 LINE 推播中";
  document.getElementById("countdownText").textContent = "每15分";
  document.getElementById("kpiLastUpdated").textContent = meta.generated_at
    ? `雲端更新：${formatRelativeTime(meta.generated_at)}`
    : "雲端同步完成";
  document.getElementById("kpiLineHint").textContent = "GitHub Actions 24H 自動推播運作中";

  applyDashboardData(state.staticData.dashboard || {});
  renderNewsList(filterStaticNews());
}

function filterStaticNews() {
  const all = state.staticData?.news || [];
  const q = state.query.toLowerCase();
  return all.filter((it) => {
    if (state.country !== "ALL" && it.country !== state.country) return false;
    if (state.sentiment !== "ALL" && it.overall_sentiment !== state.sentiment) return false;
    if (state.minProb > 0 && Number(it.max_probability || 0) < state.minProb) return false;
    if (state.vipOnly && !(it.watchlist_hits && it.watchlist_hits.length > 0)) return false;
    if (state.sector !== "ALL" && !(it.impacts || []).some((imp) => imp.sector === state.sector)) return false;
    if (q) {
      const text = [
        it.title,
        it.title_zh,
        it.ai_summary_zh,
        it.source,
        ...(it.impacts || []).map((i) => i.sector),
        ...(it.watchlist_hits || []),
      ]
        .join(" ")
        .toLowerCase();
      if (!text.includes(q)) return false;
    }
    return true;
  });
}

// ---------------- 狀態與儀表板渲染 ----------------

async function loadStatus() {
  if (state.staticMode) return;
  try {
    const st = await apiFetch("/api/status");
    state.status = st;

    const livePill = document.getElementById("liveStatusPill");
    const liveText = document.getElementById("liveStatusText");
    if (st.is_refreshing) {
      livePill.classList.add("syncing");
      liveText.textContent = "正在同步全球新聞...";
    } else {
      livePill.classList.remove("syncing");
      liveText.textContent = st.auto_refresh_enabled ? "即時監控中" : "已暫停自動排程";
    }

    const aiLabel = document.getElementById("aiStatusLabel");
    if (st.ai_provider === "gemini" && st.ai_api_key_configured) {
      aiLabel.textContent = `Gemini (${st.ai_model || "3.5-flash-lite"})`;
    } else if (st.ai_provider === "openai" && st.ai_api_key_configured) {
      aiLabel.textContent = `OpenAI (${st.ai_model || "gpt-4o-mini"})`;
    } else {
      aiLabel.textContent = "內建量化引擎";
    }

    const lineDot = document.getElementById("lineDot");
    const lineLabel = document.getElementById("lineStatusLabel");
    if (st.line_enabled && st.line_configured) {
      lineDot.classList.add("online");
      lineLabel.textContent = "LINE 自動推播中";
      document.getElementById("kpiLineHint").textContent = "已連線，符合門檻自動推播";
    } else if (st.line_configured) {
      lineDot.classList.remove("online");
      lineLabel.textContent = "LINE 已綁定（未開啟自動）";
      document.getElementById("kpiLineHint").textContent = "已綁定 Token，可手動或開啟自動推播";
    } else {
      lineDot.classList.remove("online");
      lineLabel.textContent = "LINE 未設定";
      document.getElementById("kpiLineHint").textContent = "點擊設定 LINE 自動推播 →";
    }

    const banner = document.getElementById("errorBanner");
    if (st.last_errors && st.last_errors.length > 0 && st.last_fetch_count === 0) {
      banner.classList.remove("hidden");
      banner.textContent = `⚠️ 部分新聞來源暫時無法連線（${st.last_errors[0]}）。請確認本機網路連線正常後再按「立即抓新聞」。`;
    } else {
      banner.classList.add("hidden");
    }

    document.getElementById("kpiLastUpdated").textContent = st.last_refresh_at
      ? `上次更新：${formatRelativeTime(st.last_refresh_at)}`
      : "正在進行初次同步...";

    renderDetectedLineIds(st.detected_line_ids || []);
  } catch (err) {
    console.error("loadStatus error:", err);
  }
}

function updateCountdownTick() {
  if (state.staticMode) return;
  const el = document.getElementById("countdownText");
  const st = state.status;
  if (!st || !st.auto_refresh_enabled || !st.next_refresh_at) {
    el.textContent = "手動";
    return;
  }
  const remain = Math.max(0, Math.floor((new Date(st.next_refresh_at).getTime() - Date.now()) / 1000));
  const m = String(Math.floor(remain / 60)).padStart(2, "0");
  const s = String(remain % 60).padStart(2, "0");
  el.textContent = `${m}:${s}`;
}

function applyDashboardData(data) {
  state.countriesMeta = data.countries || {};
  state.trackedSectors = data.tracked_sectors || [];

  const total = data.total_news || 0;
  const bull = data.bullish_news || 0;
  const bear = data.bearish_news || 0;
  document.getElementById("kpiTotalNews").textContent = total;
  document.getElementById("kpiBullNews").textContent = bull;
  document.getElementById("kpiBearNews").textContent = bear;
  document.getElementById("kpiLinePushed").textContent = data.pushed_count || 0;
  document.getElementById("kpiBullRatio").textContent = total ? `占比 ${Math.round((bull / total) * 100)}%` : "占比 0%";
  document.getElementById("kpiBearRatio").textContent = total ? `占比 ${Math.round((bear / total) * 100)}%` : "占比 0%";

  renderCountryPills();
  renderSectorRadar(data.sector_radar || []);
}

async function loadDashboard() {
  if (state.staticMode) {
    applyDashboardData(state.staticData?.dashboard || {});
    return;
  }
  const data = await apiFetch("/api/dashboard");
  applyDashboardData(data);
}

function renderCountryPills() {
  const wrap = document.getElementById("countryPills");
  const entries = [["ALL", { flag: "🌍", name: "全部國家" }], ...Object.entries(state.countriesMeta)];
  wrap.innerHTML = entries
    .map(
      ([code, meta]) => `
      <button class="pill ${state.country === code ? "active" : ""}" data-country="${escapeHtml(code)}">
        ${meta.flag} ${escapeHtml(meta.name)}
      </button>
    `
    )
    .join("");

  wrap.querySelectorAll(".pill").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.country = btn.dataset.country;
      renderCountryPills();
      loadNews();
    });
  });
}

function renderSectorRadar(radar) {
  state.latestRadar = radar || [];
  const grid = document.getElementById("sectorGrid");
  const clearBtn = document.getElementById("btnClearSector");
  clearBtn.classList.toggle("hidden", state.sector === "ALL");

  grid.innerHTML = radar
    .map((item) => {
      const isActive = state.sector === item.sector;
      const dirClass = item.direction === "up" ? "dir-up" : item.direction === "down" ? "dir-down" : "dir-neutral";
      const dirText = item.direction === "up" ? "📈 看漲" : item.direction === "down" ? "📉 看跌" : "⚖️ 震盪";
      const numColor = item.direction === "up" ? "text-up" : item.direction === "down" ? "text-down" : "";
      const probLabel = item.news_count > 0 ? `${item.dominant_probability}%` : "--";
      const cat = SECTOR_STOCK_CATALOG[item.sector];
      const miniTickers = cat
        ? [...cat.US.slice(0, 2).map((x) => x.code), ...cat.TW.slice(0, 1).map((x) => `${x.code} ${x.name}`)].join(" · ")
        : "";

      return `
        <div class="sector-card ${isActive ? "active" : ""}" data-sector="${escapeHtml(item.sector)}">
          <div class="sector-top">
            <div class="sector-name">${escapeHtml(item.sector)}</div>
            <span class="dir-badge ${dirClass}">${dirText}</span>
          </div>
          <div class="sector-prob-row">
            <div class="sector-prob-num mono ${numColor}">${probLabel}</div>
            <div class="sector-news-cnt">${item.news_count} 則相關</div>
          </div>
          <div class="dual-bar" title="看漲 ${item.up_probability}% / 看跌 ${item.down_probability}%">
            <div class="dual-bar-up" style="width: ${item.up_probability}%"></div>
            <div class="dual-bar-down" style="width: ${item.down_probability}%"></div>
          </div>
          <div class="sector-sub-row mono">
            <span class="text-up">多 ${item.up_count}</span>
            <span class="text-down">空 ${item.down_count}</span>
          </div>
          ${miniTickers ? `<div class="sector-tickers-mini" title="點擊展開美股與台股相關個股">📌 ${escapeHtml(miniTickers)}</div>` : ""}
        </div>
      `;
    })
    .join("");

  grid.querySelectorAll(".sector-card").forEach((card) => {
    card.addEventListener("click", () => {
      const clicked = card.dataset.sector;
      state.sector = state.sector === clicked ? "ALL" : clicked;
      if (state.sector !== "ALL") {
        state.stockMarketTab = "ALL";
      }
      renderSectorRadar(radar);
      loadNews();
    });
  });

  renderSectorStockDrawer(radar);
}

function renderSectorStockDrawer(radar) {
  const drawer = document.getElementById("sectorStockDrawer");
  if (!drawer) return;

  if (state.sector === "ALL") {
    drawer.classList.add("hidden");
    drawer.innerHTML = "";
    return;
  }

  const sectorInfo = (radar || state.latestRadar).find((x) => x.sector === state.sector) || {
    sector: state.sector,
    direction: "neutral",
    dominant_probability: 50,
    news_count: 0,
  };
  const catalog = SECTOR_STOCK_CATALOG[state.sector] || { US: [], TW: [] };
  const dirClass = sectorInfo.direction === "up" ? "dir-up" : sectorInfo.direction === "down" ? "dir-down" : "dir-neutral";
  const dirText =
    sectorInfo.direction === "up"
      ? `📈 看漲 ${sectorInfo.dominant_probability}%`
      : sectorInfo.direction === "down"
      ? `📉 看跌 ${sectorInfo.dominant_probability}%`
      : "⚖️ 震盪觀望";

  const showUS = state.stockMarketTab === "ALL" || state.stockMarketTab === "US";
  const showTW = state.stockMarketTab === "ALL" || state.stockMarketTab === "TW";
  const isSingle = state.stockMarketTab !== "ALL";

  const renderCards = (list, market) =>
    list
      .map((st) => {
        const quoteUrl =
          market === "US"
            ? `https://finance.yahoo.com/quote/${encodeURIComponent(st.code)}`
            : `https://tw.stock.yahoo.com/quote/${encodeURIComponent(st.code)}.TW`;
        const isEtf = st.type === "ETF";
        return `
          <div class="stock-card">
            <div class="stock-card-top">
              <span class="stock-code">${escapeHtml(st.code)}</span>
              <span class="stock-type-tag ${isEtf ? "etf" : ""}">${escapeHtml(st.type)}</span>
            </div>
            <div class="stock-name">${escapeHtml(st.name)}</div>
            <div class="stock-role">${escapeHtml(st.role)}</div>
            <div class="stock-card-actions">
              <button type="button" class="stock-mini-btn btn-stock-search" data-q="${escapeHtml(st.search || st.name)}">🔍 搜新聞</button>
              <a class="stock-mini-btn" href="${quoteUrl}" target="_blank" rel="noopener">📈 報價 ↗</a>
            </div>
          </div>
        `;
      })
      .join("");

  drawer.classList.remove("hidden");
  drawer.innerHTML = `
    <div class="stock-drawer-header">
      <div class="stock-drawer-title-wrap">
        <div class="stock-drawer-title">📌 「${escapeHtml(state.sector)}」相關連動個股與 ETF</div>
        <span class="dir-badge ${dirClass}">${dirText}</span>
        <span class="muted" style="font-size:0.78rem;">點擊個股可快速篩選新聞或查看即時走勢</span>
      </div>
      <div class="stock-drawer-controls">
        <button type="button" class="market-tab ${state.stockMarketTab === "ALL" ? "active" : ""}" data-mkt="ALL">🌐 全部 (${catalog.US.length + catalog.TW.length})</button>
        <button type="button" class="market-tab ${state.stockMarketTab === "US" ? "active" : ""}" data-mkt="US">🇺🇸 美股 (${catalog.US.length})</button>
        <button type="button" class="market-tab tab-tw ${state.stockMarketTab === "TW" ? "active" : ""}" data-mkt="TW">🇹🇼 台股 (${catalog.TW.length})</button>
        <button type="button" class="btn btn-ghost btn-sm" id="btnCloseStockDrawer">✕ 收合</button>
      </div>
    </div>

    <div class="stock-columns ${isSingle ? "single-col" : ""}">
      ${
        showUS
          ? `
        <div class="market-column col-us">
          <div class="market-col-head">
            <div class="market-col-title">🇺🇸 美股代表個股與 ETF</div>
            <span class="market-count mono">${catalog.US.length} 檔標的</span>
          </div>
          <div class="stock-list-grid">${renderCards(catalog.US, "US")}</div>
        </div>
      `
          : ""
      }
      ${
        showTW
          ? `
        <div class="market-column col-tw">
          <div class="market-col-head">
            <div class="market-col-title">🇹🇼 台股代表個股與 ETF</div>
            <span class="market-count mono">${catalog.TW.length} 檔標的</span>
          </div>
          <div class="stock-list-grid">${renderCards(catalog.TW, "TW")}</div>
        </div>
      `
          : ""
      }
    </div>
  `;

  drawer.querySelectorAll(".market-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.stockMarketTab = btn.dataset.mkt;
      renderSectorStockDrawer(radar);
    });
  });

  drawer.querySelectorAll(".btn-stock-search").forEach((btn) => {
    btn.addEventListener("click", () => {
      const kw = btn.dataset.q || "";
      const input = document.getElementById("searchInput");
      input.value = kw;
      state.query = kw;
      loadNews();
      input.scrollIntoView({ behavior: "smooth", block: "center" });
      showToast(`已帶入搜尋「${kw}」相關新聞`, "info");
    });
  });

  document.getElementById("btnCloseStockDrawer")?.addEventListener("click", () => {
    state.sector = "ALL";
    renderSectorRadar(radar);
    loadNews();
  });
}

// ---------------- 新聞清單渲染 ----------------

async function loadNews() {
  if (state.staticMode) {
    renderNewsList(filterStaticNews());
    return;
  }
  const params = new URLSearchParams({
    country: state.country,
    sentiment: state.sentiment,
    sector: state.sector,
    min_prob: String(state.minProb),
    vip: state.vipOnly ? "1" : "0",
    q: state.query,
    limit: "80",
  });
  const data = await apiFetch(`/api/news?${params.toString()}`);
  renderNewsList(data.items || []);
}

function renderNewsList(items) {
  document.getElementById("feedCountBadge").textContent = `${items.length} 則`;
  const parts = [];
  if (state.country !== "ALL") parts.push(`國家：${state.countriesMeta[state.country]?.name || state.country}`);
  if (state.sector !== "ALL") parts.push(`產業：${state.sector}`);
  if (state.vipOnly) parts.push("⭐ 僅看 VIP 自選股");
  if (state.sentiment === "up") parts.push("方向：看漲");
  if (state.sentiment === "down") parts.push("方向：看跌");
  if (state.minProb > 0) parts.push(`機率 ≥ ${state.minProb}%`);
  if (state.query) parts.push(`搜尋：「${state.query}」`);
  document.getElementById("activeFilterSummary").textContent =
    parts.length > 0 ? `目前篩選條件｜${parts.join(" · ")}` : "顯示全部國家與產業的最新即時新聞";

  const grid = document.getElementById("newsGrid");
  if (items.length === 0) {
    grid.innerHTML = `
      <div class="empty-state">
        <h4>目前沒有符合條件的新聞</h4>
        <p>您可以放寬篩選條件，或等待下一輪即時新聞同步。</p>
      </div>
    `;
    return;
  }

  grid.innerHTML = items.map(renderNewsCard).join("");
  if (!state.staticMode) {
    bindNewsCardEvents();
  }
}

function renderNewsCard(item) {
  const titleDisplay = item.title_zh || item.title;
  const showOrig = item.title_zh && item.title_zh !== item.title;
  const engineLabel = item.ai_engine === "local" ? "⚡ 量化引擎" : `✨ ${item.ai_engine || "AI"}`;
  const vipHits = item.watchlist_hits || [];
  const isVip = vipHits.length > 0;

  const impactsHtml = (item.impacts || [])
    .map((imp) => {
      const isUp = imp.direction === "up";
      const cls = isUp ? "up" : "down";
      const badge = isUp ? `📈 看漲 ${imp.probability}%` : `📉 看跌 ${imp.probability}%`;
      const colorCls = isUp ? "text-up" : "text-down";
      return `
        <div class="impact-item">
          <div class="impact-top">
            <div class="impact-sector">
              <span>${escapeHtml(imp.sector)}</span>
              <span class="muted" style="font-size:0.72rem;font-weight:400;">影響：${escapeHtml(imp.impact_level || "中")}</span>
            </div>
            <div class="impact-prob mono ${colorCls}">${badge}</div>
          </div>
          <div class="prob-bar-track">
            <div class="prob-bar-fill ${cls}" style="width: ${Math.min(100, Math.max(10, imp.probability || 50))}%"></div>
          </div>
          <div class="impact-reason">${escapeHtml(imp.reason || "")}</div>
          ${renderTickerChips(imp.tickers)}
        </div>
      `;
    })
    .join("");

  const localActionButtons = state.staticMode
    ? ""
    : `
      <div class="news-actions">
        <button class="btn btn-ghost btn-sm btn-reanalyze" data-id="${escapeHtml(item.id)}">✨ AI 重新分析</button>
        <button class="btn btn-ghost btn-sm btn-push-line" data-id="${escapeHtml(item.id)}">💬 推播到 LINE</button>
      </div>
    `;

  return `
    <article class="news-card ${isVip ? "vip-card" : ""}" data-id="${escapeHtml(item.id)}">
      <div class="news-meta">
        <div class="news-meta-left">
          <span class="country-tag">${item.country_flag || "🌐"} ${escapeHtml(item.country_name || item.country)}</span>
          <span>${escapeHtml(item.source || "國際媒體")}</span>
          <span>· ${formatRelativeTime(item.published_at)}</span>
        </div>
        <div class="news-meta-left">
          ${isVip ? `<span class="vip-badge">⭐ VIP：${escapeHtml(vipHits.slice(0, 2).join(" / "))}</span>` : ""}
          <span class="engine-tag">${escapeHtml(engineLabel)}</span>
          ${item.line_pushed ? '<span class="pushed-tag">✓ 已推播 LINE</span>' : ""}
        </div>
      </div>

      <div>
        <h3 class="news-title">
          <a href="${escapeHtml(item.url)}" target="_blank" rel="noopener">${escapeHtml(titleDisplay)}</a>
        </h3>
        ${showOrig ? `<div class="news-original-title">${escapeHtml(item.title)}</div>` : ""}
      </div>

      ${item.ai_summary_zh ? `<div class="ai-summary-box">${escapeHtml(item.ai_summary_zh)}</div>` : ""}

      <div class="impacts-list">${impactsHtml}</div>

      <div class="news-footer">
        ${localActionButtons}
        <a class="btn btn-ghost btn-sm" href="${escapeHtml(item.url)}" target="_blank" rel="noopener">閱讀原文 ↗</a>
      </div>
    </article>
  `;
}

function bindNewsCardEvents() {
  document.querySelectorAll(".btn-reanalyze").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = btn.dataset.id;
      const orig = btn.textContent;
      btn.disabled = true;
      btn.textContent = "分析中...";
      try {
        await apiFetch(`/api/news/${encodeURIComponent(id)}/analyze`, {
          method: "POST",
          body: JSON.stringify({ force_llm: true }),
        });
        showToast("已完成 AI 重新分析！", "success");
        await Promise.all([loadDashboard(), loadNews()]);
      } catch (err) {
        showToast(err.message, "error");
      } finally {
        btn.disabled = false;
        btn.textContent = orig;
      }
    });
  });

  document.querySelectorAll(".btn-push-line").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = btn.dataset.id;
      const orig = btn.textContent;
      btn.disabled = true;
      btn.textContent = "發送中...";
      try {
        await apiFetch(`/api/news/${encodeURIComponent(id)}/push-line`, { method: "POST" });
        showToast("已成功推播至您的 LINE！", "success");
        await Promise.all([loadDashboard(), loadNews()]);
      } catch (err) {
        showToast(err.message, "error");
        if (err.message.includes("Token") || err.message.includes("ID")) {
          openSettingsModal("line");
        }
      } finally {
        btn.disabled = false;
        btn.textContent = orig;
      }
    });
  });
}

// ---------------- 立即抓取與發送晨報 ----------------

async function triggerManualRefresh() {
  const btn = document.getElementById("btnRefreshNow");
  const spinner = document.getElementById("refreshSpinner");
  btn.disabled = true;
  spinner.classList.add("spin");
  try {
    const res = await apiFetch("/api/news/refresh", { method: "POST" });
    if (res.skipped) {
      showToast(res.message, "info");
    } else {
      const extra = res.line_pushed > 0 ? `，自動推播 ${res.line_pushed} 則至 LINE` : "";
      showToast(`同步完成：抓取 ${res.fetched_count} 則（新增 ${res.new_count} 則${extra}）`, "success");
    }
    await Promise.all([loadStatus(), loadDashboard(), loadNews()]);
  } catch (err) {
    showToast(`同步失敗：${err.message}`, "error");
  } finally {
    btn.disabled = false;
    spinner.classList.remove("spin");
  }
}

async function triggerDailyBriefing(btnEl) {
  const orig = btnEl.textContent;
  btnEl.disabled = true;
  btnEl.textContent = "發送晨報中...";
  try {
    await apiFetch("/api/line/briefing", { method: "POST", body: JSON.stringify({}) });
    showToast("☀️ AI 戰情總覽晨報已發送至您的 LINE！", "success");
    loadLineLogs();
  } catch (err) {
    showToast(`發送失敗：${err.message}`, "error");
  } finally {
    btnEl.disabled = false;
    btnEl.textContent = orig;
  }
}

// ---------------- 設定中心 Modal ----------------

async function openSettingsModal(defaultTab = "line") {
  if (state.staticMode) {
    showToast("目前為手機雲端展示版；如需修改參數請至 GitHub 儲存庫設定或開啟本機端。", "info");
    return;
  }
  const modal = document.getElementById("settingsModal");
  modal.classList.remove("hidden");
  switchSettingsTab(defaultTab);

  try {
    const data = await apiFetch("/api/settings");
    state.settings = data.settings;
    state.countriesMeta = data.countries || state.countriesMeta;
    state.trackedSectors = data.tracked_sectors || state.trackedSectors;
    populateSettingsForm(data.settings);
    loadLineLogs();
  } catch (err) {
    showToast(`讀取設定失敗：${err.message}`, "error");
  }
}

function closeSettingsModal() {
  document.getElementById("settingsModal").classList.add("hidden");
}

function switchSettingsTab(tabName) {
  document.querySelectorAll(".tab-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.tab === tabName);
  });
  document.querySelectorAll(".tab-pane").forEach((p) => {
    p.classList.toggle("active", p.id === `tab-${tabName}`);
  });
}

function populateSettingsForm(cfg) {
  document.getElementById("cfgLineEnabled").checked = Boolean(cfg.line_enabled);
  document.getElementById("cfgLineToken").value = cfg.line_channel_access_token || "";
  document.getElementById("cfgLineTargetId").value = cfg.line_target_id || "";
  document.getElementById("cfgLineMinProb").value = cfg.line_min_probability || 72;
  document.getElementById("lineMinProbLabel").textContent = `${cfg.line_min_probability || 72}%`;
  document.getElementById("cfgLineDir").value = cfg.line_direction_filter || "all";
  document.getElementById("cfgWatchlist").value = cfg.watchlist_keywords || "";
  document.getElementById("cfgDashboardUrl").value = cfg.dashboard_url || "http://127.0.0.1:8765/";
  document.getElementById("cfgLineUseFlex").checked = cfg.line_use_flex !== false;
  document.getElementById("lineTestResult").textContent = "";

  const lineSecWrap = document.getElementById("cfgLineSectors");
  const selectedLineSec = new Set(cfg.line_sectors || []);
  lineSecWrap.innerHTML = state.trackedSectors
    .map(
      (sec) => `
      <label class="check-chip">
        <input type="checkbox" value="${escapeHtml(sec)}" ${selectedLineSec.has(sec) ? "checked" : ""} />
        <span>${escapeHtml(sec)}</span>
      </label>
    `
    )
    .join("");

  const provider = cfg.ai_provider || "local";
  document.querySelectorAll('input[name="aiProvider"]').forEach((r) => {
    r.checked = r.value === provider;
  });
  document.getElementById("cfgAiKey").value = cfg.ai_api_key || "";
  document.getElementById("cfgAiModel").value = cfg.ai_model || "gemini-3.5-flash-lite";
  document.getElementById("cfgAiBaseUrl").value = cfg.ai_base_url || "https://api.openai.com/v1";
  document.getElementById("cfgAiBatchLimit").value = cfg.ai_auto_analyze_limit || 12;
  updateAiProviderUI(provider);

  document.getElementById("cfgAutoRefresh").checked = cfg.auto_refresh_enabled !== false;
  document.getElementById("cfgInterval").value = String(cfg.refresh_interval_minutes || 5);
  document.getElementById("cfgMaxPerCountry").value = cfg.max_items_per_country || 6;
  document.getElementById("cfgKeywords").value = cfg.custom_keywords || "";

  const cWrap = document.getElementById("cfgCountriesGrid");
  const selectedC = new Set(cfg.countries || []);
  cWrap.innerHTML = Object.entries(state.countriesMeta)
    .map(
      ([code, meta]) => `
      <label class="check-chip">
        <input type="checkbox" value="${escapeHtml(code)}" ${selectedC.has(code) ? "checked" : ""} />
        <span>${meta.flag} ${escapeHtml(meta.name)}</span>
      </label>
    `
    )
    .join("");
}

function updateAiProviderUI(provider) {
  const box = document.getElementById("externalAiFields");
  const baseUrlGroup = document.getElementById("openaiBaseUrlGroup");
  const quickWrap = document.getElementById("quickModelBtns");
  const modelInput = document.getElementById("cfgAiModel");

  box.classList.toggle("hidden", provider === "local");
  baseUrlGroup.classList.toggle("hidden", provider !== "openai");

  if (provider === "gemini") {
    const models = ["gemini-3.5-flash-lite", "gemini-4-hydrogen"];
    quickWrap.innerHTML = models
      .map((m) => `<button type="button" class="quick-model-btn" data-m="${m}">${m}</button>`)
      .join("");
    if (!modelInput.value || modelInput.value.startsWith("gpt-")) {
      modelInput.value = "gemini-3.5-flash-lite";
    }
  } else if (provider === "openai") {
    const models = ["gpt-4o-mini", "gpt-4o", "deepseek-chat"];
    quickWrap.innerHTML = models
      .map((m) => `<button type="button" class="quick-model-btn" data-m="${m}">${m}</button>`)
      .join("");
    if (!modelInput.value || modelInput.value.startsWith("gemini-")) {
      modelInput.value = "gpt-4o-mini";
    }
  }

  quickWrap.querySelectorAll(".quick-model-btn").forEach((b) => {
    b.addEventListener("click", () => {
      modelInput.value = b.dataset.m;
    });
  });
}

function renderDetectedLineIds(ids) {
  const box = document.getElementById("detectedLineIdsBox");
  if (!ids || ids.length === 0) {
    box.classList.add("hidden");
    return;
  }
  box.classList.remove("hidden");
  box.innerHTML =
    `<span>偵測到 Webhook ID（點擊帶入）：</span>` +
    ids
      .map(
        (x) =>
          `<button type="button" class="quick-model-btn" data-lineid="${escapeHtml(x.id)}">${escapeHtml(x.type)}: ${escapeHtml(x.id.slice(0, 12))}...</button>`
      )
      .join("");
  box.querySelectorAll("button").forEach((b) => {
    b.addEventListener("click", () => {
      document.getElementById("cfgLineTargetId").value = b.dataset.lineid;
      showToast("已帶入 LINE ID！", "info");
    });
  });
}

async function loadLineLogs() {
  if (state.staticMode) return;
  try {
    const data = await apiFetch("/api/line/logs");
    const list = document.getElementById("lineLogsList");
    const logs = data.logs || [];
    if (logs.length === 0) {
      list.innerHTML = `<div class="muted">尚無推播紀錄</div>`;
      return;
    }
    list.innerHTML = logs
      .map(
        (row) => `
        <div class="log-row">
          <div style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">
            <span class="${row.status === "success" ? "log-badge-ok" : "log-badge-err"}">
              ${row.status === "success" ? "✓ 成功" : "✕ 失敗"}
            </span>
            <span>${escapeHtml(row.title || "")}</span>
            ${row.status !== "success" ? `<div class="muted" style="font-size:0.72rem;">${escapeHtml(row.detail || "")}</div>` : ""}
          </div>
          <span class="muted mono" style="flex-shrink:0;">${formatRelativeTime(row.created_at)}</span>
        </div>
      `
      )
      .join("");
  } catch (err) {
    console.error("loadLineLogs error:", err);
  }
}

async function saveAllSettings() {
  const btn = document.getElementById("btnSaveSettings");
  btn.disabled = true;
  try {
    const countries = Array.from(document.querySelectorAll("#cfgCountriesGrid input:checked")).map((i) => i.value);
    const lineSectors = Array.from(document.querySelectorAll("#cfgLineSectors input:checked")).map((i) => i.value);
    const aiProvider = document.querySelector('input[name="aiProvider"]:checked')?.value || "local";

    const payload = {
      line_enabled: document.getElementById("cfgLineEnabled").checked,
      line_channel_access_token: document.getElementById("cfgLineToken").value.trim(),
      line_target_id: document.getElementById("cfgLineTargetId").value.trim(),
      line_min_probability: Number(document.getElementById("cfgLineMinProb").value),
      line_direction_filter: document.getElementById("cfgLineDir").value,
      line_sectors: lineSectors,
      watchlist_keywords: document.getElementById("cfgWatchlist").value.trim(),
      dashboard_url: document.getElementById("cfgDashboardUrl").value.trim() || "http://127.0.0.1:8765/",
      line_use_flex: document.getElementById("cfgLineUseFlex").checked,

      ai_provider: aiProvider,
      ai_api_key: document.getElementById("cfgAiKey").value.trim(),
      ai_model: document.getElementById("cfgAiModel").value.trim(),
      ai_base_url: document.getElementById("cfgAiBaseUrl").value.trim(),
      ai_auto_analyze_limit: Number(document.getElementById("cfgAiBatchLimit").value),

      auto_refresh_enabled: document.getElementById("cfgAutoRefresh").checked,
      refresh_interval_minutes: Number(document.getElementById("cfgInterval").value),
      max_items_per_country: Number(document.getElementById("cfgMaxPerCountry").value),
      countries: countries.length ? countries : ["US", "TW"],
      custom_keywords: document.getElementById("cfgKeywords").value.trim(),
    };

    await apiFetch("/api/settings", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    showToast("設定已儲存並立即生效！", "success");
    closeSettingsModal();
    await Promise.all([loadStatus(), loadNews()]);
  } catch (err) {
    showToast(`儲存失敗：${err.message}`, "error");
  } finally {
    btn.disabled = false;
  }
}

async function testLinePush() {
  const btn = document.getElementById("btnTestLine");
  const resEl = document.getElementById("lineTestResult");
  btn.disabled = true;
  resEl.textContent = "正在發送測試訊息...";
  try {
    const payload = {
      line_channel_access_token: document.getElementById("cfgLineToken").value.trim(),
      line_target_id: document.getElementById("cfgLineTargetId").value.trim(),
      dashboard_url: document.getElementById("cfgDashboardUrl").value.trim() || "http://127.0.0.1:8765/",
      line_use_flex: document.getElementById("cfgLineUseFlex").checked,
    };
    await apiFetch("/api/line/test", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    resEl.textContent = "✅ 測試訊息已發送，請檢查您的 LINE！";
    resEl.style.color = "#10b981";
    showToast("LINE 測試訊息發送成功！", "success");
    loadLineLogs();
  } catch (err) {
    resEl.textContent = `❌ ${err.message}`;
    resEl.style.color = "#f43f5e";
    showToast(err.message, "error");
    loadLineLogs();
  } finally {
    btn.disabled = false;
  }
}

// ---------------- 初始化與事件綁定 ----------------

function bindGlobalEvents() {
  document.getElementById("btnRefreshNow").addEventListener("click", triggerManualRefresh);
  document.getElementById("btnSendBriefing").addEventListener("click", (e) => triggerDailyBriefing(e.currentTarget));
  document.getElementById("btnModalBriefing").addEventListener("click", (e) => triggerDailyBriefing(e.currentTarget));
  document.getElementById("btnOpenSettings").addEventListener("click", () => openSettingsModal("line"));
  document.getElementById("lineStatusChip").addEventListener("click", () => openSettingsModal("line"));
  document.getElementById("kpiLineCard").addEventListener("click", () => openSettingsModal("line"));
  document.getElementById("aiStatusChip").addEventListener("click", () => openSettingsModal("ai"));

  document.getElementById("btnCloseSettings").addEventListener("click", closeSettingsModal);
  document.getElementById("btnCancelSettings").addEventListener("click", closeSettingsModal);
  document.getElementById("btnSaveSettings").addEventListener("click", saveAllSettings);
  document.getElementById("btnTestLine").addEventListener("click", testLinePush);
  document.getElementById("btnReloadLogs").addEventListener("click", loadLineLogs);

  document.getElementById("settingsModal").addEventListener("click", (e) => {
    if (e.target.id === "settingsModal") closeSettingsModal();
  });

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchSettingsTab(btn.dataset.tab));
  });

  document.getElementById("cfgLineMinProb").addEventListener("input", (e) => {
    document.getElementById("lineMinProbLabel").textContent = `${e.target.value}%`;
  });

  document.querySelectorAll('input[name="aiProvider"]').forEach((r) => {
    r.addEventListener("change", (e) => updateAiProviderUI(e.target.value));
  });

  document.getElementById("btnToggleLineToken").addEventListener("click", (e) => {
    const inp = document.getElementById("cfgLineToken");
    const show = inp.type === "password";
    inp.type = show ? "text" : "password";
    e.target.textContent = show ? "隱藏" : "顯示";
  });

  document.getElementById("btnToggleAiKey").addEventListener("click", (e) => {
    const inp = document.getElementById("cfgAiKey");
    const show = inp.type === "password";
    inp.type = show ? "text" : "password";
    e.target.textContent = show ? "隱藏" : "顯示";
  });

  document.getElementById("btnClearSector").addEventListener("click", () => {
    state.sector = "ALL";
    loadDashboard();
    loadNews();
  });

  document.querySelectorAll("#sentimentPills .pill").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#sentimentPills .pill").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.sentiment = btn.dataset.sentiment;
      state.minProb = Number(btn.dataset.minprob || 0);
      state.vipOnly = btn.dataset.vip === "1";
      loadNews();
    });
  });

  document.getElementById("searchInput").addEventListener("input", (e) => {
    clearTimeout(state.searchTimer);
    state.searchTimer = setTimeout(() => {
      state.query = e.target.value.trim();
      loadNews();
    }, 260);
  });
}

async function initApp() {
  bindGlobalEvents();

  // 自動判斷目前為「本機動態伺服器」還是「GitHub Pages 靜態手機雲端站」
  let isLocalBackend = false;
  try {
    const probe = await fetch("/api/status", { cache: "no-store" });
    if (probe.ok) {
      isLocalBackend = true;
    }
  } catch (_) {
    isLocalBackend = false;
  }

  if (!isLocalBackend) {
    try {
      await tryLoadStaticData();
      // 雲端頁每 3 分鐘自動重抓最新 data.json
      setInterval(() => tryLoadStaticData().catch(() => {}), 180000);
      return;
    } catch (err) {
      console.error("Static load failed:", err);
    }
  }

  await Promise.all([loadStatus(), loadDashboard(), loadNews()]);
  setInterval(updateCountdownTick, 1000);
  setInterval(async () => {
    const prevRefreshAt = state.status?.last_refresh_at;
    const prevRefreshing = state.status?.is_refreshing;
    await loadStatus();
    if (
      state.status?.last_refresh_at !== prevRefreshAt ||
      (prevRefreshing && !state.status?.is_refreshing)
    ) {
      await Promise.all([loadDashboard(), loadNews()]);
    }
  }, 15000);
}

initApp();
