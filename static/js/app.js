/* VAD demo frontend */

const SPEAKER_COLORS = [
  { bg: '#1e2a4a', fg: '#7c9af7' },
  { bg: '#2a1e4a', fg: '#b07cf7' },
  { bg: '#1a3a28', fg: '#5af7a0' },
  { bg: '#3a2a1a', fg: '#f79a5a' },
  { bg: '#1a3a38', fg: '#5af7e8' },
  { bg: '#383a1a', fg: '#d4d45a' },
  { bg: '#3a1a34', fg: '#f75ab0' },
  { bg: '#1a3038', fg: '#5ab0f7' },
];

function spColor(sp) {
  const n = parseInt(sp.replace(/\D/g, '') || '0') % SPEAKER_COLORS.length;
  return SPEAKER_COLORS[n];
}

function fmt(s) {
  s = Math.max(0, s);
  const m = Math.floor(s / 60);
  const sec = (s - m * 60).toFixed(1).padStart(4, '0');
  return `${String(m).padStart(2, '0')}:${sec}`;
}

// ─── State ────────────────────────────────────────────────────────────────────
let jobId = null;
let segments = [];
let currentRow = -1;
let currentSeg = null;
let pollTimer = null;
let seekDragging = false;

// ─── DOM refs ─────────────────────────────────────────────────────────────────
const dz        = document.getElementById('dropzone');
const fi        = document.getElementById('fileinput');
const pWrap     = document.getElementById('progress-wrap');
const pBar      = document.getElementById('progress-fill');
const pMsg      = document.getElementById('progress-msg');
const statsBar  = document.getElementById('stats-bar');
const segBody   = document.getElementById('seg-body');
const player    = document.getElementById('player');
const nowPlay   = document.getElementById('now-playing');
const audioEl   = document.getElementById('audio-el');
const sbWrap    = document.getElementById('seekbar-wrap');
const sbFill    = document.getElementById('seekbar-fill');
const sbThumb   = document.getElementById('seekbar-thumb');
const sbTime    = document.getElementById('seekbar-time');
const sbTotal   = document.getElementById('seekbar-total');

// ─── Drag-drop ────────────────────────────────────────────────────────────────
dz.addEventListener('dragover', e => { e.preventDefault(); dz.classList.add('over'); });
dz.addEventListener('dragleave', () => dz.classList.remove('over'));
dz.addEventListener('drop', e => {
  e.preventDefault();
  dz.classList.remove('over');
  const f = e.dataTransfer.files[0];
  if (f) uploadFile(f);
});
fi.addEventListener('change', () => { if (fi.files[0]) uploadFile(fi.files[0]); });

// ─── Upload ───────────────────────────────────────────────────────────────────
async function uploadFile(file) {
  // Reset UI
  segBody.innerHTML = '';
  statsBar.style.display = 'none';
  player.style.display = 'none';
  segments = []; currentRow = -1; currentSeg = null;

  dz.querySelector('.label').textContent = file.name;
  pWrap.style.display = 'block';
  setProgress(0, 'Đang upload…');

  if (pollTimer) clearInterval(pollTimer);

  const fd = new FormData();
  fd.append('file', file);
  const res = await fetch('/api/detect', { method: 'POST', body: fd });
  if (!res.ok) {
    setProgress(0, `❌ Upload thất bại (${res.status})`);
    return;
  }
  const data = await res.json();
  jobId = data.job_id;
  pollTimer = setInterval(pollJob, 700);
}

async function pollJob() {
  if (!jobId) return;
  const res = await fetch(`/api/jobs/${jobId}`);
  const j = await res.json();
  setProgress(j.progress || 0, j.message || '');

  if (j.status === 'done') {
    clearInterval(pollTimer);
    segments = j.segments || [];
    renderTable(segments, j.duration || 0);
    audioEl.src = `/api/audio/${jobId}`;
    audioEl.load();
    pWrap.style.display = 'none';
  } else if (j.status === 'error') {
    clearInterval(pollTimer);
    setProgress(0, `❌ ${j.error || 'Lỗi không xác định'}`);
  }
}

function setProgress(pct, msg) {
  pBar.style.width = pct + '%';
  pMsg.textContent = msg;
}

// ─── Table ────────────────────────────────────────────────────────────────────
function renderTable(segs, duration) {
  segBody.innerHTML = '';
  const totalSpeech = segs.reduce((a, s) => a + (s.end - s.start), 0);
  const spSet = new Set(segs.map(s => s.speaker));

  statsBar.style.display = 'flex';
  statsBar.innerHTML = `
    <span>⏱ Tổng <b>${fmt(duration)}</b></span>
    <span class="stats-sep">│</span>
    <span>🔊 Có tiếng <b>${fmt(totalSpeech)}</b> (${Math.round(totalSpeech / duration * 100)}%)</span>
    <span class="stats-sep">│</span>
    <span>👤 Người nói <b>${spSet.size}</b></span>
    <span class="stats-sep">│</span>
    <span>📍 Đoạn <b>${segs.length}</b></span>
  `;

  segs.forEach((seg, i) => {
    const tr = document.createElement('tr');
    tr.id = `row-${i}`;
    const c = spColor(seg.speaker);
    const dur = (seg.end - seg.start).toFixed(1);
    tr.innerHTML = `
      <td>${i + 1}</td>
      <td>${fmt(seg.start)}</td>
      <td>${fmt(seg.end)}</td>
      <td>${dur}s</td>
      <td><span class="badge" style="background:${c.bg};color:${c.fg}">${seg.speaker}</span></td>
      <td><button class="play-btn" onclick="playRow(${i});event.stopPropagation()">▶</button></td>
    `;
    tr.addEventListener('click', () => playRow(i));
    segBody.appendChild(tr);
  });

  player.style.display = 'block';
}

// ─── Playback ─────────────────────────────────────────────────────────────────
audioEl.addEventListener('timeupdate', () => {
  if (!currentSeg) return;
  const elapsed = audioEl.currentTime - currentSeg.start;
  const dur = currentSeg.end - currentSeg.start;
  updateSeekbar(Math.max(0, elapsed), dur);

  if (audioEl.currentTime >= currentSeg.end) {
    if (currentRow < segments.length - 1) {
      playRow(currentRow + 1);
    } else {
      audioEl.pause();
      nowPlay.textContent = '⏹ Đã phát xong';
    }
  }
});

function playRow(i) {
  if (i < 0 || i >= segments.length) return;
  const seg = segments[i];

  document.querySelectorAll('#seg-body tr').forEach(r => r.classList.remove('active'));
  const row = document.getElementById(`row-${i}`);
  if (row) { row.classList.add('active'); row.scrollIntoView({ block: 'nearest' }); }

  currentRow = i;
  currentSeg = seg;
  const dur = seg.end - seg.start;
  sbTotal.textContent = fmt(dur);
  nowPlay.textContent = `▶  Đoạn #${i + 1}  •  ${fmt(seg.start)} → ${fmt(seg.end)}  [${seg.speaker}]`;

  audioEl.currentTime = seg.start;
  audioEl.play();
}

function updateSeekbar(elapsed, dur) {
  const ratio = Math.min(1, elapsed / (dur || 1));
  const pct = (ratio * 100).toFixed(2) + '%';
  sbFill.style.width = pct;
  sbThumb.style.left = pct;
  sbTime.textContent = fmt(elapsed);
}

// Seekbar drag
function seekRatio(e) {
  const rect = sbWrap.getBoundingClientRect();
  return Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
}
sbWrap.addEventListener('mousedown', e => {
  if (!currentSeg) return;
  seekDragging = true;
  sbFill.style.transition = 'none';
  sbThumb.style.transition = 'none';
  const r = seekRatio(e);
  updateSeekbar(r * (currentSeg.end - currentSeg.start), currentSeg.end - currentSeg.start);
});
document.addEventListener('mousemove', e => {
  if (!seekDragging || !currentSeg) return;
  const r = seekRatio(e);
  updateSeekbar(r * (currentSeg.end - currentSeg.start), currentSeg.end - currentSeg.start);
});
document.addEventListener('mouseup', e => {
  if (!seekDragging || !currentSeg) return;
  seekDragging = false;
  sbFill.style.transition = '';
  sbThumb.style.transition = '';
  const r = seekRatio(e);
  audioEl.currentTime = currentSeg.start + r * (currentSeg.end - currentSeg.start);
  audioEl.play();
});

// Control buttons
function playCurrentRow() { playRow(currentRow >= 0 ? currentRow : 0); }
function playPrev()        { playRow(Math.max(0, currentRow - 1)); }
function playNext()        { playRow(Math.min(segments.length - 1, currentRow + 1)); }

function stopAudio() {
  audioEl.pause();
  currentSeg = null;
  nowPlay.textContent = '⏹ Đã dừng';
}

function copyTimestamps() {
  const lines = segments.map((s, i) =>
    `${String(i + 1).padStart(3, ' ')}. ${fmt(s.start)} → ${fmt(s.end)}  [${s.speaker}]`
  );
  navigator.clipboard.writeText(lines.join('\n'));
  const btn = document.getElementById('btn-copy');
  btn.textContent = '✅ Đã copy!';
  setTimeout(() => btn.textContent = '📋 Copy timestamps', 2000);
}
