import { icon } from './common.js';

const maxBytes = 16 * 1024 * 1024;
const invalid = 'Choose a still JPEG, PNG or WebP image.';
const animated = 'Animated images aren’t supported. Choose a still frame instead.';
const clamp = (n, low, high) => Math.max(low, Math.min(n, high));

function checkSize(w, h) {
  if (!w || !h) throw new Error(invalid);
  if (w > 10000 || h > 10000 || w * h > 32000000)
    throw new Error('Choose a smaller image, up to 32 megapixels and 10,000 pixels per side.');
}

// Read the container before allocating a decoded bitmap. The browser handles
// image decoding and orientation. Filenames and MIME labels alone are unreliable.
function inspect(buffer) {
  const bytes = new Uint8Array(buffer);
  const data = new DataView(buffer);
  const tag = (i) => String.fromCharCode(...bytes.subarray(i, i + 4));
  const n = bytes.length;
  if (n < 24) throw new Error(invalid);
  if (data.getUint32(0) === 0x89504e47 && data.getUint32(4) === 0x0d0a1a0a && tag(12) === 'IHDR') {
    checkSize(data.getUint32(16), data.getUint32(20));
    for (let i = 8; i + 12 <= n; i += 12 + data.getUint32(i)) {
      if (tag(i + 4) === 'acTL') throw new Error(animated);
      if (tag(i + 4) === 'IDAT') return;
    }
  } else if (tag(0) === 'RIFF' && tag(8) === 'WEBP') {
    for (let i = 12; i + 8 <= n;) {
      const chunk = tag(i);
      const size = data.getUint32(i + 4, true);
      const start = i + 8;
      if (start + size > n) break;
      if (chunk === 'ANIM' || chunk === 'ANMF' || (chunk === 'VP8X' && bytes[start] & 2))
        throw new Error(animated);
      if (chunk === 'VP8X' && size >= 10) {
        const read24 = (offset) => data.getUint16(offset, true) + (bytes[offset + 2] << 16);
        checkSize(1 + read24(start + 4), 1 + read24(start + 7));
      }
      if (chunk === 'VP8 ' && size >= 10)
        return checkSize(data.getUint16(start + 6, true) & 0x3fff, data.getUint16(start + 8, true) & 0x3fff);
      if (chunk === 'VP8L' && size >= 5) {
        const bits = data.getUint32(start + 1, true);
        return checkSize(1 + (bits & 0x3fff), 1 + ((bits >>> 14) & 0x3fff));
      }
      i = start + size + (size & 1);
    }
  } else if (data.getUint16(0) === 0xffd8) {
    for (let i = 2; i + 4 <= n && bytes[i] === 0xff;) {
      while (bytes[i] === 0xff) i++;
      const marker = bytes[i++];
      if (i + 2 > n || marker === 0xda || marker === 0xd9) break;
      const size = data.getUint16(i);
      if (size < 2 || i + size > n) break;
      // Baseline, extended sequential and progressive JPEG frame headers.
      if (marker >= 0xc0 && marker <= 0xc2 && size >= 8)
        return checkSize(data.getUint16(i + 5), data.getUint16(i + 3));
      i += size;
    }
  }
  throw new Error(invalid);
}

async function openImage(source) {
  if (typeof source === 'string') {
    if (!/^\/api\/art\/[a-f0-9]{64}$/.test(source)) throw new Error(invalid);
    const image = new Image();
    image.src = source;
    try {
      await image.decode();
    } catch {
      throw new Error('Couldn’t open that saved image. Return to the gallery and choose another.');
    }
    return image;
  }
  if (!(source instanceof File) || (source.type && !/^image\/(png|jpeg|jpg|pjpeg|webp)$/.test(source.type)))
    throw new Error(invalid);
  if (source.size > maxBytes) throw new Error('Choose an image of 16 MiB or less.');
  inspect(await source.arrayBuffer());
  try {
    return await createImageBitmap(source);
  } catch {
    throw new Error('Couldn’t decode this image. Try exporting a fresh JPEG, PNG or WebP.');
  }
}

// Encode only the opaque preview. Source bytes, filenames and EXIF stay local.
function encode(ctx, width, height) {
  const { data } = ctx.getImageData(0, 0, width, height);
  const rgb = new Uint8Array(width * height * 3);
  for (let i = 0, j = 0; i < data.length; i += 4) {
    rgb[j++] = data[i];
    rgb[j++] = data[i + 1];
    rgb[j++] = data[i + 2];
  }
  let binary = '';
  for (let i = 0; i < rgb.length; i += 16384) binary += String.fromCharCode(...rgb.subarray(i, i + 16384));
  return btoa(binary);
}

export function mountCrop(root, { width, height, source, onSave, onCancel }) {
  const panel = document.createElement('div');
  panel.className = 'crop-editor';
  panel.innerHTML = `
    <div class="crop-stage" aria-busy="true">
      <div class="crop-window">
        <canvas tabindex="0" role="img" aria-label="Crop preview. Use arrow keys to move the image, plus and minus to zoom and Home to reset."></canvas>
      </div>
      <span role="status">Opening image…</span>
    </div>
    <div class="crop-caption">
      <span class="crop-hint">Drag <span class="crop-keys">or use arrow keys </span>to move<span class="crop-touch"> · Pinch to zoom</span></span>
      <span class="crop-fixed" hidden>Zoom in to move the image</span>
      <span class="crop-size"></span>
    </div>
    <fieldset class="crop-tools" disabled aria-label="Adjust the crop">
      <button class="btn" type="button" data-crop="out" aria-label="Zoom out">${icon('minus')}</button>
      <input data-crop="zoom" aria-label="Zoom" type="range" min="100" max="500" value="100">
      <button class="btn" type="button" data-crop="in" aria-label="Zoom in">${icon('plus')}</button>
      <span class="crop-value" aria-hidden="true">100%</span>
      <button class="btn quiet" type="button" data-crop="reset">Reset</button>
    </fieldset>
    <div class="crop-error" role="alert"></div>
    <div class="crop-actions">
      <button class="btn" type="button" data-crop="cancel">Cancel</button>
      <button class="btn primary" type="button" data-crop="save" disabled>${icon('check')}<span>Save crop</span></button>
    </div>`;
  root.replaceChildren(panel);

  const find = (query) => panel.querySelector(query);
  const control = (name) => find(`[data-crop="${name}"]`);
  const canvas = find('canvas');
  canvas.width = width;
  canvas.height = height;
  find('.crop-window').style.setProperty('--crop-ratio', width / height);
  find('.crop-size').textContent = `${width} × ${height} px`;
  const ctx = canvas.getContext('2d', { alpha: false });
  const stage = find('.crop-stage');
  // Portraits double as round avatars. Guides are CSS overlays, never exported.
  stage.classList.toggle('crop-portrait', width === 384 && height === 384);
  const error = find('.crop-error');
  const zoomBar = control('zoom');
  const save = control('save');
  const cancel = control('cancel');
  let image, fit, frame;
  let x = 0,
    y = 0,
    zoom = 1;
  let disposed = false,
    busy = false;
  const pointers = new Map();

  function draw() {
    frame = null;
    const scale = fit * zoom;
    const w = width / scale,
      h = height / scale;
    const left = (image.width - w) / 2 - x / scale;
    const top = (image.height - h) / 2 - y / scale;
    ctx.fillStyle = '#0f1719';
    ctx.fillRect(0, 0, width, height);
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(image, left, top, w, h, 0, 0, width, height);
  }

  // x and y are offsets of the image centre in output pixels. Constrain
  // both axes to the crop and keep the point under the fingers stationary.
  function adjust(next, from = { x: 0, y: 0 }, to = from) {
    if (!image || busy || disposed) return;
    next = clamp(next, 1, 5);
    const dx = Math.max(0, (image.width * fit * next - width) / 2);
    const dy = Math.max(0, (image.height * fit * next - height) / 2);
    const fixed = Math.max(dx, dy) < 0.01;
    find('.crop-hint').hidden = fixed;
    find('.crop-fixed').hidden = !fixed;
    x = clamp(to.x + ((x - from.x) * next) / zoom, -dx, dx);
    y = clamp(to.y + ((y - from.y) * next) / zoom, -dy, dy);
    zoom = next;
    zoomBar.value = Math.round(zoom * 100);
    const label = zoomBar.value + '%';
    zoomBar.setAttribute('aria-valuetext', label);
    find('.crop-value').textContent = label;
    control('out').disabled = zoom <= 1;
    control('in').disabled = zoom >= 5;
    frame ??= requestAnimationFrame(draw);
  }

  function reset() {
    if (busy) return;
    x = y = 0;
    adjust(1);
  }

  function point(e) {
    const box = canvas.getBoundingClientRect();
    return {
      x: ((e.clientX - box.left) / box.width - 0.5) * width,
      y: ((e.clientY - box.top) / box.height - 0.5) * height,
    };
  }

  function gesture() {
    const [a, b] = pointers.values();
    if (!b) return { ...a, distance: 1 };
    return {
      x: (a.x + b.x) / 2,
      y: (a.y + b.y) / 2,
      distance: Math.max(1, Math.hypot(a.x - b.x, a.y - b.y)),
    };
  }
  canvas.onpointerdown = (e) => {
    if (!image || busy || pointers.size === 2 || e.button !== 0) return;
    canvas.setPointerCapture(e.pointerId);
    pointers.set(e.pointerId, point(e));
    stage.classList.add('moving');
  };
  canvas.onpointermove = (e) => {
    if (!pointers.has(e.pointerId)) return;
    const before = gesture();
    pointers.set(e.pointerId, point(e));
    const after = gesture();
    adjust((zoom * after.distance) / before.distance, before, after);
  };
  canvas.onpointerup =
    canvas.onpointercancel =
    canvas.onlostpointercapture =
      (e) => {
        pointers.delete(e.pointerId);
        if (!pointers.size) stage.classList.remove('moving');
      };
  canvas.onkeydown = (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const step = e.shiftKey ? 20 : 3;
    const delta = {
      ArrowRight: [step, 0],
      ArrowLeft: [-step, 0],
      ArrowUp: [0, -step],
      ArrowDown: [0, step],
    }[e.key];
    if (delta) adjust(zoom, undefined, { x: delta[0], y: delta[1] });
    else if (e.key === '+' || e.key === '=') adjust(zoom + 0.1);
    else if (e.key === '-') adjust(zoom - 0.1);
    else if (e.key === 'Home') reset();
    else return;
    e.preventDefault();
  };
  control('reset').onclick = reset;
  control('out').onclick = () => adjust(zoom - 0.1);
  control('in').onclick = () => adjust(zoom + 0.1);
  zoomBar.oninput = () => adjust(zoomBar.valueAsNumber / 100);
  cancel.onclick = () => onCancel();

  save.onclick = async () => {
    if (!image || busy || disposed) return;
    busy = true;
    error.textContent = '';
    save.disabled = cancel.disabled = find('.crop-tools').disabled = true;
    save.querySelector('span').textContent = 'Saving…';
    try {
      if (frame != null) {
        cancelAnimationFrame(frame);
        draw();
      }
      await onSave(encode(ctx, width, height));
      if (!disposed) save.querySelector('span').textContent = 'Saved';
    } catch (err) {
      if (disposed) return;
      busy = false;
      error.textContent = err?.message || 'Couldn’t save the image. Try again.';
      save.disabled = cancel.disabled = find('.crop-tools').disabled = false;
      save.querySelector('span').textContent = 'Save crop';
      save.focus({ preventScroll: true });
    }
  };

  openImage(source)
    .then((loaded) => {
      if (disposed) return loaded.close?.();
      image = loaded;
      checkSize(image.width, image.height);
      fit = Math.max(width / image.width, height / image.height);
      if (!ctx) throw new Error('Image editing is unavailable in this browser.');
      stage.setAttribute('aria-busy', 'false');
      find('[role="status"]').remove();
      reset();
      save.disabled = find('.crop-tools').disabled = false;
    })
    .catch((err) => {
      if (disposed) return;
      stage.hidden = find('.crop-caption').hidden = find('.crop-tools').hidden = save.hidden = true;
      error.textContent = err?.message || invalid;
      cancel.focus({ preventScroll: true });
    });

  return () => {
    disposed = true;
    if (frame != null) cancelAnimationFrame(frame);
    image?.close?.();
    image = null;
    pointers.clear();
    canvas.width = canvas.height = 0;
    panel.remove();
  };
}
