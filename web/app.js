import {
  scenery,
  themePick,
  planPanel,
  atTable,
  localProject,
  townWorks,
  notice,
  confirmOre,
  journalPanel,
} from './living.js';
import { esc as e, icon as i } from './common.js';
import { gear, bindGear } from './gear.js';
import { heroFace, setArtState, showOthers, setShowOthers } from './art.js';
import { openStudio, profileSheet, applyBackdrop } from './studio.js';
import { battle, bindBattle, playedCards } from './battle.js';
import { atlas, bindAtlas } from './map.js';
const $ = (s) => document.querySelector(s);
const game = $('#game'),
  modal = $('#modal');
let telling = false,
  state,
  screen = localStorage.getItem('screen') || 'table',
  lobby = '',
  draft = {},
  waiting = false,
  revision = 0,
  deadline = 0,
  noticeTimer,
  music,
  sound = localStorage.getItem('audio') !== 'off';
const roles = {
  warden: ['Warden', 'Counter with Guard', 0],
  binder: ['Binder', 'Link and drain foes', 1],
  cantor: ['Cantor', 'Echo your last play', 2],
};
const sites = ['quarry', 'road', 'mine'];
const titles = {
  table: ['book', 'The Table'],
  hunt: ['sword', 'The Hunt'],
  map: ['map', 'Map'],
  deck: ['cards', 'Deck'],
  forge: ['pick', 'Forge'],
  journal: ['scroll', 'Journal'],
  party: ['users', 'Party'],
  rewards: ['star', 'Rewards'],
};
const crest = '<img class="crest" alt="" src="crest.svg">';
const outcomeName = { rescue: 'Rescue', bounty: 'Bounty', expose: 'Reckoning' };
const button = (action, content, style = '', disabled = false) =>
  `<button class="btn ${style}" data-action="${e(JSON.stringify(action))}" ${disabled ? 'disabled' : ''}>${content}</button>`;
const tabBtn = (name, label = '', style = '') =>
  `<button data-tab="${name}" class="btn ${style}">${i(titles[name][0])}${label || titles[name][1]}</button>`;
const eyebrow = (s) => `<div class="kicker">${s}</div>`;
const iconBtn = (kind, name, attr) =>
  `<button class="circle" title="${name}" aria-label="${name}" ${attr}>${i(kind, 20)}</button>`;
const settingsBtn = () => iconBtn('gear', 'Settings', 'data-settings');
const audioBtn = () =>
  iconBtn(sound ? 'sound' : 'mute', sound ? 'Mute sounds' : 'Enable sounds', 'data-audio');
const lead = () => !state.party.length || state.party[0].id === state.me.id;
function chime(notes = [220, 330], vol = 0.04) {
  if (!sound) return;
  try {
    music ??= new AudioContext();
    notes.forEach((hz, n) => {
      const t = music.currentTime + n * 0.075,
        osc = music.createOscillator(),
        g = music.createGain();
      osc.frequency.value = hz;
      osc.type = 'sine';
      g.gain.setValueAtTime(0, t);
      g.gain.linearRampToValueAtTime(vol, t + 0.018);
      g.gain.exponentialRampToValueAtTime(0.0001, t + 0.7);
      osc.connect(g).connect(music.destination);
      osc.start(t);
      osc.stop(t + 0.71);
    });
  } catch {}
}
function toast(message, bad = false) {
  const t = $('#toast');
  clearTimeout(noticeTimer);
  t.className = bad ? 'show error' : 'show';
  t.textContent = message;
  noticeTimer = setTimeout(() => (t.className = ''), bad ? 6500 : 3200);
}
async function request(path, action) {
  const res = await fetch(
    '/api/' + path,
    action
      ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(action) }
      : { cache: 'no-store' },
  );
  const r = await res.json();
  if (!res.ok) throw Error(r.error || 'Could not reach the host.');
  return r;
}
// Narration can take a while on a local GPU. Let the player keep playing.
// Only the server can commit prose and only if its original scene still exists.
async function speak(text) {
  if (telling || waiting) return;
  const heroId = state.me.id;
  telling = true;
  draft.say = '';
  render();
  try {
    await request('action', { op: 'say', text, heroId });
    if (state.me?.id === heroId && screen !== 'table') toast('A new DM reply is in your journal.');
  } catch (err) {
    if (state.me?.id === heroId && !draft.say) draft.say = text;
    toast(err.message, true);
  } finally {
    telling = false;
    if (!lobby && state.me?.id === heroId && screen === 'table' && !state.battle) render();
    poll();
  }
}
async function send(action, next) {
  if (waiting) return false;
  if (action.op === 'battle' || action.op === 'retreat') {
    if (!state.battle) return false;
    Object.assign(action, {
      fightId: state.battle.id,
      round: state.battle.round,
      turnSeq: state.me.turnSeq || 0,
    });
  }
  if (state.me) action.heroId = state.me.id;
  waiting = true;
  revision++;
  const long = action.op === 'generate';
  if (long) {
    const busy = $('#busy');
    busy.hidden = false;
    busy.textContent = 'Writing the new world…';
  }
  try {
    const r = await request('action', action);
    if (long) $('#busy').hidden = true;
    const was = state?.battle;
    update(r);
    if (['create', 'switch', 'join', 'generate'].includes(action.op)) {
      lobby = '';
      draft = {};
      screen = next || 'table';
      chime([196, 293.66, 392, 493.88]);
    } else if (next) screen = next;
    if (action.op === 'plan') {
      draft.idea = '';
      draft.writing = false;
    }
    if (action.op === 'chat' && draft.chat === action.text) delete draft.chat;
    if (was && !state.battle) {
      screen = 'hunt';
      chime(state.me.result?.won ? [261, 392, 523, 659] : [196, 174, 131]);
    } else if (action.op === 'battle') chime(action.move === 'play' ? [164, 246] : [196, 293]);
    else chime([294, 392], 0.026);
    if (modal.open) modal.close();
    render();
    if (
      next ||
      (was && !state.battle) ||
      (!was && state.battle) ||
      action.op === 'travel' ||
      action.op === 'resolve'
    )
      window.scrollTo(0, 0);
    else if (action.op === 'plan') {
      $('.lv-current')?.scrollIntoView({ block: 'nearest' });
      $('.story-panel .choices button')?.scrollIntoView({ block: 'nearest' });
    } else if (action.op === 'story') {
      $('.transcript')?.scrollIntoView({ block: 'nearest' });
    }
    if (r.feedback && action.op !== 'plan') toast(r.feedback);
    else $('#toast').className = '';
    return true;
  } catch (err) {
    if (modal.open && modal.querySelector('.problem'))
      modal.querySelector('.problem').textContent = err.message;
    else toast(err.message, true);
    return false;
  } finally {
    waiting = false;
    $('#busy').hidden = true;
  }
}
function update(r) {
  if (state?.me?.id !== r.me?.id) draft = {};
  state = r;
  setArtState(r);
  deadline = Date.now() + 1000 * (r.seconds || 0);
}
// A studio dialog can make several writes in one visit. Apply each successful
// server view to the page behind it without replacing the open editor.
async function saveArtwork(action) {
  if (waiting) throw Error('A previous save is still finishing. Try again.');
  waiting = true;
  revision++;
  try {
    const r = await request('art', { ...action, heroId: state.me.id });
    update(r);
    render();
    return r;
  } finally {
    waiting = false;
  }
}
function navigate(name) {
  if (!titles[name]) return;
  $('#toast').className = '';
  screen = name;
  localStorage.setItem('screen', screen);
  lobby = '';
  chime([392], 0.022);
  render();
  window.scrollTo(0, 0);
}
function dialog(html) {
  modal.innerHTML = `<div class="dialog-top">${crest}${eyebrow('The Last Claim')}${iconBtn('close', 'Close', 'data-close')}</div>${html}<p class="problem" role="alert"></p>`;
  if (!modal.open) modal.showModal();
}
function settings() {
  dialog(`<h2>Settings</h2>
 <details><summary>How to play</summary>
 <h3>The Table</h3><p>Start a risky check and choose Try my own plan. Write an idea, preview the odds, then choose cards or a tool. A miss gives you another way forward. Choose Test my plan for a chance at a second roll instead. You can also ask the local DM about a plan and choose Try this idea during a check.</p>
 <h3>The Hunt</h3><p>Start at the quarry for an easy first fight. Check each enemy’s intent before spending actions. Select a card, then its target, or give an order for one turn. Select an optional omen or Blood Debt to take on a new risk for extra loot. In battle, open Tactics for the rules.</p>
 <h3>People and public works</h3><p>In Journal, open People to see who remembers your plans and who owes you a favor. Open Public works to see what your group can repair. Three hunts or paid contracts restore a site. You can also deliver ore for one step. New incidents pay bonuses while active.</p>
 <h3>Build a deck</h3><p>Claim rewards with the star. Swap a reserve card into your twelve-card deck, improve a pattern or pick a relic in the Forge. Eight marks can buy any relic. Mining at the quarry and mine gives ore for crafting.</p>
 <h3>Play together</h3><p>Join a friend’s world with their code. Meet in one place and open Party to group up. Each hero gets their own hand and rewards. Your whole party votes before a shared fight or final decision.</p></details>
 <div class="setting"><span>Game sounds</span>${audioBtn()}</div>
 <label class="setting art-toggle"><span>Show other players’ artwork and card names</span><input type="checkbox" data-visibility ${showOthers() ? 'checked' : ''}></label>
 ${state.me && !state.battle && !lobby ? `<div class="line"><button class="btn" data-studio="portrait">${i('image')} My artwork</button>${state.host ? '<button class="btn" data-studio="moderate">Host controls</button>' : ''}</div>` : ''}
 ${
   state.host
     ? `<form id="models"><h3>Local Dungeon Master</h3><p>Start LM Studio’s local server on the host. Use a chat model for world creation and freeform play. The rules and rewards are fixed by the game.</p>
 <label>Model ID<input name="model" list="model-list" value="${e(state.model)}" maxlength="240" placeholder="Leave blank for written scenes"></label>
 <datalist id="model-list"></datalist><div id="found" class="muted"></div>
 <div class="line"><button type="button" data-scan class="btn">Find models</button><button class="btn primary">Save model</button></div></form>`
     : '<p>The host controls the local Dungeon Master.</p>'
 }
 <p>Progress saves after every action. Use this browser on the same device when you return.</p>
 ${
   state.me && !state.battle
     ? `<h3>Campaigns</h3>${state.roster.map((r) => button({ op: 'switch', id: r.id }, e(r.name) + ' · ' + e(r.world), 'wide', r.id === state.me.id)).join('')}
 <div class="line">${state.host ? '<button class="btn" data-lobby="create">New adventure</button>' : ''}<button data-lobby="join" class="btn">Join world</button></div>`
     : ''
 }`);
}
function onboarding() {
  const { host, model, me } = state,
    mode = lobby || (host ? 'create' : 'join');
  const picked = state.themes.find((t) => t.id === draft.theme) || state.themes[0];
  const current = mode === 'join' ? null : picked;
  return `<main class="welcome" style="--realm:url('${scenery(state, 'town', current?.id || 'salt')}')">
 <div class="sky"></div><div class="glow"></div>
 <div class="corner">${me ? '<button class="btn" data-lobby="">Return to game</button>' : ''}${audioBtn()}${settingsBtn()}</div>
 <section class="start">
 <div class="mast">${crest}<span>${current && current.id !== 'salt' && mode === 'create' ? 'The Last Claim' : 'A tale of the returned'}</span></div>
 <h1>${mode === 'create' ? e(current.title) : 'The Last Claim'}</h1>
 <p class="opening">${mode === 'create' ? e(current.intro) : 'The night shift walked home this morning. The undertaker recognized all eleven miners. She buried them last winter.'}</p>
 <form id="hero" data-mode="${mode}">
 <div class="modes">${[
   ['create', 'New adventure'],
   ['generate', 'Create world'],
   ['join', 'Join world'],
 ]
   .filter((x) => host || x[0] === 'join')
   .map(
     ([k, title]) =>
       `<button type="button" data-lobby="${k}" class="${mode === k ? 'active' : ''}">${title}</button>`,
   )
   .join('')}</div>
 ${
   mode === 'generate'
     ? `<label>Your world<textarea required maxlength="1200" name="prompt" rows="2" placeholder="Describe a setting for the returning miners…">${e(draft.prompt)}</textarea></label>
 <p class="helper">Reimagine the cast, places and motive within this mystery. ${model ? 'Using ' + e(model) : '<button type="button" data-settings>Choose an LM Studio model first.</button>'}</p>`
     : ''
 }
 ${mode === 'join' ? '<label>Invitation or recovery code<input name="code" required maxlength="64" placeholder="From the host" autocomplete="off" value="' + e(draft.code) + '"></label>' : ''}
 ${themePick(state, picked, mode)}
 <label>Hero name<input autocomplete="off" name="name" ${mode === 'join' ? '' : 'required'} maxlength="24" placeholder="Enter a name" value="${e(draft.name)}"></label>
 <fieldset><legend>Choose your calling</legend><div class="callings">
 ${Object.entries(roles)
   .map(
     ([key, [title, text, pic]]) =>
       `<label class="calling"><input name="role" type="radio" ${(draft.role || 'warden') === key ? 'checked' : ''} value="${key}"><img alt="" src="art/${pic}.webp"><b>${title}</b><span>${text}</span><em>${i('check', 14)}</em></label>`,
   )
   .join('')}
 </div></fieldset>
 <div class="begin"><button name="mode" value="table" class="btn primary">${i('book', 20)} Enter the Table</button><button name="mode" value="hunt" class="btn">${i('sword', 20)} Start a Hunt</button></div>
 <p class="helper">One hero, shared progress. Switch between story and battles at any time outside a fight.</p>
 </form></section></main>`;
}
function header() {
  const { me: h, battle: b, invited } = state;
  return `<header><div class="navrow"><div class="brand">${crest}<span>The Last Claim</span></div>
 ${
   b
     ? `<div class="b-head">${e(h.name)} · Level ${h.level} ${roles[h.role][0]}${b.hard ? ' · Blood Debt +' + b.debt : ''}</div>`
     : `<nav aria-label="Game">${['table', 'hunt', 'map', 'deck', 'forge', 'journal', 'party'].map((name) => `<button data-tab="${name}" class="${screen === name || (screen === 'rewards' && name === 'deck') ? 'active' : ''}">${i(titles[name][0])}<span>${titles[name][1]}</span>${name === 'party' && invited ? '<sup>!</sup>' : ''}</button>`).join('')}</nav>`
 }
 <div class="navtools">${!b && h.offers.length ? tabBtn('rewards', String(h.offers.length), 'glint') : ''}${audioBtn()}${settingsBtn()}</div></div></header>`;
}
function profile() {
  const { me: h, lore: l } = state;
  return `<section class="profile"><button class="hero-image" data-studio="portrait" aria-label="Customize character and card artwork" title="Customize artwork"><img src="${heroFace(h.id, 'art/' + roles[h.role][2] + '.webp')}" alt=""><span>${i('image', 14)}</span></button><div><b>${e(h.name)}</b><span>Level ${h.level} ${roles[h.role][0]}</span></div>
 <div class="xp" title="Experience"><span>${h.level === 30 ? 'Master' : h.xp + ' / 100 XP'}</span><div><b style="width:${h.level === 30 ? 100 : h.xp}%"></b></div></div>
 <span class="where">${i('map')} ${e(l[h.location])}</span>
 <span title="Gold">${i('coin')} ${h.gold} gold</span><span title="Ore">${i('gem')} ${h.ore} ore</span><span title="Maker’s marks">${i('star')} ${h.marks} ${h.marks === 1 ? 'mark' : 'marks'}</span></section>`;
}
function travelList() {
  return `<div class="travel">${['town', ...sites].map((s) => button({ op: 'travel', site: s }, `<img src="${scenery(state, s)}" alt="">${e(state.lore[s])}${s === state.me.location ? i('check') : i('chevron')}`, s === state.me.location ? 'selected' : '', s === state.me.location || !lead())).join('')}</div>`;
}
function entries(items) {
  return items.map((m) => `<div class="entry"><b>${e(m.who)}</b><p>${e(m.text)}</p></div>`).join('');
}
function table() {
  const { lore: l, me: h, story: t } = state;
  const s = h.location;
  return `<div class="table-layout">
 <article class="story-panel">
 <div class="vista" style="--scene:url('${scenery(state, s)}')"><div>${eyebrow(e(l.title) + ' &nbsp; / &nbsp; ' + (state.outcome ? 'Aftermath' : 'Chapter I'))}<h1>${e(t.title)}</h1></div></div>
 <div class="prose">
 ${!h.log.length ? `<p class="lead">${e(l.intro)}</p>` : ''}
 <p class="scene">${e(t.scene)}</p>
 ${h.log.length ? `<div class="transcript">${entries(h.log.slice(-4))}</div>` : ''}
 ${t.check ? `<div class="challenge"><b>${e(t.check.title)}</b><p>${e(t.check.stake)}</p></div>` : ''}
 ${planPanel(state, draft)}
 <div class="choices">${t.choices.map((c) => button({ op: 'story', choice: c.id }, `<span><strong>${e(c.label)}</strong><small>${c.suggested ? 'DM suggestion · ' : ''}${e(c.hint)}</small></span>${i('chevron', 18)}`)).join('')}</div>
 ${t.ready ? `<button class="btn primary wide" data-decision="resolve" ${!lead() || state.reserved ? 'disabled' : ''}>${i('flag')} ${state.reserved ? 'Lift occupied' : !lead() ? 'Party leader decides' : 'Decide the mine’s fate · ' + outcomeName[t.ready]}</button>` : ''}
 ${state.online && telling ? '<p class="offline" role="status">The DM is writing… Changing this scene will discard the reply.</p>' : state.online ? `<form class="say" id="say"><textarea aria-label="Speak to the DM" required name="say" rows="2" maxlength="1200" placeholder="Tell the DM what you do…">${e(draft.say)}</textarea><button class="btn primary" aria-label="Send to DM">${i('arrow')}</button></form>` : `<div class="offline">${i('book')}<span>Written scenes · Local DM offline</span>${state.host ? '<button data-settings>Connect LM Studio</button>' : ''}</div>`}
 ${state.party.length ? '<small>Scene actions and replies appear in party chat. Your journal stays private.</small>' : ''}
 </div></article>
 <aside class="sidebar">
 <section>${eyebrow('Current lead')}<h3>${e(t.check?.title || l.mine)}</h3><p>${e(t.goal)}</p>${t.contract ? '<p>' + e(t.contract) + '</p>' : ''}${tabBtn('journal', 'Open journal', 'quiet')}</section>
 ${atTable(state)}
 <section>${eyebrow('Travel')} ${lead() ? travelList() : '<p>The party leader chooses your route.</p>'}${tabBtn('map', 'Region map', 'quiet')}</section>
 ${townWorks(state)}
 ${s !== 'town' ? `<section>${eyebrow('At this site')}${tabBtn('hunt', 'Prepare to fight', 'wide')}${s !== 'road' ? tabBtn('forge', 'Mine & forge', 'wide') : ''}</section>` : ''}
 ${state.party.length ? `<section>${eyebrow('Party')} ${entries(state.chat.slice(-2))}${tabBtn('party', 'Table talk', 'quiet')}</section>` : ''}
 </aside></div>`;
}
const debtRule =
  'Foes have 25% more health and hit heroes 2 harder. Each strike that wounds a hero adds 2 damage next round, up to 8. Take no hits for one round to clear the debt. Burn is exempt.';
function hunt() {
  const { lore: l, me: h, economy: ec, outcome: o } = state;
  const hard = !!draft.hard,
    omen = !!draft.omen,
    rule = state.omen;
  const mineFoe = { rescue: 'Debt collector', bounty: 'Salt revenant', expose: 'Strikebreaker' }[o] || l.boss;
  const tip = {
    quarry: 'Learn the work song. Return here for ore and shield relics.',
    road: 'Recover the payroll ledger. Open a path to expose the foreman.',
    mine: o
      ? {
          rescue: 'Collectors guard the rich seam. Earn two extra ore.',
          expose: 'Hold the council line for an extra mark.',
          bounty: 'Defend the company’s claim for its gold premium.',
        }[o]
      : 'Decide the fate of the returned. The outcome changes this world.',
  };
  return `<div class="section-title"><div>${eyebrow('Choose a destination')}<h1>The Hunt</h1></div><span>${lead() ? 'Every clear earns a card choice and a maker’s mark.' : 'The leader proposes a hunt for the party.'}</span></div>
 ${
   lead()
     ? `<div class="lv-risks">
        <div class="lv-switch">
         <button class="btn" data-hard aria-pressed="${hard}">${i(hard ? 'check' : 'skull')} Blood Debt</button>
         <button class="btn" data-omen aria-pressed="${omen}">${i(omen ? 'check' : 'spark')} ${e(rule.name)}</button>
        </div>
        <div>${hard ? e(debtRule) + ' Earn one extra mark per victory.' : omen ? `<b>${e(rule.bonus)} on victory.</b> ${e(rule.rule)} ${o ? '' : 'Unavailable at the lift until the chapter ends.'}` : 'Choose an optional challenge for your next hunt. Select it again to return to normal.'}</div>
       </div>`
     : ''
 }
 ${h.push ? `<div class="banner">${e(l[h.push.site])}${h.push.hard ? ' · Blood Debt' : h.push.omen ? ' · ' + e(rule.name) : ''} · Double base resources. Your last victory is safe. ${button({ op: 'push' }, 'Risk the bonus · Tier ' + h.push.tier, '', !lead())}</div>` : ''}
 ${notice(state)}
 <div class="sites">${sites
   .map((s, index) => {
     const d = ec.sites[s],
       limit = state.maxTier[s],
       t = Math.min(draft['tier' + s] || limit, limit),
       boss = s === 'mine' && !o,
       purse = ec.purses[t - 1];
     return `<article class="site">
   <div class="vista" style="--scene:url('${scenery(state, s)}')"><div>${eyebrow(['Expedition', 'Ambush', 'Boss encounter'][index])}<h2>${e(l[s])}</h2></div></div>
   <div class="site-body">
   <div class="opponent"><img src="art/${[13, 14, o === 'bounty' ? 13 : o === 'rescue' ? 14 : 12][index]}.webp" alt=""><div><b>${e([l.quarry_foe, l.road_foe, mineFoe][index])}</b><small>${h.mastery[s]} ${h.mastery[s] === 1 ? 'clear' : 'clears'} · ${d.next ? 'Next tier in ' + (d.next - h.mastery[s]) : 'Mastered'}</small></div></div>
   <p>${e(tip[s])}</p>
   <div class="tier"><label>Difficulty <select data-tier="${s}" aria-label="${e(l[s])} difficulty">${Array.from({ length: limit }, (_, k) => `<option ${k + 1 === t ? 'selected' : ''} value="${k + 1}">Tier ${k + 1}</option>`).join('')}</select></label><span>${h.level < ec.level_cap ? purse.xp + ' XP · ' : ''}${purse.gold + (o === 'bounty' ? 7 : 0)} gold</span></div>
   ${localProject(state, s)}
   <details><summary>Relic drops · ${purse.chance}%</summary>${d.relics.map((id) => `<p><b>${e(ec.relics[id].name)}</b> ${e(ec.relics[id].text)}</p>`).join('')}<p>Commission one for ${ec.commission} marks at the forge.</p></details>
   ${boss ? `<button class="btn primary wide" data-decision="hunt" ${!lead() || state.reserved ? 'disabled' : ''}>${i('bell')}${state.reserved ? 'Lift occupied' : omen ? 'Approach without omen' : 'Approach the lift'}</button>` : button({ op: 'hunt', site: s, tier: t, hard, omen }, i('sword') + (state.party.length ? 'Propose hunt' : 'Start hunt'), 'primary wide', !lead())}</div></article>`;
   })
   .join('')}</div>
 ${o && lead() ? `<div class="practice"><span>Revisit the original lift encounter without changing history or earning loot.</span><button class="btn" data-decision="practice">${i('sword')} Practice at ${e(l.mine)}</button></div>` : ''}`;
}
function decision(op) {
  const { lore: l, story: t, maxTier } = state;
  const plans = {
    rescue: [
      `Protect ${e(l.ada)}`,
      'Open the lift and keep her alive. Unlock a rich seam and draw the collectors’ attention.',
    ],
    bounty: ['Claim the bounty', `${e(l.ada)} dies. The company pays a premium on future jobs.`],
    expose: [
      `Expose ${e(l.boss)}`,
      'Use the ledger to break the company’s grip. The council pays extra marks at the mine.',
    ],
  };
  const tier = Math.min(draft.tiermine || maxTier.mine, maxTier.mine);
  if (op === 'practice') {
    dialog(
      `<h2>Practice at ${e(l.mine)}</h2><p>Tier ${tier}${draft.hard ? ' · Blood Debt' : ''} · These battles do not affect rewards, quests or the fate of the town.</p><div class="choices">${Object.entries(
        plans,
      )
        .map(([key, [name]]) =>
          button({ op, site: 'mine', tier, approach: key, hard: !!draft.hard }, name + i('arrow')),
        )
        .join('')}</div>`,
    );
    return;
  }
  dialog(`<h2>${e(l.mine)}</h2><p class="permanent">${i('flag')} A victory here permanently changes the world for everyone.</p>
 ${op === 'hunt' ? '<p>Take a stand in a tier ' + tier + ' boss encounter.' + (draft.hard ? ' Blood Debt is active. Bring upgrades and a companion.' : '') + '</p>' : '<p>Resolve the chapter through your actions at the Table.</p>'}
 <div class="choices">${Object.entries(plans)
   .filter(([key]) => op === 'hunt' || key === t.ready)
   .map(([key, [name, text]]) => {
     const locked = key === 'expose' && !state.ledger && op === 'hunt';
     return button(
       { op, site: 'mine', tier, approach: key, hard: op === 'hunt' && !!draft.hard },
       `<span><strong>${name}</strong><small>${locked ? 'Find the ledger on ' + e(l.road) + ' first.' : text}</small></span>${i(locked ? 'lock' : 'arrow')}`,
       '',
       locked || !lead(),
     );
   })
   .join('')}</div>`);
}
function journal() {
  const { lore: l, story: t, me: h } = state;
  const log = `<div class="two"><div class="panel"><h2>Field notes</h2>
 <p class="lead">${e(t.goal)}</p>${t.facts.map((f) => `<div class="fact">${i('spark', 16)}<span>${e(f)}</span></div>`).join('')}
 <h3>World chronicle</h3><p>${e(l.premise)}</p>${state.news.map((note) => '<div class="fact">' + i('flag') + '<span>' + e(note) + '</span></div>').join('')}
 <h3>Codex</h3>${[[l.nell, 'Daughter of ' + l.ada + '. The work song is a family signal.'], [l.ada, 'A miner seen after the burial of the night shift.'], [l.boss, 'Foreman at ' + l.mine + '.'], [l.company, 'The employer paying for the returned.'], ...['town', ...sites].filter((s) => s === 'town' || s === h.location || h.seen?.includes(s)).map((s) => [l[s], { town: 'Home of the weighhouse and the undertaker.', road: 'A guarded route used to transport the company’s accounts.', quarry: 'Ore seams and the voices of a lost shift.', mine: 'The bell above the cage lift calls the dead back to work.' }[s]])].map(([name, bio]) => `<details><summary>${e(name)}</summary><p>${e(bio)}</p></details>`).join('')}</div>
 <div class="panel"><h2>Recent entries</h2><p>Newest first · Private to ${e(h.name)}</p>${entries(h.log.slice().reverse()) || '<p>Your first action will appear here.</p>'}</div></div>`;
  return `<div class="section-title"><div>${eyebrow(e(l.title))}<h1>Journal</h1></div>${tabBtn('table', 'Return to the Table')}</div>${journalPanel(state, draft.notes || 'log', draft.person, log)}`;
}
function party() {
  const { host, invite, me: h, lore: l, others, party: p, invited, chat } = state;
  return `<div class="section-title"><div>${eyebrow(e(l.title))}<h1>Party</h1></div><span>${p.length || 1} / 4 heroes grouped</span></div>
 <div class="two"><section class="panel">
 ${
   host
     ? `<h2>Invite a friend</h2><p>Launch with host.bat and share your private network address. Your friend can enter this one-use code under Join world.</p>
 <div class="line"><code>${e(invite)}</code><button class="btn" data-copy>Copy</button>${button({ op: 'rotate' }, 'Renew', 'quiet')}</div><p>Only share with people you trust. A new code appears after each join.</p>`
     : ''
 }
 ${invited ? `<div class="banner">${e(invited.name)} invited you. ${button({ op: 'accept' }, 'Join party', 'primary')}${button({ op: 'decline' }, 'Decline')}</div>` : ''}
 <div class="line"><h3>Your party</h3><button type="button" class="btn quiet" data-studio="portrait">${i('image', 16)} Customize art</button></div>
 ${(p.length ? p : [h]).map((m, n) => person(m, n ? 'Member' : 'Leader')).join('')}
 ${p.length ? button({ op: 'leave' }, 'Leave party', 'quiet') : ''}
 <h3>Other heroes</h3><p>Meet on the same tile to invite someone. After grouping, the leader travels for everyone.</p>
 ${others.map((m) => person(m, m.free ? button({ op: 'invite', id: m.id }, 'Invite', '', !lead() || m.location !== h.location) : 'Busy')).join('') || '<p>No other heroes here yet.</p>'}</section>
 <section class="panel"><h2>Table talk</h2><p>Shared by the party. Sending a message here never calls the DM.</p>
 ${p.length ? `<div class="chat">${entries(chat)}</div><form id="chat" class="say"><input aria-label="Party message" name="chat" required maxlength="500" value="${e(draft.chat)}" placeholder="Message the party…"><button class="btn primary">Send</button></form>` : '<p>Form a party to start talking.</p>'}</section></div>`;
}
function person(m, n) {
  return `<div class="person"><button data-inspect="${e(m.id)}" aria-label="View ${e(m.name)}’s profile" title="View profile"><img alt="" src="${heroFace(m.id, 'art/' + roles[m.role][2] + '.webp')}"></button><div><button data-inspect="${e(m.id)}" class="person-name"><b>${e(m.name)}</b>${i('chevron', 14)}</button><small>Lv. ${m.level} ${roles[m.role][0]} · ${e(state.lore[m.location])}</small></div>${n}</div>`;
}
function vote() {
  const v = state.vote,
    p = v.plan;
  return `<section class="banner"><div><b>${v.yes.length} of ${state.party.length} ready · ${e(state.lore[p.site])} · ${p.op === 'resolve' ? 'Table resolution' : 'Tier ' + p.tier}</b>
 ${p.omen ? `<p>${e(state.omen.name)} · ${e(state.omen.rule)} ${e(state.omen.bonus)} on victory.</p>` : ''}
 ${p.hard ? `<p>Blood Debt · ${debtRule} ${p.op === 'practice' ? '' : 'Win one extra mark.'}</p>` : ''}
 ${p.op === 'practice' ? `<p>Practice · ${outcomeName[p.approach]} · No loot or lasting changes.</p>` : p.approach ? `<p>Permanent world decision · ${outcomeName[p.approach]} · ${e({ rescue: 'Save ' + state.lore.ada, bounty: state.lore.ada + ' dies', expose: 'Expose ' + state.lore.boss }[p.approach])}</p>` : ''}
 </div>${!v.yes.includes(state.me.id) ? button({ op: 'vote', id: v.id, yes: true }, 'Confirm', 'primary') : ''}${button({ op: 'vote', id: v.id, yes: false }, 'Cancel')}</section>`;
}
function result() {
  const h = state.me,
    r = h.result;
  return `<section class="panel results"><div class="vista" style="--scene:url('${scenery(state, r.site)}')"><div>${eyebrow(e(state.lore[r.site]) + ' · Tier ' + r.tier)}<h1>${r.practice ? (r.won ? 'Practice victory' : 'Practice ended') : r.won ? (r.change ? 'Chapter complete' : 'Victory') : 'Retreat'}</h1></div></div>
 <div class="prose">${r.change ? '<p class="lead">' + e(r.change) + '</p>' : ''}<p>${e(r.text)}</p>
 ${r.progress ? `<p class="lv-progress">${i('pick', 17)} ${e(r.progress)}</p>` : ''}
 ${playedCards(r.plays || [])}
 ${r.last.length ? `<details><summary>Final actions</summary>${r.last.map((text) => '<p>' + e(text) + '</p>').join('')}</details>` : ''}
 <div class="line">${!r.practice && h.offers.length ? button({ op: 'dismiss' }, 'Choose a card', 'primary').replace('data-action', 'data-next="rewards" data-action') : ''}
 ${button({ op: 'dismiss', bank: !r.practice }, r.won && !r.practice ? 'Bank & return' : 'Return to hunts', '').replace('data-action', 'data-next="hunt" data-action')}
 ${button({ op: 'dismiss' }, 'Back to the Table', 'quiet').replace('data-action', 'data-next="table" data-action')}</div>
 ${!r.practice && h.push && lead() ? `<div class="banner"><span>Try tier ${h.push.tier}${h.push.hard ? ' with Blood Debt' : h.push.omen ? ' with ' + e(state.omen.name) : ''} for double base resources. Previous loot is safe.</span>${button({ op: 'push' }, 'Risk the bonus')}</div>` : ''}
 </div></section>`;
}
function squadTalk() {
  return `<section class="squad"><div class="chat" aria-live="polite">${entries(state.chat.slice(-8)) || '<p>Inspect a combatant to call a target for your party.</p>'}</div>
 <form id="chat" class="say"><input aria-label="Party message" name="chat" required maxlength="500" value="${e(draft.chat)}" placeholder="Coordinate with your party…"><button class="btn">Send</button></form></section>`;
}
function render() {
  const active = document.activeElement,
    focus = active?.getAttribute('name'),
    pos = active?.selectionStart;
  applyBackdrop(lobby ? null : state.me);
  if (lobby || !state.me) {
    game.innerHTML = onboarding();
    return;
  }
  const { me: h, battle: b } = state;
  localStorage.setItem('screen', screen);
  const view = b
    ? battle(state, send)
    : h.result
      ? result()
      : (
          { table, hunt, map: () => atlas(state), party, journal }[screen] ||
          (() => gear(state, send, screen))
        )();
  game.innerHTML =
    header() +
    `<main class="frame ${b ? 'combat-frame' : ''}">${b ? '' : profile()}${state.vote ? vote() : ''}${state.invited && !b && screen !== 'party' ? '<div class="banner">Party invitation from ' + e(state.invited.name) + tabBtn('party', 'View invitation') + '</div>' : ''}${view}${b && state.party.length ? squadTalk() : ''}</main>`;
  if (b) bindBattle(state, send);
  else if (!h.result) {
    if (['deck', 'forge', 'rewards'].includes(screen)) bindGear(state, send, screen);
    if (screen === 'map') bindAtlas(state, send);
  }
  if (focus && ['say', 'chat', 'idea'].includes(focus)) {
    const el = $('[name="' + focus + '"]');
    if (el) {
      el.focus({ preventScroll: true });
      el.setSelectionRange(pos, pos);
    }
  }
  for (const q of ['.transcript', '.chat']) if ($(q)) $(q).scrollTop = $(q).scrollHeight;
}
document.addEventListener('input', (ev) => {
  const k = ev.target.name;
  if (['name', 'role', 'code', 'say', 'chat', 'prompt', 'idea'].includes(k)) draft[k] = ev.target.value;
});
document.addEventListener('change', (ev) => {
  if (ev.target.name === 'theme') {
    draft.theme = ev.target.value;
    render();
    $('#realm')?.focus({ preventScroll: true });
    return;
  }
  if (ev.target.hasAttribute('data-visibility')) {
    setShowOthers(ev.target.checked);
    render();
  }
  if (ev.target.dataset.tier) {
    draft['tier' + ev.target.dataset.tier] = Number(ev.target.value);
    render();
  }
});
document.addEventListener('submit', (ev) => {
  ev.preventDefault();
  const f = ev.target,
    data = Object.fromEntries(new FormData(f));
  if (f.id === 'hero') send({ ...data, op: f.dataset.mode }, ev.submitter?.value || 'table');
  if (f.id === 'models') send({ ...data, op: 'model' });
  if (f.id === 'plan') send({ op: 'plan', text: data.idea });
  if (f.id === 'say') speak(data.say);
  if (f.id === 'chat') send({ op: 'chat', text: data.chat });
});
document.addEventListener('click', async (ev) => {
  const b = ev.target.closest('button');
  if (!b || b.disabled) return;
  const d = b.dataset;
  if ('writePlan' in d) {
    draft.writing = !draft.writing;
    render();
    if (draft.writing) $('#plan-text')?.focus();
    else $('[data-write-plan]')?.focus({ preventScroll: true });
  } else if (d.notes) {
    draft.notes = d.notes;
    draft.person = d.person;
    if (screen === 'journal') render();
    else navigate('journal');
  } else if (d.contribute) {
    const html = confirmOre(state, d.contribute);
    if (html) dialog(html);
  } else if ('studio' in d) {
    if (!state.me || state.battle) return;
    if (modal.open) modal.close();
    revision++;
    openStudio({
      state,
      slot: d.studio,
      save: saveArtwork,
      refresh: () => request('state'),
      onClose: () => {
        render();
        poll();
      },
    });
  } else if (d.inspect) {
    const who = [state.me, ...state.party, ...state.others].find((m) => m.id === d.inspect);
    if (who) dialog(profileSheet(who, state));
  } else if (d.action) {
    const a = JSON.parse(d.action);
    await send(a, d.next);
  } else if (d.tab) {
    if (state.me.result && !state.battle) await send({ op: 'dismiss' }, d.tab);
    else navigate(d.tab);
  } else if (d.decision) decision(d.decision);
  else if ('omen' in d) {
    draft.omen = !draft.omen;
    draft.hard = false;
    render();
    $('[data-omen]')?.focus({ preventScroll: true });
  } else if ('hard' in d) {
    draft.omen = false;
    draft.hard = !draft.hard;
    render();
    $('[data-hard]')?.focus({ preventScroll: true });
  } else if ('settings' in d) settings();
  else if ('close' in d) modal.close();
  else if ('lobby' in d) {
    modal.close();
    lobby = d.lobby;
    render();
  } else if ('audio' in d) {
    sound = !sound;
    localStorage.setItem('audio', sound ? 'on' : 'off');
    chime();
    document.querySelectorAll('[data-audio]').forEach((x) => (x.outerHTML = audioBtn()));
  } else if ('copy' in d) {
    try {
      await navigator.clipboard.writeText(state.invite);
      toast('Code copied.');
    } catch {
      toast('Select the code to copy it.', true);
    }
  } else if ('scan' in d) {
    const found = $('#found');
    found.textContent = 'Looking for LM Studio…';
    try {
      const { models } = await request('models');
      if (!found.isConnected) return;
      found.textContent = models.length
        ? 'Choose a model below.'
        : 'No chat models found. Load a model in LM Studio and retry.';
      if (models.length) {
        const select = document.createElement('select');
        select.setAttribute('aria-label', 'Available models');
        models.forEach((m) => select.add(new Option(m, m)));
        select.onchange = () => ($('#models input').value = select.value);
        found.append(select);
        select.onchange();
      }
    } catch (err) {
      found.textContent = err.message;
    }
  }
});
function fingerprint(r) {
  return JSON.stringify(r, (k, v) => (['seconds', 'gather_in', 'feedback'].includes(k) ? undefined : v));
}
async function poll() {
  if (waiting || lobby || modal.open || $('#art-studio[open]')) return;
  const id = ++revision;
  try {
    const r = await request('state');
    if (waiting || id !== revision) return;
    const changed = fingerprint(state) !== fingerprint(r);
    const transition = !!state?.battle !== !!r.battle || !!state?.me?.result !== !!r.me?.result;
    update(r);
    if (changed) render();
    if (transition) window.scrollTo(0, 0);
    document.body.classList.remove('disconnected');
  } catch (err) {
    if (!state) game.innerHTML = '<div class="load">Could not open the game. Is the host running?</div>';
    document.body.classList.add('disconnected');
    console.warn(err);
  }
}
poll();
document.addEventListener('visibilitychange', () => {
  if (!document.hidden) poll();
});
setInterval(() => {
  if (!document.hidden) poll();
}, 1600);
setInterval(() => {
  document
    .querySelectorAll('[data-countdown]')
    .forEach((el) => (el.textContent = Math.max(0, Math.ceil((deadline - Date.now()) / 1000))));
}, 500);
