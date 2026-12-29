"""Conto Zero - strategia Asia, versione C (regole chiarite il 29/12/2026).
Uso: python3 asia_c.py file.csv [file2.csv ...]"""
import sys, pandas as pd
H = lambda x: pd.Timedelta(hours=x)
d = pd.concat([pd.read_csv(f, sep=';', header=None, names=['t','o','h','l','c','v']) for f in sys.argv[1:]])
d['t'] = pd.to_datetime(d['t'], format='%Y%m%d %H%M%S') + H(6)
d = d.drop_duplicates('t').set_index('t').sort_index()[['o','h','l','c']]
agg = {'o':'first','h':'max','l':'min','c':'last'}
m5, m15 = (d.resample(x).agg(agg).dropna() for x in ('5min','15min'))

def zones(day, ah, al):
    """Ultima candela contraria + estremo dell'impulso che parte dopo (il piu' lontano dei due)."""
    end = day + H(8)
    z = m15[(m15.index >= end - pd.Timedelta(days=LOOK)) & (m15.index < end)]
    m = m5[(m5.index < end)]
    R = list(z.itertuples()); sup, dem = [], []
    for a, b in zip(R, R[1:]):
        later = m.c[b.Index + pd.Timedelta(minutes=15):]
        if a.c > a.o and b.c < b.o:
            hi = max(a.h, b.h)
            if hi > ah and not (later > hi).any(): sup.append((a.l, hi, a.Index))
        if a.c < a.o and b.c > b.o:
            lo = min(a.l, b.l)
            if lo < al and not (later < lo).any(): dem.append((lo, a.h, a.Index))
    return sorted(sup), sorted(dem, key=lambda x: -x[1])

def esito(t0, s, tg, sp):
    for t, r in d[t0:].iterrows():
        if (r.h >= sp) if s == 'S' else (r.l <= sp): return 'STOP', t
        if (r.l <= tg) if s == 'S' else (r.h >= tg): return 'TARGET', t
    return 'APERTO', None

LOOK, busy, tot = 90, None, 0
for day in sorted(set(d.index.normalize())):
    if day.weekday() >= 5 or (day.month, day.day) in ((12,24),(12,31)): continue
    asia = d[day:day + H(8) - H(1/60)]
    if len(asia) < 300: continue
    ah, al = asia.h.max(), asia.l.min()
    fr = d[day + H(8):day + H(9) - H(1/60)]
    th, tl = fr.h.max() > ah, fr.l.min() < al
    lh, ll = max(ah, fr.h.max()), min(al, fr.l.min())
    sup, dem = zones(day, ah, al)
    side = None; seen = set(); res = 'nessuna chiusura M5 oltre il livello'; info = ''
    for c in m5.c[day + H(8):day + H(9) - H(1/60)]:
        sup = [z for z in sup if c <= z[1]]; dem = [z for z in dem if c >= z[0]]
    if th and tl: res = 'Francoforte prende i due lati'
    else:
        for t, r in m5[day + H(9):day + H(23)].iterrows():
            th |= r.h > ah; tl |= r.l < al
            if th and tl: res = 'presi i due lati'; break
            if side is None:
                sup = [z for z in sup if r.c <= z[1]]; dem = [z for z in dem if r.c >= z[0]]
                if r.c > lh: side, Z = 'S', list(sup)
                elif r.c < ll: side, Z = 'L', list(dem)
                else: continue
                info = f'presa {t:%H:%M}'
            if side == 'S':
                Z = [z for z in Z if r.c <= z[1]]; hit = [z for z in Z if r.h >= z[0]]; ok = r.c < r.o
            else:
                Z = [z for z in Z if r.c >= z[0]]; hit = [z for z in Z if r.l <= z[1]]; ok = r.c > r.o
            if not Z: res = 'nessuna zona M15 valida'; break
            seen |= {z[2] for z in hit}
            act = [z for z in Z if z[2] in seen]
            res = 'zona non toccata' if not act else 'zona toccata, niente candela'
            if act and ok:
                e = r.c; tg = al if side == 'S' else ah; sp = e + (e - tg) / 2
                z = act[0]; out, tt = esito(t + H(5/60), side, tg, sp)
                skip = busy is not None and t < busy
                res = f"{'SHORT' if side=='S' else 'LONG'} {t:%H:%M} a {e:.1f} tg {tg:.1f} sl {sp:.1f} zona {z[0]:.1f}-{z[1]:.1f} ({z[2]:%d %H:%M}) {out} {tt if tt is not None else ''}" + (' [SALTATO: trade aperto]' if skip else '')
                if not skip:
                    busy = tt if tt is not None else pd.Timestamp.max; tot += {'STOP':-1,'TARGET':2}.get(out,0)
                break
    print(f'{day:%a %d/%m} Asia {ah:.1f}/{al:.1f} FR {fr.h.max():.1f}/{fr.l.min():.1f} {info:<12} {res}')
print('TOTALE R', tot)
