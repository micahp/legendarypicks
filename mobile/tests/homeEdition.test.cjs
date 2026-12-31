const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const h=require('../homeData.cjs');
const {teamColor,COLORS}=require('../teamColors.cjs');

const API='https://legendarypicks.xyz/api';
const lead=(images)=>({lead:{league:'nba',headline:'Aaron Nesmith made 16 threes in five games.',body:'Body.',
  header:'Indiana Pacers at Utah Jazz · Sat, Dec 26 · 4:00 pm CT',start_time:'2026-12-26T22:00:00Z',frozen:false,
  images,featured:{player:'Aaron Nesmith',player_id:25160,team:'IND'}}});

test('the lead reads the edition and has no picture when the library approved none',()=>{
  const l=h.editionLead(lead({mobile:null}),API);
  assert.equal(h.HOME_PATHS.edition,'/home/edition');
  assert.deepEqual([l.league,l.team,l.playerId,l.image],['nba','IND','25160',null]);
  assert.equal(h.editionLead({lead:null}),null);
  assert.equal(h.editionLead({}),null);
});

test('an approved phone image becomes a full address on the API origin with its focal point',()=>{
  const l=h.editionLead(lead({mobile:{url:'/editorial/corum-hero.png',focal:{x:60,y:20},credit:'AI illustration',test_only:true,disclosure:'AI illustration'}}),API);
  assert.deepEqual(l.image,{uri:'https://legendarypicks.xyz/editorial/corum-hero.png',focal:{x:60,y:20},credit:'AI illustration',testOnly:true,disclosure:'AI illustration',caption:null});
  // A file photo from an older team carries its caption to the phone card.
  assert.equal(h.editionLead(lead({mobile:{url:'/api/editorial/recap-nhl-ab.jpg',archive_caption:'File photo · with the Minnesota Wild · Nov 7, 2024'}}),API).image.caption,
    'File photo · with the Minnesota Wild · Nov 7, 2024');
  assert.equal(h.editionLead(lead({mobile:{url:'/editorial/a.jpg'}}),'https://dev.example.com/api').image.uri,'https://dev.example.com/editorial/a.jpg');
  assert.equal(h.editionLead(lead({mobile:{url:'/api/editorial/nba-25160-abc.jpg',focal:{x:70,y:30},disclosure:'AI illustration'}}),API).image.uri,'https://legendarypicks.xyz/api/editorial/nba-25160-abc.jpg');
  assert.deepEqual(h.editionLead(lead({mobile:{url:'/editorial/a.jpg',focal:{x:140}}}),API).image.focal,{x:100,y:35});
});

test('only library paths are drawn, never another address',()=>{
  for(const url of ['https://evil.example/x.jpg','//evil.example/x.jpg','/editorial/../secret.png','/api/x.png','/api/editorial/../x.jpg','/api/api/editorial/x.jpg','/editorial/x.svg','/editorial/','',null])
    assert.equal(h.editorialUri(url,API),null,String(url));
  assert.equal(h.editionLead(lead({mobile:{url:'https://evil.example/x.jpg'}}),API).image,null);
  assert.equal(h.editorialUri('/editorial/a.jpg',null),null);
});

test('team colors match the website table',()=>{
  const web=fs.readFileSync(path.join(__dirname,'..','..','lib','teamColors.ts'),'utf8');
  let n=0;
  for(const [league,table] of Object.entries(COLORS)) for(const [abbrev,color] of Object.entries(table)){
    assert.match(web,new RegExp(`\\b${abbrev}: '${color}'`),league+' '+abbrev); n++;
  }
  assert.ok(n>=94);
  assert.equal(teamColor('nba','ind'),'#002D62');
  assert.equal(teamColor('cricket','IND'),'#3f3f46');
});

test('a player with no library photo shows the ESPN headshot, and no other outside picture is accepted',()=>{
  const url='https://a.espncdn.com/i/headshots/college-football/players/full/5173431.png';
  const got=h.editionLead(lead({mobile:{url,kind:'headshot',credit:'ESPN',focal:{x:50,y:30}}}),API).image;
  assert.equal(got.uri,url);
  assert.equal(got.headshot,true);
  assert.equal(got.credit,'ESPN');
  for(const bad of ['https://evil.example/i/headshots/nfl/players/full/1.png',url+'?x=1','http://a.espncdn.com/i/headshots/nfl/players/full/1.png','https://a.espncdn.com/i/teamlogos/nfl/500/sf.png'])
    assert.equal(h.editionLead(lead({mobile:{url:bad,kind:'headshot'}}),API).image,null,bad);
  assert.equal(h.editionLead(lead({mobile:{url,kind:'photo'}}),API).image,null);
});
