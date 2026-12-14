import { esc as e, icon } from './common.js';
import { heroArt, heroFace, heroAlias, artURL, showOthers } from './art.js';
import { artFor } from './battle.js';

const rolePic = { warden: 0, binder: 1, cantor: 2 };
const picture = (n) => 'art/' + n + '.webp';
const backdropKey = (h) => 'lc.backdrop.' + h.id;
const byHero = (state, id) =>
  [state.me, ...state.party, ...state.others, ...state.roster].find((h) => h.id === id);
const backdrop = (h) => {
  const data = h && localStorage.getItem(backdropKey(h));
  return data?.startsWith('data:image/jpeg;base64,') ? data : '';
};
let displayed = '';
export function applyBackdrop(hero) {
  const key = hero?.id || '';
  if (key === displayed) return;
  displayed = key;
  const image = backdrop(hero);
  document.body.classList.toggle('custom-wall', !!image);
  document.body.style.setProperty('--user-scene', image ? 'url("' + image + '")' : 'none');
}
function localImage(hero, pixels, width, height) {
  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext('2d'),
    img = ctx.createImageData(width, height),
    raw = atob(pixels);
  for (let p = 0, j = 0; p < raw.length; p += 3, j += 4) {
    img.data[j] = raw.charCodeAt(p);
    img.data[j + 1] = raw.charCodeAt(p + 1);
    img.data[j + 2] = raw.charCodeAt(p + 2);
    img.data[j + 3] = 255;
  }
  ctx.putImageData(img, 0, 0);
  try {
    localStorage.setItem(backdropKey(hero), canvas.toDataURL('image/jpeg', 0.82));
  } catch {
    throw Error('This browser does not have enough local space for a background.');
  }
  displayed = '';
  applyBackdrop(hero);
}
function heroPortrait(h) {
  return heroFace(h.id, picture(rolePic[h.role]));
}
function customSlots(state) {
  const h = state.me,
    image = picture(rolePic[h.role]);
  const slots = {
    portrait: ['Portrait', 384, 384, image, 'In the party, on the map and in battle.'],
    full: ['Full portrait', 400, 600, image, 'Shown when someone opens your profile.'],
    banner: ['Profile banner', 768, 256, picture('town'), 'Behind your name on your party profile.'],
    back: ['Card back', 300, 420, 'crest.svg', 'On your profile and at the battle table.'],
    pip: ['Pip', 320, 320, picture(3), 'Your companion portrait in the Forge and on your profile.'],
  };
  for (const c of Object.values(state.economy.cards).sort((a, b) => a.name.localeCompare(b.name))) {
    slots['card.' + c.id] = [
      c.name,
      480,
      320,
      picture(artFor(c)),
      'Shared with your party when you play this card.',
    ];
  }
  for (const [id, r] of Object.entries(state.economy.relics)) {
    slots['relic.' + id] = [r.name, 320, 320, '', 'Shown in the Forge and on your party profile.'];
  }
  slots.wall = ['Background', 960, 540, picture('town'), 'Just for you. Saved in this browser only.'];
  return slots;
}
export function profileSheet(person, state) {
  const h = person,
    own = h.id === state.me.id,
    bg = heroArt(h.id, 'banner', picture('town'));
  const display = heroArt(h.id, 'full', heroPortrait(h));
  const items = [
    ['back', 'Card back'],
    ['pip', 'Pip'],
    ...Object.entries(state.economy.relics).map(([id, r]) => ['relic.' + id, r.name]),
  ].filter(([key]) => heroArt(h.id, key));
  return `<div class="art-profile">
   <div class="art-panorama" style="--panorama:url('${bg}')"><img src="${heroPortrait(h)}" alt="">
   <div><small>Level ${h.level} · ${e(h.role)}</small><h2>${e(h.name)}</h2></div></div>
   <img class="art-character" src="${display}" alt="Portrait of ${e(h.name)}">
   ${items.length ? `<div class="art-trinkets">${items.map(([key, title]) => `<figure><img src="${heroArt(h.id, key)}" alt=""><figcaption>${e(title)}</figcaption></figure>`).join('')}</div>` : ''}
   ${own ? `<button data-studio="portrait" class="btn wide">${icon('image')} Customize artwork</button>` : !showOthers() ? '<p>Shared artwork is hidden in your settings.</p>' : ''}
 </div>`;
}
const sectionOf = (key) => (key.startsWith('card.') ? 'cards' : key.startsWith('relic.') ? 'relics' : 'hero');
const labels = { hero: 'Character', cards: 'Cards', relics: 'Relics' };
function slotPreview(state, key, details) {
  const [name, w, h, fallback] = details,
    me = state.me,
    card = state.economy.cards[key.slice(5)];
  const url = key === 'wall' ? backdrop(me) : heroArt(me.id, key);
  const illustration = key === 'portrait' ? heroFace(me.id, fallback) : url || fallback;
  if (key.startsWith('card.')) {
    const custom = heroAlias(me.id, key);
    return `<figure class="art-card">
   <div><img src="${illustration}" alt=""><b>${card.cost}</b><small>${e(card.type)}</small></div>
   <figcaption><strong>${e(custom || name)}</strong>${custom ? `<small>${e(name)}</small>` : ''}<p>${e(card.text)}</p></figcaption>
  </figure>`;
  }
  return `<div data-kind="${key}" class="art-sample ${key === 'back' && !url ? 'art-original-back' : ''}" style="aspect-ratio:${w}/${h}">${illustration ? `<img src="${illustration}" alt="${e(name)} preview">` : icon(state.economy.relics[key.slice(6)].icon, 60)}</div>`;
}
const confirmAction = (el, warning) => {
  if (el.dataset.sure === 'yes') return true;
  const label = el.textContent;
  el.dataset.sure = 'yes';
  el.textContent = warning;
  setTimeout(() => {
    delete el.dataset.sure;
    el.textContent = label;
  }, 4000);
  return false;
};

export function openStudio({ state, slot, save, refresh, onClose }) {
  if (document.querySelector('#art-studio')) return;
  const slots = customSlots(state);
  const nameDrafts = new Map();
  let key = Object.hasOwn(slots, slot) ? slot : 'portrait';
  let screen = '',
    teardown,
    serial = 0,
    writing = false;
  const dialog = document.createElement('dialog');
  dialog.id = 'art-studio';
  dialog.setAttribute('aria-labelledby', 'studio-heading');
  document.body.append(dialog);
  const get = (s) => dialog.querySelector(s);
  function failure(err) {
    const status = get('.art-notice');
    if (status) {
      status.textContent = err.message;
      status.classList.add('bad');
      status.scrollIntoView({ block: 'nearest' });
    }
  }
  async function write(action) {
    if (writing || !dialog.open) throw Error('The editor is busy. Try again.');
    writing = true;
    dialog.setAttribute('aria-busy', 'true');
    try {
      state = await save(action);
      return state;
    } finally {
      writing = false;
      dialog.removeAttribute('aria-busy');
    }
  }
  function frame(title, html, page = 'edit', message = '') {
    teardown?.();
    teardown = null;
    serial++;
    screen = page;
    dialog.dataset.page = page;
    dialog.innerHTML = `<div class="art-top"><div><div class="kicker">${e(state.me.name)} · Artwork</div><h2 id="studio-heading">${e(title)}</h2></div>
   <button data-exit class="circle" title="Close" aria-label="Close artwork">${icon('close')}</button></div>
   <div class="art-notice" role="status">${e(message)}</div>
   ${html}`;
    if (!dialog.open) dialog.showModal();
    dialog.scrollTop = 0;
  }
  function edit(message = '') {
    const policy = state.artPolicy,
      details = slots[key],
      [name, w, h, , info] = details,
      section = sectionOf(key);
    const personal = key === 'wall',
      card = key.startsWith('card.'),
      alias = state.me.aliases?.[key] || '';
    const active = personal ? backdrop(state.me) : heroArt(state.me.id, key) || alias;
    const enabled = personal || policy.enabled;
    const choices = Object.keys(slots).filter((k) => section === sectionOf(k));
    frame(
      'Customize artwork',
      `
    <div class="art-tabs">${Object.entries(labels)
      .map(([id, label]) => `<button data-section="${id}" aria-pressed="${section === id}">${label}</button>`)
      .join('')}</div>
    <div class="art-area">
    <div class="art-display">${slotPreview(state, key, details)}</div>
    <div class="art-config">
    <label class="kicker" for="art-slot">Editing</label>
    <select id="art-slot" aria-label="Artwork slot">${choices.map((k) => `<option value="${k}" ${key === k ? 'selected' : ''}>${e(slots[k][0])}${state.me.art[k] || state.me.aliases[k] ? ' · Custom' : ''}</option>`).join('')}</select>
    <p>${info}</p>
    ${
      card
        ? `<form id="art-name"><label for="art-alias">Card name <small>Optional</small></label>
     <div><input id="art-alias" placeholder="${e(name)}" value="${e(nameDrafts.get(key) ?? alias)}" maxlength="24" autocomplete="off"><button type="submit" class="btn">Save name</button></div>
    </form>`
        : ''
    }
    ${
      enabled
        ? `<button class="art-drop" aria-label="Upload image" data-upload>${icon('image', 23)}<strong>Upload image</strong>
       <small>Drop or choose a JPG, PNG or WebP<br>Up to 16 MiB · Cropped to ${w} × ${h}</small></button>
       <input type="file" accept="image/jpeg,image/png,image/webp" hidden id="art-file">`
        : '<p class="art-paused">The host has paused uploads.</p>'
    }
     <div class="art-actions"><button class="btn" data-library>${icon('cards', 16)} Saved art</button>
     <button data-default class="btn quiet" ${active ? '' : 'disabled'}>Restore default</button></div>
    </div></div>
    <div class="art-bottom"><small>${policy.used} / ${policy.limit} pictures stored for this hero</small>
      <button data-portable>Import / export</button>
      ${state.host ? '<button data-admin>Host controls</button>' : ''}
    </div>`,
      'edit',
      message,
    );
  }
  const backBtn = '<button class="btn quiet art-back" data-back>← Back to artwork</button>';
  function library(message = '') {
    const items = state.artLibrary;
    frame(
      'Saved art',
      `${backBtn}<p>Select a picture to crop for <strong>${e(slots[key][0])}</strong>. You can reuse pictures from your other heroes on this host.</p>
     <div class="art-gallery">${
       items
         .map((item, n) => {
           const self = item.heroId === state.me.id;
           const used = self && Object.values(state.me.art).includes(item.id);
           return `<article><button data-reuse="${n}" ${state.artPolicy.enabled || key === 'wall' ? '' : 'disabled'}><img loading="lazy" src="${artURL(item.id)}" alt="">
        <b>${e(byHero(state, item.heroId)?.name)}</b><small>${e(slots[item.slot]?.[0] || 'Artwork')}</small></button>
        ${used ? '<small>In use</small>' : self ? `<button data-remove="${n}">Delete</button>` : ''}</article>`;
         })
         .join('') || '<p>Save your first crop to start a collection.</p>'
     }</div>`,
      'library',
      message,
    );
  }
  function moderationRows(view) {
    let rows = '';
    for (const [hid, data] of Object.entries(view.artModeration)) {
      const player = byHero(view, hid);
      for (const slot of new Set([...Object.keys(data.art), ...Object.keys(data.aliases)])) {
        const url = artURL(data.art[slot]);
        rows += `<div class="art-review">${url && (showOthers() || hid === state.me.id) ? `<img loading="lazy" src="${url}" alt="">` : icon('image', 24)}
      <div><strong>${e(player?.name)}</strong><small>${e(slots[slot]?.[0] || slot)} ${e(data.aliases[slot] || '')}</small></div>
      <button class="btn" data-target-hero="${e(hid)}" data-clear="${e(slot)}">Remove</button></div>`;
      }
    }
    return rows || '<small>No custom art or names in this world yet.</small>';
  }
  function moderate(message = '') {
    if (!state.host) return;
    const p = state.artPolicy;
    let rows = moderationRows(state);
    frame(
      'Host controls',
      `${backBtn}
    <form id="art-policy">
     <label>Allow uploads in ${e(state.lore.title)}<input id="art-allowed" type="checkbox" ${p.enabled ? 'checked' : ''}></label>
     <label>Saved pictures per hero<input id="art-limit" type="number" required min="1" max="100" value="${p.limit}"></label>
     <button class="btn primary">Save settings</button>
    </form>
    <h3>Shared artwork</h3>
    <p>Removing a picture or name restores the default. The player keeps their saved copy. Only the host can review all custom cards here.</p>
    <div data-review-list>${rows}</div>
    <small data-sync role="status"></small>`,
      'admin',
      message,
    );
    // Refresh just the list. Leave unsaved quota and policy edits alone.
    const token = serial;
    let checking = false;
    async function check() {
      if (checking || writing || document.hidden || !dialog.open) return;
      checking = true;
      try {
        const latest = await refresh();
        if (token !== serial || !dialog.open || writing) return;
        if (latest.me?.id !== state.me.id || !latest.host) {
          dialog.close();
          return;
        }
        const next = moderationRows(latest);
        if (next !== rows) {
          rows = next;
          get('[data-review-list]').innerHTML = rows;
        }
        get('[data-sync]').textContent = '';
      } catch {
        if (token === serial && dialog.open)
          get('[data-sync]').textContent = 'Could not refresh the list. Retrying…';
      } finally {
        checking = false;
      }
    }
    check();
    const timer = setInterval(check, 2000);
    teardown = () => clearInterval(timer);
  }
  async function crop(source) {
    const [name, width, height] = slots[key],
      alias = nameDrafts.get(key);
    const cancel = screen === 'library' ? () => library() : () => edit();
    frame('Crop · ' + name, '<div class="art-crop"></div>', 'crop');
    const token = serial;
    const { mountCrop } = await import('./crop.js');
    if (token !== serial || !dialog.open) return;
    teardown = mountCrop(get('.art-crop'), {
      source,
      width,
      height,
      onCancel: cancel,
      onSave: async (pixels) => {
        if (key === 'wall') localImage(state.me, pixels, width, height);
        else await write({ op: 'upload', slot: key, pixels, ...(alias !== undefined ? { alias } : {}) });
        nameDrafts.delete(key);
        if (dialog.open)
          edit(key === 'wall' ? 'Background saved to this browser.' : 'Artwork saved for ' + name + '.');
      },
    });
  }
  async function portable() {
    frame('Appearance packs', `<div class="art-portable"></div>`, 'portable');
    const token = serial;
    const { mountPortable } = await import('./portable.js');
    if (token !== serial || !dialog.open) return;
    teardown = mountPortable(get('.art-portable'), {
      state,
      save: write,
      done: () => {
        nameDrafts.clear();
        edit();
      },
    });
  }
  dialog.addEventListener('cancel', (ev) => {
    if (writing) ev.preventDefault();
  });
  dialog.addEventListener(
    'close',
    () => {
      serial++;
      teardown?.();
      dialog.remove();
      onClose();
    },
    { once: true },
  );
  dialog.addEventListener('input', (ev) => {
    if (ev.target.id === 'art-alias') nameDrafts.set(key, ev.target.value);
  });
  dialog.addEventListener('change', (ev) => {
    if (ev.target.id === 'art-slot') {
      key = ev.target.value;
      edit();
      get('#art-slot').focus();
    }
    if (ev.target.id === 'art-file' && ev.target.files[0]) crop(ev.target.files[0]).catch(failure);
  });
  dialog.addEventListener('dragover', (ev) => {
    if (get('#art-file')) {
      ev.preventDefault();
      if (ev.dataTransfer) ev.dataTransfer.dropEffect = 'copy';
    }
  });
  dialog.addEventListener('drop', (ev) => {
    ev.preventDefault();
    const file = ev.dataTransfer.files[0];
    if (file && get('#art-file') && !writing) crop(file).catch(failure);
  });
  dialog.addEventListener('submit', async (ev) => {
    if (!['art-policy', 'art-name'].includes(ev.target.id)) return;
    ev.preventDefault();
    try {
      if (ev.target.id === 'art-policy') {
        await write({
          op: 'policy',
          enabled: get('#art-allowed').checked,
          limit: Number(get('#art-limit').value),
        });
        moderate('Settings saved.');
      } else {
        await write({ op: 'alias', slot: key, alias: get('#art-alias').value });
        nameDrafts.delete(key);
        edit('Card name saved.');
      }
    } catch (err) {
      failure(err);
    }
  });
  dialog.addEventListener('click', async (ev) => {
    const button = ev.target.closest('button');
    if (!button || button.disabled || writing || button.closest('.art-portable, .art-crop')) return;
    const d = button.dataset;
    try {
      if ('exit' in d) dialog.close();
      else if (d.section) {
        key = Object.keys(slots).find((k) => sectionOf(k) === d.section);
        edit();
      } else if ('back' in d) edit();
      else if ('library' in d) library();
      else if ('portable' in d) await portable();
      else if ('admin' in d) moderate();
      else if ('upload' in d) get('#art-file').click();
      else if ('reuse' in d) await crop(artURL(state.artLibrary[d.reuse].id));
      else if ('default' in d) {
        if (key === 'wall') {
          localStorage.removeItem(backdropKey(state.me));
          displayed = '';
          applyBackdrop(state.me);
        } else await write({ op: 'reset', slot: key });
        nameDrafts.delete(key);
        edit('Original appearance restored.');
      } else if ('remove' in d && confirmAction(button, 'Delete now?')) {
        await write({ op: 'delete', id: state.artLibrary[d.remove].id });
        library('Picture deleted.');
      } else if ('clear' in d && confirmAction(button, 'Remove now?')) {
        await write({ op: 'moderate', target: d.targetHero, slot: d.clear });
        moderate('Original appearance restored.');
      }
    } catch (err) {
      failure(err);
    }
  });
  if (slot === 'moderate' && state.host) moderate();
  else edit();
}
