// Only validated host-issued image identifiers can form an image URL.
// Choosing to hide shared art prevents requests for it, as well as hiding aliases.
let view = null;
export function setArtState(state) {
  view = state;
}
export function artURL(id) {
  return typeof id === 'string' && /^[a-f0-9]{64}$/.test(id) ? '/api/art/' + id : '';
}
export function showOthers() {
  return globalThis.localStorage?.getItem('lc.hideSharedArt') !== 'yes';
}
export function setShowOthers(value) {
  globalThis.localStorage?.setItem('lc.hideSharedArt', value ? 'no' : 'yes');
}
function visible(id) {
  if (!id || !view?.me) return;
  if (id === view.me.id) return view.me;
  return showOthers() ? view.artPublic?.[id] : null;
}
export function heroArt(heroId, slot, fallback = '') {
  return artURL(visible(heroId)?.art?.[slot]) || fallback;
}
export function heroFace(heroId, fallback) {
  return heroArt(heroId, 'portrait', heroArt(heroId, 'full', fallback));
}
export function heroAlias(heroId, slot) {
  return visible(heroId)?.aliases?.[slot] || '';
}
