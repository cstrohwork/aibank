"""Bounded incremental top-level JSON archive reader, never materialize whole archive."""
import gzip,hashlib,json,pathlib
from verify_retained_atom_roster import need,unique
def verify(path,pin):
 n=path.stat().st_size;need(n==pin['compressed_bytes'],'compressed size mismatch')
 h=hashlib.sha256();g=hashlib.sha1(b'blob '+str(n).encode()+b'\0')
 with path.open('rb') as f:
  while b:=f.read(1024*1024):h.update(b);g.update(b)
 need(h.hexdigest()==pin['sha256'] and g.hexdigest()==pin['git_blob'],'compressed blob digest mismatch')
 return {'size':n,'sha256':h.hexdigest(),'git_blob':g.hexdigest()}
def select_json(path,keys):
 dec=json.JSONDecoder(object_pairs_hook=unique);result={};total=0;count=0
 with gzip.open(path,'rt',encoding='utf-8') as f:
  buf=f.read(262144);pos=0;eof=False;total=len(buf)
  def refill():
   nonlocal buf,pos,eof,total
   buf=buf[pos:];pos=0;b=f.read(262144);buf+=b;total+=len(b);eof=not b
   need(len(buf)<4_000_000 and total<350_000_000,'bounded top-level archive scan')
  def ws():
   nonlocal pos
   while True:
    while pos<len(buf) and buf[pos].isspace():pos+=1
    if pos<len(buf) or eof:return
    refill()
  def take(c):
   nonlocal pos
   ws();need(pos<len(buf) and buf[pos]==c,'archive JSON structure');pos+=1
  def value():
   nonlocal pos
   ws()
   while True:
    try:v,end=dec.raw_decode(buf,pos)
    except json.JSONDecodeError:
     need(not eof,'truncated archive JSON');refill();continue
    pos=end;return v
  take('{')
  while True:
   ws()
   if pos<len(buf) and buf[pos]=='}':pos+=1;break
   key=value();need(isinstance(key,str),'archive key');take(':');row=value();need(isinstance(row,dict),'archive row')
   count+=1
   if key in keys:need(key not in result,'duplicate requested key');result[key]=row
   ws()
   if pos<len(buf) and buf[pos]=='}':pos+=1;break
   take(',')
  ws()
  need(eof and pos==len(buf),'trailing archive JSON')
 need(set(result)==set(keys),'target roster missing')
 return result,count
