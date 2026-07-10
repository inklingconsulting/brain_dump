/* =============================================
   Brain Dump — static snapshot script.
   Read-only: renders notes embedded in the page
   (window.__NOTES__). No fetch, no polling, no
   control server, no move buttons.
   ============================================= */
(function () {
  const NOTES = (window.__NOTES__ || []).slice();

  const CAT_COLORS = {
    idea: '#f0b429', task: '#00d9a6', journal: '#a78bfa', work: '#3b82f6',
    shopping: '#34d399', reminder: '#f97316', jokes: '#ec4899', misc: '#8b949e',
  };
  const catColor = (c) => CAT_COLORS[c] || '#8b949e';
  const rgba = (hex, a) => {
    const n = parseInt(hex.slice(1), 16);
    return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`;
  };

  const STATUS_META = {
    active:        { label: 'Active',      color: '#00d9a6', emoji: '🟢' },
    'back-burner': { label: 'Back burner', color: '#f0b429', emoji: '🔽' },
    done:          { label: 'Done',        color: '#3fb950', emoji: '✅' },
    abandoned:     { label: 'Gave up',     color: '#8b949e', emoji: '🚫' },
  };
  const STATUS_ORDER = ['active', 'back-burner', 'done', 'abandoned'];
  const statusOf = (n) => (STATUS_META[n.status] ? n.status : 'active');

  // which move buttons to offer given a note's current status
  const MOVES = {
    active:        ['done', 'back-burner', 'abandoned'],
    'back-burner': ['done', 'active', 'abandoned'],
    done:          ['active', 'back-burner'],
    abandoned:     ['active', 'back-burner'],
  };

  let activeStatus = 'active';
  let activeCategory = 'all';
  let searchTerm = '';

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

  function noteCard(n) {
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
    return `
      <article class="note-card note-card--${status}" style="${style}">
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
        ${moveBar(n, status)}
      </article>`;
  }

  // demo move buttons: they reorganize the sample notes in-browser (no backend)
  function moveBar(n, status) {
    const btns = (MOVES[status] || []).map((s) => {
      const m = STATUS_META[s];
      return `<button class="move-btn" data-id="${esc(n.note_id)}" data-status="${s}"
        style="--st:${m.color}">${m.emoji} ${m.label}</button>`;
    }).join('');
    return `<div class="note-move">${btns}</div>`;
  }

  function moveNote(noteId, status) {
    const n = NOTES.find((x) => x.note_id === noteId);
    if (!n) return;
    n.status = status;
    renderStatusSeg();
    renderChips();
    render();
  }

  const statusFiltered = () => (activeStatus === 'all'
    ? NOTES : NOTES.filter((n) => statusOf(n) === activeStatus));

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
      grid.innerHTML = `<div class="feed-state" style="grid-column:1/-1">
        <h3>No notes here</h3><p>Try a different status, category, or search term.</p></div>`;
      return;
    }
    grid.innerHTML = filtered.map(noteCard).join('');
  }

  function renderStatusSeg() {
    const counts = { all: NOTES.length };
    STATUS_ORDER.forEach((s) => { counts[s] = 0; });
    NOTES.forEach((n) => { counts[statusOf(n)] += 1; });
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
        activeCategory = 'all';
        renderStatusSeg();
        renderChips();
        render();
      });
    });
  }

  function renderChips() {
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

  function renderStats() {
    const weekAgo = Date.now() - 7 * 24 * 3600 * 1000;
    const thisWeek = NOTES.filter((n) => new Date(n.created).getTime() > weekAgo).length;
    const cats = new Set(NOTES.map((n) => n.category)).size;
    const open = new Set(['active', 'back-burner']);
    const todos = NOTES.reduce((s, n) => s + (open.has(statusOf(n)) ? (n.actions || []).length : 0), 0);
    document.getElementById('stat-total').textContent = NOTES.length;
    document.getElementById('stat-cats').textContent = cats;
    document.getElementById('stat-week').textContent = thisWeek;
    document.getElementById('stat-todos').textContent = todos;
  }

  document.getElementById('search').addEventListener('input', (e) => {
    searchTerm = e.target.value;
    render();
  });

  document.getElementById('feed-grid').addEventListener('click', (e) => {
    const btn = e.target.closest('.move-btn');
    if (btn) moveNote(btn.dataset.id, btn.dataset.status);
  });

  renderStatusSeg();
  renderChips();
  render();
  renderStats();
})();
