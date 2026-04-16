/**
 * SpamShield AI — script.js
 * Handles: email fetching, filtering, search, modal, chart, stats
 */

// ─── State ────────────────────────────────────────────────────────────────────
let allEmails = [];
let currentFilter = 'all';
let currentSearch = '';

// ─── DOM References ───────────────────────────────────────────────────────────
const $ = (id) => document.getElementById(id);

// ─── Init ─────────────────────────────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
  checkStatus();
});

// ─── Auth Status ──────────────────────────────────────────────────────────────
async function checkStatus() {
  try {
    const res = await fetch('/api/status');
    const data = await res.json();
    updateStatusBadge(data.authenticated);
  } catch (e) {
    console.error('Status check failed:', e);
  }
}

function updateStatusBadge(authenticated) {
  const badge = $('status-badge');
  const text  = $('status-text');
  if (!badge) return;
  if (authenticated) {
    badge.className = 'status-badge online';
    text.textContent = 'Gmail Connected';
  } else {
    badge.className = 'status-badge offline';
    text.textContent = 'Not Connected';
  }
}

// ─── Fetch & Classify Emails ──────────────────────────────────────────────────
async function fetchEmails() {
  const btn = $('refresh-btn');
  const icon = $('refresh-icon');

  // Loading state
  setVisible('loading-state', true);
  setVisible('empty-state', false);
  setVisible('table-wrap', false);
  setVisible('error-state', false);
  setVisible('chart-wrap', false);
  setVisible('stats-row', false);

  if (btn) btn.disabled = true;
  if (icon) icon.style.animation = 'spin 0.8s linear infinite';

  try {
    const res = await fetch('/api/fetch_emails');

    if (res.status === 401) {
      window.location.href = '/login';
      return;
    }

    const data = await res.json();

    if (data.error) {
      showError(data.error);
      return;
    }

    allEmails = data.emails || [];
    renderStats(data.stats);
    renderTable(allEmails);
    renderChart(data.stats);

    setVisible('loading-state', false);
    setVisible('stats-row', true);
    setVisible('chart-wrap', true);

  } catch (e) {
    showError('Network error: ' + e.message);
  } finally {
    if (btn) btn.disabled = false;
    if (icon) icon.style.animation = '';
  }
}

// ─── Stats ────────────────────────────────────────────────────────────────────
function renderStats(stats) {
  if (!stats) return;
  animateCount('stat-total', stats.total);
  animateCount('stat-spam',  stats.spam);
  animateCount('stat-safe',  stats.not_spam);

  const pct = $('stat-pct');
  if (pct) pct.textContent = stats.spam_percentage + '%';

  const bar = $('stat-bar');
  if (bar) {
    setTimeout(() => { bar.style.width = stats.spam_percentage + '%'; }, 100);
  }
}

function animateCount(id, target) {
  const el = $(id);
  if (!el) return;
  let start = 0;
  const duration = 600;
  const startTime = performance.now();
  const step = (now) => {
    const progress = Math.min((now - startTime) / duration, 1);
    el.textContent = Math.round(progress * target);
    if (progress < 1) requestAnimationFrame(step);
    else el.textContent = target;
  };
  requestAnimationFrame(step);
}

// ─── Table Rendering ──────────────────────────────────────────────────────────
function renderTable(emails) {
  const tbody = $('email-tbody');
  if (!tbody) return;
  tbody.innerHTML = '';

  const filtered = applyFilters(emails);

  const count = $('email-count');
  if (count) count.textContent = `${filtered.length} of ${emails.length}`;

  if (filtered.length === 0) {
    setVisible('table-wrap', false);
    setVisible('empty-state', true);
    return;
  }

  setVisible('table-wrap', true);
  setVisible('empty-state', false);

  filtered.forEach((email, index) => {
    const isSpam = email.prediction === 'Spam';
    const tr = document.createElement('tr');
    tr.className = isSpam ? 'row-spam animate-in' : 'animate-in';
    tr.style.animationDelay = `${index * 20}ms`;
    tr.onclick = () => openModal(email);

    const phishingIcon = (email.phishing_links && email.phishing_links.length > 0)
      ? `<span class="phishing-icon" title="⚠️ Phishing links detected">⚠️</span>` : '';

    const confColor = isSpam ? 'conf-bar-spam' : 'conf-bar-safe';

    tr.innerHTML = `
      <td>
        <span class="badge ${isSpam ? 'badge-spam' : 'badge-safe'}">
          ${isSpam ? '🔴 SPAM' : '🟢 SAFE'}
        </span>
      </td>
      <td><div class="cell-sender" title="${escHtml(email.sender)}">${escHtml(truncate(email.sender, 30))}</div></td>
      <td><div class="cell-subject">${escHtml(truncate(email.subject, 55))}${phishingIcon}</div></td>
      <td><div class="cell-date">${escHtml(email.date || '—')}</div></td>
      <td>
        <div class="conf-wrap">
          <div class="conf-bar-outer">
            <div class="conf-bar-inner ${confColor}" style="width:${email.confidence}%"></div>
          </div>
          <span class="conf-pct">${email.confidence}%</span>
        </div>
      </td>
    `;

    tbody.appendChild(tr);
  });
}

// ─── Filters & Search ─────────────────────────────────────────────────────────
function applyFilters(emails) {
  return emails.filter(email => {
    const matchesFilter =
      currentFilter === 'all' ||
      (currentFilter === 'spam' && email.prediction === 'Spam') ||
      (currentFilter === 'safe' && email.prediction !== 'Spam');

    const q = currentSearch.toLowerCase();
    const matchesSearch = !q ||
      email.sender.toLowerCase().includes(q) ||
      email.subject.toLowerCase().includes(q) ||
      (email.snippet || '').toLowerCase().includes(q);

    return matchesFilter && matchesSearch;
  });
}

function setFilter(filter, btn) {
  currentFilter = filter;
  document.querySelectorAll('.filter-tab').forEach(t => t.classList.remove('active'));
  if (btn) btn.classList.add('active');
  renderTable(allEmails);
}

function filterEmails() {
  currentSearch = $('search-input')?.value || '';
  renderTable(allEmails);
}

// ─── Donut Chart ──────────────────────────────────────────────────────────────
function renderChart(stats) {
  if (!stats || stats.total === 0) return;

  const circumference = 2 * Math.PI * 50; // r=50
  const spamFraction = stats.spam / stats.total;
  const spamArc = spamFraction * circumference;
  const gapArc  = circumference - spamArc;

  const arc = $('donut-spam-arc');
  if (arc) {
    // Animate from 0
    setTimeout(() => {
      arc.setAttribute('stroke-dasharray', `${spamArc} ${gapArc}`);
    }, 200);
  }

  const pct = $('donut-pct');
  if (pct) pct.textContent = stats.spam_percentage + '%';

  const legendSpam = $('legend-spam-count');
  const legendSafe = $('legend-safe-count');
  if (legendSpam) legendSpam.textContent = `${stats.spam} spam email${stats.spam !== 1 ? 's' : ''}`;
  if (legendSafe) legendSafe.textContent = `${stats.not_spam} safe email${stats.not_spam !== 1 ? 's' : ''}`;
}

// ─── Modal ────────────────────────────────────────────────────────────────────
function openModal(email) {
  const overlay = $('modal-overlay');
  if (!overlay) return;

  const isSpam = email.prediction === 'Spam';

  $('modal-badge').innerHTML = `<span class="badge ${isSpam ? 'badge-spam' : 'badge-safe'}">${isSpam ? '🔴 SPAM' : '🟢 SAFE'}</span>`;
  $('modal-subject').textContent = email.subject || '(No Subject)';
  $('modal-sender').textContent  = email.sender  || '—';
  $('modal-date').textContent    = email.date    || '—';
  $('modal-conf').textContent    = `${email.confidence}%`;
  $('modal-body').textContent    = email.snippet || email.body || '(No content available)';

  const phishingWrap = $('modal-phishing');
  if (email.phishing_links && email.phishing_links.length > 0) {
    $('modal-phishing-text').textContent = `Phishing indicators detected: ${email.phishing_links[0]}`;
    phishingWrap.style.display = 'flex';
  } else {
    phishingWrap.style.display = 'none';
  }

  overlay.classList.add('open');
  document.body.style.overflow = 'hidden';
}

function closeModal() {
  const overlay = $('modal-overlay');
  if (overlay) overlay.classList.remove('open');
  document.body.style.overflow = '';
}

document.addEventListener('keydown', e => {
  if (e.key === 'Escape') closeModal();
});

// ─── Helpers ──────────────────────────────────────────────────────────────────
function setVisible(id, visible) {
  const el = $(id);
  if (!el) return;
  el.style.display = visible ? '' : 'none';
}

function showError(msg) {
  setVisible('loading-state', false);
  setVisible('error-state', true);
  const el = $('error-message');
  if (el) el.textContent = msg;
}

function escHtml(str) {
  return String(str || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function truncate(str, n) {
  return str && str.length > n ? str.slice(0, n) + '…' : str;
}
