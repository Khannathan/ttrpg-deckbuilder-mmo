// Views shared by the Table, journal, map and Hunt. Only bundled art is
// selected by a theme. Every string from a campaign is rendered as text.
import { esc as e, icon as i } from './common.js';

export function scenery(state, site, theme = state.projects?.theme.id) {
  const prefix = theme === 'ash' || theme === 'tide' ? theme + '-' : '';
  const key = ['town', 'road', 'quarry', 'mine'].includes(site) ? site : 'town';
  return 'art/' + prefix + key + '.webp';
}
const rune = { salt: 'gem', ash: 'fire', tide: 'spark' };
const action = (payload, label, next = '') =>
  `<button class="btn" data-action="${e(JSON.stringify(payload))}" ${next ? 'data-next="' + next + '"' : ''}>${label}</button>`;
const section = (name) => `data-notes="${name}"`;
const lead = (s) => !s.party.length || s.me.id === s.party[0].id;
const meter = (x) =>
  `<div class="lv-meter" aria-hidden="true">${Array.from({ length: x.target }, (_, n) => `<b class="${n < x.progress ? 'lit' : ''}"></b>`).join('')}</div>`;

export function themePick(s, chosen, mode) {
  if (mode === 'join') return '';
  return `<div class="lv-world">
    <label for="realm">${mode === 'create' ? 'Adventure' : 'World omen'}</label>
    <select id="realm" name="theme">
    ${s.themes.map((t) => `<option value="${t.id}" ${t.id === chosen.id ? 'selected' : ''}>${e(mode === 'create' ? t.title : t.name)}</option>`).join('')}
    </select>
    <span>${i(rune[chosen.id], 16)} ${mode === 'create' ? e(chosen.name) + ' · ' : ''}${e(chosen.threat)} ${e(chosen.reward)}</span>
  </div>`;
}

export function planPanel(s, draft) {
  const t = s.story,
    plan = t.plan;
  if (plan?.attached)
    return `<div class="lv-current"><b>${i('spark', 16)} Your plan</b><p>${e(plan.text)}</p><small>${plan.direct ? 'Choose a method below to attempt it. Your witness will remember the result.' : 'Test the idea below to earn a second roll on a future check.'}</small></div>`;
  if (!t.canPlan) return '';
  const example = {
    town: 'I hide a message in the rhythm of the song.',
    quarry: 'I tap the salt along the cracks until it sings.',
    road: 'I distract the clerk by disputing a toll.',
    mine: 'I use the whistle to signal the lift keeper.',
  };
  const contact = s.witnesses.contacts.find((c) => c.here);
  return `<div class="lv-plan">
    <button class="lv-plan-toggle" data-write-plan aria-expanded="${!!draft.writing}">${i('spark', 17)} ${draft.writing ? 'Set the draft aside' : 'Try my own plan'}${i(draft.writing ? 'minus' : 'plus', 15)}</button>
    ${
      draft.writing
        ? `<form id="plan">
     <label for="plan-text">How do you try it?</label>
     <textarea id="plan-text" name="idea" required maxlength="1200" rows="2" placeholder="${e(example[s.me.location])}">${e(draft.idea)}</textarea>
     <small>${t.check ? 'Choose cards or tools next.' : 'Next, preview the chance to gain a second roll.'} ${e(contact.name)} can witness the result. ${s.party.length ? 'Your party can see the plan. ' : ''}The rules resolve the action offline.</small>
     <button type="submit" class="btn primary">Preview plan ${i('arrow', 16)}</button>
    </form>`
        : ''
    }
  </div>`;
}

function witnessRecord(s, m) {
  return `<article class="lv-record">
    <b class="${m.success ? 'lv-good' : 'lv-miss'}">${i(m.success ? 'check' : 'flag', 15)} ${m.success ? 'Succeeded' : 'Setback'} · ${e(s.lore[m.site])}</b>
    <p>${e(m.action)}</p>
    <span>${e(m.purpose)}</span>
    <small>Witnessed by ${e(m.witnesses.join(', '))}</small>
  </article>`;
}
function contactActions(s, c) {
  if (c.canClaim) return action({ op: 'visit', contact: c.id }, i('heart', 16) + ' Accept favor');
  if (!c.here && lead(s))
    return action({ op: 'travel', site: c.site }, i('map', 16) + ' Travel to ' + e(s.lore[c.site]), 'table');
  return '';
}
export function atTable(s) {
  const c = s.witnesses.contacts.find((c) => c.here);
  const recent = s.witnesses.memories.find((m) => m.contact === c.id);
  return `<section class="lv-here">
    <button class="lv-face" ${section('people')} data-person="${c.id}" title="Open record">
      <img alt="" src="art/${c.id}.webp"><span><b>${e(c.name)}</b><small>${e(c.role)} · ${e(c.standing)}</small></span>${i('chevron', 17)}
    </button>
    <p>${e(c.reaction)}</p>
    ${recent ? `<button class="lv-link" ${section('people')} data-person="${c.id}">${i('eye', 15)} Saw your last ${recent.success ? 'success' : 'setback'}</button>` : ''}
    ${c.canClaim ? contactActions(s, c) : ''}
  </section>`;
}
function people(s, person) {
  const w = s.witnesses;
  const local = w.contacts.find((c) => c.id === person) || w.contacts.find((c) => c.here);
  const memories = w.memories.filter((m) => m.contact === local.id);
  return `<div class="lv-people">
   <div class="lv-faces">${w.contacts
     .map(
       (c) => `
    <button class="lv-face" data-person="${c.id}" ${section('people')} aria-pressed="${local.id === c.id}">
      <img alt="" src="art/${c.id}.webp">
      <span><b>${e(c.name)}</b><small>${e(c.standing)}${c.canClaim ? ' · Favor' : ''}</small></span>
    </button>`,
     )
     .join('')}</div>
    <section class="lv-contact panel">
     <img class="lv-paint" src="art/${local.id}.webp" alt="${e(local.name)}">
     <div>
       <div class="kicker">${e(local.role)} · ${e(s.lore[local.site])}</div>
       <h2>${e(local.name)}</h2>
       <p class="lead">${e(local.reaction)}</p>
       <p>${e(local.belief)}</p>
       <p class="lv-aid">${i('heart', 15)} ${e(local.help)}</p>
       ${contactActions(s, local)}
     </div>
    </section>
    <section class="panel lv-memory">
     <div class="kicker">Private to ${e(s.me.name)}</div><h3>What ${e(local.name)} saw</h3>
     ${local.id === 'nell' && w.promise ? `<div class="fact">${i('bell', 17)} ${e(w.promise)}</div>` : ''}
     ${memories.map((m) => witnessRecord(s, m)).join('') || `<p>Test a plan at ${e(s.lore[local.site])}. Successes and setbacks will appear here, along with who saw them.</p>`}
    </section>
   </div>`;
}

export function localProject(s, key) {
  const w = s.projects.sites[key],
    x = s.projects.event;
  if (!w) return '';
  const urgent = x?.site === key;
  return `<button class="lv-mini" ${section('works')}>
   <strong>${i(urgent ? 'bell' : w.complete ? 'check' : 'pick', 15)} ${e(urgent ? x.name : w.name)} ${i('chevron', 15)}</strong>
   <span>${urgent ? e(x.reward) + ' · ' + x.progress + '/' + x.target + ' responses' : w.complete ? e(w.benefit) : w.progress + '/' + w.target + ' repaired · ' + e(w.benefit) + ' when open'}</span></button>`;
}
export function notice(s) {
  const x = s.projects.event;
  if (!x) return '';
  return `<button class="lv-notice" ${section('works')}>
    ${i('bell', 21)}<span><strong>${e(x.name)} · ${e(s.lore[x.site])}</strong><small>${e(x.reward)} · ${x.progress}/${x.target} responses · ${e(x.risk)}</small></span>${i('chevron')}
  </button>`;
}
export function townWorks(s) {
  const count = Object.values(s.projects.sites).filter((c) => c.complete).length;
  return `<section class="lv-side"><div class="kicker">Shared world</div>
  ${notice(s) || `<p>${e(s.projects.theme.threat)}</p>`}
  ${localProject(s, s.me.location)}
  <button class="lv-link" ${section('works')}>${i('pick', 16)} Public works · ${count} / 3 restored</button></section>`;
}
function works(s) {
  const { theme, sites, event: x } = s.projects;
  return `<section class="lv-crisis">
    <div>
     <div class="kicker">${i(rune[theme.id], 16)} ${e(theme.name)} · ${x ? 'Incident at ' + e(s.lore[x.site]) : 'Shared progress'}</div>
     <h2>${e(x?.name || 'Repair the region')}</h2>
     <p>${e(x?.scene || theme.threat)} ${x ? '' : e(theme.reward) + ' Restore a site to unlock incidents.'}</p>
    </div>
    <div>${x ? `<b>${e(x.reward)} per response · ${x.progress}/${x.target} resolved</b>${meter(x)}<small>${e(x.risk)}</small>` : ''}
      <p>Win a hunt or collect pay for a contract at the site. One party advances the work once. Each hero keeps their rewards.</p>
    </div>
  </section>
  <div class="lv-works">${Object.values(sites)
    .map(
      (w) => `<article class="site">
    <div class="vista" style="--scene:url('${scenery(s, w.site)}')"><div>
      <div class="kicker">${e(s.lore[w.site])}</div><h2>${e(w.name)}</h2>
    </div></div>
    <div class="site-body">
      <b>${w.complete ? 'Restored' : w.progress + ' / ' + w.target + ' repaired'}</b>
      ${meter(w)}
      <p>${e(w.scene)}</p>
      <strong class="lv-good">${w.complete ? 'Active' : 'When restored'} · ${e(w.benefit)}</strong>
      ${w.contributors.length ? `<small>Helped by ${w.contributors.map((c) => e(c.name) + (c.count > 1 ? ' × ' + c.count : '')).join(', ')}</small>` : ''}
      <div class="lv-work-end">
       ${w.canDonate ? `<button class="btn" data-contribute="${w.site}">${i('gem', 16)} Deliver ${w.cost} ore</button>` : !w.complete ? `<small>${e(w.reason)}</small>` : ''}
       ${w.site === s.me.location ? '<button class="btn quiet" data-tab="table">Visit the Table</button>' : lead(s) ? action({ op: 'travel', site: w.site }, i('map', 16) + ' Travel', 'table') : ''}
      </div>
    </div>
   </article>`,
    )
    .join('')}</div>
   <p class="lv-foot">One delivery per site from the whole world. Only completed objectives advance incidents. There’s no countdown while you’re away.</p>`;
}
export function confirmOre(s, key) {
  const w = s.projects.sites[key];
  if (!w?.canDonate) return '';
  return `<div class="kicker">${e(s.lore[key])}</div><h2>Help repair the ${e(w.name)}?</h2><p>Deliver ${w.cost} of your ${s.me.ore} ore to move the work from ${w.progress} to ${w.progress + 1} of ${w.target}. This uses the world’s one supply delivery at this site. Your teammates keep their ore.</p>
    <div class="line">${action({ op: 'contribute', site: key, progress: w.progress }, i('gem') + ' Confirm delivery')}<button data-close class="btn quiet">Cancel</button></div>`;
}
export function journalPanel(s, tab, person, log) {
  const pages = { log: 'Field notes', people: 'People', works: 'Public works' };
  return `<div class="lv-index" aria-label="Journal sections">${Object.entries(pages)
    .map(([id, label]) => `<button ${section(id)} aria-pressed="${tab === id}">${label}</button>`)
    .join('')}</div>
    ${tab === 'people' ? people(s, person) : tab === 'works' ? works(s) : log}`;
}
