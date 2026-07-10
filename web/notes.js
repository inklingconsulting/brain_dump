/* =============================================
   Brain Dump — live notes feed (notes.js)
   Fetches notes.json, renders the feed, and polls
   for updates so the page stays live.
   ============================================= */

const FEED_URL = 'notes.json';
const POLL_MS = 25000;        // re-fetch every 25s
const STALE_MS = 6 * 60 * 1000; // "live" dot goes grey if feed is older than this

const CAT_COLORS = {
  idea: '#f0b429', task: '#00d9a6', journal: '#a78bfa', work: '#3b82f6',
  shopping: '#34d399', reminder: '#f97316', jokes: '#ec4899', misc: '#8b949e',
};
const catColor = (c) => CAT_COLORS[c] || '#8b949e';
const rgba = (hex, a) => {
  const n = parseInt(hex.slice(1), 16);
  return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`;
};

// The lifecycle dimension. Order here drives the segmented control.
const STATUS_META = {
  active:        { label: 'Active',      color: '#00d9a6', emoji: '🟢' },
  'back-burner': { label: 'Back burner', color: '#f0b429', emoji: '🔽' },
  done:          { label: 'Done',        color: '#3fb950', emoji: '✅' },
  abandoned:     { label: 'Gave up',     color: '#8b949e', emoji: '🚫' },
};
const STATUS_ORDER = ['active', 'back-burner', 'done', 'abandoned'];
const statusOf = (n) => (STATUS_META[n.status] ? n.status : 'active');

// --- state ---
let allNotes = [];
let activeStatus = 'active';   // default view: things still in play
let activeCategory = 'all';
let searchTerm = '';
let knownIds = new Set();
let firstLoad = true;
let controlMode = false;       // true when the local control server is present
let pendingIds = new Set();    // notes with an in-flight move (buttons disabled)

// Which move buttons to offer for a note in a given status.
const MOVES = {
  active:        ['done', 'back-burner', 'abandoned'],
  'back-burner': ['done', 'active', 'abandoned'],
  done:          ['active', 'back-burner'],
  abandoned:     ['active', 'back-burner'],
};

// --- helpers ---
const esc = (s) => (s || '').replace(/[&<>"']/g, (c) => (
  { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
));

function relativeTime(iso) {
  const then = new Date(iso);
  const secs = Math.floor((Date.now() - then.getTime()) / 1000);
  if (secs < 60) return 'just now';
  const mins = Math.floor(secs / 60);
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  const days = Math.floor(hrs / 24);
  if (days < 7) return `${days}d ago`;
  const weeks = Math.floor(days / 7);
  if (weeks < 5) return `${weeks}w ago`;
  return then.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
}

const check = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="20 6 9 17 4 12"/></svg>';

// --- rendering ---
function noteCard(n, isNew) {
  const color = catColor(n.category);
  const style = `--card-accent:${color};--card-accent-bg:${rgba(color, 0.12)}`;
  const status = statusOf(n);
  const sm = STATUS_META[status];
  const statusPill = status !== 'active'
    ? `<span class="note-status" style="--st:${sm.color};--st-bg:${rgba(sm.color, 0.14)}">${sm.emoji} ${sm.label}</span>`
    : '';
  const actions = (n.actions && n.actions.length)
    ? `<div class="note-actions"><span class="note-actions__label">To-dos</span>${
        n.actions.map((a) => `<div class="note-action">${check}<span>${esc(a)}</span></div>`).join('')
      }</div>`
    : '';
  const tags = (n.tags && n.tags.length)
    ? `<div class="note-tags">${n.tags.map((t) => `<span>#${esc(t)}</span>`).join('')}</div>`
    : '';
  const moves = controlMode ? moveBar(n, status) : '';
  return `
    <article class="note-card note-card--${status}${isNew ? ' is-new' : ''}" style="${style}" data-id="${esc(n.note_id)}">
      <div class="note-card__top">
        <span class="note-badge"><span class="chip__dot" style="background:${color}"></span>${esc(n.category)}</span>
        <div class="note-card__meta">
          ${statusPill}
          <time class="note-time" title="${esc(n.created)}">${relativeTime(n.created)}</time>
        </div>
      </div>
      <h3 class="note-card__title">${esc(n.title)}</h3>
      <p class="note-card__body">${esc(n.cleaned)}</p>
      ${actions}
      ${tags}
      ${moves}
    </article>`;
}

// row of "move to …" buttons shown when the local control server is running
function moveBar(n, status) {
  const busy = pendingIds.has(n.note_id);
  const btns = (MOVES[status] || []).map((s) => {
    const m = STATUS_META[s];
    return `<button class="move-btn" data-id="${esc(n.note_id)}" data-status="${s}"
      style="--st:${m.color}" ${busy ? 'disabled' : ''}>${m.emoji} ${m.label}</button>`;
  }).join('');
  return `<div class="note-move">${busy ? '<span class="note-move__busy">saving…</span>' : btns}</div>`;
}

// notes matching the current status filter (before category/search)
function statusFiltered() {
  return activeStatus === 'all'
    ? allNotes
    : allNotes.filter((n) => statusOf(n) === activeStatus);
}

function render() {
  const grid = document.getElementById('feed-grid');
  const term = searchTerm.trim().toLowerCase();
  const filtered = statusFiltered().filter((n) => {
    if (activeCategory !== 'all' && n.category !== activeCategory) return false;
    if (!term) return true;
    const hay = `${n.title} ${n.cleaned} ${(n.tags || []).join(' ')} ${(n.actions || []).join(' ')} ${n.category}`.toLowerCase();
    return hay.includes(term);
  });

  if (!filtered.length) {
    const where = activeStatus === 'all' ? '' : ` in ${STATUS_META[activeStatus].label}`;
    grid.innerHTML = `<div class="feed-state" style="grid-column:1/-1">
      <h3>No notes${where}</h3><p>Try a different status, category, or search term.</p></div>`;
    return;
  }
  grid.innerHTML = filtered.map((n) => noteCard(n, !firstLoad && !knownIds.has(n.note_id))).join('');
}

function renderStatusSeg() {
  const counts = { all: allNotes.length };
  STATUS_ORDER.forEach((s) => { counts[s] = 0; });
  allNotes.forEach((n) => { counts[statusOf(n)] += 1; });

  const btn = (id, label, color) => `
    <button class="seg-btn${activeStatus === id ? ' is-active' : ''}" data-status="${id}"
      style="${color ? `--st:${color}` : ''}">
      ${color ? '<span class="seg-btn__dot"></span>' : ''}${label}
      <span class="seg-btn__count">${counts[id] || 0}</span>
    </button>`;
  const el = document.getElementById('status-seg');
  el.innerHTML = STATUS_ORDER.map((s) => btn(s, STATUS_META[s].label, STATUS_META[s].color)).join('') +
    btn('all', 'All', '');
  el.querySelectorAll('.seg-btn').forEach((b) => {
    b.addEventListener('click', () => {
      activeStatus = b.dataset.status;
      activeCategory = 'all';   // reset category when switching buckets
      renderStatusSeg();
      renderChips();
      render();
    });
  });
}

function renderChips() {
  // category counts are within the current status bucket
  const scope = statusFiltered();
  const counts = {};
  scope.forEach((n) => { counts[n.category] = (counts[n.category] || 0) + 1; });
  const cats = Object.keys(counts).sort((a, b) => counts[b] - counts[a]);
  const chip = (id, label, count, color) => `
    <button class="chip${activeCategory === id ? ' is-active' : ''}" data-cat="${id}"
      style="${color ? `--chip-color:${color}` : ''}">
      ${color ? '<span class="chip__dot"></span>' : ''}${label}
      <span class="chip__count">${count}</span>
    </button>`;
  const el = document.getElementById('chips');
  el.innerHTML = chip('all', 'All', scope.length, '') +
    cats.map((c) => chip(c, c, counts[c], catColor(c))).join('');
  el.querySelectorAll('.chip').forEach((b) => {
    b.addEventListener('click', () => {
      activeCategory = b.dataset.cat;
      renderChips();
      render();
    });
  });
}

function renderStats(generated) {
  const now = Date.now();
  const weekAgo = now - 7 * 24 * 3600 * 1000;
  const thisWeek = allNotes.filter((n) => new Date(n.created).getTime() > weekAgo).length;
  const cats = new Set(allNotes.map((n) => n.category)).size;
  // "open" to-dos = still in play (active or back-burnered), not done/abandoned
  const openStatuses = new Set(['active', 'back-burner']);
  const todos = allNotes.reduce(
    (s, n) => s + (openStatuses.has(statusOf(n)) ? (n.actions || []).length : 0), 0);
  document.getElementById('stat-total').textContent = allNotes.length;
  document.getElementById('stat-cats').textContent = cats;
  document.getElementById('stat-week').textContent = thisWeek;
  document.getElementById('stat-todos').textContent = todos;

  const pill = document.getElementById('live-pill');
  const stale = (now - new Date(generated).getTime()) > STALE_MS;
  pill.classList.toggle('is-stale', stale);
  document.getElementById('live-text').textContent = stale ? 'Idle' : 'Live';
  document.getElementById('updated').textContent = `Updated ${relativeTime(generated)}`;
}

// --- toast ---
let toastTimer;
function notify(text, onClick) {
  const t = document.getElementById('toast');
  t.textContent = text;
  t.onclick = onClick || null;
  t.style.cursor = onClick ? 'pointer' : 'default';
  t.classList.add('is-visible');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove('is-visible'), onClick ? 6000 : 2600);
}
function showToast(count) {
  notify(`${count} new note${count > 1 ? 's' : ''} · click to view`, () => {
    activeStatus = 'active';   // new notes land here
    activeCategory = 'all';
    document.getElementById('search').value = '';
    searchTerm = '';
    renderStatusSeg();
    renderChips();
    render();
    window.scrollTo({ top: 0, behavior: 'smooth' });
    document.getElementById('toast').classList.remove('is-visible');
  });
}

// --- moving a note (control mode only) ---
async function moveNote(noteId, status) {
  if (pendingIds.has(noteId)) return;
  pendingIds.add(noteId);
  render();
  try {
    const res = await fetch('api/status', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ note_id: noteId, status }),
    });
    if (!res.ok) {
      const j = await res.json().catch(() => ({}));
      throw new Error(j.error || res.status);
    }
    const n = allNotes.find((x) => x.note_id === noteId);
    if (n) n.status = status;   // optimistic; next poll confirms
    notify(`Moved to ${STATUS_META[status].label}`);
  } catch (e) {
    notify(`Couldn't move: ${e.message}`);
  } finally {
    pendingIds.delete(noteId);
    renderStatusSeg();
    renderChips();
    render();
  }
}

// --- data ---
async function load() {
  try {
    const res = await fetch(`${FEED_URL}?t=${Date.now()}`, { cache: 'no-store' });
    if (!res.ok) throw new Error(res.status);
    const data = await res.json();
    const incoming = data.notes || [];

    // detect genuinely new notes (by id) after the first load
    const newIds = incoming.filter((n) => !knownIds.has(n.note_id)).map((n) => n.note_id);

    allNotes = incoming;
    renderStatusSeg();
    renderChips();
    render();
    renderStats(data.generated);

    if (!firstLoad && newIds.length) showToast(newIds.length);
    incoming.forEach((n) => knownIds.add(n.note_id));
    firstLoad = false;
  } catch (err) {
    if (firstLoad) {
      document.getElementById('feed-grid').innerHTML =
        `<div class="feed-state" style="grid-column:1/-1">
           <h3>Couldn't load the feed</h3>
           <p>The notes feed is temporarily unavailable. It'll retry automatically.</p></div>`;
    }
    // otherwise keep showing the last good data
  }
}

// --- boot ---
document.getElementById('search').addEventListener('input', (e) => {
  searchTerm = e.target.value;
  render();
});

// one delegated handler for all move buttons (survives re-renders)
document.getElementById('feed-grid').addEventListener('click', (e) => {
  const btn = e.target.closest('.move-btn');
  if (!btn) return;
  moveNote(btn.dataset.id, btn.dataset.status);
});

// Are we running against the local control server? If so, show move buttons.
async function detectControlMode() {
  try {
    const res = await fetch('api/ping', { cache: 'no-store' });
    controlMode = res.ok;
  } catch {
    controlMode = false;
  }
  if (controlMode) {
    document.body.classList.add('control-mode');
    render();  // re-render with buttons now that we know
  }
}
detectControlMode();

// keep relative timestamps fresh without refetching
setInterval(() => {
  document.querySelectorAll('.note-time').forEach((el) => {
    const iso = el.getAttribute('title');
    if (iso) el.textContent = relativeTime(iso);
  });
}, 60000);

load();
setInterval(load, POLL_MS);
