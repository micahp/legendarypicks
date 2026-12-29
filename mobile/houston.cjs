function isHouston(p) {
  return p.homeState === 'TX' && /^(houston|alief)$/i.test(String(p.hometown || '').trim());
}
module.exports = { isHouston };
