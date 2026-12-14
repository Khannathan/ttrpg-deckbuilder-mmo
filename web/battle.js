import { scenery } from './living.js';
// Combat presentation only. The host supplies legal targets, card text and enemy plans.
import { esc, icon } from './common.js';
import { heroAlias, heroArt, heroFace } from './art.js';

const portraits = {
  warden: 0,
  binder: 1,
  cantor: 2,
  add: 3,
  winch: 9,
  bell: 7,
  boss: 12,
  quarry: 13,
  road: 14,
  ada: 15,
  witness: 15,
};
const illustrations = {
  strike: 4,
  brace: 5,
  rope: 9,
  interpose: 0,
  hush: 7,
  quick: 8,
  backlash: 12,
  ram: 8,
  watch: 3,
  tether: 6,
  siphon: 10,
  transfer: 1,
  echo: 11,
  verse: 2,
  refrain: 7,
  leech: 10,
  flash: 9,
  break: 8,
  ember: 4,
  bastion: 0,
  wall: 5,
  reprisal: 4,
  pyre: 10,
  rite: 6,
  unravel: 1,
  finale: 2,
  chord: 11,
  choir: 15,
};
function faceFor(u) {
  const fallback = `art/${u.id === 'returned' ? 15 : (portraits[u.role] ?? portraits[u.kind] ?? 3)}.webp`;
  return u.kind === 'hero' ? heroFace(u.id, fallback) : fallback;
}
export function artFor(c) {
  return illustrations[c.id] ?? { Attack: 4, Guard: 5, Arcane: 6 }[c.type] ?? 11;
}

function aliasFor(hero, card) {
  const alias = heroAlias(hero, 'card.' + card.id);
  return alias === card.name ? '' : alias;
}

function cardName(hero, card) {
  const alias = aliasFor(hero, card);
  return alias ? `${alias} (${card.name})` : card.name;
}

// Build reveals exclusively from the host's resolved plays. A hero's other
// cards, hand size and draw order are never part of the shared display.
function recentPlays(plays) {
  return [...(plays || [])].reverse().map((p) => {
    const card = { id: p.cardId, name: p.name };
    const alias = aliasFor(p.heroId, card);
    const art = heroArt(p.heroId, 'card.' + p.cardId);
    return {
      ...p,
      alias,
      custom: !!(alias || art),
      image: art || `art/${artFor(card)}.webp`,
    };
  });
}

function playEntry(p) {
  const image = `<img src="${esc(p.image)}" alt="">`;
  const entry = `<span class="bt-play-entry">
    ${image}
    <span>
      <small>Round ${esc(p.round)} · ${esc(p.cost)} AP</small>
      <strong>${esc(p.alias || p.name)}${p.alias ? ` <span>· ${esc(p.name)}</span>` : ''}</strong>
      <span class="bt-play-path">${esc(p.who)} ${icon('arrow', 13)} ${esc(p.target)}</span>
      <span>${esc(p.text)}</span>
    </span>
  </span>`;
  if (!p.custom) return entry;
  return `<details class="bt-inspect-play" data-play="${esc(p.seq)}">
    <summary title="Inspect card art">${entry}${icon('plus', 14)}${icon('minus', 14)}</summary>
    <img src="${esc(p.image)}" alt="${esc(p.alias || p.name)} artwork">
  </details>`;
}

// Results may also be a legacy save. Keep them compact, showing each
// player's individual design at most once for a given card.
export function playedCards(plays) {
  const designs = new Map();
  for (const p of recentPlays(plays)) {
    const key = p.heroId + ':' + p.cardId;
    if (p.custom && !designs.has(key)) designs.set(key, p);
    if (designs.size === 2) break;
  }
  if (!designs.size) return '';
  return `<section class="bt-play-gallery" aria-label="Custom cards played">${[...designs.values()].map(playEntry).join('')}</section>`;
}

function latestPlay(p) {
  if (!p) return '';
  const back = heroArt(p.heroId, 'back');
  return `<button type="button" class="bt-latest" data-b-command="plays" data-seq="${esc(p.seq)}" title="View recent plays">
    <span class="bt-play-thumb">
      ${back ? `<img class="bt-card-back" alt="" src="${esc(back)}">` : ''}
      <img src="${esc(p.image)}" alt="">
    </span>
    <span class="bt-preview">
      <strong>${esc(p.alias || p.name)}${p.alias ? ` <small>· ${esc(p.name)}</small>` : ''}</strong>
      <span>${esc(p.who)} ${icon('arrow', 12)} ${esc(p.target)}</span>
    </span>
    <span class="bt-history">Recent plays</span>${icon('chevron', 15)}
  </button>`;
}

const percent = (unit) => Math.max(0, Math.min(100, (100 * unit.hp) / unit.max_hp));
const field = (b) => [...b.enemies, ...b.allies];
const positions = new Map();
let previous;
let controls;
let orderDraft;
let playDraft;
let revealed;
const turnKey = (b) => JSON.stringify([b.id, b.me.id, b.round, b.hand.map((c) => c.id)]);

function fighter(b, u, friendly) {
  const self = u.id === b.me.id;
  const old = positions.get(u.id);
  const healthChange = old ? u.hp - old.hp : 0;
  const blockChange = old ? u.guard - old.guard : 0;
  const delta = healthChange || blockChange;
  const flash = delta
    ? `<span class="bt-delta ${delta < 0 ? 'bt-red' : 'bt-mint'}">
    ${delta > 0 ? '+' : ''}${delta} ${healthChange ? 'HP' : 'Guard'}</span>`
    : '';
  const badge =
    friendly && u.hp > 0 && u.incoming
      ? `<span class="bt-threat ${u.danger ? 'bt-red' : 'bt-mint'} ${u.danger >= u.hp ? 'bt-lethal' : ''}" title="Incoming damage after Guard">
        ${icon(u.danger >= u.hp ? 'skull' : u.danger ? 'sword' : 'shield', 14)} ${u.danger ? '−' + u.danger + ' HP' : 'Blocked'}</span>`
      : '';
  const status = !friendly
    ? ''
    : u.hp <= 0
      ? 'Down'
      : u.kind !== 'hero'
        ? 'Ally'
        : u.done
          ? 'Ready'
          : self
            ? 'You'
            : u.ap + ' AP';
  const target = b.allies.find((a) => a.id === u.target);
  const intent = u.intent || '';
  const targetText =
    target && !intent.toLowerCase().includes(target.name.toLowerCase()) ? ' → ' + target.name : '';
  const alert = friendly
    ? ''
    : `<span class="bt-intent ${u.damage > 0 ? 'bt-danger' : ''}">
    ${icon(u.damage > 0 ? 'sword' : u.kind === 'bell' ? 'bell' : 'eye', 15)}
    <span>${esc(intent + targetText || 'Waiting')}</span></span>`;
  const tags = u.tags.map((tag) => `<span class="bt-tag">${esc(tag)}</span>`).join('');
  return `<button type="button" class="bt-unit ${self ? 'bt-you' : ''} ${u.hp <= 0 ? 'bt-fallen' : ''}"
      data-b-unit="${esc(u.id)}" title="Inspect ${esc(u.name)}">
      ${alert}
      <span class="bt-plaque">
        <span class="bt-face" style="background-image:url('${esc(faceFor(u))}')"></span>
        <span class="bt-line">
          <span class="bt-name">${esc(u.name)}</span>
          <span class="bt-stats">
            ${icon('heart', 12)} <span><b>${u.hp}</b> / ${u.max_hp}</span>
            ${u.guard ? `<span class="bt-guard">${icon('shield', 13)}${u.guard}</span>` : ''}
          </span>
          <span class="bt-hp"><i style="width:${percent(u)}%"></i></span>
          ${friendly ? `<span class="bt-role">${status} ${badge}</span>` : ''}
        </span>
        ${flash}
        <span class="bt-target-key"></span>
      </span>
      ${tags ? `<span class="bt-tags">${tags}</span>` : ''}
    </button>`;
}

function handCard(hero, c, n) {
  const canPlay = c.playable && c.targets.length;
  const note = canPlay ? (c.targets.length > 1 ? 'Choose a target' : 'Play card') : c.reason || 'Unavailable';
  const type = c.type.toLowerCase();
  const art = heroArt(hero, 'card.' + c.id);
  const alias = aliasFor(hero, c);
  const center = art ? 50 : [0, 1, 2, 3, 12, 15].includes(artFor(c)) ? 21 : 39;
  return `<button type="button" class="bt-card bt-${esc(type)}" data-b-card="${c.index}"
    draggable="${!!canPlay}" aria-disabled="${!canPlay}" title="${esc(note)}"
    aria-label="${esc(cardName(hero, c) + ', ' + c.cost + ' AP. ' + c.text + ' ' + note)}">
    <span class="bt-paper">
      <span class="bt-picture" style="background-image:url('${esc(art || `art/${artFor(c)}.webp`)}');background-position:center ${center}%">
        <span class="bt-cost">${c.cost}</span>
        <kbd>${n + 1}</kbd>
        <span class="bt-sigil">${icon(c.icon || 'star', 13)} ${esc(c.type)}</span>
      </span>
      <span class="bt-description">
        <span class="bt-title">${esc(alias || c.name)}${c.upgrade ? ` <sup>+${c.upgrade}</sup>` : ''}</span>
        ${alias ? `<span class="bt-original">${esc(c.name)}</span>` : ''}
        <span class="bt-effect">${esc(c.text)}</span>
        <span class="bt-ornament" aria-hidden="true">${icon('spark', 11)}</span>
      </span>
    </span>
  </button>`;
}

function piles(b) {
  const back = heroArt(b.me.id, 'back');
  return [
    ['draw', 'Draw'],
    ['discard', 'Discard'],
    ['exhausted', 'Spent'],
  ]
    .map(
      ([key, label]) =>
        `<button type="button" class="bt-stack" data-b-pile="${key}" title="Inspect ${label.toLowerCase()} pile">
      ${back && key === 'draw' ? `<img src="${esc(back)}" alt="" class="bt-back">` : ''}
      <span>${label}</span><b>${b[key]}</b></button>`,
    )
    .join('');
}

function instructions(b) {
  if (b.me.hp <= 0) return 'You are down. Your party can still win this encounter.';
  if (b.me.done) return 'Waiting for the rest of the party to finish.';
  if (b.can_keep) return 'You can carry one card into your next hand when you end this turn.';
  if (!b.hand.some((c) => c.playable)) return 'No playable cards left. End your turn when ready.';
  if (b.me.role === 'cantor' && b.repeat) return 'Ready to repeat · ' + b.repeat;
  return 'Play a card to spend actions. Select a combatant to inspect them.';
}

export function battle(state) {
  const b = state.battle;
  const plays = recentPlays(b.plays);
  const shared = b.allies.filter((u) => u.kind === 'hero').length > 1;
  const latest = shared || heroArt(b.me.id, 'back') || plays.some((p) => p.custom) ? plays[0] : null;
  const openPlays = globalThis.document?.querySelector('.bt-dialog[open] .bt-play-list');
  playDraft =
    b.id === previous && openPlays
      ? {
          scroll: openPlays.closest('dialog').scrollTop,
          expanded: [...openPlays.querySelectorAll('[data-play][open]')].map((el) => el.dataset.play),
        }
      : null;
  if (b.id !== previous) positions.clear();
  // Another party member can change the board while we are typing. Preserve
  // our command, then regenerate the order previews from their latest move.
  const openOrder = globalThis.document?.querySelector('.bt-dialog[open] [data-b-priority]');
  orderDraft = openOrder && {
    turn: openOrder.closest('dialog').dataset.turn,
    text: openOrder.value,
    typing: openOrder === document.activeElement,
    cursor: openOrder.selectionStart,
  };
  const site = ['quarry', 'mine', 'road'].includes(b.site) ? b.site : 'mine';
  const noTurn = b.me.done || b.me.hp <= 0;
  const canRetreat = !state.party?.length || state.party[0].id === b.me.id;
  const timed = shared && state.seconds != null;
  const pips = Array.from(
    { length: Math.max(3, b.me.ap) },
    (_, i) => `<i class="${i < b.me.ap ? 'lit' : ''}"></i>`,
  ).join('');
  const html = `
    <section class="bt" aria-label="Card battle">
      <div class="bt-field" style="--scenery:url('${scenery(state, site)}')">
        <div class="bt-header">
          <div class="bt-round">
            <span>Round</span><b>${b.round}</b>
            ${timed ? `<span class="bt-clock">${icon('clock', 12)}<span data-countdown>${state.seconds}</span></span>` : ''}
          </div>
          <div class="bt-mission">
            <div class="bt-heading"><h2>${esc(b.title)}</h2><span>Tier ${b.tier}</span></div>
            <p>${esc(b.objective)}</p>
          </div>
          <div class="bt-tools">
            <button data-b-command="guide" title="Objective, controls and tactics">${icon('book', 16)}<span>Tactics</span></button>
            ${canRetreat ? `<button data-b-command="retreat" title="Retreat">${icon('flag', 16)}<span>Retreat</span></button>` : ''}
          </div>
        </div>
        ${b.omen ? `<div class="lv-warning">${icon('spark', 15)} <b>${esc(state.omen.name)}</b> ${esc(b.omenHint)}</div>` : ''}
        <div class="bt-foes">${b.enemies.map((u) => fighter(b, u, false)).join('')}</div>
        <div class="bt-lane">
          ${
            b.listen && !noTurn
              ? `<button class="bt-listen" data-b-command="listen" title="Distract the overseer and stop the first strike on the cage" ${b.me.ap < 1 ? 'disabled' : ''}>
            ${icon('music', 16)} Listen <b>1 AP</b></button>`
              : ''
          }
        </div>
        <div class="bt-allies">${b.allies.map((u) => fighter(b, u, true)).join('')}</div>
      </div>
      <div class="bt-announcement" role="status">
        <button data-b-command="log" title="Open battle log">${icon('scroll', 16)}
          <span>${esc(b.log.at(-1) || b.hint || 'View battle log')}</span> ${icon('chevron', 16)}</button>
        ${latestPlay(latest)}
      </div>
      <div class="bt-tray">
        <div class="bt-resources">
          <div class="bt-actions" title="Action points left this turn">
            <div><b>${b.me.ap}</b> <span>${b.me.ap === 1 ? 'Action' : 'Actions'}</span></div>
            <div class="bt-pips">${pips}</div>
          </div>
          <div class="bt-piles">${piles(b)}</div>
        </div>
        <div class="bt-hand ${b.hand.length > 5 ? 'bt-large' : ''}">
          ${b.hand.length ? b.hand.map((c, n) => handCard(b.me.id, c, n)).join('') : '<p class="muted">No cards in hand</p>'}
        </div>
        <div class="bt-turn">
          <button class="btn" data-b-command="orders" ${noTurn ? 'disabled' : ''}>${icon('users', 16)} Give order</button>
          <button class="btn primary bt-end" data-b-command="end" title="End turn (E)" ${noTurn ? 'disabled' : ''}>
            ${noTurn ? 'Waiting' : b.can_keep && b.hand.length ? 'Keep & end' : 'End turn'} ${icon(noTurn ? 'clock' : 'arrow', 17)}</button>
        </div>
      </div>
      <div class="bt-prompt" aria-live="polite">${esc(instructions(b))}</div>
      <dialog class="bt-dialog" aria-labelledby="bt-dialog-title"></dialog>
    </section>`;
  previous = b.id;
  positions.clear();
  for (const u of field(b)) positions.set(u.id, { hp: u.hp, guard: u.guard });
  return html;
}

function unitDetails(b, u) {
  const sources = b.enemies.filter((e) => e.target === u.id && e.damage > 0);
  const tags = u.tags.map((t) => `<span class="bt-tag">${esc(t)}</span>`).join('');
  const picture = u.kind === 'hero' ? heroArt(u.id, 'full', faceFor(u)) : faceFor(u);
  return `
    <div class="bt-detail">
      <img src="${esc(picture)}" alt="">
      <div>
        <div class="bt-label">${esc(u.role || u.kind)}</div>
        <p>${u.hp} / ${u.max_hp} HP · ${u.guard} Guard</p>
        ${u.intent ? `<p>${esc(u.intent)}</p>` : ''}
        ${u.kind === 'hero' ? `<p>${u.done ? 'Turn complete' : u.ap + ' actions remaining'}</p>` : ''}
        ${tags ? `<div class="bt-tags">${tags}</div>` : ''}
      </div>
    </div>
    ${
      sources.length
        ? `<h3>Incoming attacks</h3>
      ${sources.map((e) => `<p>${esc(e.name)} · ${esc(e.intent)}</p>`).join('')}`
        : ''
    }`;
}

function tactics(b) {
  return `<p><strong>${esc(b.objective)}</strong></p>
    <p>${esc(b.hint)}</p>
    <h3>Play a hand</h3>
    <p>Spend up to three actions per turn. Each card’s cost is in its upper left corner. If only one target is legal, selecting the card plays it immediately. Otherwise select a highlighted target or drag the card to it.</p>
    <p>Enemy plans are shown above their portraits. Guard absorbs damage and clears after the enemy acts. A spent card stays out for this fight. Discarded cards shuffle back when the draw pile runs out.</p>
    <h3>Controls</h3>
    <p>Press 1–9 to play a card, then the matching number to choose a target. Press Escape to cancel or E to end your turn. Give an order to let your hero finish this turn with the cards they have.</p>`;
}

function orders(b) {
  const example = b.orders.find((o) => o.id === 'protect') || b.orders[1];
  const preview = (text) => {
    const card = b.hand.find((c) => text.startsWith(c.name + ' → '));
    return card ? cardName(b.me.id, card) + text.slice(card.name.length) : text;
  };
  return `<p>Your hero plays from this hand and ends the turn. You take over again next round.</p>
    <label class="bt-order-prompt">Type a priority or choose one below
      <input data-b-priority type="text" maxlength="100" placeholder="${esc(example.name)}" autocomplete="off">
    </label>
    <p class="bt-match" role="status"></p>
    ${b.orders
      .map(
        (o) => `<button data-b-order="${esc(o.id)}" class="bt-choice">
      <strong>${esc(o.name)}</strong><span>${esc(o.text)}</span>
      ${o.preview ? `<small>First move · ${esc(preview(o.preview))}</small>` : ''}
    </button>`,
      )
      .join('')}`;
}

// Short battle commands map to host-defined orders. Show the player the match
// and its first move. Only clicking an order can commit the rest of a turn.
function suggestOrder(dialog, b, value) {
  const text = value.trim().toLowerCase();
  const captive = b.allies.find((u) => u.kind === 'ada');
  const key =
    captive && (text.includes(captive.name.toLowerCase()) || /\b(rescue|cage|winch)\b/.test(text))
      ? 'protect'
      : /\b(quiet|bell|silence|interrupt|summons?|hush)\b/.test(text)
        ? 'silence'
        : /\b(defend|protect|hold|guard|shield|block|save|help|defense)\b/.test(text)
          ? 'defend'
          : /\b(attack|strike|press|hit|fight|damage|kill|offense)\b/.test(text)
            ? 'attack'
            : '';
  const order = b.orders.find((o) => o.id === key);
  for (const node of dialog.querySelectorAll('[data-b-order]')) {
    node.classList.toggle('bt-matched', node.dataset.bOrder === key);
  }
  dialog.querySelector('.bt-match').textContent = !text
    ? ''
    : order
      ? 'Choose “' + order.name + '” below to confirm.'
      : 'No matching order is available. Choose another priority.';
}

function pileList(state, pile) {
  const b = state.battle;
  const names = b[pile + '_ids'] || [];
  const cards = Object.values(state.economy?.cards || {});
  const back = pile === 'draw' && heroArt(b.me.id, 'back');
  const counts = new Map();
  for (const name of names) counts.set(name, (counts.get(name) || 0) + 1);
  const info = {
    draw: 'Shown alphabetically. The next draw is hidden.',
    discard: 'Shuffles back into your deck when you run out of cards.',
    exhausted: 'These cards return after this fight.',
  };
  return (
    (back ? `<img class="bt-deck-art" src="${esc(back)}" alt="Card back">` : '') +
    `<p>${info[pile]}</p>` +
    (names.length
      ? [...counts]
          .map(([name, n]) => {
            const card = cards.find((c) => c.name === name);
            const art = card && heroArt(b.me.id, 'card.' + card.id);
            return `<p class="bt-pile-row">
          ${art ? `<img src="${esc(art)}" alt="">` : ''}
          <span>${esc(card ? cardName(b.me.id, card) : name)}</span> <b>×${n}</b></p>`;
          })
          .join('')
      : '<p>This pile is empty.</p>')
  );
}

// Keep the aim through party updates only if the same card remains in the same hand.
let aim = null;
export function bindBattle(state, send) {
  controls?.abort();
  controls = new AbortController();
  const root = document.querySelector('.bt');
  if (!root) return;
  const b = state.battle;
  const dialog = root.querySelector('.bt-dialog');
  const prompt = root.querySelector('.bt-prompt');
  const banner = root.querySelector('.bt-announcement');
  const initialBanner = banner.innerHTML;
  const reveal = banner.querySelector('.bt-latest');
  if (reveal) {
    const playKey = b.id + '/' + reveal.dataset.seq;
    if (revealed !== playKey) reveal.classList.add('bt-reveal');
    revealed = playKey;
  }
  const nameFor = (c) => cardName(b.me.id, c);
  const unitButtons = [...root.querySelectorAll('[data-b-unit]')];
  const cards = [...root.querySelectorAll('[data-b-card]')];
  const key = turnKey(b);
  dialog.dataset.turn = key;
  const byIndex = (i) => b.hand.find((c) => c.index === Number(i));
  const byId = (id) => field(b).find((u) => u.id === id);
  const noTurn = b.me.done || b.me.hp <= 0;
  let active = null,
    busy = false,
    dragging = false;

  function show(title, html) {
    dialog.innerHTML = `<div class="bt-dialog-head">
      <h2 id="bt-dialog-title">${esc(title)}</h2>
      <button data-b-command="close" aria-label="Close">${icon('close', 20)}</button>
    </div><div class="bt-dialog-body">${html}</div>`;
    dialog.showModal();
  }

  function preview(c) {
    const stripsGuard = c?.id === 'break' || (c?.id === 'echo' && b.repeat === 'Fracture');
    for (const node of unitButtons) {
      const hit = c?.hits?.[node.dataset.bUnit];
      const unit = byId(node.dataset.bUnit);
      const bar = node.querySelector('.bt-hp i');
      const loss = Math.min(unit.hp, Math.max(0, (hit || 0) - (stripsGuard ? 0 : unit.guard)));
      bar.style.setProperty('--loss', (unit.hp ? (100 * loss) / unit.hp : 0) + '%');
      node.classList.toggle('bt-highlight', !!c && c.targets.includes(unit.id));
    }
    if (!c) return;
    const single = c.targets.length === 1 ? byId(c.targets[0]) : null;
    const damage = single && c.hits?.[single.id];
    prompt.textContent = !c.playable
      ? c.reason
      : !single
        ? nameFor(c) + ' · Select a highlighted target.'
        : nameFor(c) + ' → ' + single.name + (damage ? ' · ' + damage + ' damage before Guard' : '');
  }

  function select(c) {
    active = c;
    aim = c ? { key, index: c.index, effect: c.text } : null;
    root.classList.toggle('bt-aim', !!c);
    for (const node of cards) {
      node.classList.toggle('bt-selected', !!c && +node.dataset.bCard === c.index);
    }
    for (const node of unitButtons) {
      const n = c ? c.targets.indexOf(node.dataset.bUnit) : -1;
      node.classList.toggle('bt-valid', n >= 0);
      node.querySelector('.bt-target-key').textContent = n >= 0 ? n + 1 : '';
      node.title =
        n >= 0
          ? 'Play ' + nameFor(c) + ' on ' + byId(node.dataset.bUnit).name
          : 'Inspect ' + byId(node.dataset.bUnit).name;
    }
    preview(c);
    if (c) {
      prompt.textContent = 'Choose a target for ' + nameFor(c) + '. Escape cancels.';
      banner.innerHTML = `<div class="bt-aimbox"><strong>${esc(nameFor(c))} ${icon('arrow', 15)}</strong>
        ${c.targets
          .map(
            (id, i) =>
              `<button data-b-target="${esc(id)}"><kbd>${i + 1}</kbd>${esc(byId(id).name)}${c.hits?.[id] ? ` ${icon('sword', 13)}${c.hits[id]}` : ''}</button>`,
          )
          .join('')}
        <button data-b-command="cancel" aria-label="Cancel card">${icon('close', 16)}</button>
      </div>`;
    } else {
      banner.innerHTML = initialBanner;
      prompt.textContent = instructions(b);
    }
  }

  async function commit(move) {
    if (busy) return;
    busy = true;
    if (dialog.open) dialog.close();
    select(null);
    root.setAttribute('aria-busy', 'true');
    try {
      await send(move.op ? move : { op: 'battle', ...move });
    } finally {
      root.removeAttribute('aria-busy');
      busy = false;
    }
  }

  function target(id) {
    if (!active) return;
    if (active.targets.includes(id)) commit({ move: 'play', index: active.index, target: id });
    else prompt.textContent = 'That is not a valid target. Choose a highlighted character.';
  }

  function choose(c) {
    if (!c || noTurn) return;
    if (!c.playable || !c.targets.length) {
      select(null);
      prompt.textContent = c.reason || 'No legal targets for ' + nameFor(c);
    } else if (c.targets.length === 1) {
      commit({ move: 'play', index: c.index, target: c.targets[0] });
    } else {
      select(c === active ? null : c);
    }
  }

  function endTurn() {
    if (noTurn || busy) return;
    if (!b.can_keep || !b.hand.length) return commit({ move: 'end' });
    show(
      'Carry a card forward',
      `<p>Choose a card to keep in your next hand. This ends your turn.</p>
       ${b.hand
         .map(
           (c) => `<button class="bt-choice" data-b-keep="${c.index}">
         <strong>${esc(nameFor(c))} · ${c.cost} AP</strong>
         <span>${esc(c.text)}</span></button>`,
         )
         .join('')}
       <button class="btn" data-b-command="skip">End without choosing</button>`,
    );
  }

  const commands = {
    end: endTurn,
    skip: () => commit({ move: 'end' }),
    cancel: () => select(null),
    close: () => dialog.close(),
    guide: () => show('Field guide', tactics(b)),
    plays: () =>
      show('Recent plays', `<div class="bt-play-list">${recentPlays(b.plays).map(playEntry).join('')}</div>`),
    log: () =>
      show(
        'Battle log',
        `<p>${esc(b.hint)}</p>
      ${b.log.length ? '<p class="bt-label">Most recent first</p>' : ''}
      ${[...b.log]
        .reverse()
        .map((line) => `<p class="bt-entry">${esc(line)}</p>`)
        .join('')}`,
      ),
    listen: () => commit({ move: 'listen' }),
    orders: () => show('Give an order', orders(b)),
    retreat: () =>
      show(
        'Retreat from battle?',
        `<p>${state.party?.length > 1 ? 'Your whole party will leave' : 'You will leave'} this fight without a reward.</p>
      <div class="bt-confirm"><button class="btn" data-b-command="flee">Retreat</button>
      <button class="btn primary" data-b-command="close">Keep fighting</button></div>`,
      ),
    flee: () => commit({ op: 'retreat' }),
  };

  root.addEventListener('input', (e) => {
    if (e.target.matches('[data-b-priority]')) suggestOrder(dialog, b, e.target.value);
  });

  root.addEventListener('click', (event) => {
    if (busy) return;
    if (event.target === dialog) {
      const rect = dialog.getBoundingClientRect();
      if (
        event.clientX < rect.left ||
        event.clientX > rect.right ||
        event.clientY < rect.top ||
        event.clientY > rect.bottom
      )
        dialog.close();
      return;
    }
    const button = event.target.closest('button');
    if (!button) return;
    const data = button.dataset;
    if (data.bCommand) commands[data.bCommand]();
    else if (data.bUnit) {
      if (active) target(data.bUnit);
      else {
        const u = byId(data.bUnit);
        const callout = state.party.length
          ? `<button class="btn wide" data-b-call="${esc(u.id)}">${icon('users', 16)} Call target in party chat</button>`
          : '';
        show(u.name, unitDetails(b, u) + callout);
      }
    } else if (data.bCall) {
      dialog.close();
      send({ op: 'chat', text: `Round ${b.round} · I’ll focus on ${byId(data.bCall).name}.` });
    } else if (data.bCard != null) choose(byIndex(data.bCard));
    else if (data.bTarget) target(data.bTarget);
    else if (data.bOrder) commit({ move: 'auto', intent: data.bOrder });
    else if (data.bKeep != null) commit({ move: 'end', keep: Number(data.bKeep) });
    else if (data.bPile)
      show(
        { draw: 'Draw pile', discard: 'Discard pile', exhausted: 'Spent cards' }[data.bPile],
        pileList(state, data.bPile),
      );
  });

  for (const node of cards) {
    const on = () => {
      if (!active && !noTurn && !busy) preview(byIndex(node.dataset.bCard));
    };
    const off = () => {
      if (active || noTurn || busy) return;
      preview(null);
      prompt.textContent = instructions(b);
    };
    node.addEventListener('mouseenter', on);
    node.addEventListener('focus', on);
    node.addEventListener('mouseleave', off);
    node.addEventListener('blur', off);
  }

  root.addEventListener('dragstart', (e) => {
    const node = e.target.closest('[data-b-card]');
    const card = node && byIndex(node.dataset.bCard);
    if (!card?.playable || busy || noTurn) return e.preventDefault();
    dragging = true;
    e.dataTransfer.effectAllowed = 'move';
    e.dataTransfer.setData('text/plain', nameFor(card));
    select(card);
  });
  root.addEventListener('dragover', (e) => {
    if (dragging && e.target.closest('.bt-valid, [data-b-target]')) e.preventDefault();
  });
  root.addEventListener('drop', (e) => {
    if (!dragging) return;
    e.preventDefault();
    const node = e.target.closest('.bt-valid, [data-b-target]');
    if (node) target(node.dataset.bTarget || node.dataset.bUnit);
  });
  root.addEventListener('dragend', () => {
    dragging = false;
    select(null);
  });

  document.addEventListener(
    'keydown',
    (e) => {
      if (
        !root.isConnected ||
        busy ||
        dialog.open ||
        noTurn ||
        e.repeat ||
        e.metaKey ||
        e.ctrlKey ||
        e.altKey ||
        document.querySelector('dialog[open]') ||
        e.target.closest('input, textarea, select, [contenteditable]')
      )
        return;
      if (e.key === 'Escape') select(null);
      else if (e.key.toLowerCase() === 'e' && !active) endTurn();
      else if (/^[1-9]$/.test(e.key)) {
        const i = +e.key - 1;
        if (active) target(active.targets[i]);
        else choose(b.hand[i]);
      } else return;
      e.preventDefault();
    },
    { signal: controls.signal },
  );
  const aimedCard = aim?.key === key && byIndex(aim.index);
  if (aimedCard?.playable && aimedCard.text === aim.effect && !noTurn) select(aimedCard);
  else aim = null;
  if (playDraft != null && reveal) {
    commands.plays();
    for (const el of dialog.querySelectorAll('[data-play]'))
      el.open = playDraft.expanded.includes(el.dataset.play);
    dialog.scrollTop = playDraft.scroll;
  }
  if (orderDraft?.turn === key && !noTurn) {
    commands.orders();
    const input = dialog.querySelector('[data-b-priority]');
    input.value = orderDraft.text;
    suggestOrder(dialog, b, input.value);
    if (orderDraft.typing) {
      input.focus();
      input.setSelectionRange(orderDraft.cursor, orderDraft.cursor);
    }
  }
}
