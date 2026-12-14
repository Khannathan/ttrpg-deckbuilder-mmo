// The server sends every price, scaled card description and upgrade preview.
import { esc, icon } from './common.js';
import { artFor } from './battle.js';
import { heroAlias, heroArt } from './art.js';

let selection = {};
let recipe;
let gatherTimer;
const glyph = (name, n) => icon(name, n || 16);
const button = (move, label, data = {}, enabled = true, variant = '') =>
  `<button type="button" class="btn ${variant}" data-equip="${esc(JSON.stringify({ op: 'manage', move, ...data }))}"${enabled ? '' : ' disabled'}>${label}</button>`;
const count = (ids) => {
  const entries = new Map();
  for (const id of ids) entries.set(id, (entries.get(id) || 0) + 1);
  return entries;
};

const cardSlot = (card) => 'card.' + card.id;
const defaultCardArt = (card) => 'art/' + artFor(card) + '.webp';
const cardArt = (h, card) => heroArt(h.id, cardSlot(card), defaultCardArt(card));

// Keep the rules name readable even when two patterns share a nickname.
function cardLabel(h, card, rank = false) {
  const alias = heroAlias(h.id, cardSlot(card));
  const name = esc(card.name) + (rank && card.rank ? ' +' + card.rank : '');
  return alias ? `<bdi>${esc(alias)}</bdi><small class="eg-pattern-name">${name}</small>` : name;
}

function cardText(h, card) {
  const alias = heroAlias(h.id, cardSlot(card));
  return alias ? `${card.name} (${alias})` : card.name;
}

function customize(slot, name, label = '') {
  const hint = esc(label ? label + ' — ' + name : 'Customize ' + name);
  return `<button type="button" class="eg-customize" data-studio="${esc(slot)}" aria-label="${hint}" title="${hint}">
    ${glyph('image', 17)}${esc(label)}</button>`;
}

function relicImage(h, id, fallback = '') {
  const url = heroArt(h.id, 'relic.' + id);
  return url ? `<img class="eg-relic-art" src="${esc(url)}" alt="">` : fallback;
}

function heading({ me: h, economy: e }, tab) {
  const titles = { deck: 'Your deck', forge: 'The forge', rewards: 'Card rewards' };
  const captions = {
    deck: `${new Set(h.collection).size} patterns · ${h.collection.length} cards`,
    forge: `${h.relics.length} / ${Object.keys(e.relics).length} relics owned`,
    rewards: 'Personal spoils',
  };
  return `<div class="eg-heading">
    <div><div class="kicker">${captions[tab]}</div><h2>${titles[tab]}</h2></div>
    <div class="eg-links">
      ${tab === 'deck' ? '<button class="btn" data-tab="forge">Forge</button>' : '<button class="btn" data-tab="deck">Edit deck</button>'}
      ${tab !== 'rewards' && h.offers.length ? `<button class="btn primary" data-tab="rewards">${glyph('cards')} Rewards (${h.offers.length})</button>` : ''}
    </div>
  </div>`;
}

function showCard(h, c) {
  const custom = heroArt(h.id, cardSlot(c));
  return `<div class="eg-face">
    <div class="eg-art${custom ? ' eg-painted' : ''}" style="background-image:url('${esc(custom || defaultCardArt(c))}')">
      <b class="eg-cost" title="Action cost">${c.cost}</b>
      <span>${glyph(c.icon || 'spark')} ${esc(c.type)}</span>
    </div>
    <h3>${cardLabel(h, c, true)}</h3><p>${esc(c.text)}</p>
  </div>`;
}

// Without replacement: a copy already in the draw cannot be drawn again.
function openingChance(total, copies, hand) {
  let miss = 1;
  for (let i = 0; i < hand; i++) miss *= (total - copies - i) / (total - i);
  return Math.round(100 * (1 - miss));
}

function drawPreview(h, e, id, swapping) {
  const relic = e.relics[h.relic];
  const hand = h.relic === 'lamp' ? 6 : 5;
  const owned = h.deck.filter((cid) => cid === id).length;
  const current = openingChance(h.deck.length, owned, hand);
  const projected = openingChance(h.deck.length, owned + (selection.focus === 'active' ? -1 : 1), hand);
  return `<div class="eg-probability">
    <div class="kicker">Opening hand · ${hand} cards</div>
    <div class="eg-pair"><span>${cardLabel(h, e.cards[id])}</span>
      <strong>${current}%${swapping ? ' ' + glyph('arrow') + ' ' + projected + '%' : ''}</strong>
    </div>
    <p class="eg-note">Chance of drawing at least one copy${swapping ? ', before and after the swap' : ''}.</p>
    ${relic ? `<div class="eg-bonus">${relicImage(h, h.relic, glyph(relic.icon))} ${esc(relic.name)}<p class="eg-note">${esc(relic.text)}</p></div>` : ''}
  </div>`;
}

function listCards(h, e, entries, section) {
  const inHand = section === 'active';
  const sum = entries.reduce((n, pair) => n + pair[1], 0);
  const labels = inHand ? ['Active deck', 'in play'] : ['Reserve', 'spare'];
  return `<div class="eg-folio eg-${section}">
    <div class="eg-pair"><h3>${labels[0]}</h3><span class="eg-note">${sum} ${labels[1]}</span></div>
    <div class="eg-rows">${
      entries
        .map(([id, n]) => {
          const c = e.cards[id];
          return `<button type="button" data-eg-select="${section}" data-id="${esc(id)}" class="eg-row"
                    title="${esc(c.text)}" aria-pressed="${selection[section] === id}">
        <span class="eg-thumb" style="background-image:url('${esc(cardArt(h, c))}')"></span>
        <b>${cardLabel(h, c, true)}</b>
        <span class="eg-copies">×${n}</span><span class="eg-pip" title="Actions">${c.cost}</span>
      </button>`;
        })
        .join('') || '<p class="eg-note">Complete a contract or hunt to earn reserve cards.</p>'
    }</div>
  </div>`;
}

function editor({ me: h, economy: e }) {
  const active = count(h.deck);
  const reserve = [...count(h.collection)]
    .map(([id, n]) => [id, n - (active.get(id) || 0)])
    .filter(([, n]) => n > 0);
  if (h.id !== selection.hero) selection = { hero: h.id, focus: 'active' };
  if (!active.has(selection.active)) selection.active = h.deck[0];
  if (!reserve.some(([id]) => id === selection.reserve)) selection.reserve = null;
  if (!selection.reserve) selection.focus = 'active';
  const id = selection[selection.focus],
    current = e.cards[id],
    upgrade = current.upgrade;
  const ready = upgrade && h.gold >= upgrade.gold && h.ore >= upgrade.ore;
  const selected = selection.reserve && selection.reserve !== selection.active;
  const swap = selected
    ? button(
        'swap',
        glyph('arrow') + ' Swap one copy',
        { card: selection.reserve, out: selection.active },
        true,
        'primary',
      )
    : '';
  return `<div class="eg-columns">
    ${listCards(h, e, [...active], 'active')}
    <div class="eg-inspector">
      ${showCard(h, current)}
      <div class="eg-details">
      ${customize(cardSlot(current), current.name, 'Customize card')}
      ${
        upgrade
          ? `<div class="eg-upgrade">
        <span class="kicker">Temper to +${current.rank + 1}</span>
        <p>${esc(upgrade.text)}</p>
        ${button(
          'upgrade',
          'Upgrade all copies · ' + glyph('coin') + upgrade.gold + ' ' + glyph('gem') + upgrade.ore,
          { card: id, rank: current.rank },
          ready,
        )}
      </div>`
          : '<p class="eg-cap">Fully tempered</p>'
      }
      </div>
    </div>
    <div class="eg-choices">
      ${listCards(h, e, reserve, 'reserve')}
      <div class="eg-exchange">${
        selected
          ? `<div class="eg-route"><span>${cardLabel(h, e.cards[selection.active])}</span> ${glyph('arrow')} <b>${cardLabel(h, e.cards[selection.reserve])}</b></div>${swap}`
          : `<div class="eg-note">${glyph('cards')} Choose an active card and a different reserve card to exchange them. The number at right is its action cost.</div>`
      }
      </div>
      ${drawPreview(h, e, id, selected)}
    </div>
  </div>`;
}

function loadouts({ me: h, economy: e }) {
  return `<div class="eg-loadouts">${['1', '2', '3']
    .map((slot) => {
      const saved = h.loadouts[slot];
      const label = saved ? (saved.relic ? e.relics[saved.relic].name : 'No relic') : 'Empty slot';
      const same = saved && saved.relic === h.relic && saved.deck.join() === h.deck.join();
      const detail = saved
        ? [...count(saved.deck)].map(([cid, qty]) => qty + '× ' + cardText(h, e.cards[cid])).join(' · ')
        : '';
      return `<div title="${esc(detail)}"><span class="eg-slot">${slot}</span>
      <span class="eg-note">${saved?.relic ? relicImage(h, saved.relic) : ''}${esc(label)}</span>
      ${saved ? button('load', same ? 'Active' : 'Load', { slot }, !same) : ''}
      ${button('save', saved ? 'Replace' : 'Save build', { slot }, !same, 'quiet')}
    </div>`;
    })
    .join('')}</div>`;
}

function cardPress(h, e) {
  const pool = Object.values(e.cards)
    .filter((c) => c.craft)
    .sort((a, b) => a.craft.copies - b.craft.copies || a.name.localeCompare(b.name));
  if (!pool.length) return '<p class="eg-note">You own all copies available to your calling.</p>';
  const chosen = pool.find((c) => c.id === recipe) || pool[0];
  const { gold, ore, copies } = chosen.craft;
  return `<label class="kicker" for="eg-pattern">Card press · ${copies} owned</label>
    <select id="eg-pattern">${pool
      .map(
        (c) => `<option value="${esc(c.id)}" ${c.id === chosen.id ? 'selected' : ''}>
      ${esc(cardText(h, c))}${c.craft.copies ? ' · ' + c.craft.copies + ' owned' : ' · New'}</option>`,
      )
      .join('')}</select>
    <div class="eg-recipe">
      <img src="${esc(cardArt(h, chosen))}" alt="">
      <p>${chosen.cost} AP · ${esc(chosen.text)}</p>
      ${customize(cardSlot(chosen), chosen.name)}
    </div>
    ${button(
      'craft',
      'Craft a copy · ' + glyph('coin') + gold + ' ' + glyph('gem') + ore,
      { card: chosen.id, copies },
      h.gold >= gold && h.ore >= ore,
    )}`;
}

function forge({ me: h, economy: e, lore, outcome }) {
  const mine = h.location === 'mine' || h.location === 'quarry';
  return `<div class="eg-workshop">
    <div class="eg-relics"><div class="eg-intro">
      <h3>Relic collection</h3>
      <p class="eg-note">Wear one at a time. Win a relic at its source or spend ${e.commission} maker’s marks to forge your choice. Extra copies yield 3 ore and 1 mark.</p>
    </div>
    ${Object.entries(e.relics)
      .map(([id, r]) => {
        const owned = h.relics.includes(id),
          worn = h.relic === id;
        return `<article class="eg-relic ${worn ? 'eg-worn' : ''}">
        <div class="eg-relic-title"><span>${relicImage(h, id, glyph(r.icon, 22))}</span>
          <div><div class="kicker">${worn ? 'Equipped' : esc(lore[r.site])}</div><h4>${esc(r.name)}</h4></div>
          ${customize('relic.' + id, r.name)}
        </div>
        <p>${esc(r.text)}</p>
        ${
          owned
            ? button(
                'equip',
                worn ? 'Unequip' : 'Equip',
                { relic: worn ? '' : id },
                true,
                worn ? 'quiet' : 'primary',
              )
            : button(
                'commission',
                glyph('star') + ' Forge · ' + e.commission + ' marks',
                { relic: id },
                h.marks >= e.commission,
              )
        }
      </article>`;
      })
      .join('')}
    </div>
    <div class="eg-supply">
      <article><div class="eg-banner" style="background-image:url('art/quarry.webp')"></div>
        <div class="eg-block"><div class="kicker">Mining · Rank ${h.mining} / 10</div>
          <h3>Work the seam</h3>
          <p>${mine ? (outcome === 'rescue' && h.location === 'mine' ? 'The rescued crew grants 2 extra ore here.' : 'Extract ore every 20 seconds.') : `Travel to ${esc(lore.quarry)} or ${esc(lore.mine)} to gather ore.`} Temper cards in your deck with gold and ore.</p>
          ${h.mining < 10 ? `<span class="eg-note">${4 - (h.gathers % 4)} digs to the next rank</span>` : ''}
          ${mine ? button('gather', glyph('pick') + ` <span data-dig>${e.gather_in ? 'Ready in ' + e.gather_in + 's' : 'Gather ore'}</span>`, {}, !e.gather_in, 'primary') : ''}
        </div>
      </article>
      <article class="eg-block" data-press>${cardPress(h, e)}</article>
      <article><div class="eg-block">
        <div class="eg-pip-head"><img alt="" src="${esc(heroArt(h.id, 'pip', 'art/3.webp'))}">
          <div><div class="kicker">${h.companion ? 'In party' : h.hired ? 'In camp' : 'Companion'}</div>
          <h3>Pip, the miner</h3></div>${customize('pip', 'Pip')}</div>
        <p>Pip strikes for 4 damage every second round. Pay once, then bring Pip along or leave him at camp for free.</p>
        ${button(
          'companion',
          h.companion
            ? 'Leave in camp'
            : h.hired
              ? 'Bring Pip'
              : glyph('coin') + ' Recruit · ' + e.pip_cost + ' gold',
          {},
          h.hired || h.gold >= e.pip_cost,
          h.companion ? 'quiet' : 'primary',
        )}
      </div></article>
    </div>
  </div>`;
}

function rewards({ me: h, economy: e, lore }) {
  if (!h.offers.length)
    return `<div class="eg-clear">
    ${glyph('check', 34)}<h3>All rewards claimed</h3>
    <p>New cards are in your reserve. Swap them into the active deck before your next hunt.</p>
    <button class="btn primary" data-tab="deck">Open deck ${glyph('arrow')}</button>
  </div>`;
  const offer = h.offers[0];
  return `<div class="eg-rewards">
    <div class="kicker">${esc(lore[offer.site])} · Tier ${offer.tier} · ${h.offers.length} waiting</div>
    <h3>Choose one for your reserve</h3>
    <div class="eg-drafts">
      ${offer.cards
        .map((id) => {
          const card = e.cards[id],
            copies = h.collection.filter((c) => c === id).length;
          return `<article>
          ${showCard(h, card)}
          <div class="eg-pair"><span class="kicker">${card.role === 'any' ? 'Universal' : esc(card.role)}</span>
          <span class="eg-note">${copies ? copies + ' owned' : 'New pattern'}</span></div>
          ${button('choose', copies >= e.copy_limit ? 'All copies owned' : 'Take ' + esc(card.name), { offer: offer.id, card: id }, copies < e.copy_limit, 'primary')}
        </article>`;
        })
        .join('')}
    </div>
    ${button('choose', 'Pass for 10 gold and 2 ore', { offer: offer.id, card: 'salvage' })}
  </div>`;
}

export function gear(state, send, tab) {
  const body =
    tab === 'deck'
      ? `<div data-editor>${editor(state)}</div><h3 class="eg-save-title">Saved decks &amp; relics</h3>${loadouts(state)}`
      : tab === 'forge'
        ? forge(state)
        : rewards(state);
  return `<section class="eg-gear">${heading(state, tab)}${body}</section>`;
}

export function bindGear(state, send, tab) {
  const root = document.querySelector('.eg-gear');
  if (!root) return;
  clearInterval(gatherTimer);
  // Studio saves rebuild the page. Keep the edited pattern in sight without
  // scrolling the whole page back to the top of the deck.
  for (const row of root.querySelectorAll('.eg-row[aria-pressed="true"]')) {
    const list = row.parentElement;
    const overflow = row.getBoundingClientRect().bottom - list.getBoundingClientRect().bottom;
    if (overflow > 0) list.scrollTop += overflow;
  }
  root.onchange = (event) => {
    if (event.target.id !== 'eg-pattern') return;
    recipe = event.target.value;
    root.querySelector('[data-press]').innerHTML = cardPress(state.me, state.economy);
    root.querySelector('#eg-pattern').focus({ preventScroll: true });
  };
  const timer = root.querySelector('[data-dig]');
  if (timer && state.economy.gather_in) {
    const ready = Date.now() + 1000 * state.economy.gather_in;
    gatherTimer = setInterval(() => {
      const secs = Math.ceil((ready - Date.now()) / 1000);
      if (!timer.isConnected || secs <= 0) {
        clearInterval(gatherTimer);
        timer.closest('button').disabled = false;
        timer.textContent = 'Gather ore';
      } else timer.textContent = 'Ready in ' + secs + 's';
    }, 250);
  }
  root.onclick = (event) => {
    const target = event.target.closest('button');
    if (!target || target.disabled) return;
    if (target.dataset.egSelect) {
      const column = target.dataset.egSelect;
      selection[column] = target.dataset.id;
      selection.focus = column;
      const scroll = [...root.querySelectorAll('.eg-rows')].map((el) => el.scrollTop);
      root.querySelector('[data-editor]').innerHTML = editor(state);
      root.querySelectorAll('.eg-rows').forEach((el, index) => (el.scrollTop = scroll[index]));
      root.querySelector('.eg-' + column + ' [aria-pressed="true"]')?.focus({ preventScroll: true });
    } else if (target.dataset.equip) {
      const action = JSON.parse(target.dataset.equip);
      if (action.move === 'swap') selection = { hero: state.me.id, active: action.card, focus: 'active' };
      if (action.move === 'load') selection = {};
      if (
        action.move === 'save' &&
        state.me.loadouts[action.slot] &&
        !confirm('Replace saved build ' + action.slot + '?')
      )
        return;
      send(action);
    }
  };
}
