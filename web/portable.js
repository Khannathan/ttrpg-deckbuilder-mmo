// One portable format. Input images are fixed-size RGB bytes only, never file
// paths, encoded source images, or HTML. Keys are resolved against this hero.
import { artURL } from './art.js';
import { icon } from './common.js';

const FORMAT = 'last-claim-appearance';
const MAX_BYTES = 32 * 1024 * 1024;
const MAX_SLOTS = 64;
const labels = [
  ['portrait', 'Portrait', 384, 384],
  ['full', 'Full portrait', 400, 600],
  ['banner', 'Profile banner', 768, 256],
  ['back', 'Card back', 300, 420],
  ['pip', 'Pip', 320, 320],
];

function available(state) {
  const slots = new Map(labels.map(([key, name, w, h]) => [key, { name, w, h }]));
  for (const [key, card] of Object.entries(state.economy.cards))
    slots.set('card.' + key, { name: card.name, w: 480, h: 320 });
  for (const [key, relic] of Object.entries(state.economy.relics))
    slots.set('relic.' + key, { name: relic.name, w: 320, h: 320 });
  return slots;
}

// Only read this browser's active hero's assigned pictures from the game.
async function readCrop(id, { w, h }, signal) {
  const url = artURL(id);
  if (!url) throw Error('One of the assigned pictures is unavailable.');
  const response = await fetch(url, { signal, mode: 'same-origin', redirect: 'error' });
  if (!response.ok || response.headers.get('Content-Type')?.split(';')[0] !== 'image/png')
    throw Error('Could not read a saved picture. Reopen the studio and try again.');
  const image = await createImageBitmap(await response.blob(), { colorSpaceConversion: 'none' });
  try {
    if (image.width !== w || image.height !== h) throw Error('A saved crop has the wrong size.');
    const canvas = document.createElement('canvas');
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(image, 0, 0);
    const bytes = ctx.getImageData(0, 0, w, h).data;
    const rgb = new Uint8Array(w * h * 3);
    for (let i = 0, j = 0; i < bytes.length; i += 4) {
      rgb[j++] = bytes[i];
      rgb[j++] = bytes[i + 1];
      rgb[j++] = bytes[i + 2];
    }
    const chunks = [];
    for (let i = 0; i < rgb.length; i += 8192) chunks.push(String.fromCharCode(...rgb.subarray(i, i + 8192)));
    return btoa(chunks.join(''));
  } finally {
    image.close();
  }
}

function download(slots) {
  const blob = new Blob([JSON.stringify({ format: FORMAT, version: 1, slots })], {
    type: 'application/json',
  });
  if (blob.size > MAX_BYTES || slots.length > MAX_SLOTS)
    throw Error('The appearance is too large to export.');
  const link = document.createElement('a');
  link.download = 'appearance.lastclaim.json';
  link.href = URL.createObjectURL(blob);
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 30000);
}

function onlyKeys(value, keys) {
  return (
    value &&
    typeof value === 'object' &&
    !Array.isArray(value) &&
    Object.keys(value).every((k) => keys.includes(k))
  );
}

async function readPackage(file, slots) {
  if (!file.size || file.size > MAX_BYTES) throw Error('Choose a nonempty appearance file up to 32 MiB.');
  let data;
  try {
    data = JSON.parse(await file.text());
  } catch {
    throw Error('This file could not be read. Choose a .lastclaim.json export.');
  }
  if (
    !onlyKeys(data, ['format', 'version', 'slots']) ||
    data.format !== FORMAT ||
    data.version !== 1 ||
    !Array.isArray(data.slots) ||
    !data.slots.length ||
    data.slots.length > MAX_SLOTS
  )
    throw Error('Choose a supported appearance package exported by The Last Claim.');

  const seen = new Set();
  const items = [];
  let skipped = 0;
  for (const row of data.slots) {
    if (!onlyKeys(row, ['slot', 'pixels', 'alias']) || typeof row.slot !== 'string' || seen.has(row.slot))
      throw Error('The file contains an invalid or repeated slot. No changes made.');
    const { slot, pixels, alias } = row;
    seen.add(slot);
    if (!slots.has(slot)) {
      skipped++;
      continue;
    }
    const { w, h, name } = slots.get(slot);
    // Each group of four base64 characters must encode exactly one RGB pixel.
    if (
      pixels !== undefined &&
      (typeof pixels !== 'string' || pixels.length !== w * h * 4 || /[^A-Za-z0-9+/]/.test(pixels))
    )
      throw Error('Invalid picture for ' + name + '. No changes made.');
    if (
      alias !== undefined &&
      (!slot.startsWith('card.') ||
        typeof alias !== 'string' ||
        alias.length > 48 ||
        !alias.trim() ||
        alias.trim() !== alias ||
        Array.from(alias).length > 24 ||
        /[\p{C}\p{Z}]/u.test(alias.replaceAll(' ', '')))
    )
      throw Error('Invalid card name for ' + name + '. No changes made.');
    if (!pixels && !alias) throw Error('An appearance slot is empty. No changes made.');
    const action = { op: pixels ? 'upload' : 'alias', slot };
    if (pixels) action.pixels = pixels;
    if (alias) action.alias = alias;
    items.push({ name, action, w, h });
  }
  if (!items.length) throw Error('No matching slots for this hero. Try a hero with the same calling.');
  return { items, skipped };
}

// Sample directly into the thumbnail. No image decoder or request touches import data.
function preview({ w, h, action }) {
  const thumb = document.createElement('canvas');
  const scale = 112 / Math.max(w, h);
  thumb.width = Math.round(w * scale);
  thumb.height = Math.round(h * scale);
  thumb.style.cssText = 'width:56px;height:56px;object-fit:contain;background:var(--night);border-radius:4px';
  thumb.setAttribute('aria-hidden', 'true');
  const ctx = thumb.getContext('2d');
  const dest = ctx.createImageData(thumb.width, thumb.height);
  const source = atob(action.pixels);
  for (let y = 0, d = 0; y < thumb.height; y++) {
    for (let x = 0; x < thumb.width; x++) {
      const s = 3 * (Math.floor(y / scale) * w + Math.floor(x / scale));
      for (let k = 0; k < 3; k++) dest.data[d++] = source.charCodeAt(s + k);
      dest.data[d++] = 255;
    }
  }
  ctx.putImageData(dest, 0, 0);
  return thumb;
}

export function mountPortable(root, { state, save, done }) {
  const heroId = state.me.id;
  const slots = available(state);
  const controller = new AbortController();
  let busy = false;
  let items = [];
  root.innerHTML = `
    <p>Take this hero’s equipped pictures and custom card names to another game. Your personal background stays on this device.</p>
    <div class="line">
      <button type="button" class="btn" data-export>${icon('bag')} Export pack</button>
      <button type="button" class="btn" data-open>${icon('cards')} Import pack</button>
      <input type="file" style="display:none" accept=".json,application/json" aria-label="Choose appearance file">
    </div>
    <small data-count></small>
    <div data-review hidden style="margin-top:18px">
      <h3>Review changes</h3>
      <p data-summary style="margin:8px 0 12px"></p>
      <div data-list style="max-height:34dvh;overflow:auto;overscroll-behavior:contain"></div>
    </div>
    <p role="status" aria-live="polite" style="margin:12px 0"></p>
    <div class="line">
      <button type="button" class="btn quiet" data-back>Done</button>
      <button type="button" class="btn primary" style="margin-left:auto;display:none" data-apply>Apply selected</button>
    </div>`;
  const find = (name) => root.querySelector('[data-' + name + ']');
  const file = root.querySelector('input[type=file]');
  const status = root.querySelector('[role=status]');
  const apply = find('apply'),
    back = find('back'),
    open = find('open'),
    pack = find('export');
  const review = find('review'),
    list = find('list'),
    count = find('count'),
    summary = find('summary');
  const active = () => !controller.signal.aborted && root.contains(status);
  const own = () => [...slots.keys()].filter((key) => state.me.art?.[key] || state.me.aliases?.[key]);
  const selected = () => items.filter((item) => !item.saved && item.box.checked);
  function tell(message, error = false) {
    status.textContent = message;
    status.style.color = error ? 'var(--red)' : 'var(--jade)';
  }
  function update() {
    const n = own().length;
    const number = selected().length;
    count.textContent = n
      ? `${n} customized slot${n === 1 ? '' : 's'} · Only share packs containing pictures you want others to see.`
      : 'No custom pictures or names equipped. You can still import a pack.';
    back.disabled = busy;
    open.disabled = file.disabled = busy || state.artPolicy?.enabled === false;
    pack.disabled = busy || !n;
    apply.disabled = busy || !number;
    apply.style.display = items.length ? 'inline-flex' : 'none';
    apply.textContent = busy ? 'Working…' : 'Apply selected (' + number + ')';
    for (const item of items) item.box.disabled = busy || item.saved;
    review.hidden = !items.length;
  }
  function show({ items: incoming, skipped }) {
    list.replaceChildren();
    for (const item of incoming) {
      const { action } = item;
      const oldName = state.me.aliases?.[action.slot];
      const changes = [];
      if (action.pixels && state.me.art?.[action.slot]) changes.push('picture');
      if (action.alias && oldName && action.alias !== oldName) changes.push('name “' + oldName + '”');
      const label = document.createElement('label');
      label.style.cssText =
        'display:flex;align-items:center;gap:12px;cursor:pointer;border-top:1px solid var(--edge);padding:10px 4px';
      const box = document.createElement('input');
      box.type = 'checkbox';
      box.style.cssText = 'flex:none;width:18px;height:18px;margin:0;padding:0;accent-color:var(--jade)';
      box.checked = !changes.length;
      box.onchange = update;
      item.box = box;
      label.append(box);
      if (action.pixels) label.append(preview(item));
      const description = document.createElement('span');
      description.textContent = item.name + (action.alias ? ' → ' + action.alias : '');
      const detail = document.createElement('small');
      detail.textContent = changes.length
        ? 'Replaces ' + changes.join(' and ')
        : action.pixels
          ? action.alias
            ? 'Picture and name'
            : 'Picture only'
          : 'Name only';
      if (changes.length) detail.style.color = 'var(--gold)';
      description.append(detail);
      item.detail = detail;
      label.append(description);
      list.append(label);
    }
    items = incoming;
    summary.textContent =
      'Replacements start unchecked. Other players can see your equipped pictures and card names.' +
      (skipped ? ' Skipped ' + skipped + ' unavailable slot' + (skipped === 1 ? '' : 's') + '.' : '');
  }
  async function run(job) {
    if (busy || !active()) return;
    busy = true;
    update();
    try {
      await job();
    } catch (err) {
      if (active()) tell(err.message || 'The operation failed. Please try again.', true);
    } finally {
      busy = false;
      if (active()) update();
    }
  }
  back.onclick = () => {
    if (!busy) done();
  };
  open.onclick = () => file.click();
  pack.onclick = () =>
    run(async () => {
      const keys = own();
      const records = [];
      for (const slot of keys) {
        if (!active()) return;
        tell(`Preparing ${records.length + 1} of ${keys.length}…`);
        const row = { slot };
        const picture = state.me.art?.[slot];
        if (picture) row.pixels = await readCrop(picture, slots.get(slot), controller.signal);
        const alias = state.me.aliases?.[slot];
        if (alias && slot.startsWith('card.')) row.alias = alias;
        records.push(row);
      }
      if (active()) {
        download(records);
        tell('Your .lastclaim.json download is ready.');
      }
    });
  file.onchange = () =>
    run(async () => {
      const source = file.files[0];
      if (!source) return;
      file.value = '';
      items = [];
      list.replaceChildren();
      update();
      tell('Checking the selected pack…');
      const result = await readPackage(source, slots);
      if (!active()) return;
      show(result);
      tell('');
    });
  apply.onclick = () =>
    run(async () => {
      const pending = selected();
      if (!pending.length) return;
      let applied = 0;
      for (const item of pending) {
        if (!active()) return;
        tell(`Saving ${applied + 1} of ${pending.length} · ${item.name}…`);
        try {
          const next = await save(item.action);
          if (next.me?.id !== heroId) throw Error('The active hero changed. Reopen the studio.');
          state = next;
          item.saved = true;
          item.box.checked = false;
          item.box.disabled = true;
          item.detail.textContent = 'Applied';
          item.detail.style.color = 'var(--jade)';
          applied++;
        } catch (err) {
          throw Error(
            `Saved ${applied} of ${pending.length}. Stopped at ${item.name}. ${err.message || 'Try again.'}`,
          );
        }
      }
      if (!active()) return;
      if (items.every((item) => item.saved)) {
        items = [];
        list.replaceChildren();
      }
      tell(`Applied ${applied} slot${applied === 1 ? '' : 's'}. Unselected slots are unchanged.`);
    });
  update();
  if (state.artPolicy?.enabled === false) tell('The host has paused uploads and custom names.');
  return () => controller.abort();
}
