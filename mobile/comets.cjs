const opener = Date.parse('2027-05-07T18:30:00-05:00');
const years = {
  1997: 'Cynthia Cooper scored 25 against New York in the single-game final. Houston won the first title in WNBA history.',
  1998: 'Phoenix took the first game of the Finals. Houston won the next two to defend its title.',
  1999: 'Teresa Weatherspoon stunned Houston with a half-court shot in Game 2. The Comets came back the next day and beat New York in Game 3.',
  2000: 'Houston swept New York. Cooper finished the run with four Finals MVP awards in four seasons.'
};
function recordPick(team, now = Date.now()) {
  if (!(now < opener) || !['Houston','New York'].includes(team)) return null;
  return { team, at: now };
}
module.exports = { opener, years, recordPick };
