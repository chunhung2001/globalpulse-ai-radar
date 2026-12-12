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
  horizon: "short", // short | medium | long
  stockMarketTab: "ALL", // ALL | US | TW
  stockTypeFilter: "ALL", // ALL | 個股 | ETF
  visibleSectors: null, // null 代表全部 18 產業皆顯示，Set<string> 代表使用者自訂勾選
  latestRadar: [],
  query: "",
  countriesMeta: {},
  trackedSectors: [],
  settings: null,
  status: null,
  searchTimer: null,
};

const SECTOR_PRESETS = {
  tech: ["半導體與晶片", "AI與雲端運算", "網通與電信", "工業自動化與機器人", "電動車與汽車", "加密貨幣與區塊鏈"],
  defensive: ["金融與銀行", "公用事業與電力", "不動產與營建", "食品飲料與農業", "生技與醫療"],
  cyclical: ["能源與石油", "航運與物流", "軍工與航太", "原物料與貴金屬", "消費與零售", "觀光旅遊與餐飲", "媒體娛樂與遊戲"],
};

function loadVisibleSectorsPref(allSectors) {
  try {
    const raw = localStorage.getItem("gp_visible_sectors");
    if (!raw) return new Set(allSectors);
    const parsed = JSON.parse(raw);
    if (Array.isArray(parsed) && parsed.length > 0) {
      const valid = parsed.filter((s) => allSectors.includes(s));
      if (valid.length > 0) return new Set(valid);
    }
  } catch (_) {}
  return new Set(allSectors);
}

function saveVisibleSectorsPref() {
  try {
    if (state.visibleSectors) {
      localStorage.setItem("gp_visible_sectors", JSON.stringify(Array.from(state.visibleSectors)));
    }
  } catch (_) {}
}

function renderSectorPicker(allSectors) {
  const grid = document.getElementById("sectorPickerGrid");
  const countEl = document.getElementById("selectedSectorCount");
  if (!grid || !allSectors.length) return;

  if (!state.visibleSectors) {
    state.visibleSectors = loadVisibleSectorsPref(allSectors);
  }
  if (countEl) {
    countEl.textContent = `${state.visibleSectors.size}/${allSectors.length}`;
  }

  grid.innerHTML = allSectors
    .map((sec) => {
      const checked = state.visibleSectors.has(sec);
      return `
        <label class="sector-toggle-chip ${checked ? "checked" : ""}">
          <input type="checkbox" value="${escapeHtml(sec)}" ${checked ? "checked" : ""} />
          <span>${escapeHtml(sec)}</span>
        </label>
      `;
    })
    .join("");

  grid.querySelectorAll("input[type='checkbox']").forEach((inp) => {
    inp.addEventListener("change", () => {
      const sec = inp.value;
      if (inp.checked) {
        state.visibleSectors.add(sec);
      } else {
        if (state.visibleSectors.size <= 1) {
          inp.checked = true;
          showToast("至少需保留 1 個產業顯示", "info");
          return;
        }
        state.visibleSectors.delete(sec);
        if (state.sector === sec) {
          state.sector = "ALL";
          loadNews();
        }
      }
      saveVisibleSectorsPref();
      renderSectorRadar(state.latestRadar);
    });
  });
}

function getStockCatalog(sectorName) {
  const catalog = window.SECTOR_STOCK_CATALOG || {};
  return catalog[sectorName] || { US: [], TW: [] };
}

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
  renderMacroBar(data.macro || null);
  renderSectorRadar(data.sector_radar || []);
}

function renderMacroBar(macro) {
  const bar = document.getElementById("macroBar");
  const grid = document.getElementById("macroGrid");
  const upd = document.getElementById("macroUpdatedText");
  if (!bar || !grid) return;

  const cards = (macro && macro.cards) || [];
  if (cards.length === 0) {
    bar.classList.add("hidden");
    return;
  }
  bar.classList.remove("hidden");
  upd.textContent = macro.updated_at ? `行情更新：${formatRelativeTime(macro.updated_at)}` : "即時總經基準";

  grid.innerHTML = cards
    .map((c) => {
      const priceStr = c.price !== null && c.price !== undefined ? `${c.price}${c.unit === "%" ? "%" : ""}` : "--";
      const chg = Number(c.change_1d || 0);
      const chgCls = chg > 0 ? "text-up" : chg < 0 ? "text-down" : "muted";
      const chgStr = c.price !== null ? `${chg >= 0 ? "+" : ""}${chg.toFixed(2)}%` : "";
      return `
        <div class="macro-card">
          <div class="macro-name">
            <span>${escapeHtml(c.name)}</span>
            <span class="mono" style="font-size:0.68rem;">${escapeHtml(c.symbol)}</span>
          </div>
          <div class="macro-price-row">
            <span class="macro-price mono">${escapeHtml(priceStr)}</span>
            <span class="macro-chg mono ${chgCls}">${escapeHtml(chgStr)}</span>
          </div>
          <div class="macro-mood ${escapeHtml(c.mood_type || "neutral")}">${escapeHtml(c.mood || "")}</div>
        </div>
      `;
    })
    .join("");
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

function getHorizonView(item, hz) {
  const h = item.horizons && item.horizons[hz];
  if (h) return h;
  return {
    direction: item.direction || "neutral",
    probability: item.dominant_probability || 50,
    score: 0,
    tag: "新聞面估算",
    reason: "依據最新新聞多空比例統計",
  };
}

function renderSectorRadar(radar) {
  state.latestRadar = radar || [];
  const allSectors = state.latestRadar.map((x) => x.sector);
  renderSectorPicker(allSectors);

  const grid = document.getElementById("sectorGrid");
  const clearBtn = document.getElementById("btnClearSector");
  clearBtn.classList.toggle("hidden", state.sector === "ALL");

  const hz = state.horizon;
  const hzDesc = {
    short: "⚡ 短期視角（1-5天）：融合「即時新聞 40% × 5日量價/MA5 35% × RSI(14) 過熱修正 25%」。點擊任一產業展開 24 檔美台股標的！",
    medium: "📊 中期視角（2週-3月）：融合「月季線多空排列 45% × 相對 S&P 500 強弱 RS 35% × 新聞趨勢 20%」。點擊任一產業展開 24 檔美台股標的！",
    long: "🏛️ 長期視角（半年以上）：融合「200日年線牛熊分水嶺 55% × 全球四大總經風向球 45%」。點擊任一產業展開 24 檔美台股標的！",
  };
  const descEl = document.getElementById("horizonDescText");
  if (descEl) descEl.textContent = hzDesc[hz] || hzDesc.short;

  // 僅顯示使用者在「選擇產業」中勾選的產業
  const visibleList = state.visibleSectors
    ? radar.filter((x) => state.visibleSectors.has(x.sector))
    : radar;

  // 依目前所選週期機率排序（多頭與高訊號優先）
  const sorted = [...visibleList].sort((a, b) => {
    const ha = getHorizonView(a, hz);
    const hb = getHorizonView(b, hz);
    const sa = Math.abs(ha.score || (ha.probability - 50));
    const sb = Math.abs(hb.score || (hb.probability - 50));
    return sb - sa || (hb.probability - ha.probability);
  });

  grid.innerHTML = sorted
    .map((item) => {
      const isActive = state.sector === item.sector;
      const hv = getHorizonView(item, hz);
      const dirClass = hv.direction === "up" ? "dir-up" : hv.direction === "down" ? "dir-down" : "dir-neutral";
      const dirText = hv.direction === "up" ? "📈 看漲" : hv.direction === "down" ? "📉 看跌" : "⚖️ 震盪";
      const numColor = hv.direction === "up" ? "text-up" : hv.direction === "down" ? "text-down" : "";
      const probLabel = `${hv.probability}%`;
      const upBar = hv.direction === "up" ? hv.probability : hv.direction === "down" ? 100 - hv.probability : 50;
      const downBar = 100 - upBar;

      const bm = item.benchmark || {};
      const chg = Number(bm.change_1d || 0);
      const chgCls = chg > 0 ? "text-up" : chg < 0 ? "text-down" : "";
      const etfRow =
        bm.price !== null && bm.price !== undefined
          ? `<div class="sector-etf-row mono">
               <span>${escapeHtml(bm.etf)} $${bm.price}</span>
               <span class="${chgCls}">${chg >= 0 ? "+" : ""}${chg.toFixed(2)}%</span>
             </div>`
          : "";

      const hs = getHorizonView(item, "short");
      const hm = getHorizonView(item, "medium");
      const hl = getHorizonView(item, "long");
      const arrowOf = (x) => (x.direction === "up" ? "▲" : x.direction === "down" ? "▼" : "▬");

      const resType = item.resonance_type || "neutral";
      const resHtml = item.resonance
        ? `<div class="resonance-badge res-${escapeHtml(resType)}">${escapeHtml(item.resonance)}</div>`
        : "";

      return `
        <div class="sector-card ${isActive ? "active" : ""}" data-sector="${escapeHtml(item.sector)}">
          <div class="sector-top">
            <div class="sector-name">${escapeHtml(item.sector)}</div>
            <span class="dir-badge ${dirClass}">${dirText}</span>
          </div>
          <div class="sector-prob-row">
            <div class="sector-prob-num mono ${numColor}">${probLabel}</div>
            <div class="sector-news-cnt">${escapeHtml(hv.tag || "")}</div>
          </div>
          <div class="dual-bar">
            <div class="dual-bar-up" style="width: ${upBar}%"></div>
            <div class="dual-bar-down" style="width: ${downBar}%"></div>
          </div>
          ${etfRow}
          <div class="sector-tri-row mono">
            <div class="tri-pill ${hs.direction} ${hz === "short" ? "selected" : ""}">短${arrowOf(hs)}${hs.probability}%</div>
            <div class="tri-pill ${hm.direction} ${hz === "medium" ? "selected" : ""}">中${arrowOf(hm)}${hm.probability}%</div>
            <div class="tri-pill ${hl.direction} ${hz === "long" ? "selected" : ""}">長${arrowOf(hl)}${hl.probability}%</div>
          </div>
          ${resHtml}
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
        state.stockTypeFilter = "ALL";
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
  const catalog = getStockCatalog(state.sector);
  const filterByType = (arr) =>
    state.stockTypeFilter === "ALL" ? arr : arr.filter((x) => x.type === state.stockTypeFilter);

  const usList = filterByType(catalog.US || []);
  const twList = filterByType(catalog.TW || []);

  const hs = getHorizonView(sectorInfo, "short");
  const hm = getHorizonView(sectorInfo, "medium");
  const hl = getHorizonView(sectorInfo, "long");
  const labelOf = (x) =>
    x.direction === "up" ? `📈 看漲 ${x.probability}%` : x.direction === "down" ? `📉 看跌 ${x.probability}%` : "⚖️ 震盪 50%";
  const clsOf = (x) => (x.direction === "up" ? "text-up" : x.direction === "down" ? "text-down" : "muted");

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
              <div style="display:flex;gap:4px;align-items:center;">
                ${st.sub ? `<span class="stock-sub-tag">${escapeHtml(st.sub)}</span>` : ""}
                <span class="stock-type-tag ${isEtf ? "etf" : ""}">${escapeHtml(st.type)}</span>
              </div>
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

  const bm = sectorInfo.benchmark || {};
  const bmBadge =
    bm.price !== null && bm.price !== undefined
      ? `<span class="count-badge mono">基準 ${escapeHtml(bm.etf)} $${bm.price} (${bm.change_1d >= 0 ? "+" : ""}${Number(bm.change_1d || 0).toFixed(2)}%) · RSI ${bm.rsi14}</span>`
      : "";

  drawer.classList.remove("hidden");
  drawer.innerHTML = `
    <div class="stock-drawer-header">
      <div class="stock-drawer-title-wrap">
        <div class="stock-drawer-title">📌 「${escapeHtml(state.sector)}」短中長期診斷 × 相關美台股標的</div>
        ${sectorInfo.resonance ? `<span class="resonance-badge res-${escapeHtml(sectorInfo.resonance_type || "neutral")}">${escapeHtml(sectorInfo.resonance)}</span>` : ""}
        ${bmBadge}
      </div>
      <div class="stock-drawer-controls">
        <button type="button" class="market-tab ${state.stockMarketTab === "ALL" ? "active" : ""}" data-mkt="ALL">🌐 全部 (${usList.length + twList.length})</button>
        <button type="button" class="market-tab ${state.stockMarketTab === "US" ? "active" : ""}" data-mkt="US">🇺🇸 美股 (${usList.length})</button>
        <button type="button" class="market-tab tab-tw ${state.stockMarketTab === "TW" ? "active" : ""}" data-mkt="TW">🇹🇼 台股 (${twList.length})</button>
        <button type="button" class="market-tab ${state.stockTypeFilter === "ALL" ? "active" : ""}" data-stype="ALL">全部類型</button>
        <button type="button" class="market-tab ${state.stockTypeFilter === "個股" ? "active" : ""}" data-stype="個股">僅個股</button>
        <button type="button" class="market-tab ${state.stockTypeFilter === "ETF" ? "active" : ""}" data-stype="ETF">僅 ETF</button>
        <button type="button" class="btn btn-ghost btn-sm" id="btnCloseStockDrawer">✕ 收合</button>
      </div>
    </div>

    <!-- 短・中・長期三維量化診斷詳解 -->
    <div class="horizon-diag-grid">
      <div class="horizon-diag-card ${hs.direction}">
        <div class="hd-top">
          <span>⚡ 短期 (1-5 天)</span>
          <span class="mono ${clsOf(hs)}">${labelOf(hs)}</span>
        </div>
        <div class="hd-tag">${escapeHtml(hs.tag || "")}</div>
        <div class="hd-reason">${escapeHtml(hs.reason || "")}</div>
      </div>
      <div class="horizon-diag-card ${hm.direction}">
        <div class="hd-top">
          <span>📊 中期 (2 週 - 3 月)</span>
          <span class="mono ${clsOf(hm)}">${labelOf(hm)}</span>
        </div>
        <div class="hd-tag">${escapeHtml(hm.tag || "")}</div>
        <div class="hd-reason">${escapeHtml(hm.reason || "")}</div>
      </div>
      <div class="horizon-diag-card ${hl.direction}">
        <div class="hd-top">
          <span>🏛️ 長期 (半年以上)</span>
          <span class="mono ${clsOf(hl)}">${labelOf(hl)}</span>
        </div>
        <div class="hd-tag">${escapeHtml(hl.tag || "")}</div>
        <div class="hd-reason">${escapeHtml(hl.reason || "")}</div>
      </div>
    </div>

    <div class="stock-columns ${isSingle ? "single-col" : ""}">
      ${
        showUS
          ? `
        <div class="market-column col-us">
          <div class="market-col-head">
            <div class="market-col-title">🇺🇸 美股代表個股與 ETF（含上中下游分類）</div>
            <span class="market-count mono">${usList.length} 檔標的</span>
          </div>
          <div class="stock-list-grid">${renderCards(usList, "US")}</div>
        </div>
      `
          : ""
      }
      ${
        showTW
          ? `
        <div class="market-column col-tw">
          <div class="market-col-head">
            <div class="market-col-title">🇹🇼 台股代表個股與 ETF（含上中下游分類）</div>
            <span class="market-count mono">${twList.length} 檔標的</span>
          </div>
          <div class="stock-list-grid">${renderCards(twList, "TW")}</div>
        </div>
      `
          : ""
      }
    </div>
  `;

  drawer.querySelectorAll("[data-mkt]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.stockMarketTab = btn.dataset.mkt;
      renderSectorStockDrawer(radar);
    });
  });

  drawer.querySelectorAll("[data-stype]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.stockTypeFilter = btn.dataset.stype;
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

  document.getElementById("btnToggleSectorPicker")?.addEventListener("click", () => {
    document.getElementById("sectorPickerPanel")?.classList.toggle("hidden");
  });
  document.getElementById("btnCloseSectorPicker")?.addEventListener("click", () => {
    document.getElementById("sectorPickerPanel")?.classList.add("hidden");
  });

  document.querySelectorAll("#sectorPickerPanel .preset-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const p = btn.dataset.preset;
      const allSectors = state.latestRadar.map((x) => x.sector);
      if (p === "all") {
        state.visibleSectors = new Set(allSectors);
      } else if (SECTOR_PRESETS[p]) {
        state.visibleSectors = new Set(SECTOR_PRESETS[p].filter((s) => allSectors.includes(s)));
      }
      if (state.sector !== "ALL" && !state.visibleSectors.has(state.sector)) {
        state.sector = "ALL";
        loadNews();
      }
      saveVisibleSectorsPref();
      renderSectorRadar(state.latestRadar);
      showToast(`已套用「${btn.textContent.trim()}」`, "info");
    });
  });

  document.querySelectorAll("#horizonSwitcher .hz-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#horizonSwitcher .hz-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.horizon = btn.dataset.hz;
      renderSectorRadar(state.latestRadar);
    });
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
