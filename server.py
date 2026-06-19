#!/usr/bin/env python3
import json, os, time, hashlib
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlparse
import xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parent
if (ROOT/'.env').exists():
 for line in (ROOT/'.env').read_text().splitlines():
  if '=' in line and not line.startswith('#'):
   k,v=line.split('=',1); os.environ.setdefault(k.strip(),v.strip())
TOKEN=os.environ.get('FOOTBALL_DATA_TOKEN',''); CACHE={}
FIFA_VENUES={
 ('Mexico','Korea Republic'):'Guadalajara Stadium',
 ('USA','Australia'):'Seattle Stadium',
 ('Scotland','Morocco'):'Boston Stadium',
 ('Brazil','Haiti'):'Philadelphia Stadium',
 ('Turkey','Paraguay'):'San Francisco Bay Area Stadium',
 ('Türkiye','Paraguay'):'San Francisco Bay Area Stadium',
 ('Netherlands','Sweden'):'Houston Stadium',
 ('Germany','Ivory Coast'):'Toronto Stadium',
 ('Germany',"Côte d'Ivoire"):'Toronto Stadium',
 ('Ecuador','Curaçao'):'Kansas City Stadium'
}
def cached(key,seconds,loader):
 now=time.time()
 if key in CACHE and now-CACHE[key][0]<seconds:return CACHE[key][1]
 data=loader(); CACHE[key]=(now,data); return data
def competition_context(code):
 def load():
  table={}; stars={}
  try:
   d=api_get(f'competitions/{code}/standings')
   groups=d.get('standings',[]); rows=next((x.get('table',[]) for x in groups if x.get('type')=='TOTAL'),groups[0].get('table',[]) if groups else [])
   for row in rows:
    played=max(row.get('playedGames') or 0,1); table[row.get('team',{}).get('id')]={'ppg':(row.get('points') or 0)/played,'position':row.get('position'),'form':row.get('form')}
  except Exception: pass
  try:
   d=api_get(f'competitions/{code}/scorers?limit=30')
   for row in d.get('scorers',[]):
    team=row.get('team',{}).get('id'); stars.setdefault(team,[]).append({'name':row.get('player',{}).get('name'),'goals':row.get('goals') or 0,'assists':row.get('assists') or 0})
  except Exception: pass
  return {'table':table,'stars':stars}
 return cached('context-'+str(code),1800,load)
def match_probabilities(home,away):
 hp=(home or {}).get('ppg',1.35); ap=(away or {}).get('ppg',1.35); diff=max(-1.5,min(1.5,hp-ap))
 h=max(.16,min(.68,.42+diff*.16)); a=max(.14,min(.62,.31-diff*.14)); d=max(.18,1-h-a); total=h+a+d
 return {'home':round(h/total*100),'draw':round(d/total*100),'away':round(a/total*100)}
def load_scores():
 today=datetime.now(timezone.utc).date(); end=today+timedelta(days=2)
 req=Request(f'https://api.football-data.org/v4/matches?dateFrom={today}&dateTo={end}',headers={'X-Auth-Token':TOKEN,'User-Agent':'JovansDigest/1.0'})
 with urlopen(req,timeout=12) as r: payload=json.load(r)
 out=[]
 for m in payload.get('matches',[]):
  status=m.get('status','SCHEDULED'); live=status in ('IN_PLAY','PAUSED','LIVE'); finished=status in ('FINISHED','AWARDED','CANCELLED','POSTPONED'); score=m.get('score',{}).get('fullTime',{})
  comp=m.get('competition',{}); home=m.get('homeTeam',{}); away=m.get('awayTeam',{}); ctx=competition_context(comp.get('code')) if not live else {'table':{},'stars':{}}
  home_name=home.get('shortName') or home.get('name'); away_name=away.get('shortName') or away.get('name')
  venue=m.get('venue') or m.get('season',{}).get('venue') or FIFA_VENUES.get((home_name,away_name)) or 'Venue to be confirmed'
  area=m.get('area',{}).get('name'); area=None if area=='World' else area
  out.append({'league':comp.get('name','Football'),'leagueLogo':comp.get('emblem'),'state':'live' if live else ('finished' if finished else 'upcoming'),'status':status,'utcDate':m.get('utcDate'),'a':home_name,'b':away_name,'sa':score.get('home'),'sb':score.get('away'),'ca':home.get('tla') or 'HOME','cb':away.get('tla') or 'AWAY','homeCrest':home.get('crest'),'awayCrest':away.get('crest'),'venue':venue,'area':area,'stage':(m.get('stage') or '').replace('_',' ').title(),'matchday':m.get('matchday'),'probability':match_probabilities(ctx['table'].get(home.get('id')),ctx['table'].get(away.get('id'))),'homePlayers':ctx['stars'].get(home.get('id'),[])[:2],'awayPlayers':ctx['stars'].get(away.get('id'),[])[:2]})
 return sorted(out,key=lambda x:(x['state']!='live',x.get('utcDate') or ''))[:12]
def load_news():
 req=Request('https://feeds.bbci.co.uk/sport/football/rss.xml',headers={'User-Agent':'JovansDigest/1.0'})
 with urlopen(req,timeout=12) as r: root=ET.fromstring(r.read())
 out=[]
 for item in root.findall('./channel/item')[:9]:
  val=lambda n:((item.find(n).text or '').strip() if item.find(n) is not None else '')
  media=item.find('{http://search.yahoo.com/mrss/}thumbnail'); image=media.get('url') if media is not None else ''
  if image:
   try:
    folder=ROOT/'assets'/'news'; folder.mkdir(parents=True,exist_ok=True); name=hashlib.sha1(image.encode()).hexdigest()+'.jpg'; target=folder/name
    if not target.exists():
     with urlopen(Request(image,headers={'User-Agent':'JovansDigest/1.0'}),timeout=12) as source: target.write_bytes(source.read())
    image='/assets/news/'+name
   except Exception: pass
  out.append({'title':val('title'),'summary':val('description'),'url':val('link'),'published':val('pubDate'),'image':image})
 return out
def api_get(path):
 req=Request('https://api.football-data.org/v4/'+path,headers={'X-Auth-Token':TOKEN,'User-Agent':'JovansDigest/1.0'})
 with urlopen(req,timeout=12) as r:return json.load(r)
def load_insights():
 tables={}
 for code,label in [('PL','Premier League'),('PD','La Liga'),('CL','Champions League')]:
  try:
   data=api_get(f'competitions/{code}/standings')
   standings=data.get('standings',[])
   table=next((s.get('table',[]) for s in standings if s.get('type')=='TOTAL'),standings[0].get('table',[]) if standings else [])
   tables[code]={'label':label,'teams':[{'position':r.get('position'),'name':r.get('team',{}).get('shortName') or r.get('team',{}).get('name'),'crest':r.get('team',{}).get('crest'),'played':r.get('playedGames'),'won':r.get('won'),'gd':r.get('goalDifference'),'points':r.get('points')} for r in table[:4]]}
  except Exception: tables[code]={'label':label,'teams':[]}
 players=[]
 try:
  data=api_get('competitions/WC/scorers?limit=8')
  for i,r in enumerate(data.get('scorers',[])):
   goals=r.get('goals') or 0; assists=r.get('assists') or 0
   players.append({'name':r.get('player',{}).get('name'),'team':r.get('team',{}).get('shortName') or r.get('team',{}).get('name'),'goals':goals,'assists':assists,'penalties':r.get('penalties') or 0,'score':goals*5+assists*3,'pick':'Captain shout' if i<2 else ('Strong pick' if i<5 else 'Differential')})
 except Exception: pass
 return {'tables':tables,'players':players}
class Handler(SimpleHTTPRequestHandler):
 def translate_path(self,path):return str(ROOT/(urlparse(path).path.lstrip('/') or 'index.html'))
 def send_json(self,data,status=200):
  body=json.dumps(data).encode(); self.send_response(status); self.send_header('Content-Type','application/json'); self.send_header('Cache-Control','no-store'); self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body)
 def do_GET(self):
  try:
   if self.path.startswith('/api/scores'):return self.send_json({'matches':cached('scores',60,load_scores)})
   if self.path.startswith('/api/news'):return self.send_json({'stories':cached('news',600,load_news)})
   if self.path.startswith('/api/insights'):return self.send_json(cached('insights',900,load_insights))
   return super().do_GET()
  except Exception:return self.send_json({'error':'Live data is temporarily unavailable.'},502)
if __name__=='__main__':
 print("Jovan's Digest: http://localhost:4173"); ThreadingHTTPServer(('127.0.0.1',4173),Handler).serve_forever()
