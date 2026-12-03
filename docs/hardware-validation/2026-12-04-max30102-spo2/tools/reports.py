import gzip,json,sys
def lines():
    f=gzip.open(sys.argv[1],'rt',errors='replace') if sys.argv[1].endswith('.gz') else open(sys.argv[1],errors='replace')
    try: yield from f
    except EOFError: return
rows=[]
for l in lines():
    t,_,r=l.partition(' ')
    if r.startswith('R,'):
        try: d=json.loads(r[2:])
        except Exception: continue
        k='s2' if 's2' in d else 's1'; d=d.get('s2',d)
        if 'state' not in d: continue
        rows.append((round(float(t)%1000,1),k,d.get('ch'),d['state'],d['hr'],d['red']['dc'],d['red']['ac_pp'],d['ir']['dc'],d['ir']['ac_pp'],d.get('lost'),d.get('i2c_err')))
for r in rows[-int(sys.argv[2]):]: print(r)
