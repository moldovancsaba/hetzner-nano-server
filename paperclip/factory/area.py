"""Borough and neighborhood read from a listing's own verified street address.

The borough follows from the address itself: its ZIP code, or the borough it names before "NY". The neighborhood comes from
OpenStreetMap's free address search (Nominatim, which ClassScout uses for the same purpose) and counts only when the answer is
the same building in that borough and names one of ClassScout's own neighborhoods there. Only the street address is sent, at
most one request a second, and each answer is kept."""
import json,re,time,urllib.parse,urllib.request

SEARCH='https://nominatim.openstreetmap.org/search'
BOROUGHS=['Brooklyn','Manhattan','Queens','Bronx','Staten Island']
ZIPS=[(r'10[0-2]','Manhattan'),(r'103','Staten Island'),(r'104','Bronx'),(r'112','Brooklyn'),(r'1100[45]|11[1346]','Queens')]
COUNTIES={'new york county':'Manhattan','kings county':'Brooklyn','queens county':'Queens','bronx county':'Bronx','richmond county':'Staten Island'}
RETRY=30*86400
_asked=[0.0]

def key(value):return re.sub(r'[^a-z0-9]+',' ',str(value or '').lower()).strip()

def zip_code(address):
 """The last five-digit group, unless it is the house number that opens the address."""
 found=list(re.finditer(r'\b(\d{5})(?:-\d{4})?\b',address or ''))
 return found[-1][1] if found and address[:found[-1].start()].strip() else None

def zip_borough(code):return next((borough for pattern,borough in ZIPS if re.match(pattern,code or '')),None)

def outside(address):
 """True when the address carries a ZIP code that is not in the five boroughs."""
 code=zip_code(address)
 return bool(code) and not zip_borough(code)

def borough_of(address):
 code=zip_code(address)
 if code:return zip_borough(code)
 named=re.findall(r'\b('+'|'.join(BOROUGHS)+r')\b,?\s*(?:NY\b|N\.Y\.|New York\b)',address or '',re.I)
 return next((b for b in BOROUGHS if named and b.lower()==named[-1].lower()),None)

def street_of(address):
 """(house number, street) from the start of an address, without suite or floor notes; None when it has no house number."""
 m=re.match(r'\s*(\d+(?:-\d+)?[A-Za-z]?)\s+([^,\n|#;()]+)',address or '')
 if not m:return None
 parts=re.split(r'\b(?:suite|ste|floor|fl|unit|room|rm|apt|bldg|building)\b\.?',m[2],maxsplit=1,flags=re.I)
 street=parts[0].strip(' .-')
 if len(parts)>1:street=re.sub(r'\s+\d+(?:st|nd|rd|th)$','',street,flags=re.I)
 return (m[1],street) if street else None

def town_of(address,listed):
 """The listed neighborhood the address itself gives as its town ("94-00 Liberty Ave, Ozone Park, NY 11417")."""
 m=re.search(r'[,\n|]\s*([^,\n|]+?)\s*[,\n|]?\s*(?:NY|N\.Y\.)[\s,|]*\d{5}',address or '')
 return next((n for n in listed if m and key(n)==key(m[1])),None)

def search(query):
 import catalog
 wait=1.2-(time.monotonic()-_asked[0])
 if wait>0:time.sleep(wait)
 _asked[0]=time.monotonic()
 url=SEARCH+'?'+urllib.parse.urlencode({'format':'jsonv2','addressdetails':1,'limit':1,'countrycodes':'us','accept-language':'en','q':query})
 request=urllib.request.Request(url,headers={'User-Agent':'listing-area-check/1.0'})
 with urllib.request.build_opener(catalog.NoRedirect).open(request,timeout=15) as response:
  raw=response.read(65537)
  if len(raw)>65536:raise ValueError('Address search exceeded its response bound')
 return json.loads(raw)

def match(result,house,borough,listed):
 """The neighborhood from `listed` that the search result gives for this building, or None."""
 detail=(result or {}).get('address') or {}
 if str(detail.get('house_number','')).replace(' ','').lower()!=house.lower():return None
 named={COUNTIES.get(key(detail.get('county')))}
 for field in ['borough','suburb','city_district','city']:
  named.add(next((b for b in BOROUGHS if re.sub(r'^the ','',key(detail.get(field)))==key(b)),None))
 if borough not in named or zip_borough(str(detail.get('postcode',''))[:5]) not in {borough,None}:return None
 names={key(n):n for n in listed}
 for field in ['neighbourhood','quarter','suburb','residential','city_district']:
  value=re.sub(r' district$','',key(detail.get(field)))
  if value in names:return names[value]
 return None

def initialize(database):
 with database() as db:db.execute('CREATE TABLE IF NOT EXISTS address_areas(address TEXT PRIMARY KEY,borough TEXT,neighborhood TEXT,checked_at REAL)')

def neighborhood_of(address,borough,listed,database,fetch=search):
 """Look one address up once. A failed request is not kept; an unusable answer is asked again after 30 days."""
 street=street_of(address)
 if not street or borough not in BOROUGHS:return None
 initialize(database)
 with database() as db:row=db.execute('SELECT borough,neighborhood,checked_at FROM address_areas WHERE address=?',(key(address),)).fetchone()
 if row and row['borough']==borough and (row['neighborhood'] or time.time()-row['checked_at']<RETRY):return row['neighborhood']
 found=town_of(address,listed);code=zip_code(address)
 if not found:
  try:results=fetch(street[0]+' '+street[1]+', '+borough+', NY'+(' '+code if code else ''))
  except (OSError,ValueError):return None
  found=match(results[0] if isinstance(results,list) and results else None,street[0],borough,listed)
 with database() as db:db.execute('INSERT OR REPLACE INTO address_areas VALUES(?,?,?,?)',(key(address),borough,found,time.time()))
 return found

def recorded(database):
 """A reader for the publication checks: the neighborhood already found for an address. It never searches."""
 def read(address):
  initialize(database)
  with database() as db:row=db.execute('SELECT neighborhood FROM address_areas WHERE address=?',(key(address),)).fetchone()
  return row['neighborhood'] if row else None
 return read
