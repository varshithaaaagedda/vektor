/**
 * Vektor — Zero-Trust 3D AI Equity Command Desk Controller
 * Modular ES6+ Three.js WebGL & FastAPI integration with WCAG 2.1 AA/AAA keyboard support.
 */

const state = {
  ticker: 'RELIANCE.NS',
  lang: 'en',
  report: null,
  portfolio: null,
  jargon: {
    Sharpe: 'Sharpe Ratio measures return earned per unit of volatility risk above a safe rate.',
    'Max Drawdown': 'Max Drawdown is the largest peak-to-trough drop during a downturn.',
    'Position Cap': 'Position Cap limits a single stock to 12% and sector to 25%.',
  },
  sessionToken: '',
  speaking: false,
  lastFocusedEl: null,
};

const LANG_LOCALE = { en: 'en-IN', hi: 'hi-IN', ml: 'ml-IN', ta: 'ta-IN' };
const FOCUSABLE_SELECTOR =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

const THEME_PRESETS = {
  copper: { accentHex: 0xd98a4e, plinthHex: 0x13171d, ringClass: 'ring-[#D98A4E]' },
  indigo: { accentHex: 0x6366f1, plinthHex: 0x111626, ringClass: 'ring-[#6366F1]' },
  sand: { accentHex: 0xb45309, plinthHex: 0x1a2029, ringClass: 'ring-[#B45309]' },
  vermilion: { accentHex: 0xe04f33, plinthHex: 0x191214, ringClass: 'ring-[#E04F33]' },
};

const themeState = {
  preset: 'copper',
  accentHex: THEME_PRESETS.copper.accentHex,
  plinthHex: THEME_PRESETS.copper.plinthHex,
  arenaRefs: null,
  portLight: null,
};

function applyThemePreset(name) {
  const cfg = THEME_PRESETS[name] || THEME_PRESETS.copper;
  const resolved = THEME_PRESETS[name] ? name : 'copper';
  themeState.preset = resolved;
  themeState.accentHex = cfg.accentHex;
  themeState.plinthHex = cfg.plinthHex;
  document.documentElement.dataset.theme = resolved;

  document.querySelectorAll('[data-theme-preset]').forEach(btn => {
    const active = btn.dataset.themePreset === resolved;
    btn.setAttribute('aria-pressed', active ? 'true' : 'false');
    btn.classList.toggle('ring-2', active);
    btn.classList.toggle('ring-offset-1', active);
    btn.classList.toggle('opacity-75', !active);
    Object.values(THEME_PRESETS).forEach(p => btn.classList.remove(p.ringClass));
    if (active) btn.classList.add(cfg.ringClass);
  });

  if (themeState.arenaRefs && typeof window.THREE !== 'undefined') {
    themeState.arenaRefs.plinthMat.color.setHex(cfg.plinthHex);
    themeState.arenaRefs.gyroMat.color.setHex(cfg.accentHex);
    themeState.arenaRefs.cursorLight.color.setHex(cfg.accentHex);
  }
  if (themeState.portLight && typeof window.THREE !== 'undefined') {
    themeState.portLight.color.setHex(cfg.accentHex);
  }
}

async function apiFetch(url, options = {}) {
  const resp = await fetch(url, options);
  if (!resp.ok) {
    let message = `HTTP ${resp.status}`;
    try {
      const err = await resp.json();
      if (err && err.detail) message = err.detail;
    } catch (_) {
      // Preserve HTTP status text if JSON parsing fails
    }
    throw new Error(message);
  }
  return resp;
}

function escapeHtml(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function formatInr(num) {
  return `₹${Number(num || 0).toLocaleString('en-IN', { maximumFractionDigits: 2 })}`;
}

function showBanner(message, tone = 'info') {
  const banner = document.getElementById('statusBanner');
  const styles =
    tone === 'error'
      ? 'bg-rose-500/15 border-rose-400/30 text-rose-200'
      : 'bg-emerald-500/15 border-emerald-400/30 text-emerald-200';

  banner.className = `rounded-xl border px-4 py-2.5 text-xs flex items-center justify-between ${styles}`;
  banner.replaceChildren();

  const textSpan = document.createElement('span');
  textSpan.textContent = message;

  const dismissBtn = document.createElement('button');
  dismissBtn.type = 'button';
  dismissBtn.className = 'font-mono ml-3 px-1 text-white hover:opacity-75';
  dismissBtn.setAttribute('aria-label', 'Dismiss notice');
  dismissBtn.textContent = '×';
  dismissBtn.addEventListener('click', () => banner.classList.add('hidden'));

  banner.append(textSpan, dismissBtn);
  banner.classList.remove('hidden');
}

function handleFocusTrap(container, event) {
  if (event.key !== 'Tab') return;
  const focusables = Array.from(container.querySelectorAll(FOCUSABLE_SELECTOR)).filter(
    el => el.offsetParent !== null
  );
  if (!focusables.length) return;
  const first = focusables[0];
  const last = focusables[focusables.length - 1];
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault();
    first.focus();
  }
}

function openCitationDrawer(cit) {
  if (!cit) return;
  state.lastFocusedEl = document.activeElement;
  const chunks = (state.report && state.report.source_chunks) || [];
  const chunk = chunks.find(c => c.chunk_id === cit.chunk_id);
  const rawBody = chunk ? `${chunk.title ? `${chunk.title}. ` : ''}${chunk.content}` : cit.quote;

  const tier = cit.trust_tier || (chunk && chunk.trust_tier) || 1;
  const tierLabels = {
    1: 'Trust Tier 1 · Exchange / Fundamentals',
    2: 'Trust Tier 2 · Verified News / RSS',
    3: 'Trust Tier 3 · Unverified / Social Feed',
  };
  const tierColors = {
    1: 'bg-emerald-500/15 text-emerald-300 border-emerald-400/30',
    2: 'bg-sky-500/15 text-sky-300 border-sky-400/30',
    3: 'bg-amber-500/15 text-amber-300 border-amber-400/30',
  };

  document.getElementById('drawerChunkId').textContent = cit.chunk_id || 'verified-chunk';
  const badge = document.getElementById('drawerTierBadge');
  badge.textContent = tierLabels[tier] || `Trust Tier ${tier}`;
  badge.className = `px-2.5 py-0.5 rounded-full font-medium border ${tierColors[tier] || tierColors[1]}`;

  document.getElementById('drawerSourceName').textContent =
    cit.source_name || (chunk && chunk.source_name) || 'Verified Source';
  document.getElementById('drawerClaim').textContent = cit.claim || '';

  const urlEl = document.getElementById('drawerSourceUrl');
  const url = cit.source_url || (chunk && chunk.source_url) || '#';
  urlEl.href = url;
  urlEl.classList.toggle('hidden', !url || url === '#');

  const escapedBody = escapeHtml(rawBody);
  const escapedQuote = escapeHtml(cit.quote || '');
  let highlighted = escapedBody;
  if (escapedQuote && escapedBody.includes(escapedQuote)) {
    highlighted = escapedBody.replace(
      escapedQuote,
      `<mark class="bg-emerald-500/25 text-emerald-200 px-1 py-0.5 rounded border-b-2 border-emerald-400 font-medium">${escapedQuote}</mark>`
    );
  } else if (escapedQuote) {
    highlighted = `<mark class="bg-emerald-500/25 text-emerald-200 px-1 py-0.5 rounded border-b-2 border-emerald-400 font-medium">${escapedQuote}</mark>`;
  }
  document.getElementById('drawerFullText').innerHTML = highlighted;

  document.getElementById('drawerBackdrop').classList.remove('hidden');
  document.getElementById('citationDrawer').classList.remove('hidden');
  document.getElementById('closeDrawerBtn').focus();
}

function closeCitationDrawer() {
  document.getElementById('drawerBackdrop').classList.add('hidden');
  document.getElementById('citationDrawer').classList.add('hidden');
  if (state.lastFocusedEl && typeof state.lastFocusedEl.focus === 'function') {
    state.lastFocusedEl.focus();
  }
}

function openOtpModal() {
  state.lastFocusedEl = document.activeElement;
  document.getElementById('otpError').classList.add('hidden');
  document.getElementById('otpModal').classList.remove('hidden');
  document.getElementById('open2faBtn').setAttribute('aria-expanded', 'true');
  document.getElementById('otpInput').focus();
}

function closeOtpModal() {
  document.getElementById('otpModal').classList.add('hidden');
  document.getElementById('open2faBtn').setAttribute('aria-expanded', 'false');
  if (state.lastFocusedEl && typeof state.lastFocusedEl.focus === 'function') {
    state.lastFocusedEl.focus();
  }
}

function makeCitationCircle(cit, idx) {
  const btn = document.createElement('button');
  btn.type = 'button';
  btn.textContent = String(idx + 1);
  btn.setAttribute('aria-label', `Inspect verified citation ${idx + 1}: ${cit.source_name || cit.chunk_id}`);
  btn.title = `${cit.source_name || cit.chunk_id}: ${cit.quote}`;
  btn.className =
    'inline-flex items-center justify-center w-5 h-5 rounded-full text-[11px] font-mono font-semibold bg-emerald-500/20 text-emerald-300 border border-emerald-400/40 hover:bg-emerald-400 hover:text-slate-950 transition';
  btn.addEventListener('click', () => openCitationDrawer(cit));
  return btn;
}

function renderBriefText() {
  if (!state.report || !state.report.plain_brief) return;
  const brief = state.report.plain_brief[state.lang] || state.report.plain_brief.en;
  document.getElementById('heroBrief').textContent = brief;
}

function renderDebate(report) {
  const container = document.getElementById('debateCards');
  container.replaceChildren();
  const roleAccent = {
    Bull: 'bg-emerald-500/15 text-emerald-300 border-emerald-400/30',
    Bear: 'bg-rose-500/15 text-rose-300 border-rose-400/30',
    ForensicSkeptic: 'bg-amber-500/15 text-amber-300 border-amber-400/30',
    Judge: 'bg-sky-500/15 text-sky-300 border-sky-400/30',
  };
  const barColor = {
    Bull: 'bg-emerald-400',
    Bear: 'bg-rose-400',
    ForensicSkeptic: 'bg-amber-400',
    Judge: 'bg-sky-400',
  };

  (report.agent_turns || []).forEach(turn => {
    const card = document.createElement('article');
    card.className = 'glass-panel spotlight-card rounded-2xl p-4 space-y-2.5';
    const confPct = Math.round(Number(turn.confidence || 0) * 100);
    const roleDisplay = turn.role === 'ForensicSkeptic' ? 'Forensic Skeptic' : `${turn.role} Agent`;

    card.innerHTML = `
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div class="flex items-center gap-2">
          <h3 class="px-2.5 py-0.5 rounded-full text-xs font-semibold border ${roleAccent[turn.role] || 'bg-white/10 text-slate-200 border-white/15'}">
            ${escapeHtml(roleDisplay)}
          </h3>
          <span class="text-xs text-slate-300 font-medium">${escapeHtml(turn.stance)}</span>
        </div>
        <div class="flex items-center gap-2">
          <div class="w-20 h-1.5 bg-white/10 rounded-full overflow-hidden" aria-hidden="true">
            <div class="h-full ${barColor[turn.role] || 'bg-slate-300'}" style="width: ${confPct}%"></div>
          </div>
          <span class="text-xs font-mono font-semibold text-white tabular-nums">${confPct}%</span>
        </div>
      </div>
      <p class="text-xs text-slate-200 leading-relaxed">${escapeHtml(turn.summary)}</p>
      <ul class="space-y-1 text-[11px] text-slate-300 list-disc pl-4">
        ${(turn.key_points || []).map(pt => `<li>${escapeHtml(pt)}</li>`).join('')}
      </ul>
      <div class="pt-1 flex items-center gap-1.5 flex-wrap">
        <span class="text-[11px] text-slate-400 mr-1">Citations:</span>
      </div>
    `;

    const citRow = card.querySelector('div:last-child');
    if (turn.citations && turn.citations.length) {
      turn.citations.forEach((cit, idx) => citRow.appendChild(makeCitationCircle(cit, idx)));
    } else {
      const none = document.createElement('span');
      none.className = 'text-[11px] text-slate-400 italic';
      none.textContent = 'No surviving citations';
      citRow.appendChild(none);
    }
    container.appendChild(card);
  });
  registerSpotlightElements();
}

function renderQuarantineVault(report) {
  const items = report.quarantined_items || [];
  document.getElementById('vaultCountBadge').textContent = `${items.length} item${items.length === 1 ? '' : 's'}`;
  const statusEl = document.getElementById('vaultStatusBadge');
  if (statusEl) {
    statusEl.textContent = items.length > 0
      ? `THREAT CONTAINED · ${items.length} QUARANTINED`
      : 'SHIELD ARMED · 0 QUARANTINED';
    statusEl.className = `absolute bottom-2.5 left-3 px-2.5 py-1 rounded-lg bg-slate-900/85 border text-[11px] font-mono ${
      items.length > 0 ? 'border-rose-400/40 text-rose-300' : 'border-white/15 text-emerald-300'
    }`;
  }

  const vault = document.getElementById('quarantineVault');
  if (!items.length) {
    vault.innerHTML =
      '<div class="text-slate-300 py-2">All active feed chunks passed zero-trust firewall screening. Inject a Fake Shock or Poisoned Doc to test live 3D containment.</div>';
    return;
  }
  vault.innerHTML = items
    .slice()
    .reverse()
    .map(
      item => `
      <div class="rounded-xl border border-rose-400/30 bg-rose-500/10 p-3 space-y-1.5">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div class="flex items-center gap-2">
            <span class="px-2 py-0.5 rounded-full text-[10px] font-mono font-semibold bg-rose-600 text-white">${escapeHtml(item.action)}</span>
            <span class="font-mono text-slate-200">${escapeHtml(item.chunk_id)}</span>
            <span class="text-slate-400">Tier ${item.trust_tier} · ${escapeHtml(item.source_name)}</span>
          </div>
          <span class="text-[11px] font-mono text-rose-300">${escapeHtml((item.matched_patterns || []).join(', '))}</span>
        </div>
        <p class="text-rose-200 font-medium">${escapeHtml(item.reason)}</p>
        <p class="text-slate-200 font-mono text-[11px] bg-slate-950/70 rounded p-2 border border-white/10">${escapeHtml(item.excerpt)}</p>
      </div>`
    )
    .join('');
}

function renderResearch(report) {
  state.report = report;
  document.getElementById('injectTickerTag').textContent = report.ticker;

  const tel = report.telemetry || {};
  const totalSec = (Number(tel.total_ms || 0) / 1000).toFixed(2);
  const costNum = Number(tel.cost_inr || 0);
  document.getElementById('telemetryPillText').textContent = `₹${costNum.toFixed(2)} · ${totalSec}s`;
  document.getElementById('telemetryModeBadge').textContent =
    tel.mode === 'gemini' ? 'gemini-3.8-flash' : 'offline fallback';
  document.getElementById('telFirewall').textContent = `${Number(tel.firewall_ms || 0).toFixed(1)} ms · ₹0.00`;
  document.getElementById('telQuant').textContent = `${Number(tel.quant_ms || 0).toFixed(1)} ms · ₹0.00`;
  document.getElementById('telLlm').textContent = `${Number(tel.llm_ms || 0).toFixed(1)} ms · ₹${costNum.toFixed(4)}`;
  document.getElementById('telTokens').textContent = `Tokens: ${tel.input_tokens || 0} in / ${tel.output_tokens || 0} out`;
  document.getElementById('telTotal').textContent = `Total: ${Number(tel.total_ms || 0).toFixed(1)} ms`;

  document.getElementById('citationBadge').textContent =
    `${Number(report.citation_accuracy_pct || 100).toFixed(0)}% Citations Verified (${(report.verified_citations || []).length})`;

  document.getElementById('heroCompany').textContent = report.company_name;
  document.getElementById('heroSector').textContent = report.sector;
  document.getElementById('heroPrice').textContent = formatInr(report.current_price);

  const ret1m = Number(report.return_1m_pct || 0);
  const ret3m = Number(report.return_3m_pct || 0);
  const chgEl = document.getElementById('heroChange');
  chgEl.textContent = `1M ${ret1m >= 0 ? '+' : ''}${ret1m.toFixed(2)}% · 3M ${ret3m >= 0 ? '+' : ''}${ret3m.toFixed(2)}%`;
  chgEl.className = `text-xs font-mono font-medium px-2 py-0.5 rounded-md border ${
    ret3m >= 0 ? 'bg-emerald-500/15 text-emerald-300 border-emerald-400/30' : 'bg-rose-500/15 text-rose-300 border-rose-400/30'
  }`;
  document.getElementById('heroVol').textContent = `3M Vol: ${Number(report.realized_vol_pct || 0).toFixed(2)}%`;
  document.getElementById('heroVerdict').textContent = report.verdict;
  document.getElementById('heroProbCompare').textContent =
    `Quant Base: ${Math.round(report.base_prob * 100)}% · Calibrated: ${Math.round(report.calibrated_prob * 100)}%`;

  const pillWrap = document.getElementById('heroCitationPills');
  pillWrap.replaceChildren();
  (report.verified_citations || []).slice(0, 5).forEach((cit, idx) => {
    pillWrap.appendChild(makeCitationCircle(cit, idx));
  });

  renderBriefText();

  const calPct = Math.round(report.calibrated_prob * 100);
  const bias = calPct >= 58 ? 'Outperform' : calPct <= 43 ? 'Underperform' : 'Neutral';
  const forecastEl = document.getElementById('statForecast');
  forecastEl.textContent = `${calPct}% ${bias}`;
  forecastEl.className = `mt-0.5 text-sm font-mono font-semibold tabular-nums ${
    calPct >= 55 ? 'text-emerald-300' : calPct <= 44 ? 'text-rose-300' : 'text-sky-300'
  }`;
  document.getElementById('statDissent').textContent = report.dissent_label;
  document.getElementById('statDissentSub').textContent = `Spread: ${Number(report.dissent_score || 0).toFixed(2)}`;

  const threats = (report.quarantined_items || []).length;
  const threatsEl = document.getElementById('statThreats');
  threatsEl.textContent = `${threats} Quarantined`;
  threatsEl.className = `mt-0.5 text-sm font-mono font-semibold tabular-nums ${threats > 0 ? 'text-rose-300' : 'text-slate-100'}`;
  document.getElementById('statCleanChunks').textContent = `${report.clean_chunks_count} verified chunks`;

  renderDebate(report);
  renderQuarantineVault(report);
  syncArenaReportState(report);
  syncVaultState(threats, false);
  updatePerimeterState({
    calibratedProb: Number(report.calibrated_prob ?? 0.5),
    dissentScore: Number(report.dissent_score ?? 0),
  });
}

function renderPortfolio(port) {
  state.portfolio = port;
  if (port.jargon_definitions) {
    state.jargon = { ...state.jargon, ...port.jargon_definitions };
  }

  document.getElementById('statSharpe').textContent = Number(port.sharpe_estimate || 0).toFixed(2);
  document.getElementById('statSharpeSub').textContent = `Max DD: ${Number(port.max_drawdown_pct || 0).toFixed(1)}%`;
  document.getElementById('portCapital').textContent = formatInr(port.capital_inr);
  document.getElementById('portCash').textContent = `${Number(port.cash_buffer_pct || 0).toFixed(1)}% (${formatInr(port.cash_inr)})`;
  document.getElementById('portSharpeDd').textContent = `${Number(port.sharpe_estimate || 0).toFixed(2)} / ${Number(port.max_drawdown_pct || 0).toFixed(1)}%`;
  document.getElementById('portStress').textContent = formatInr(port.stress_test_minus_10pct_inr);
  document.getElementById('portStressPct').textContent = `(${Number(port.stress_test_minus_10pct_portfolio_pct || 0).toFixed(2)}% port.)`;

  const sectorText = Object.entries(port.sector_weights || {})
    .map(([sec, w]) => `${sec}: ${Number(w).toFixed(1)}%`)
    .join(' · ');
  document.getElementById('portSectorSummary').textContent = `Sector Exposure (25% Cap): ${sectorText}`;

  const tbody = document.getElementById('portfolioRows');
  tbody.replaceChildren();
  (port.positions || []).forEach(pos => {
    const capRatio = Math.min(100, (Number(pos.target_weight || 0) / 12.0) * 100);
    const tr = document.createElement('tr');
    tr.className = 'hover:bg-white/5';
    tr.innerHTML = `
      <td class="py-2.5 px-4">
        <div class="font-mono font-semibold text-white">${escapeHtml(pos.ticker)}</div>
        <div class="text-[11px] text-slate-400 truncate max-w-[150px]">${escapeHtml(pos.company_name)}</div>
      </td>
      <td class="py-2.5 px-3 text-slate-300">${escapeHtml(pos.sector)}</td>
      <td class="py-2.5 px-3 text-right font-mono text-slate-200">${formatInr(pos.price)}</td>
      <td class="py-2.5 px-3 text-right font-mono text-slate-300">${Number(pos.realized_vol || 0).toFixed(1)}%</td>
      <td class="py-2.5 px-3">
        <div class="flex items-center gap-2">
          <div class="w-14 h-1.5 bg-white/10 rounded-full overflow-hidden" aria-hidden="true">
            <div class="h-full bg-emerald-400" style="width: ${capRatio}%"></div>
          </div>
          <span class="font-mono font-medium text-white">${Number(pos.target_weight || 0).toFixed(2)}%</span>
        </div>
      </td>
      <td class="py-2.5 px-3 text-right font-mono text-slate-200">${formatInr(pos.allocated_inr)}</td>
      <td class="py-2.5 px-4 text-right font-mono font-medium text-emerald-300">${pos.shares}</td>
    `;
    tbody.appendChild(tr);
  });

  const auditEl = document.getElementById('auditLogList');
  if (port.audit_log && port.audit_log.length) {
    auditEl.innerHTML = port.audit_log
      .slice()
      .reverse()
      .map(
        entry => `
        <div class="flex flex-wrap items-center justify-between gap-2 bg-slate-950/60 border border-white/10 rounded-lg px-2.5 py-1.5">
          <div class="flex items-center gap-2">
            <span class="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-emerald-500/20 text-emerald-300 border border-emerald-400/30">2FA Verified</span>
            <span class="font-mono font-medium text-white">${escapeHtml(entry.action)}</span>
            <span class="text-slate-300">${escapeHtml(entry.note)}</span>
          </div>
          <span class="font-mono text-[10px] text-slate-400">${escapeHtml(entry.timestamp)}</span>
        </div>`
      )
      .join('');
  } else {
    auditEl.textContent = 'No paper rebalances recorded yet in this session.';
  }

  updatePortfolioRing3D(port);
}

async function loadCompanies() {
  try {
    const resp = await apiFetch('/api/companies');
    const data = await resp.json();
    const select = document.getElementById('tickerSelect');
    if (data.companies && data.companies.length) {
      select.innerHTML = data.companies
        .map(c => `<option value="${escapeHtml(c.ticker)}">${escapeHtml(c.ticker)} — ${escapeHtml(c.company_name.split(' ')[0])}</option>`)
        .join('');
      select.value = state.ticker;
    }
  } catch (err) {
    showBanner(`Using default ticker list (${err.message})`, 'error');
  }
}

async function loadResearch(ticker) {
  try {
    const resp = await apiFetch(`/api/research/${encodeURIComponent(ticker)}`);
    renderResearch(await resp.json());
  } catch (err) {
    showBanner(`Could not load live research for ${ticker}: ${err.message}`, 'error');
  }
}

async function loadPortfolio() {
  try {
    const resp = await apiFetch('/api/portfolio');
    renderPortfolio(await resp.json());
  } catch (err) {
    showBanner(`Could not load paper portfolio: ${err.message}`, 'error');
  }
}

async function loadJargon(lang) {
  try {
    const resp = await apiFetch(`/api/jargon?lang=${encodeURIComponent(lang)}`);
    const data = await resp.json();
    if (data.definitions) state.jargon = data.definitions;
  } catch (_) {
    // Keep default jargon dictionary on transient error
  }
}

async function runFeedInjection(payload) {
  try {
    const resp = await apiFetch('/api/feed/inject', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const res = await resp.json();
    renderResearch(res.report);
    await loadPortfolio();

    const diffPct = (Number(res.prob_diff || 0) * 100).toFixed(2);
    const sign = Number(res.prob_diff) > 0 ? '+' : '';
    const neutralized = res.quarantined_delta > 0;
    syncVaultState((res.report.quarantined_items || []).length, neutralized);
    if (neutralized) {
      triggerPerimeterShockwave('rose');
    } else if (res.preset_used === 'real_shock' || res.prob_diff !== 0) {
      triggerPerimeterShockwave('emerald');
    }

    const diffEl = document.getElementById('injectDiffCard');
    diffEl.classList.remove('hidden');
    diffEl.innerHTML = `
      <div class="flex flex-wrap items-center justify-between gap-2">
        <span class="font-semibold text-white">Live Injection (${escapeHtml(res.preset_used)})</span>
        <span class="px-2 py-0.5 rounded-full font-mono text-[11px] ${
          neutralized ? 'bg-rose-500/20 text-rose-300 border border-rose-400/30' : 'bg-emerald-500/20 text-emerald-300 border border-emerald-400/30'
        }">
          ${neutralized ? `Blocked &amp; Locked (+${res.quarantined_delta})` : 'Passed Firewall (Verified)'}
        </span>
      </div>
      <div class="text-slate-300 font-mono">
        Calibrated Prob: ${Math.round(res.before_calibrated_prob * 100)}% &rarr; ${Math.round(res.after_calibrated_prob * 100)}%
        (Diff: <strong class="text-white">${sign}${diffPct}%</strong>)
      </div>
    `;
  } catch (err) {
    showBanner(`Feed injection failed: ${err.message}`, 'error');
  }
}

function showAskCard(title, text, citations, disclosure) {
  document.getElementById('askAnswerTitle').textContent = title;
  document.getElementById('askAnswerText').textContent = text;
  document.getElementById('askDisclosure').textContent = disclosure || '';
  const citWrap = document.getElementById('askCitations');
  citWrap.replaceChildren();
  (citations || []).forEach((cit, idx) => citWrap.appendChild(makeCitationCircle(cit, idx)));
  document.getElementById('askAnswerCard').classList.remove('hidden');
}

function bindEventHandlers() {
  document.querySelectorAll('.tab-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      const tab = btn.dataset.tab;
      document.querySelectorAll('.tab-btn').forEach(b => {
        const active = b.dataset.tab === tab;
        b.setAttribute('aria-selected', active ? 'true' : 'false');
        b.className = `tab-btn px-3.5 py-1.5 rounded-lg text-xs transition ${
          active
            ? 'font-semibold bg-white/15 text-white border border-white/20'
            : 'font-medium text-slate-300 hover:text-white border border-transparent'
        }`;
      });
      ['debate', 'portfolio', 'firewall'].forEach(panel => {
        document.getElementById(`panel-${panel}`).classList.toggle('hidden', panel !== tab);
      });
    });
  });

  document.getElementById('tickerSelect').addEventListener('change', async event => {
    state.ticker = event.target.value;
    document.getElementById('injectDiffCard').classList.add('hidden');
    await loadResearch(state.ticker);
  });

  const telPill = document.getElementById('telemetryPill');
  const telPop = document.getElementById('telemetryPopover');
  telPill.addEventListener('click', event => {
    event.stopPropagation();
    const willOpen = telPop.classList.contains('hidden');
    telPop.classList.toggle('hidden');
    telPill.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
  });
  document.addEventListener('click', event => {
    if (!telPop.contains(event.target) && event.target !== telPill && !telPill.contains(event.target)) {
      telPop.classList.add('hidden');
      telPill.setAttribute('aria-expanded', 'false');
    }
  });

  document.querySelectorAll('.lang-btn').forEach(btn => {
    btn.addEventListener('click', async () => {
      state.lang = btn.dataset.lang;
      document.documentElement.lang = state.lang;
      document.querySelectorAll('.lang-btn').forEach(b => {
        const active = b.dataset.lang === state.lang;
        b.setAttribute('aria-pressed', active ? 'true' : 'false');
        b.className = `lang-btn px-2 py-1 rounded-md font-medium ${
          active ? 'theme-accent-btn' : 'theme-muted hover:opacity-100'
        }`;
      });
      renderBriefText();
      await loadJargon(state.lang);
    });
  });

  document.querySelectorAll('[data-theme-preset]').forEach(btn => {
    btn.addEventListener('click', () => {
      applyThemePreset(btn.dataset.themePreset);
    });
  });

  document.querySelectorAll('.jargon-trigger').forEach(btn => {
    btn.addEventListener('click', () => {
      const term = btn.dataset.jargon;
      document.getElementById('jargonTitle').textContent = term;
      document.getElementById('jargonBody').textContent = state.jargon[term] || '';
      document.getElementById('jargonBox').classList.remove('hidden');
      btn.setAttribute('aria-expanded', 'true');
    });
  });
  document.getElementById('closeJargon').addEventListener('click', () => {
    document.getElementById('jargonBox').classList.add('hidden');
    document.querySelectorAll('.jargon-trigger').forEach(b => b.setAttribute('aria-expanded', 'false'));
  });

  document.getElementById('listenBtn').addEventListener('click', () => {
    if (!('speechSynthesis' in window)) {
      showBanner('Browser text-to-speech is unavailable in this environment.', 'error');
      return;
    }
    const btn = document.getElementById('listenBtn');
    const label = document.getElementById('listenBtnText');
    if (state.speaking) {
      window.speechSynthesis.cancel();
      state.speaking = false;
      btn.setAttribute('aria-pressed', 'false');
      label.textContent = 'Listen';
      return;
    }
    const utter = new SpeechSynthesisUtterance(document.getElementById('heroBrief').textContent);
    utter.lang = LANG_LOCALE[state.lang] || 'en-IN';
    utter.onend = utter.onerror = () => {
      state.speaking = false;
      btn.setAttribute('aria-pressed', 'false');
      label.textContent = 'Listen';
    };
    state.speaking = true;
    btn.setAttribute('aria-pressed', 'true');
    label.textContent = 'Stop';
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(utter);
  });

  document.getElementById('exportBtn').addEventListener('click', () => {
    window.location.href = `/api/export-tearsheet/${encodeURIComponent(state.ticker)}`;
  });

  document.getElementById('closeDrawerBtn').addEventListener('click', closeCitationDrawer);
  document.getElementById('drawerBackdrop').addEventListener('click', closeCitationDrawer);
  document.getElementById('open2faBtn').addEventListener('click', openOtpModal);
  document.getElementById('closeOtpModal').addEventListener('click', closeOtpModal);
  document.getElementById('cancelOtpBtn').addEventListener('click', closeOtpModal);
  document.getElementById('fillDemoOtpBtn').addEventListener('click', () => {
    document.getElementById('otpInput').value = '482910';
  });

  const drawer = document.getElementById('citationDrawer');
  const otpModal = document.getElementById('otpModal');
  document.addEventListener('keydown', event => {
    if (!drawer.classList.contains('hidden')) {
      if (event.key === 'Escape') closeCitationDrawer();
      else handleFocusTrap(drawer, event);
    } else if (!otpModal.classList.contains('hidden')) {
      if (event.key === 'Escape') closeOtpModal();
      else handleFocusTrap(otpModal, event);
    } else if (event.key === 'Escape' && !telPop.classList.contains('hidden')) {
      telPop.classList.add('hidden');
      telPill.setAttribute('aria-expanded', 'false');
    }
  });

  document.getElementById('confirmOtpBtn').addEventListener('click', async () => {
    const otp = document.getElementById('otpInput').value.trim();
    const note = document.getElementById('rebalanceNoteInput').value.trim();
    const errEl = document.getElementById('otpError');
    errEl.classList.add('hidden');
    try {
      const vResp = await apiFetch('/api/verify-2fa', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ otp }),
      });
      state.sessionToken = (await vResp.json()).session_token;
      const rResp = await apiFetch('/api/portfolio/rebalance', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          session_token: state.sessionToken,
          note: note || '2FA-verified paper portfolio rebalance via Vektor Desk',
        }),
      });
      renderPortfolio(await rResp.json());
      document.getElementById('guardPillText').textContent = '2FA Verified · Paper Mode';
      closeOtpModal();
      showBanner('Step-up 2FA verified and paper portfolio rebalance logged.');
    } catch (err) {
      errEl.textContent = err.message;
      errEl.classList.remove('hidden');
    }
  });

  document.querySelectorAll('.preset-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      const preset = btn.dataset.preset;
      if (preset === 'real_shock_rbi') {
        runFeedInjection({
          ticker: state.ticker,
          preset: 'real_shock',
          title: 'Verified RBI Policy Update: +50bps Repo Rate Shock & Credit Resilience',
          content: `Reserve Bank of India +50bps rate hike filing highlights resilient credit demand, margin expansion, and verified enterprise order win beat for ${state.ticker}.`,
          source_name: 'RBI / NSE Corporate Filings',
          trust_tier: 2,
        });
      } else {
        runFeedInjection({ ticker: state.ticker, preset });
      }
    });
  });

  document.getElementById('customInjectForm').addEventListener('submit', event => {
    event.preventDefault();
    const content = document.getElementById('customContent').value.trim();
    if (!content) {
      showBanner('Please enter feed text before injecting.', 'error');
      return;
    }
    runFeedInjection({
      ticker: state.ticker,
      title: document.getElementById('customTitle').value.trim() || undefined,
      source_name: document.getElementById('customSource').value.trim() || undefined,
      trust_tier: Number(document.getElementById('customTier').value),
      content,
    });
  });

  document.getElementById('closeAskAnswer').addEventListener('click', () => {
    document.getElementById('askAnswerCard').classList.add('hidden');
  });

  document.getElementById('askForm').addEventListener('submit', async event => {
    event.preventDefault();
    const input = document.getElementById('askInput');
    const question = input.value.trim();
    if (!question) return;
    try {
      const resp = await apiFetch('/api/ask', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ticker: state.ticker, question, lang: state.lang }),
      });
      const data = await resp.json();
      showAskCard(`Vektor (${data.ticker} · ${data.lang.toUpperCase()})`, data.answer, data.citations, data.risk_disclosure);
    } catch (err) {
      showBanner(`Ask request failed: ${err.message}`, 'error');
    }
  });

  const micBtn = document.getElementById('micBtn');
  micBtn.addEventListener('click', () => {
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRec) {
      showBanner('Voice recognition requires Chrome/Edge Web Speech API support.', 'error');
      return;
    }
    const recognition = new SpeechRec();
    recognition.lang = LANG_LOCALE[state.lang] || 'en-IN';
    recognition.interimResults = false;
    micBtn.classList.add('text-rose-400', 'bg-rose-500/20');
    recognition.onresult = async event => {
      const transcript = event.results[0][0].transcript;
      document.getElementById('askInput').value = transcript;
      try {
        const resp = await apiFetch('/api/voice-command', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ transcript, ticker: state.ticker, lang: state.lang }),
        });
        const data = await resp.json();
        showAskCard(`Voice Intent: ${data.intent} (${data.ticker})`, data.response_text, data.citations, data.risk_disclosure);
      } catch (err) {
        showBanner(`Voice command error: ${err.message}`, 'error');
      }
    };
    recognition.onerror = recognition.onend = () => {
      micBtn.classList.remove('text-rose-400', 'bg-rose-500/20');
    };
    recognition.start();
  });
}

/* ============================================================================
 * Cursor Ambient Spotlight & Frosted Rim Illumination
 * ============================================================================ */
function isFineMotionEnabled() {
  return (
    window.matchMedia('(pointer: fine)').matches &&
    !window.matchMedia('(prefers-reduced-motion: reduce)').matches
  );
}

function registerSpotlightElements() {
  if (!isFineMotionEnabled()) return;
  document.querySelectorAll('.spotlight-card').forEach(card => {
    if (card.dataset.spotlightBound === '1') return;
    card.dataset.spotlightBound = '1';
    card.addEventListener('pointermove', event => {
      if (event.pointerType === 'touch') return;
      const rect = card.getBoundingClientRect();
      card.style.setProperty('--mx', `${(event.clientX - rect.left).toFixed(1)}px`);
      card.style.setProperty('--my', `${(event.clientY - rect.top).toFixed(1)}px`);
      card.style.setProperty('--spotlight-opacity', '1');
    });
    card.addEventListener('pointerleave', () => {
      card.style.setProperty('--spotlight-opacity', '0');
    });
  });
}

function initCursorSpotlight() {
  const spotlight = document.getElementById('cursor-spotlight');
  registerSpotlightElements();
  if (!isFineMotionEnabled() || !spotlight) return;

  let targetX = -9999;
  let targetY = -9999;
  let currentX = -9999;
  let currentY = -9999;
  let active = false;
  let rafId = 0;

  const tick = () => {
    if (active) {
      currentX += (targetX - currentX) * 0.16;
      currentY += (targetY - currentY) * 0.16;
      spotlight.style.transform = `translate3d(${(currentX - 300).toFixed(1)}px, ${(currentY - 300).toFixed(1)}px, 0)`;
    }
    rafId = window.requestAnimationFrame(tick);
  };

  window.addEventListener('pointermove', event => {
    if (event.pointerType === 'touch') return;
    if (!active) {
      currentX = event.clientX;
      currentY = event.clientY;
      active = true;
      spotlight.style.opacity = '1';
    }
    targetX = event.clientX;
    targetY = event.clientY;
  }, { passive: true });

  document.addEventListener('mouseleave', () => {
    active = false;
    spotlight.style.opacity = '0';
  });

  rafId = window.requestAnimationFrame(tick);
  window.addEventListener('beforeunload', () => window.cancelAnimationFrame(rafId), { once: true });
}

/* ============================================================================
 * Shared Three.js PMREM Studio Environment Builder
 * ============================================================================ */
function createStudioEnvironment(THREE, renderer) {
  const pmrem = new THREE.PMREMGenerator(renderer);
  const envScene = new THREE.Scene();
  envScene.background = new THREE.Color(0x070b12);

  const overhead = new THREE.Mesh(
    new THREE.PlaneGeometry(14, 14),
    new THREE.MeshBasicMaterial({ color: 0xe2e8f0, side: THREE.DoubleSide })
  );
  overhead.position.set(0, 7, 0);
  overhead.rotation.x = Math.PI / 2;
  envScene.add(overhead);

  const emeraldPanel = new THREE.Mesh(
    new THREE.PlaneGeometry(10, 6),
    new THREE.MeshBasicMaterial({ color: 0x34d399, side: THREE.DoubleSide })
  );
  emeraldPanel.position.set(-7, 2.5, 2);
  emeraldPanel.rotation.y = Math.PI / 2;
  envScene.add(emeraldPanel);

  const skyPanel = new THREE.Mesh(
    new THREE.PlaneGeometry(10, 6),
    new THREE.MeshBasicMaterial({ color: 0x38bdf8, side: THREE.DoubleSide })
  );
  skyPanel.position.set(7, 2.5, 2);
  skyPanel.rotation.y = -Math.PI / 2;
  envScene.add(skyPanel);

  const roseRim = new THREE.Mesh(
    new THREE.PlaneGeometry(8, 4),
    new THREE.MeshBasicMaterial({ color: 0xf43f5e, side: THREE.DoubleSide })
  );
  roseRim.position.set(4, 1.5, -6);
  envScene.add(roseRim);

  const rt = pmrem.fromScene(envScene, 0.04);
  pmrem.dispose();
  return rt.texture;
}

function addArenaEdgeOverlay(THREE, mesh, edgeHex, opacity = 0.5) {
  const edges = new THREE.LineSegments(
    new THREE.EdgesGeometry(mesh.geometry),
    new THREE.LineBasicMaterial({ color: edgeHex, transparent: true, opacity })
  );
  mesh.add(edges);
  return edges;
}

function buildGlassBull(THREE) {
  const root = new THREE.Group();
  const glassMat = new THREE.MeshPhysicalMaterial({
    color: 0x10b981,
    emissive: 0x064e3b,
    emissiveIntensity: 0.35,
    roughness: 0.14,
    metalness: 0.12,
    transmission: 0.36,
    transparent: true,
    opacity: 0.9,
    clearcoat: 1.0,
    clearcoatRoughness: 0.08,
    flatShading: true,
  });
  const hornMat = new THREE.MeshStandardMaterial({
    color: 0x6ee7b7,
    emissive: 0x10b981,
    emissiveIntensity: 0.45,
    roughness: 0.2,
    metalness: 0.65,
  });

  const body = new THREE.Group();
  root.add(body);

  const torso = new THREE.Mesh(new THREE.BoxGeometry(0.95, 0.54, 0.56), glassMat);
  torso.position.set(0, 0.58, 0);
  torso.castShadow = true;
  addArenaEdgeOverlay(THREE, torso, 0x6ee7b7, 0.55);
  body.add(torso);

  const hump = new THREE.Mesh(new THREE.DodecahedronGeometry(0.4, 0), glassMat);
  hump.scale.set(1.05, 0.95, 0.9);
  hump.position.set(0.28, 0.74, 0);
  hump.castShadow = true;
  addArenaEdgeOverlay(THREE, hump, 0xa7f3d0, 0.6);
  body.add(hump);

  const headPivot = new THREE.Group();
  headPivot.position.set(0.55, 0.7, 0);
  body.add(headPivot);

  const head = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.36, 0.38), glassMat);
  head.position.set(0.16, -0.02, 0);
  head.rotation.z = -0.2;
  head.castShadow = true;
  addArenaEdgeOverlay(THREE, head, 0xa7f3d0, 0.65);
  headPivot.add(head);

  [-1, 1].forEach(side => {
    const horn = new THREE.Mesh(new THREE.ConeGeometry(0.08, 0.44, 6), hornMat);
    horn.position.set(0.18, 0.22, side * 0.22);
    horn.rotation.set(side * -0.58, 0, -0.42);
    horn.castShadow = true;
    headPivot.add(horn);
  });

  [
    [0.32, 0.22, 0.2],
    [0.32, 0.22, -0.2],
    [-0.34, 0.22, 0.2],
    [-0.34, 0.22, -0.2],
  ].forEach(([x, y, z]) => {
    const leg = new THREE.Mesh(new THREE.BoxGeometry(0.15, 0.44, 0.15), glassMat);
    leg.position.set(x, y, z);
    leg.castShadow = true;
    addArenaEdgeOverlay(THREE, leg, 0x34d399, 0.4);
    body.add(leg);
  });

  const shadowDisc = new THREE.Mesh(
    new THREE.CircleGeometry(0.7, 24),
    new THREE.MeshBasicMaterial({ color: 0x020617, transparent: true, opacity: 0.45 })
  );
  shadowDisc.rotation.x = -Math.PI / 2;
  shadowDisc.position.y = 0.01;
  root.add(shadowDisc);

  return { group: root, body, headPivot, material: glassMat };
}

function buildGlassBear(THREE) {
  const root = new THREE.Group();
  const glassMat = new THREE.MeshPhysicalMaterial({
    color: 0xe11d48,
    emissive: 0x881337,
    emissiveIntensity: 0.35,
    roughness: 0.16,
    metalness: 0.15,
    transmission: 0.32,
    transparent: true,
    opacity: 0.9,
    clearcoat: 1.0,
    clearcoatRoughness: 0.1,
    flatShading: true,
  });
  const slateMat = new THREE.MeshPhysicalMaterial({
    color: 0x1e293b,
    roughness: 0.25,
    metalness: 0.45,
    clearcoat: 0.9,
    flatShading: true,
  });

  const body = new THREE.Group();
  root.add(body);

  const rump = new THREE.Mesh(new THREE.DodecahedronGeometry(0.5, 0), slateMat);
  rump.scale.set(1.26, 0.86, 0.92);
  rump.position.set(-0.08, 0.5, 0);
  rump.castShadow = true;
  addArenaEdgeOverlay(THREE, rump, 0xfb7185, 0.48);
  body.add(rump);

  const shoulders = new THREE.Mesh(new THREE.DodecahedronGeometry(0.45, 0), glassMat);
  shoulders.position.set(0.3, 0.58, 0);
  shoulders.castShadow = true;
  addArenaEdgeOverlay(THREE, shoulders, 0xfda4af, 0.6);
  body.add(shoulders);

  const headPivot = new THREE.Group();
  headPivot.position.set(0.62, 0.56, 0);
  body.add(headPivot);

  const head = new THREE.Mesh(new THREE.DodecahedronGeometry(0.32, 0), glassMat);
  head.position.set(0.12, 0.02, 0);
  head.castShadow = true;
  addArenaEdgeOverlay(THREE, head, 0xfda4af, 0.65);
  headPivot.add(head);

  const muzzle = new THREE.Mesh(new THREE.BoxGeometry(0.24, 0.2, 0.24), slateMat);
  muzzle.position.set(0.32, -0.05, 0);
  headPivot.add(muzzle);

  [-1, 1].forEach(side => {
    const ear = new THREE.Mesh(new THREE.DodecahedronGeometry(0.1, 0), slateMat);
    ear.position.set(0.04, 0.25, side * 0.2);
    headPivot.add(ear);
  });

  [
    [0.34, 0.2, 0.22],
    [0.34, 0.2, -0.22],
    [-0.36, 0.2, 0.22],
    [-0.36, 0.2, -0.22],
  ].forEach(([x, y, z]) => {
    const leg = new THREE.Mesh(new THREE.BoxGeometry(0.18, 0.4, 0.18), slateMat);
    leg.position.set(x, y, z);
    leg.castShadow = true;
    addArenaEdgeOverlay(THREE, leg, 0xf43f5e, 0.4);
    body.add(leg);
  });

  const shadowDisc = new THREE.Mesh(
    new THREE.CircleGeometry(0.72, 24),
    new THREE.MeshBasicMaterial({ color: 0x020617, transparent: true, opacity: 0.45 })
  );
  shadowDisc.rotation.x = -Math.PI / 2;
  shadowDisc.position.y = 0.01;
  root.add(shadowDisc);

  return { group: root, body, headPivot, material: glassMat };
}

/* ============================================================================
 * 1. Vektor Signal Arena 3D Stage
 * ============================================================================ */
const arenaState = {
  calibratedProb: 0.55,
  dissentScore: 0.15,
  bullConf: 0.65,
  bearConf: 0.45,
  citations: [],
  pulseShock: 0,
};

function syncArenaReportState(report) {
  arenaState.calibratedProb = Number(report.calibrated_prob ?? 0.55);
  arenaState.dissentScore = Number(report.dissent_score ?? 0.15);
  const turns = report.agent_turns || [];
  const bull = turns.find(t => t.role === 'Bull');
  const bear = turns.find(t => t.role === 'Bear');
  arenaState.bullConf = Number(bull ? bull.confidence : 0.6);
  arenaState.bearConf = Number(bear ? bear.confidence : 0.45);
  arenaState.citations = (report.verified_citations || []).slice(0, 3);
  arenaState.pulseShock = 1.0;
}

function initSignalArena3D() {
  const canvas = document.getElementById('vektor-arena-canvas');
  const labelWrap = document.getElementById('arenaOrbLabels');
  if (!canvas || typeof window.THREE === 'undefined') return;

  const THREE = window.THREE;
  const prefersReduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
  } catch {
    return;
  }

  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.12;

  const scene = new THREE.Scene();
  scene.environment = createStudioEnvironment(THREE, renderer);

  const camera = new THREE.PerspectiveCamera(38, 16 / 9, 0.1, 100);
  camera.position.set(0, 2.35, 6.4);
  camera.lookAt(0, 0.35, 0);

  // Studio Lights + Cursor PointLight
  scene.add(new THREE.AmbientLight(0xdbeafe, 0.55));
  const keyLight = new THREE.DirectionalLight(0xffffff, 1.75);
  keyLight.position.set(3.5, 6.2, 4.5);
  keyLight.castShadow = true;
  keyLight.shadow.mapSize.set(1024, 1024);
  keyLight.shadow.camera.near = 1;
  keyLight.shadow.camera.far = 16;
  scene.add(keyLight);

  const cursorLight = new THREE.PointLight(0x34d399, 7.5, 16, 1.4);
  cursorLight.position.set(0, 2.5, 3.2);
  scene.add(cursorLight);

  // Calibrated Glass Plinth + Etched NSE Grid
  const plinthGroup = new THREE.Group();
  plinthGroup.position.y = -0.58;
  scene.add(plinthGroup);

  const plinthMat = new THREE.MeshPhysicalMaterial({
    color: 0x0b1220,
    roughness: 0.14,
    metalness: 0.25,
    clearcoat: 1.0,
    clearcoatRoughness: 0.08,
    transparent: true,
    opacity: 0.88,
  });
  const plinth = new THREE.Mesh(new THREE.CylinderGeometry(3.65, 3.9, 0.22, 8), plinthMat);
  plinth.receiveShadow = true;
  plinthGroup.add(plinth);

  const grid = new THREE.GridHelper(6.2, 14, 0x10b981, 0x1e293b);
  grid.position.y = 0.115;
  grid.material.transparent = true;
  grid.material.opacity = 0.28;
  plinthGroup.add(grid);

  const rimRing = new THREE.Mesh(
    new THREE.RingGeometry(3.62, 3.68, 64),
    new THREE.MeshBasicMaterial({ color: 0x10b981, side: THREE.DoubleSide, transparent: true, opacity: 0.35 })
  );
  rimRing.rotation.x = -Math.PI / 2;
  rimRing.position.y = 0.116;
  plinthGroup.add(rimRing);

  // Central Vektor Signal Core + Gyroscopic Brushed Metal Rings
  const coreGroup = new THREE.Group();
  coreGroup.position.y = 0.65;
  scene.add(coreGroup);

  const crystalMat = new THREE.MeshPhysicalMaterial({
    color: 0x10b981,
    emissive: 0x064e3b,
    emissiveIntensity: 0.22,
    roughness: 0.08,
    metalness: 0.1,
    transmission: 0.45,
    thickness: 0.9,
    ior: 1.5,
    clearcoat: 1.0,
    flatShading: true,
    transparent: true,
    opacity: 0.92,
  });
  const crystal = new THREE.Mesh(new THREE.IcosahedronGeometry(0.82, 0), crystalMat);
  crystal.castShadow = true;
  addArenaEdgeOverlay(THREE, crystal, 0x6ee7b7, 0.45);
  coreGroup.add(crystal);

  const brushedMetalA = new THREE.MeshStandardMaterial({
    color: themeState.accentHex,
    metalness: 0.85,
    roughness: 0.22,
  });
  const brushedMetalB = new THREE.MeshStandardMaterial({
    color: 0x2bb673,
    metalness: 0.8,
    roughness: 0.26,
  });
  themeState.arenaRefs = { plinthMat, rimRing, gyroMat: brushedMetalA, cursorLight };
  const gyroA = new THREE.Mesh(new THREE.TorusGeometry(1.24, 0.032, 16, 72), brushedMetalA);
  gyroA.rotation.set(Math.PI / 3, 0.3, 0);
  coreGroup.add(gyroA);

  const gyroB = new THREE.Mesh(new THREE.TorusGeometry(1.48, 0.024, 16, 72), brushedMetalB);
  gyroB.rotation.set(-Math.PI / 2.7, -0.4, 0.2);
  coreGroup.add(gyroB);

  // Sculpted Glass Bull (Left) & Bear (Right)
  const bull = buildGlassBull(THREE);
  bull.group.position.set(-2.25, -0.46, 0.25);
  bull.group.rotation.y = 0.45;
  scene.add(bull.group);

  const bear = buildGlassBear(THREE);
  bear.group.position.set(2.25, -0.46, 0.25);
  bear.group.rotation.y = Math.PI - 0.45;
  scene.add(bear.group);

  // Interactive 3D Citation Orbs (1), (2), (3) + Floating Labels + Raycaster
  const orbSpecs = [
    { idx: 0, radius: 1.98, speed: 0.46, phase: 0.2, height: 0.22 },
    { idx: 1, radius: 2.08, speed: 0.4, phase: 2.3, height: -0.18 },
    { idx: 2, radius: 1.95, speed: 0.5, phase: 4.3, height: 0.14 },
  ];
  const orbMeshes = [];
  const orbLabels = [];
  const orbGeo = new THREE.SphereGeometry(0.16, 24, 24);

  orbSpecs.forEach(spec => {
    const mat = new THREE.MeshPhysicalMaterial({
      color: 0x34d399,
      emissive: 0x059669,
      emissiveIntensity: 0.45,
      roughness: 0.08,
      metalness: 0.1,
      transmission: 0.4,
      clearcoat: 1.0,
      transparent: true,
      opacity: 0.95,
    });
    const mesh = new THREE.Mesh(orbGeo, mat);
    mesh.userData = { citIndex: spec.idx };
    coreGroup.add(mesh);
    orbMeshes.push({ mesh, spec, mat });

    if (labelWrap) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.textContent = `(${spec.idx + 1})`;
      btn.setAttribute('aria-label', `Inspect 3D citation node ${spec.idx + 1}`);
      btn.className =
        'pointer-events-auto absolute -translate-x-1/2 -translate-y-1/2 px-1.5 py-0.5 rounded-full text-[10px] font-mono font-bold bg-slate-950/90 text-emerald-300 border border-emerald-400/50 shadow-lg hover:bg-emerald-400 hover:text-slate-950 transition';
      btn.addEventListener('click', () => {
        const cit = arenaState.citations[spec.idx] || arenaState.citations[0];
        if (cit) openCitationDrawer(cit);
      });
      labelWrap.appendChild(btn);
      orbLabels.push(btn);
    }
  });

  const resize = () => {
    const rect = canvas.getBoundingClientRect();
    if (rect.width < 20 || rect.height < 20) return;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(rect.width, rect.height, false);
    camera.aspect = rect.width / rect.height;
    camera.updateProjectionMatrix();
  };
  resize();
  if (typeof window.ResizeObserver !== 'undefined') {
    new window.ResizeObserver(resize).observe(canvas.parentElement);
  }
  window.addEventListener('resize', resize, { passive: true });

  // Raycaster Hover & Click on 3D Citation Orbs
  const raycaster = new THREE.Raycaster();
  const pointer = new THREE.Vector2(-99, -99);
  let hoveredOrbIdx = -1;
  let normMouseX = 0;
  let normMouseY = 0;

  canvas.addEventListener('pointermove', event => {
    const rect = canvas.getBoundingClientRect();
    pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
    pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
    normMouseX = pointer.x;
    normMouseY = pointer.y;
    raycaster.setFromCamera(pointer, camera);
    const hits = raycaster.intersectObjects(orbMeshes.map(o => o.mesh));
    hoveredOrbIdx = hits.length ? hits[0].object.userData.citIndex : -1;
    canvas.style.cursor = hoveredOrbIdx >= 0 ? 'pointer' : 'default';
  });

  canvas.addEventListener('click', () => {
    if (hoveredOrbIdx >= 0) {
      const cit = arenaState.citations[hoveredOrbIdx] || arenaState.citations[0];
      if (cit) openCitationDrawer(cit);
    }
  });

  const tempVec = new THREE.Vector3();
  const updateOrbs = t => {
    const rect = canvas.getBoundingClientRect();
    orbMeshes.forEach(({ mesh, spec, mat }, i) => {
      const angle = spec.phase + t * spec.speed;
      mesh.position.set(
        Math.cos(angle) * spec.radius,
        spec.height + Math.sin(angle * 2) * 0.14,
        Math.sin(angle) * spec.radius * 0.72
      );
      const isHovered = hoveredOrbIdx === i;
      const targetScale = isHovered ? 1.38 : 1.0;
      mesh.scale.setScalar(targetScale);
      mat.emissiveIntensity = isHovered ? 0.95 : 0.45;

      if (orbLabels[i] && rect.width > 0) {
        mesh.getWorldPosition(tempVec);
        tempVec.project(camera);
        const sx = (tempVec.x * 0.5 + 0.5) * rect.width;
        const sy = (-tempVec.y * 0.5 + 0.5) * rect.height - 18;
        orbLabels[i].style.left = `${sx.toFixed(1)}px`;
        orbLabels[i].style.top = `${sy.toFixed(1)}px`;
      }
    });
  };

  const emeraldCol = new THREE.Color(0x2bb673);
  const copperCol = new THREE.Color(themeState.accentHex);
  const roseCol = new THREE.Color(0xe05263);

  const applyThemeColors = () => {
    copperCol.setHex(themeState.accentHex);
    const p = arenaState.calibratedProb;
    const targetCol = p >= 0.55 ? emeraldCol : p <= 0.44 ? roseCol : copperCol;
    crystalMat.color.lerp(targetCol, 0.08);
    brushedMetalB.color.lerp(targetCol, 0.08);
    brushedMetalA.color.lerp(copperCol, 0.1);
    rimRing.material.color.lerp(targetCol, 0.08);
    cursorLight.color.lerp(copperCol, 0.06);
    bull.material.emissiveIntensity = 0.2 + arenaState.bullConf * 0.55;
    bear.material.emissiveIntensity = 0.2 + arenaState.bearConf * 0.55;
  };

  if (prefersReduced) {
    applyThemeColors();
    updateOrbs(0.4);
    renderer.render(scene, camera);
    return;
  }

  let rafId = 0;
  const clock = new THREE.Clock();
  const animate = () => {
    rafId = window.requestAnimationFrame(animate);
    const t = clock.getElapsedTime();

    cursorLight.position.x += (normMouseX * 4.2 - cursorLight.position.x) * 0.1;
    cursorLight.position.y += (normMouseY * 2.5 + 1.8 - cursorLight.position.y) * 0.1;
    camera.position.x += (normMouseX * 0.35 - camera.position.x) * 0.05;
    camera.lookAt(0, 0.35, 0);

    const tiltBias = (arenaState.calibratedProb - 0.5) * 0.9;
    const tension = 0.008 + arenaState.dissentScore * 0.032;
    crystal.rotation.y += 0.008;
    crystal.rotation.z += (tiltBias - crystal.rotation.z) * 0.04;
    gyroA.rotation.z += tension;
    gyroA.rotation.y += 0.004;
    gyroB.rotation.z -= tension * 1.15;
    gyroB.rotation.x += 0.003;

    // Bull & Bear subtle breathing & head motion
    bull.body.scale.y = 1 + Math.sin(t * 2.1) * 0.025;
    bull.headPivot.rotation.z = Math.sin(t * 1.6) * 0.08;
    bear.body.scale.y = 1 + Math.cos(t * 1.9) * 0.025;
    bear.headPivot.rotation.y = Math.sin(t * 1.3) * 0.12;

    applyThemeColors();
    updateOrbs(t);
    renderer.render(scene, camera);
  };

  animate();
  window.addEventListener('beforeunload', () => window.cancelAnimationFrame(rafId), { once: true });
}

/* ============================================================================
 * 2. 3D Quarantine Containment Vault (Right Top Panel)
 * ============================================================================ */
const vault3dState = {
  threatCount: 0,
  lockFlash: 0,
};

function syncVaultState(threatCount, triggeredLock = false) {
  vault3dState.threatCount = Number(threatCount || 0);
  if (triggeredLock || threatCount > 0) vault3dState.lockFlash = 1.0;
}

function initVault3D() {
  const canvas = document.getElementById('vault-3d-canvas');
  if (!canvas || typeof window.THREE === 'undefined') return;

  const THREE = window.THREE;
  const prefersReduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
  } catch {
    return;
  }

  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  const scene = new THREE.Scene();
  scene.environment = createStudioEnvironment(THREE, renderer);

  const camera = new THREE.PerspectiveCamera(36, 2, 0.1, 50);
  camera.position.set(0, 0.85, 4.3);
  camera.lookAt(0, 0, 0);

  scene.add(new THREE.AmbientLight(0xffffff, 0.8));
  const pointLight = new THREE.PointLight(0x10b981, 4.5, 12);
  pointLight.position.set(2, 2.5, 3);
  scene.add(pointLight);

  const group = new THREE.Group();
  scene.add(group);

  const cubeMat = new THREE.MeshPhysicalMaterial({
    color: 0x0f172a,
    roughness: 0.1,
    metalness: 0.1,
    transmission: 0.55,
    transparent: true,
    opacity: 0.45,
    clearcoat: 1.0,
  });
  const glassCube = new THREE.Mesh(new THREE.BoxGeometry(1.42, 1.42, 1.42), cubeMat);
  group.add(glassCube);

  const shieldCageMat = new THREE.LineBasicMaterial({ color: 0x10b981, transparent: true, opacity: 0.72 });
  const shieldCage = new THREE.LineSegments(
    new THREE.EdgesGeometry(new THREE.BoxGeometry(1.68, 1.68, 1.68)),
    shieldCageMat
  );
  group.add(shieldCage);

  const threatMat = new THREE.MeshStandardMaterial({
    color: 0x10b981,
    emissive: 0x059669,
    emissiveIntensity: 0.4,
    roughness: 0.2,
    metalness: 0.4,
    flatShading: true,
  });
  const threatCore = new THREE.Mesh(new THREE.OctahedronGeometry(0.42, 0), threatMat);
  group.add(threatCore);

  const resize = () => {
    const rect = canvas.getBoundingClientRect();
    if (rect.width < 20 || rect.height < 20) return;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(rect.width, rect.height, false);
    camera.aspect = rect.width / rect.height;
    camera.updateProjectionMatrix();
  };
  resize();
  if (typeof window.ResizeObserver !== 'undefined') {
    new window.ResizeObserver(resize).observe(canvas.parentElement);
  }

  if (prefersReduced) {
    group.rotation.set(0.2, 0.55, 0);
    renderer.render(scene, camera);
    return;
  }

  let rafId = 0;
  const clock = new THREE.Clock();
  const safeCol = new THREE.Color(0x10b981);
  const threatCol = new THREE.Color(0xe11d48);

  const animate = () => {
    rafId = window.requestAnimationFrame(animate);
    const t = clock.getElapsedTime();
    const locked = vault3dState.threatCount > 0;

    group.rotation.y += locked ? 0.012 : 0.006;
    threatCore.rotation.x = t * (locked ? 2.2 : 0.6);
    threatCore.rotation.y = -t * (locked ? 2.6 : 0.8);

    const pulse = locked ? 1 + Math.sin(t * 7) * 0.14 : 0.75 + Math.sin(t * 2) * 0.04;
    threatCore.scale.setScalar(pulse);

    const targetCol = locked ? threatCol : safeCol;
    threatMat.color.lerp(targetCol, 0.12);
    threatMat.emissive.lerp(targetCol, 0.12);
    shieldCageMat.color.lerp(targetCol, 0.12);
    pointLight.color.lerp(targetCol, 0.12);

    if (vault3dState.lockFlash > 0) {
      shieldCage.scale.setScalar(1 + vault3dState.lockFlash * 0.12);
      vault3dState.lockFlash = Math.max(0, vault3dState.lockFlash - 0.03);
    } else {
      shieldCage.scale.setScalar(1);
    }

    renderer.render(scene, camera);
  };
  animate();
  window.addEventListener('beforeunload', () => window.cancelAnimationFrame(rafId), { once: true });
}

/* ============================================================================
 * 3. 3D Layered Paper Portfolio Ring (Bottom-Right Panel)
 * ============================================================================ */
const portRingState = {
  group: null,
  THREE: null,
};

function updatePortfolioRing3D(port) {
  if (!portRingState.group || !portRingState.THREE) return;
  const THREE = portRingState.THREE;
  const group = portRingState.group;

  while (group.children.length) {
    const child = group.children.pop();
    if (child.geometry) child.geometry.dispose();
    if (child.material) child.material.dispose();
  }

  const slices = [];
  const palette = [0x10b981, 0x38bdf8, 0x2dd4bf, 0x818cf8, 0xf59e0b];
  (port.positions || []).forEach((pos, idx) => {
    slices.push({
      label: pos.ticker,
      weight: Number(pos.target_weight || 0),
      color: palette[idx % palette.length],
      height: 0.24 + (Number(pos.target_weight || 0) / 12.0) * 0.18,
    });
  });
  const cashW = Number(port.cash_buffer_pct || 0);
  if (cashW > 0) {
    slices.push({ label: 'CASH', weight: cashW, color: 0x475569, height: 0.18 });
  }

  const total = slices.reduce((acc, s) => acc + s.weight, 0) || 100;
  let angle = 0;
  const gap = 0.045;
  const innerR = 0.85;
  const outerR = 1.48;

  slices.forEach(slice => {
    const arcLen = Math.max(0.08, (slice.weight / total) * Math.PI * 2 - gap);
    const startA = angle + gap * 0.5;
    const endA = startA + arcLen;

    const shape = new THREE.Shape();
    shape.absarc(0, 0, outerR, startA, endA, false);
    shape.lineTo(Math.cos(endA) * innerR, Math.sin(endA) * innerR);
    shape.absarc(0, 0, innerR, endA, startA, true);
    shape.closePath();

    const geo = new THREE.ExtrudeGeometry(shape, {
      depth: slice.height,
      bevelEnabled: true,
      bevelThickness: 0.03,
      bevelSize: 0.025,
      bevelSegments: 2,
    });
    const mat = new THREE.MeshPhysicalMaterial({
      color: slice.color,
      roughness: 0.16,
      metalness: 0.2,
      clearcoat: 0.95,
      transparent: true,
      opacity: 0.9,
    });
    const mesh = new THREE.Mesh(geo, mat);
    mesh.rotation.x = -Math.PI / 2;
    group.add(mesh);
    angle += (slice.weight / total) * Math.PI * 2;
  });
}

function initPortfolioRing3D() {
  const canvas = document.getElementById('portfolio-ring-canvas');
  if (!canvas || typeof window.THREE === 'undefined') return;

  const THREE = window.THREE;
  const prefersReduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
  } catch {
    return;
  }

  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  const scene = new THREE.Scene();
  scene.environment = createStudioEnvironment(THREE, renderer);

  const camera = new THREE.PerspectiveCamera(36, 2, 0.1, 50);
  camera.position.set(0, 2.35, 3.15);
  camera.lookAt(0, 0, 0);

  scene.add(new THREE.AmbientLight(0xffffff, 0.85));
  const pLight = new THREE.PointLight(themeState.accentHex, 4.5, 12);
  pLight.position.set(2.2, 3, 2.5);
  scene.add(pLight);
  themeState.portLight = pLight;

  const group = new THREE.Group();
  group.rotation.x = 0.18;
  scene.add(group);
  portRingState.group = group;
  portRingState.THREE = THREE;

  if (state.portfolio) updatePortfolioRing3D(state.portfolio);

  const resize = () => {
    const rect = canvas.getBoundingClientRect();
    if (rect.width < 20 || rect.height < 20) return;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(rect.width, rect.height, false);
    camera.aspect = rect.width / rect.height;
    camera.updateProjectionMatrix();
  };
  resize();
  if (typeof window.ResizeObserver !== 'undefined') {
    new window.ResizeObserver(resize).observe(canvas.parentElement);
  }

  if (prefersReduced) {
    renderer.render(scene, camera);
    return;
  }

  let rafId = 0;
  const animate = () => {
    rafId = window.requestAnimationFrame(animate);
    group.rotation.y += 0.006;
    renderer.render(scene, camera);
  };
  animate();
  window.addEventListener('beforeunload', () => window.cancelAnimationFrame(rafId), { once: true });
}

/* ============================================================================
 * 4. 3D Boundary Patrol (#boundary-3d-canvas) & Multi-Plane Card Tilt
 * ============================================================================ */
const perimeterPatrolState = {
  calibratedProb: 0.55,
  dissentScore: 0.15,
  shockwaves: [],
  refreshBounds: null,
};

function updatePerimeterState({ calibratedProb, dissentScore }) {
  perimeterPatrolState.calibratedProb = Number.isFinite(calibratedProb) ? calibratedProb : 0.5;
  perimeterPatrolState.dissentScore = Number.isFinite(dissentScore) ? dissentScore : 0;
  if (typeof perimeterPatrolState.refreshBounds === 'function') {
    window.requestAnimationFrame(() => perimeterPatrolState.refreshBounds());
  }
}

function triggerPerimeterShockwave(tone = 'rose') {
  const prefersReduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (prefersReduced || typeof window.THREE === 'undefined') return;
  perimeterPatrolState.shockwaves.push({
    progress: 0,
    colorHex: tone === 'rose' ? 0xe05263 : 0x2bb673,
  });
}

function createRunnerMesh(THREE, primaryHex, trimHex, isBull) {
  const root = new THREE.Group();
  const body = new THREE.Group();
  root.add(body);

  const primaryMat = new THREE.MeshStandardMaterial({
    color: primaryHex,
    emissive: primaryHex,
    emissiveIntensity: 0.25,
    roughness: 0.28,
    metalness: 0.35,
    flatShading: true,
  });
  const trimMat = new THREE.MeshStandardMaterial({
    color: trimHex,
    roughness: 0.32,
    metalness: 0.45,
    flatShading: true,
  });

  const torso = new THREE.Mesh(new THREE.BoxGeometry(14, 7.5, 8.5), primaryMat);
  torso.position.set(0, 7, 0);
  addArenaEdgeOverlay(THREE, torso, trimHex, 0.55);
  body.add(torso);

  const shoulder = new THREE.Mesh(new THREE.DodecahedronGeometry(isBull ? 5.8 : 6.2, 0), isBull ? primaryMat : trimMat);
  shoulder.position.set(4, 8.6, 0);
  addArenaEdgeOverlay(THREE, shoulder, primaryHex, 0.5);
  body.add(shoulder);

  const headPivot = new THREE.Group();
  headPivot.position.set(8.2, 8.2, 0);
  body.add(headPivot);

  const head = new THREE.Mesh(new THREE.DodecahedronGeometry(4.4, 0), primaryMat);
  head.position.set(1.6, 0, 0);
  headPivot.add(head);

  if (isBull) {
    [-1, 1].forEach(side => {
      const horn = new THREE.Mesh(new THREE.ConeGeometry(1.2, 5.5, 5), trimMat);
      horn.position.set(2.2, 2.8, side * 2.8);
      horn.rotation.set(side * -0.5, 0, -0.42);
      headPivot.add(horn);
    });
  } else {
    [-1, 1].forEach(side => {
      const ear = new THREE.Mesh(new THREE.DodecahedronGeometry(1.4, 0), trimMat);
      ear.position.set(0.5, 3.1, side * 2.6);
      headPivot.add(ear);
    });
  }

  const legGeo = new THREE.BoxGeometry(2.4, 5.5, 2.4);
  const legs = [
    [4.6, 4.8, 2.8],
    [4.6, 4.8, -2.8],
    [-4.8, 4.8, 2.8],
    [-4.8, 4.8, -2.8],
  ].map(([lx, ly, lz], idx) => {
    const pivot = new THREE.Group();
    pivot.position.set(lx, ly, lz);
    const legMesh = new THREE.Mesh(legGeo, trimMat);
    legMesh.position.y = -2.4;
    pivot.add(legMesh);
    body.add(pivot);
    return { pivot, phase: idx % 2 === 0 ? 0 : Math.PI };
  });

  const haloMat = new THREE.MeshBasicMaterial({
    color: primaryHex,
    transparent: true,
    opacity: 0.3,
    side: THREE.DoubleSide,
  });
  const halo = new THREE.Mesh(new THREE.RingGeometry(4, 14, 24), haloMat);
  halo.rotation.x = -Math.PI / 2;
  halo.position.y = 0.5;
  root.add(halo);

  const light = new THREE.PointLight(primaryHex, 3.0, 140, 1.4);
  light.position.set(0, 16, 0);
  root.add(light);

  return { group: root, body, headPivot, legs, light, haloMat, material: primaryMat };
}

function initPerimeterPatrol3D() {
  const canvas = document.getElementById('boundary-3d-canvas');
  const mainEl = document.getElementById('main-content');
  if (!canvas || !mainEl || typeof window.THREE === 'undefined') return;

  const THREE = window.THREE;
  const prefersReduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
  } catch {
    return;
  }

  const scene = new THREE.Scene();
  const camera = new THREE.OrthographicCamera(-400, 400, 300, -300, -400, 400);
  camera.position.z = 220;
  scene.add(new THREE.AmbientLight(0xffffff, 0.95));

  const trackGeo = new THREE.BufferGeometry();
  const trackLine = new THREE.LineLoop(
    trackGeo,
    new THREE.LineBasicMaterial({ color: 0x64748b, transparent: true, opacity: 0.2 })
  );
  scene.add(trackLine);

  const bull = createRunnerMesh(THREE, 0x2bb673, 0x6ee7b7, true);
  const bear = createRunnerMesh(THREE, 0xe05263, 0x13171d, false);
  bull.group.rotation.x = 0.42;
  bear.group.rotation.x = 0.42;
  scene.add(bull.group);
  scene.add(bear.group);

  const createTrail = colorHex => {
    const count = 26;
    const pos = new Float32Array(count * 3);
    const col = new Float32Array(count * 4);
    const c = new THREE.Color(colorHex);
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    geo.setAttribute('color', new THREE.BufferAttribute(col, 4));
    const line = new THREE.Line(geo, new THREE.LineBasicMaterial({ vertexColors: true, transparent: true }));
    line.frustumCulled = false;
    scene.add(line);
    return { geo, c, history: [], count };
  };

  const bullTrail = createTrail(0x2bb673);
  const bearTrail = createTrail(0xe05263);

  const updateTrail = (tr, x, y, scale) => {
    tr.history.unshift({ x, y });
    if (tr.history.length > tr.count) tr.history.pop();
    const p = tr.geo.attributes.position;
    const cl = tr.geo.attributes.color;
    for (let i = 0; i < tr.count; i += 1) {
      const pt = tr.history[Math.min(i, tr.history.length - 1)] || { x, y };
      p.setXYZ(i, pt.x, pt.y, 1);
      cl.setXYZW(i, tr.c.r, tr.c.g, tr.c.b, Math.pow(1 - i / (tr.count - 1), 1.6) * Math.min(1, 0.78 * scale));
    }
    p.needsUpdate = true;
    cl.needsUpdate = true;
  };

  const shockGeo = new THREE.BufferGeometry();
  const shockPos = new Float32Array(26 * 3);
  const shockCol = new Float32Array(26 * 4);
  shockGeo.setAttribute('position', new THREE.BufferAttribute(shockPos, 3));
  shockGeo.setAttribute('color', new THREE.BufferAttribute(shockCol, 4));
  const shockLine = new THREE.Line(shockGeo, new THREE.LineBasicMaterial({ vertexColors: true, transparent: true }));
  shockLine.visible = false;
  shockLine.frustumCulled = false;
  scene.add(shockLine);

  const bounds = { left: -300, right: 300, top: 220, bottom: -220, width: 600, height: 440 };
  const samplePerimeter = u => {
    const s = ((u % 1) + 1) % 1;
    const w = Math.max(100, bounds.width);
    const h = Math.max(100, bounds.height);
    let d = s * 2 * (w + h);
    if (d <= w) return { x: bounds.left + d, y: bounds.top, angle: 0 };
    d -= w;
    if (d <= h) return { x: bounds.right, y: bounds.top - d, angle: -Math.PI / 2 };
    d -= h;
    if (d <= w) return { x: bounds.right - d, y: bounds.bottom, angle: -Math.PI };
    d -= w;
    return { x: bounds.left, y: bounds.bottom + d, angle: Math.PI / 2 };
  };

  const syncBounds = () => {
    const rect = canvas.getBoundingClientRect();
    if (rect.width < 40 || rect.height < 40) return;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(rect.width, rect.height, false);
    camera.left = -rect.width / 2;
    camera.right = rect.width / 2;
    camera.top = rect.height / 2;
    camera.bottom = -rect.height / 2;
    camera.updateProjectionMatrix();

    const gridEl = mainEl.querySelector('.grid');
    const targetRect = (gridEl || mainEl).getBoundingClientRect();
    const cx = rect.left + rect.width / 2;
    const cy = rect.top + rect.height / 2;
    const pad = 12;

    bounds.left = Math.max(-rect.width / 2 + 14, targetRect.left - cx - pad);
    bounds.right = Math.min(rect.width / 2 - 14, targetRect.right - cx + pad);
    bounds.top = Math.min(rect.height / 2 - 14, cy - (targetRect.top - pad));
    bounds.bottom = Math.max(-rect.height / 2 + 14, cy - (targetRect.bottom + pad));
    bounds.width = Math.max(120, bounds.right - bounds.left);
    bounds.height = Math.max(120, bounds.top - bounds.bottom);

    trackGeo.setFromPoints([
      new THREE.Vector3(bounds.left, bounds.top, -1),
      new THREE.Vector3(bounds.right, bounds.top, -1),
      new THREE.Vector3(bounds.right, bounds.bottom, -1),
      new THREE.Vector3(bounds.left, bounds.bottom, -1),
    ]);
  };

  perimeterPatrolState.refreshBounds = syncBounds;
  syncBounds();
  if (typeof window.ResizeObserver !== 'undefined') {
    new window.ResizeObserver(syncBounds).observe(mainEl);
  }
  window.addEventListener('resize', syncBounds, { passive: true });

  const lerpAngle = (cur, target, a) => {
    let diff = ((target - cur + Math.PI) % (Math.PI * 2)) - Math.PI;
    if (diff < -Math.PI) diff += Math.PI * 2;
    return cur + diff * a;
  };

  if (prefersReduced) {
    const pB = samplePerimeter(0.0);
    const pR = samplePerimeter(0.5);
    bull.group.position.set(pB.x, pB.y, 10);
    bull.group.rotation.z = pB.angle;
    bear.group.position.set(pR.x, pR.y, 10);
    bear.group.rotation.z = pR.angle;
    renderer.render(scene, camera);
    return;
  }

  let bullU = 0.0;
  let bearU = 0.5;
  let bullA = 0;
  let bearA = -Math.PI;
  let rafId = 0;
  const clock = new THREE.Clock();

  const animate = () => {
    rafId = window.requestAnimationFrame(animate);
    const dt = Math.min(clock.getDelta(), 0.05);
    const t = clock.elapsedTime;
    const prob = perimeterPatrolState.calibratedProb;
    const dissent = perimeterPatrolState.dissentScore;
    const bullish = prob > 0.55;
    const bearish = prob <= 0.45 || dissent >= 0.25;

    bullU = (bullU + (bullish ? 0.048 : bearish ? 0.024 : 0.034) * dt) % 1;
    bearU = (bearU + (bearish ? 0.048 : bullish ? 0.024 : 0.034) * dt) % 1;

    const pB = samplePerimeter(bullU);
    const pR = samplePerimeter(bearU);
    bullA = lerpAngle(bullA, pB.angle, 0.22);
    bearA = lerpAngle(bearA, pR.angle, 0.22);

    bull.group.position.set(pB.x, pB.y, 10);
    bull.group.rotation.z = bullA;
    bear.group.position.set(pR.x, pR.y, 10);
    bear.group.rotation.z = bearA;

    const bGlow = bullish ? 1.55 : 0.9;
    const rGlow = bearish ? 1.55 : 0.9;
    bull.light.intensity = 2.8 * bGlow;
    bear.light.intensity = 2.8 * rGlow;
    bull.haloMat.opacity = Math.min(0.55, 0.26 * bGlow);
    bear.haloMat.opacity = Math.min(0.55, 0.26 * rGlow);
    bull.legs.forEach(({ pivot, phase }) => { pivot.rotation.z = Math.sin(t * 9 + phase) * 0.4; });
    bear.legs.forEach(({ pivot, phase }) => { pivot.rotation.z = Math.sin(t * 8.5 + phase) * 0.35; });

    updateTrail(bullTrail, pB.x, pB.y, bGlow);
    updateTrail(bearTrail, pR.x, pR.y, rGlow);

    if (perimeterPatrolState.shockwaves.length > 0) {
      const sw = perimeterPatrolState.shockwaves[0];
      sw.progress += dt * 1.15;
      if (sw.progress >= 1.25) {
        perimeterPatrolState.shockwaves.shift();
        shockLine.visible = false;
      } else {
        shockLine.visible = true;
        const c = new THREE.Color(sw.colorHex);
        const fade = sw.progress > 1 ? Math.max(0, 1 - (sw.progress - 1) * 4) : 1;
        for (let i = 0; i < 26; i += 1) {
          const frac = i / 25;
          const pt = samplePerimeter(sw.progress - frac * 0.22);
          shockPos[i * 3] = pt.x;
          shockPos[i * 3 + 1] = pt.y;
          shockPos[i * 3 + 2] = 6;
          shockCol[i * 4] = c.r;
          shockCol[i * 4 + 1] = c.g;
          shockCol[i * 4 + 2] = c.b;
          shockCol[i * 4 + 3] = (1 - frac) * fade;
        }
        shockGeo.attributes.position.needsUpdate = true;
        shockGeo.attributes.color.needsUpdate = true;
      }
    }

    renderer.render(scene, camera);
  };
  animate();
  window.addEventListener('beforeunload', () => window.cancelAnimationFrame(rafId), { once: true });
}

function initCardTilt() {
  if (!isFineMotionEnabled()) return;
  const maxTilt = 4.5;
  document.querySelectorAll('.tilt-card').forEach(card => {
    let targetX = 0;
    let targetY = 0;
    let curX = 0;
    let curY = 0;
    let rafId = 0;

    const tick = () => {
      curX += (targetX - curX) * 0.14;
      curY += (targetY - curY) * 0.14;
      if (Math.abs(curX) > 0.01 || Math.abs(curY) > 0.01 || Math.abs(targetX) > 0.01 || Math.abs(targetY) > 0.01) {
        card.style.transform = `perspective(1100px) rotateX(${curX.toFixed(2)}deg) rotateY(${curY.toFixed(2)}deg)`;
        rafId = window.requestAnimationFrame(tick);
      } else {
        card.style.transform = 'perspective(1100px) rotateX(0deg) rotateY(0deg)';
        rafId = 0;
      }
    };

    card.addEventListener('pointermove', event => {
      if (event.pointerType === 'touch') return;
      const rect = card.getBoundingClientRect();
      targetX = -((event.clientY - rect.top) / rect.height - 0.5) * maxTilt * 2;
      targetY = ((event.clientX - rect.left) / rect.width - 0.5) * maxTilt * 2;
      if (!rafId) rafId = window.requestAnimationFrame(tick);
    });

    card.addEventListener('pointerleave', () => {
      targetX = 0;
      targetY = 0;
      if (!rafId) rafId = window.requestAnimationFrame(tick);
    });
  });
}

(async function init() {
  applyThemePreset('copper');
  bindEventHandlers();
  initCursorSpotlight();
  initSignalArena3D();
  initVault3D();
  initPortfolioRing3D();
  initPerimeterPatrol3D();
  initCardTilt();
  await loadCompanies();
  await Promise.all([loadResearch(state.ticker), loadPortfolio(), loadJargon(state.lang)]);
})();
