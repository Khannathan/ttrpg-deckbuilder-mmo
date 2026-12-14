import { scenery, localProject } from './living.js';
import { heroFace } from './art.js';
import { esc, icon } from './common.js';

// The four travel sites use odd-row offset coordinates on a point-up grid.
// The surrounding terrain is illustration, not extra movement or encounter tiles.
const W = 900,
  H = 560,
  radius = 40,
  step = Math.sqrt(3) * radius;
const center = (q, r) => [34 + (q + (r % 2) * 0.5) * step, 40 + r * radius * 1.5];
const sites = {
  town: { xy: center(3, 6), kind: 'Settlement', mark: 'flag' },
  quarry: { xy: center(4, 2), kind: 'Quarry', mark: 'pick' },
  road: { xy: center(8, 6), kind: 'Trade route', mark: 'sword' },
  mine: { xy: center(9, 2), kind: 'Deep mine', mark: 'bell' },
};
const keys = Object.keys(sites);
const portraits = { warden: 0, binder: 1, cantor: 2 };
const locations = {
  town: `<path d="M-47 22l12-10 3-23 6 6 15-34 5 9 5-22 8 27 6-3 7 15 11-20 5 36 10 12-2 8-34 8-40-2z" fill="#292f29"/>
    <g fill="#efd299"><path d="M-32-2h7v23h-7zm17-14h8v36h-8zm11-11h9v43h-9zm13 11h8v34H9zm17 3h8v30h-8z"/>
    <path d="M-37 11h16v15h-16zm21-3h9v15h-9zm32-5h9v20h-9z"/></g>
    <g fill="#914629"><path d="M-36-2l8-14 7 14zm17-14 8-21 8 21zm12-11 7-28 9 28zm12 11 7-13 9 13zm17 3 8-21 8 21zM-41 11l8-10 11 10zm22-3 9-10 9 10zm31-5 7-10L28 3z"/></g>
    <path fill="#f3d595" d="M-42 19l32 3V12H9v10l33-5v8l-32 7H-9l-33-6z"/>
    <path d="M-7 32V21Q0 12 6 21v11zM0-49V-62l13 2L0-56" fill="#413325"/>
    <path d="M-28 4v5m16-19v4M0-21v8m0 5v6m13-10v6m17-2v8m-62 14v3m22-6v4m31-7v5m-47 10v4m8-3v4m37-4v4m8-5v3" stroke-width="2.6"/>`,
  road: `<path d="M-49 25l17-8 4-33-3-9h20l2 12 16-1 1-12h22l-2 11 3 27 17 9-6 7-38 1-40 2z" fill="#4a4633"/>
    <path fill="#e8bf80" d="M-17-11h36v26h-36z"/>
    <path fill="#433a2a" d="M-10 19V7Q-9-3 0-6 10-2 10 7v12z"/>
    <path d="M-18-14h35v8h-35z" fill="#88452c"/>
    <path fill="#f0c688" d="M-32 21l3-35h15l-1 34-8 4zm44-3v-32h16l4 34-9 4z"/>
    <path d="M-34-23h5v5h4v-5h5v5h4v-5h5v10h-23zm43 0h5v5h4v-5h5v5h4v-5h5v10H9z" fill="#b99662"/>
    <path d="M-35 30L-8 11H7l24 20-26-2z" fill="#ecd29a" stroke="none"/>
    <path d="M-24-9v9m4 5v8m38-21v9m5 3v8m-46-33v-25l13 2-13 5M20-20v-30l16 4-16 2" fill="#9d4029"/>
    <path d="M-43 24l10-5m68-4 8 5m-57-20h-8m39 10h11m-28 8-1 2m8 3 5 2m-25-4-5 3" fill="none"/>`,
  quarry: `<path fill="#cab079" d="M-52 20l12-22 6 2 9-19 12 3 9-20 9 5 14 24 8-11 8 11 16 26-12 8-39 5-27-3z"/>
    <path fill="#514838" d="M-46 17l13-13 8-18 4 10-7 20L-6-31 7 4l15 11 4-29 19 32-24 7-34 3z"/>
    <g fill="#c0d8c1"><path d="M-37 13l-6-30 5-5 14 11 6 25zM-21 16l4-45 8-9 7 20-6 32zM2 15l6-24 17-15-2 29-8 12z"/></g>
    <path d="M-38-21l10 19 7 17m5-42 7 13-2 27m35-34L13-3 9 14" fill="none"/>
    <path d="M-43 17l14-8 27 2 6 5 17-2 11 6-10 6-31 2-22-3z" fill="#568071"/>
    <path d="M-31 16l13-1m-4 5 15 2m6 2 14-1m1-5h9" stroke="#dece9e"/>
    <path d="M29 15l5-44m9 49-9-49m-22 4 36-9M17-25v14m0-1-4 6h8zM30-6l9 3m-8-10 5 6" stroke-width="2" fill="none"/>`,
  mine: `<path fill="#a18d61" d="M-53 18l18-31 10 9 15-34L4-57 23-8l6-11 9 7 15 30-12 10-18 2-53 1z"/>
    <path fill="#393c32" d="M-46 18l11-29-1 17 8 1L2-50-2-23l18 23 11-14 15 25 8 9-40 7-36-1z"/>
    <path d="M-13-29L4-57l11 30-12-9-8 11v-9z" fill="#f5e5be"/>
    <path d="M-22 24v-41h43v41z" fill="#312b22"/>
    <path d="M-24-19h47v6h-47zm3 6h5v36h-5zm36 0h5v36h-5zM-30 29l17-10h24l18 11z" fill="#dbb374"/>
    <path fill="#d89343" d="M-11 5c6-6 1-14 11-14s5 8 11 14l3 3h-28zm8 4a3 3 0 0 0 6 0z"/>
    <path d="M0-8v-5m-26 43 13-8m38 8-13-9m-30 5h34M-22-13l7 9m36-9-7 10" fill="none" stroke-width="2"/>`,
};
const coast =
  'M-30 250Q11 240 34 264T52 311Q55 349 111 376T137 442Q176 475 239 472T337 502Q375 528 456 498T576 511Q621 537 706 535T792 583H-30Z';
const river = 'M503-14Q461 22 501 78T477 174Q418 198 450 266T424 364Q392 405 412 432T350 533';
const lanes =
  'M242 400C179 319 224 284 273 250Q310 229 311 160 M242 400Q331 390 355 329T451 279Q536 278 534 330T588 400 M311 160C328 198 407 209 451 279Q521 249 550 200T658 160 M588 400C655 384 649 336 707 309S720 225 658 160';

function compass() {
  let points = '';
  for (let n = 0; n < 8; n++) {
    const len = n % 2 ? 29 : 47;
    points += `<g transform="rotate(${45 * n})"><path d="M0 ${-len}L-6 0H0Z" fill="#dfce91"/><path d="M0 ${-len}L6 0H0Z" fill="#754a2b"/></g>`;
  }
  return `<g transform="translate(83 474)" stroke="#342f24" stroke-width="1.2">
  <circle r="35" fill="#c7ab70"/><circle r="31" fill="none" stroke-dasharray="2 3"/>
  ${points}<circle r="5" fill="#211f1a" stroke="#e6d592"/>
  <text y="-52" text-anchor="middle" fill="#fff0bc" stroke="none" style="font:bold 18px Georgia">N</text></g>`;
}

function landscape() {
  // Deterministic terrain is shared between party members and remains stable on refresh.
  let seed = 32442;
  function rand() {
    seed = (Math.imul(seed, 1664525) + 1013904223) | 0;
    return (seed >>> 0) / 4294967296;
  }
  const hex = Array.from({ length: 6 }, (_, n) => {
    const a = ((n - 0.5) * Math.PI) / 3;
    return [radius * Math.cos(a), radius * Math.sin(a)].map((v) => v.toFixed(2)).join(',');
  }).join(' ');
  let grid = '',
    marks = '',
    wash = '';
  for (let row = -1; row <= 9; row++)
    for (let col = -1; col < 14; col++) {
      const [x, y] = center(col, row);
      grid += `<polygon points="${hex}" transform="translate(${x.toFixed(1)} ${y})" fill="${rand() > 0.55 ? '#6c5826' : '#fff0be'}" fill-opacity="${(0.06 * rand()).toFixed(2)}"/>`;
    }
  const group = [];
  function scatter(id, x, y, w, h, n, scale) {
    if (id === 'pine')
      wash += `<ellipse fill="url(#atlasGreen)" cx="${x}" cy="${y}" rx="${w * 1.6}" ry="${h * 1.5}"/>`;
    for (let k = 0; k < n; k++) {
      const a = rand() * Math.PI * 2,
        d = Math.sqrt(rand()),
        px = Math.round(x + Math.cos(a) * w * d),
        py = Math.round(y + Math.sin(a) * h * d);
      if (keys.some((key) => Math.hypot(px - sites[key].xy[0], py - sites[key].xy[1]) < 60)) continue;
      const s = ((0.58 + rand() * 0.8) * scale).toFixed(2);
      group.push({
        y: py,
        shape: `<use href="#atlas-${id}" transform="translate(${px} ${py}) scale(${s})"/>`,
      });
    }
  }
  scatter('grass', 430, 270, 680, 440, 540, 0.85);
  for (const [x, y, w, h, n] of [
    [53, 212, 121, 105, 106],
    [183, 311, 62, 52, 32],
    [367, 241, 54, 35, 20],
    [682, 467, 136, 43, 57],
    [846, 352, 95, 165, 142],
    [519, 80, 36, 37, 16],
    [158, 136, 42, 35, 15],
    [509, 405, 39, 39, 18],
  ])
    scatter('pine', x, y, w, h, n, 1);
  for (const [x, y, w, h, n] of [
    [74, 58, 162, 55, 20],
    [238, 68, 120, 39, 9],
    [394, 112, 47, 71, 6],
    [715, 70, 174, 55, 24],
    [794, 157, 57, 84, 11],
    [316, 443, 45, 30, 3],
  ])
    scatter('peak', x, y, w, h, n, 1.17);
  marks = group
    .sort((a, b) => a.y - b.y)
    .map((v) => v.shape)
    .join('');
  return `<svg class="atlas-ink" aria-hidden="true" viewBox="0 0 ${W} ${H}" xmlns="http://www.w3.org/2000/svg">
   <defs>
    <radialGradient id="atlasPaper"><stop stop-color="#ead5a0"/><stop offset=".76" stop-color="#d1b47e"/><stop offset="1" stop-color="#b69460"/></radialGradient>
    <radialGradient id="atlasGreen"><stop stop-color="#57633b" stop-opacity=".83"/><stop offset="1" stop-color="#7a7b49" stop-opacity="0"/></radialGradient>
    <radialGradient id="atlasShade" r=".69"><stop offset=".49" stop-color="#352514" stop-opacity="0"/><stop offset="1" stop-color="#382207" stop-opacity=".5"/></radialGradient>
    <pattern id="atlasWater" patternUnits="userSpaceOnUse" width="50" height="24">
      <rect width="50" height="24" fill="#477576"/><path d="M-8 6q7 3 14 0t15 0m5 0q9 3 18 0M5 18q8-4 16 0t16 0" stroke="#e8d797" stroke-opacity=".56" stroke-width="1.3" fill="none"/>
    </pattern>
    <pattern id="atlasHatch" patternUnits="userSpaceOnUse" width="4" height="5" patternTransform="rotate(23)">
      <path d="M0 0v5" stroke="#533928" stroke-width="2"/>
    </pattern>
    <filter id="atlasFibers"><feTurbulence type="fractalNoise" baseFrequency=".65" numOctaves="3" seed="4" stitchTiles="stitch"/><feColorMatrix type="saturate" values="0"/></filter>
    <pattern id="atlasGrain" patternUnits="userSpaceOnUse" width="128" height="128"><rect width="128" height="128" filter="url(#atlasFibers)"/></pattern>
    <g id="atlas-pine" stroke="#333b29" stroke-width=".9" stroke-linejoin="round">
     <path d="M-7-2l4-8h-2l5-13 5 13H3l4 8-7-1z" fill="#52603f"/><path d="M-6-3l5-7h-3l4-11-1 8 1 11z" fill="#a79c60" stroke="none"/><path d="M0-4v5m-5 1h6"/>
    </g>
    <g id="atlas-grass" fill="none" stroke="#6e5839" stroke-width="1.2" opacity=".58"><path d="M-5 1h6m-3-2-4-3m8 3 4-4M0-2v-4"/></g>
    <g id="atlas-peak" stroke="#5d4933" stroke-width="1.1" stroke-linejoin="round">
     <path d="M-31-1l12-14 7-6 5-11 6-9 8 10 8 14 4 1L29 0" fill="#c5a469"/>
     <path d="M0-40l4 21 7 6L22 1 5-5 0-16-6-12l3-9-9 6z" fill="#987847" stroke="none"/>
     <path d="M0-40l5 12L20-8 27-1l-12-2-9-12-2 3-5-12-7 3z" fill="url(#atlasHatch)" stroke="none"/>
     <path d="M-17-16l5-6 7-13 4-7 6 8 8 14-8-8 2 8-6-7-2 7-1-9-6 9v-6z" fill="#ede0b3"/>
     <path d="M-28 2l8-3m-9 6 8-2m5-6 8-9m-13 8 14-15m-4 15 6-6m2 2 3-6m25 17 11 1m-18 1 6 1" fill="none"/>
    </g>
   </defs>
   <rect width="900" height="560" fill="url(#atlasPaper)"/>
   ${wash}
   <g opacity=".83">${marks}</g>
   <path d="${coast}" stroke="#5d4a2d" stroke-width="4" fill="url(#atlasWater)"/>
   <path d="${coast}" stroke="#dfce90" transform="translate(-4 5)" stroke-width="2" fill="none"/>
   <g stroke-linecap="round" fill="none">
    <path d="${river}" stroke="#5a563a" stroke-width="21"/>
    <path d="${river}" stroke="#ddd39b" stroke-width="18"/>
    <path d="${river}" stroke="#528083" stroke-width="14"/>
    <path d="${river}" stroke="#e6d79d" stroke-width="1.3" stroke-dasharray="14 7 4 19"/>
    <path d="${lanes}" stroke="#4f3821" stroke-width="8" opacity=".7"/>
    <path d="${lanes}" stroke="#f2d598" stroke-width="6"/>
    <path d="${lanes}" stroke="#764123" stroke-width="2.4" stroke-dasharray="6 8"/>
   </g>
   <g transform="translate(452 281) rotate(-12)" stroke="#423323">
    <rect x="-22" y="-8" width="44" height="16" fill="#bf8146" stroke-width="2"/>
    <path d="M-16-8v16m5-16v16m5-16v16M0-8v16m5-16v16m6-16v16m5-16v16"/>
    <path d="M-24-5h48m-48 10h48" stroke-width="2"/>
   </g>
   <g stroke="#4c321c" stroke-width=".76" stroke-opacity=".32">${grid}</g>
   <rect width="900" height="560" fill="url(#atlasGrain)" opacity=".38" style="mix-blend-mode:multiply"/>
   <rect width="900" height="560" fill="url(#atlasShade)"/>
   ${compass()}
   ${keys
     .map(
       (
         k,
       ) => `<g transform="translate(${sites[k].xy.join(' ')})" stroke="#372d21" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round">
    <ellipse cx="0" cy="29" rx="43" ry="6" fill="#4e3923" opacity=".38" stroke="none"/>
    ${locations[k]}</g>`,
     )
     .join('')}
  </svg>`;
}

let chart, selected, lastView;
function travelers(s, key) {
  return [...(s.party.length ? s.party : [s.me]), ...s.others].filter((m) => m.location === key);
}

function pin(s, key, known) {
  const [x, y] = sites[key].xy,
    here = s.me.location === key,
    people = travelers(s, key);
  const name = esc(s.lore[key]);
  return `<button type="button" class="atlas-pin ${here ? 'here' : ''} ${known ? 'known' : ''}" data-place="${key}" aria-pressed="${selected === key}" aria-controls="atlas-sheet"
    aria-label="Inspect ${name}, ${here ? 'current location' : known ? 'visited' : 'unvisited'}${people.length ? ', heroes here ' + people.length : ''}"
    style="left:${(x / W) * 100}%;top:${(y / H) * 100}%">
    <span class="atlas-aura"></span>
    ${people.length ? `<span class="atlas-presence">${here ? icon('flag', 14) : icon('users', 14)}${here ? 'You' : people.length}${here && people.length > 1 ? ' +' + (people.length - 1) : ''}</span>` : ''}
    <span class="atlas-plaque">${icon(known ? 'check' : 'spark', 14)}<span>${name}</span></span>
  </button>`;
}

function describe(s, key) {
  const l = s.lore,
    f = s.me.flags;
  if (key === 'town')
    return s.outcome
      ? f.answer || `${l.nell} waits on the weighhouse steps. Bring her news of ${l.ada}.`
      : f.promise
        ? `${l.nell} gave you the whistle. Carry her song to the lift at ${l.mine}.`
        : l.hook;
  if (s.outcome && key === 'quarry')
    return s.outcome === 'rescue' && f.legacy_offer && !f.legacy
      ? 'The cutters are waiting. Decide who gets the survey at the Table.'
      : 'Salt hangs heavy above the cutters. Take a job at the Table or hunt for ore.';
  if (s.outcome && key === 'road')
    return s.outcome === 'expose' && f.legacy_offer && !f.legacy
      ? 'The courier waits for your decision. Settle the petition at the Table.'
      : 'The collectors still patrol the road. Take a job at the Table or hunt the patrol.';
  if (key !== 'mine' && f.witness && f.ledger)
    return `You have a witness and the payroll ledger. Confront ${l.boss} at ${l.mine}.`;
  if (key === 'quarry' && f.witness) return `The keeper will testify. Find the payroll ledger at ${l.road}.`;
  if (key === 'quarry')
    return f.whistle
      ? 'You know the miners’ work song. Use it to help the lift keeper testify.'
      : 'Dig for ore and seek out the lift keeper. Win a hunt here to learn the miners’ work song.';
  if (key === 'road')
    return f.ledger
      ? `You have the payroll ledger. A witness from ${l.quarry} could help you make a case.`
      : 'Hunt the collectors or inspect the paymaster’s case at the Table. The payroll ledger could expose the foreman.';
  if (s.reserved) return 'Another hero is deciding the fate of the lift. You can still visit the mine.';
  return (
    {
      rescue: `${l.ada} escaped. The crew has opened a rich seam, but the collectors are closing in.`,
      bounty:
        f.souvenir || f.answer
          ? 'The bounty has been paid. The company pays a premium for every delivery.'
          : `The bounty has been paid. Listen for ${l.ada}’s last verse in the shaft.`,
      expose: `${l.boss} has been exposed. The miners hold the lift, and the new council needs help.`,
    }[s.outcome] ||
    `The returned wait beneath the bell. Your decision here will change the mine for everyone.`
  );
}

function details(s, key) {
  const here = s.me.location === key,
    party = s.party,
    leader = !party.length || party[0].id === s.me.id;
  const stats = s.economy.sites[key],
    people = travelers(s, key);
  const known = key === 'town' || s.me.seen?.includes(key);
  return `<div class="atlas-picture"><img src="${scenery(s, key)}" alt=""><span class="atlas-label">${icon(sites[key].mark, 15)}${sites[key].kind}</span></div>
  <div class="atlas-copy">
    <div class="kicker">${here ? 'Your location' : known ? 'Visited' : 'Unvisited'}</div>
    <h2>${esc(s.lore[key])}</h2>
    <p>${esc(describe(s, key))}</p>
    ${localProject(s, key)}
    ${
      stats
        ? `<div class="atlas-stats">
      <span>${icon('sword', 16)} Tier ${s.maxTier[key]} available · ${s.me.mastery[key]} ${s.me.mastery[key] === 1 ? 'clear' : 'clears'}</span>
      <span>${icon('gem', 16)} ${stats.relics.map((id) => esc(s.economy.relics[id].name)).join(' · ')}</span>
    </div>`
        : ''
    }
    ${
      people.length
        ? `<div class="atlas-visitors">${people
            .map(
              (p) => `<span>
      <img alt="" src="${heroFace(p.id, 'art/' + portraits[p.role] + '.webp')}">${esc(p.name)}${p.id === s.me.id ? ' (you)' : party.some((m) => m.id === p.id) ? ' · party' : ''}</span>`,
            )
            .join('')}</div>`
        : ''
    }
    <div class="atlas-actions">
      ${
        here
          ? `<button class="btn primary" data-tab="table">${icon('book')} The Table</button>`
          : !leader
            ? '<p class="muted">Your party leader chooses where to travel.</p>'
            : s.vote
              ? '<p class="muted">Finish the party vote to travel.</p>'
              : `<button class="btn primary" data-journey="${key}">${icon('arrow')} Travel${party.length ? ' together' : ''}</button>`
      }
      ${stats ? `<button class="btn" data-tab="hunt">${icon('sword')} The Hunt</button>` : ''}
    </div>
  </div>`;
}

export function atlas(s) {
  const known = new Set(['town', s.me.location, ...(s.me.seen || [])]);
  const view = s.me.id + '/' + s.me.location;
  if (lastView !== view) selected = s.me.location;
  lastView = view;
  chart ??= landscape();
  return `<div class="section-title atlas-title"><div><div class="kicker">${esc(s.lore.title)}</div><h1>Region map</h1></div>
    <span>${known.size} of ${keys.length} places visited</span></div>
    <section class="atlas">
      <div class="atlas-left">
        <div class="atlas-map" role="group" aria-label="Inspect a destination">
          ${chart}
          ${keys.map((k) => pin(s, k, known.has(k))).join('')}
        </div>
        <div class="atlas-guide"><span>${icon('flag', 15)} ${s.party.length ? 'Your party' : 'You'}</span><span>${icon('check', 15)} Visited</span><span>${icon('spark', 15)} Unvisited</span><small>Select a landmark to inspect it.</small></div>
      </div>
      <article id="atlas-sheet" aria-live="polite">${details(s, selected)}</article>
    </section>`;
}

export function bindAtlas(state, send) {
  const atlasRoot = document.querySelector('.atlas');
  if (!atlasRoot) return;
  atlasRoot.addEventListener('click', async (ev) => {
    const b = ev.target.closest('button');
    if (!b) return;
    if (b.dataset.place) {
      selected = b.dataset.place;
      atlasRoot
        .querySelectorAll('[data-place]')
        .forEach((other) => other.setAttribute('aria-pressed', String(other === b)));
      atlasRoot.querySelector('#atlas-sheet').innerHTML = details(state, selected);
      if (matchMedia('(max-width: 940px)').matches) {
        // Keep both the map and the controls in view on a phone when they fit.
        atlasRoot.scrollIntoView({
          block: atlasRoot.offsetHeight < innerHeight ? 'nearest' : 'start',
          behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth',
        });
      }
    }
    if (b.dataset.journey) {
      const traveled = await send({ op: 'travel', site: b.dataset.journey }, 'table');
      if (traveled) window.scrollTo(0, 0);
    }
  });
}
