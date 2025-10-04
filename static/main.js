// Poll /api/gpu and update UI and charts
const POLL_INTERVAL = 1000; // ms

let utilChart = null;
let memChart = null;
let history = {
  timestamps: [],
  utils: {},   // per GPU index -> array
  mems: {}
};

function humanBytes(bytes) {
  if (bytes == null) return '-';
  const units = ['B','KB','MB','GB','TB'];
  let i = 0;
  let num = bytes;
  while (num >= 1024 && i < units.length-1) { num /= 1024; i++; }
  return num.toFixed(1) + ' ' + units[i];
}

function ensureGpuArrays(idx) {
  if (!history.utils[idx]) history.utils[idx] = [];
  if (!history.mems[idx]) history.mems[idx] = [];
}

function trimHistory(maxPoints=60) {
  if (history.timestamps.length > maxPoints) {
    history.timestamps.shift();
    for (let idx in history.utils) history.utils[idx].shift();
    for (let idx in history.mems) history.mems[idx].shift();
  }
}

async function fetchAndUpdate() {
  try {
    const res = await fetch('/api/gpu');
    const data = await res.json();
    const ts = new Date();

    document.getElementById('last-update').innerText = 'Last update: ' + ts.toLocaleTimeString();

    // System
    document.getElementById('sys-cpu').innerText = data.system.cpu_percent + ' %';
    document.getElementById('sys-mem').innerText = Math.round(data.system.virtual_memory.percent) + '% (' + humanBytes(data.system.virtual_memory.used) + ' / ' + humanBytes(data.system.virtual_memory.total) + ')';

    const gpus = Array.isArray(data.gpu) ? data.gpu : [];
    const container = document.getElementById('gpus');
    container.innerHTML = '';

    // prepare for charts
    const utilDatasets = [];
    const memDatasets = [];
    const labels = history.timestamps.map(t => new Date(t).toLocaleTimeString());

    // Add new timestamp
    history.timestamps.push(Date.now());

    gpus.forEach(g => {
      const idx = g.index;
      ensureGpuArrays(idx);
      history.utils[idx].push(g.utilization_gpu ?? 0);
      const memPct = g.memory_total ? (g.memory_used / g.memory_total * 100) : 0;
      history.mems[idx].push(memPct);

      // Build GPU card
      const card = document.createElement('div');
      card.className = 'card';
      card.style.padding = '10px';
      card.innerHTML = `
        <strong>GPU ${idx}: ${g.name}</strong>
        <div class="small">Temp: ${g.temperature ?? '-'} °C &nbsp; Util: ${g.utilization_gpu ?? '-'}% &nbsp; Mem: ${g.memory_used ? humanBytes(g.memory_used) : '-'} / ${g.memory_total ? humanBytes(g.memory_total) : '-'} (${memPct ? memPct.toFixed(1) : '-' }%)</div>
      `;
      container.appendChild(card);

      // datasets for charts (we'll recreate charts each update)
      utilDatasets.push({
        label: `GPU ${idx}`,
        data: history.utils[idx].slice(),
        fill: false,
        tension: 0.2
      });
      memDatasets.push({
        label: `GPU ${idx}`,
        data: history.mems[idx].slice(),
        fill: false,
        tension: 0.2
      });
    });

    // trim history
    trimHistory(60);

    // create/update charts
    const ctxU = document.getElementById('chartUtil').getContext('2d');
    const ctxM = document.getElementById('chartMem').getContext('2d');

    const labelsUpdated = history.timestamps.map(t => new Date(t).toLocaleTimeString());
    if (utilChart) utilChart.destroy();
    utilChart = new Chart(ctxU, {
      type: 'line',
      data: { labels: labelsUpdated, datasets: utilDatasets },
      options: { responsive:true, scales: { y: { beginAtZero:true, max:100 } } }
    });

    if (memChart) memChart.destroy();
    memChart = new Chart(ctxM, {
      type: 'line',
      data: { labels: labelsUpdated, datasets: memDatasets },
      options: { responsive:true, scales: { y: { beginAtZero:true, max:100 } } }
    });

  } catch (err) {
    console.error('Fetch error', err);
    document.getElementById('last-update').innerText = 'Error fetching data';
  } finally {
    setTimeout(fetchAndUpdate, POLL_INTERVAL);
  }
}

// Start polling
fetchAndUpdate();
