const manifest = await fetch('playbook-evaluation-manifest.json').then((response) => response.json());
const selected = new Map();
const passSelect = document.querySelector('#pass-play');
const runSelect = document.querySelector('#run-seeds');
const focusSelect = document.querySelector('#player-focus');
const trailsToggle = document.querySelector('#show-trails');
const clock = document.querySelector('#play-clock');
const frameSlider = document.querySelector('#play-frame');
const speedSelect = document.querySelector('#play-speed');
const panels = document.querySelector('#replay-panels');
const diagram = document.querySelector('#play-diagram');
let frameNumber = 0;
let playing = false;
let lastTick = 0;
let activeItems = [];

for (const play of manifest.plays.filter((item) => item.family === 'pass')) {
  passSelect.add(new Option(`${play.concept} · seed ${play.seed}`, play.id));
}
passSelect.insertBefore(new Option('Compare rushing seeds', ''), passSelect.firstChild);
passSelect.value = '';
for (const play of manifest.plays.filter((item) => item.family === 'run')) {
  runSelect.add(new Option(`seed ${play.seed}`, play.id, true, true));
}

async function loadPlay(id) {
  if (!selected.has(id)) {
    const entry = manifest.plays.find((play) => play.id === id);
    const record = await fetch(entry.path).then((response) => response.json());
    selected.set(id, { entry, record });
  }
  return selected.get(id);
}

function activeEntries() {
  return passSelect.value
    ? [manifest.plays.find((play) => play.id === passSelect.value)]
    : [...runSelect.selectedOptions].map((option) => manifest.plays.find((play) => play.id === option.value));
}

function assignmentsDiagram(canvas, record) {
  const context = canvas.getContext('2d');
  const width = canvas.clientWidth;
  const height = 370;
  canvas.width = width * devicePixelRatio;
  canvas.height = height * devicePixelRatio;
  context.scale(devicePixelRatio, devicePixelRatio);
  context.fillStyle = '#f6f4ef';
  context.fillRect(0, 0, width, height);
  const tasks = record.call.assignments;
  const losY = 131;
  const positions = { WR1: 0.08, WR2: 0.92, WR3: 0.27, TE: 0.73,
    LT: 0.40, LG: 0.45, C: 0.50, RG: 0.55, RT: 0.60, QB: 0.50, RB: 0.56 };
  context.strokeStyle = '#aaa396';
  context.setLineDash([4, 3]);
  context.beginPath(); context.moveTo(8, losY); context.lineTo(width - 8, losY); context.stroke();
  context.setLineDash([]);
  context.fillStyle = '#635e55';
  context.font = '9px sans-serif';
  context.fillText('OFFENSE · line of scrimmage', 8, 12);
  const arrow = (points) => {
    context.beginPath();
    context.moveTo(points[0][0], points[0][1]);
    for (const point of points.slice(1)) context.lineTo(point[0], point[1]);
    context.stroke();
    const [x2, y2] = points.at(-1);
    const [x1, y1] = points.at(-2);
    const angle = Math.atan2(y2 - y1, x2 - x1);
    context.beginPath();
    context.moveTo(x2, y2);
    context.lineTo(x2 - 5 * Math.cos(angle - 0.5), y2 - 5 * Math.sin(angle - 0.5));
    context.moveTo(x2, y2);
    context.lineTo(x2 - 5 * Math.cos(angle + 0.5), y2 - 5 * Math.sin(angle + 0.5));
    context.stroke();
  };
  for (const [slot, task] of Object.entries(tasks.offense)) {
    const x = 9 + positions[slot] * (width - 18);
    const y = slot === 'QB' ? losY + 25 : slot === 'RB' ? losY + 42 : losY - 4;
    const sign = x < width / 2 ? 1 : -1;
    let route = null;
    if (task.route === 'go' || task.route === 'seam') route = [[x, y], [x, 42]];
    else if (task.route === 'slant') route = [[x, y], [x + sign * 26, 82]];
    else if (task.route === 'flat') route = [[x, y], [x + sign * 42, y - 7]];
    else if (task.route === 'curl') route = [[x, y], [x, 83], [x + sign * 3, 97]];
    else if (task.route === 'out') route = [[x, y], [x, 82], [x + sign * 26, 82]];
    else if (task.aiming_gap) route = [[x, y], [x + (task.aiming_gap.includes('a') ? 0 : sign * 18), 91]];
    if (route) {
      context.strokeStyle = '#317b69';
      context.lineWidth = 1.2;
      arrow(route);
    }
    context.fillStyle = slot === 'QB' ? '#355c8a' : '#317b69';
    context.beginPath(); context.arc(x, y, 3, 0, Math.PI * 2); context.fill();
    context.fillStyle = '#302e29';
    context.font = '8px sans-serif';
    context.fillText(slot, x - 9, y + (slot === 'QB' || slot === 'RB' ? 11 : -6));
  }
  const columns = [
    { label: 'OFFENSE', color: '#317b69', rows: Object.entries(tasks.offense) },
    { label: 'DEFENSE', color: '#a8443b', rows: Object.entries(tasks.defense) },
  ];
  columns.forEach((column, columnIndex) => {
    const left = 8 + columnIndex * width / 2;
    context.fillStyle = column.color;
    context.font = 'bold 10px sans-serif';
    context.fillText(column.label, left, 14);
    column.rows.forEach(([slot, task], index) => {
      const y = 205 + index * 14;
      const detail = task.route ?? task.read_order?.join(' > ') ?? task.track_gap
        ?? task.aiming_gap ?? task.target_slot ?? task.responsibility
        ?? (task.kind === 'zone' ? 'zone bounds' : task.kind);
      context.fillStyle = column.color;
      context.fillRect(left, y - 8, 3, 11);
      context.fillStyle = '#302e29';
      context.font = '9px sans-serif';
      context.fillText(slot, left + 7, y);
      context.fillStyle = '#635e55';
      context.fillText(detail, left + 35, y, Math.max(30, width / 2 - 46));
    });
  });
}

function drawFrame(canvas, item, seconds) {
  const { record } = item;
  const context = canvas.getContext('2d');
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  canvas.width = width * devicePixelRatio;
  canvas.height = height * devicePixelRatio;
  context.scale(devicePixelRatio, devicePixelRatio);
  context.fillStyle = '#f6f4ef';
  context.fillRect(0, 0, width, height);
  const x0 = 42;
  const x1 = width - 16;
  const y0 = 14;
  const y1 = height - 18;
  const x = (yard) => x0 + yard * (x1 - x0) / 100;
  const y = (yard) => y1 - yard * (y1 - y0) / (160 / 3);
  context.strokeStyle = '#d5d0c6';
  context.lineWidth = 1;
  for (let yard = 0; yard <= 100; yard += 10) {
    context.beginPath(); context.moveTo(x(yard), y0); context.lineTo(x(yard), y1); context.stroke();
  }
  for (let yard = 0; yard <= 53; yard += 5) {
    context.beginPath(); context.moveTo(x0, y(yard)); context.lineTo(x1, y(yard)); context.stroke();
  }
  context.fillStyle = '#777065';
  context.font = '10px sans-serif';
  context.fillText(`${seconds.toFixed(2)} s · ${record.result.event} · ${record.result.yards_gained} yd`, 8, 12);
  const frameIndex = Math.min(record.trajectory.frames.length - 1,
    Math.max(0, Math.round(seconds * record.trajectory.hz)));
  const frame = record.trajectory.frames[frameIndex];
  const focus = focusSelect.value;
  const allTracks = [...record.trajectory.roster.map((player, index) => ({ id: player.id, index })),
    { id: 'FOOTBALL', index: 22 }];
  if (trailsToggle.checked) {
    for (const track of allTracks) {
      if (focus !== 'all' && track.id !== focus) continue;
      context.strokeStyle = track.id === 'FOOTBALL' ? '#c87a28'
        : track.id.startsWith('O.') ? '#4679a8' : '#b14c42';
      context.globalAlpha = 0.28;
      context.beginPath();
      for (let i = 0; i <= frameIndex; i += Math.max(1, Math.floor(record.trajectory.hz / 8))) {
        const trail = record.trajectory.frames[i];
        const px = x(trail[track.index * 6]);
        const py = y(trail[track.index * 6 + 1]);
        if (i === 0) context.moveTo(px, py); else context.lineTo(px, py);
      }
      context.stroke();
      context.globalAlpha = 1;
    }
  }
  for (const track of allTracks) {
    const isBall = track.id === 'FOOTBALL';
    const px = x(frame[track.index * 6]);
    const py = y(frame[track.index * 6 + 1]);
    const highlighted = focus === 'all' || focus === track.id;
    context.fillStyle = isBall ? '#dc8d30' : track.id.startsWith('O.') ? '#4679a8' : '#b14c42';
    context.globalAlpha = highlighted ? 1 : 0.19;
    context.beginPath();
    context.arc(px, py, isBall ? 4 : 3.2, 0, Math.PI * 2);
    context.fill();
    if (focus === track.id) {
      const heading = isBall ? frame[22 * 6 + 4]
        : record.native_player_trajectories[track.id]?.[frameIndex]?.heading;
      if (Number.isFinite(heading)) {
        context.strokeStyle = '#24231f';
        context.lineWidth = 1.5;
        context.beginPath();
        context.moveTo(px, py);
        context.lineTo(px + Math.cos(heading) * 11, py - Math.sin(heading) * 11);
        context.stroke();
      }
    }
    if (focus === track.id && !isBall) {
      context.fillStyle = '#24231f';
      context.font = '9px sans-serif';
      context.fillText(track.id, px + 4, py - 4);
    }
    context.globalAlpha = 1;
  }
}

function drawCurrent() {
  const seconds = Number(frameSlider.value) / 30;
  activeItems.forEach((item, index) => {
    drawFrame(panels.children[index].querySelector('.movement'), item, seconds);
  });
  clock.textContent = `${seconds.toFixed(2)} s`;
}

async function render() {
  const entries = activeEntries();
  const items = await Promise.all(entries.map((entry) => loadPlay(entry.id)));
  activeItems = items;
  panels.replaceChildren();
  items.forEach((item) => {
    const card = document.createElement('article');
    card.className = 'play-card';
    card.innerHTML = `<h3>${item.entry.concept} · seed ${item.entry.seed}</h3><p>${item.record.result.event} · ${item.record.result.yards_gained} yd · ${item.record.trajectory.frames.length} frames</p><div class="play-pair"><div><strong>Assigned diagram</strong><canvas class="diagram"></canvas></div><div><strong>Executed movement</strong><canvas class="movement"></canvas></div></div><details><summary>Timestamped events</summary><pre></pre></details>`;
    card.querySelector('pre').textContent = item.record.events.map((event) =>
      `${event.t.toFixed(3)} s  ${event.type}  ${event.player_id ?? event.on ?? ''} ${event.target_id ?? event.by ?? ''}`).join('\n');
    panels.append(card);
    assignmentsDiagram(card.querySelector('.diagram'), item.record);
  });
  const maxFrames = Math.max(1, ...items.map((item) => item.record.trajectory.frames.length));
  frameSlider.max = maxFrames - 1;
  frameNumber = Math.min(frameNumber, maxFrames - 1);
  const playerOptions = items[0]?.record.trajectory.roster.map((player) => new Option(player.id, player.id)) ?? [];
  const previous = focusSelect.value;
  focusSelect.replaceChildren(new Option('All players and ball', 'all'), new Option('Football', 'FOOTBALL'), ...playerOptions);
  if ([...focusSelect.options].some((option) => option.value === previous)) focusSelect.value = previous;
  drawCurrent();
}

passSelect.addEventListener('change', () => {
  if (passSelect.value) runSelect.selectedIndex = -1;
  else for (const option of runSelect.options) option.selected = true;
  frameNumber = 0;
  frameSlider.value = 0;
  render();
});
runSelect.addEventListener('change', () => { passSelect.value = ''; frameNumber = 0; frameSlider.value = 0; render(); });
for (const control of [focusSelect, trailsToggle]) control.addEventListener('input', drawCurrent);
frameSlider.addEventListener('input', () => { frameNumber = Number(frameSlider.value); drawCurrent(); });
document.querySelector('#step-back').addEventListener('click', () => { frameNumber = Math.max(0, frameNumber - 1); frameSlider.value = frameNumber; drawCurrent(); });
document.querySelector('#step-forward').addEventListener('click', () => { frameNumber = Math.min(Number(frameSlider.max), frameNumber + 1); frameSlider.value = frameNumber; drawCurrent(); });
document.querySelector('#play-toggle').addEventListener('click', (event) => { playing = !playing; event.currentTarget.textContent = playing ? 'Pause' : 'Play'; });
function animate(now) {
  if (playing && now - lastTick > 1000 / 30 / Number(speedSelect.value)) {
    frameNumber = frameNumber >= Number(frameSlider.max) ? 0 : frameNumber + 1;
    frameSlider.value = frameNumber;
    drawCurrent();
    lastTick = now;
  }
  requestAnimationFrame(animate);
}
render();
requestAnimationFrame(animate);
