const API = 'https://api.football-data.org/v4';
const FIFA_VENUES = {
  'Mexico|Korea Republic':'Guadalajara Stadium','USA|Australia':'Seattle Stadium',
  'Scotland|Morocco':'Boston Stadium','Brazil|Haiti':'Philadelphia Stadium',
  'Turkey|Paraguay':'San Francisco Bay Area Stadium','Türkiye|Paraguay':'San Francisco Bay Area Stadium',
  'Netherlands|Sweden':'Houston Stadium','Germany|Ivory Coast':'Toronto Stadium',
  "Germany|Côte d'Ivoire":'Toronto Stadium','Ecuador|Curaçao':'Kansas City Stadium'
};

const reply = (data, statusCode=200) => ({statusCode,headers:{'content-type':'application/json','cache-control':'public, max-age=60, s-maxage=300'},body:JSON.stringify(data)});
const api = async path => {
  const token=process.env.FOOTBALL_DATA_TOKEN;
  if(!token) throw new Error('FOOTBALL_DATA_TOKEN is not configured in Netlify');
  const r=await fetch(`${API}/${path}`,{headers:{'X-Auth-Token':token}});
  if(!r.ok) throw new Error(`Football data request failed (${r.status})`);
  return r.json();
};
const iso=d=>d.toISOString().slice(0,10);
const escapeXml=s=>(s||'').replace(/<!\[CDATA\[|\]\]>/g,'').replace(/<[^>]+>/g,'').replace(/&amp;/g,'&').replace(/&#39;/g,"'").replace(/&quot;/g,'"').trim();
const tag=(xml,name)=>escapeXml((xml.match(new RegExp(`<${name}[^>]*>([\\s\\S]*?)<\\/${name}>`,'i'))||[])[1]||'');

async function scores(){
  const start=new Date(),end=new Date(Date.now()+2*86400000);
  const data=await api(`matches?dateFrom=${iso(start)}&dateTo=${iso(end)}`);
  return {matches:data.matches.slice(0,12).map(m=>{
    const live=['IN_PLAY','PAUSED','LIVE'].includes(m.status),finished=['FINISHED','AWARDED','CANCELLED','POSTPONED'].includes(m.status);
    const h=m.homeTeam.shortName||m.homeTeam.name,a=m.awayTeam.shortName||m.awayTeam.name,score=m.score?.fullTime||{};
    return {league:m.competition.name,leagueLogo:m.competition.emblem,state:live?'live':finished?'finished':'upcoming',status:m.status,utcDate:m.utcDate,a:h,b:a,sa:score.home,sb:score.away,ca:m.homeTeam.tla||'HOME',cb:m.awayTeam.tla||'AWAY',homeCrest:m.homeTeam.crest,awayCrest:m.awayTeam.crest,venue:m.venue||FIFA_VENUES[`${h}|${a}`]||'Venue to be confirmed',area:m.area?.name==='World'?null:m.area?.name,stage:(m.stage||'').replaceAll('_',' ').toLowerCase().replace(/\b\w/g,c=>c.toUpperCase()),matchday:m.matchday,probability:{home:42,draw:27,away:31},homePlayers:[],awayPlayers:[]};
  })};
}

async function news(){
  const r=await fetch('https://feeds.bbci.co.uk/sport/football/rss.xml');
  if(!r.ok) throw new Error('BBC feed unavailable');
  const xml=await r.text();
  const items=[...xml.matchAll(/<item>([\s\S]*?)<\/item>/gi)].slice(0,12).map(x=>{
    const item=x[1],thumb=(item.match(/<media:thumbnail[^>]+url=["']([^"']+)/i)||[])[1]||'';
    return {title:tag(item,'title'),summary:tag(item,'description'),url:tag(item,'link'),published:tag(item,'pubDate'),image:thumb};
  });
  return {stories:items};
}

async function insights(){
  const comps=[['PL','Premier League'],['PD','La Liga'],['CL','Champions League']];
  const results=await Promise.all(comps.map(async([code,label])=>{try{const d=await api(`competitions/${code}/standings`),groups=d.standings||[],rows=(groups.find(x=>x.type==='TOTAL')||groups[0]||{}).table||[];return [code,{label,teams:rows.slice(0,4).map(r=>({position:r.position,name:r.team.shortName||r.team.name,crest:r.team.crest,played:r.playedGames,won:r.won,gd:r.goalDifference,points:r.points}))}]}catch{return [code,{label,teams:[]}]} }));
  let players=[];try{const d=await api('competitions/WC/scorers?limit=8');players=(d.scorers||[]).map((r,i)=>({name:r.player.name,team:r.team.shortName||r.team.name,goals:r.goals||0,assists:r.assists||0,penalties:r.penalties||0,score:(r.goals||0)*5+(r.assists||0)*3,pick:i<2?'Captain shout':i<5?'Strong pick':'Differential'}))}catch{}
  return {tables:Object.fromEntries(results),players};
}

export async function handler(event){
  try{const type=event.queryStringParameters?.type;if(type==='scores')return reply(await scores());if(type==='news')return reply(await news());if(type==='insights')return reply(await insights());return reply({error:'Unknown API type'},404)}
  catch(e){return reply({error:'Live data is temporarily unavailable.',detail:e.message},500)}
}
