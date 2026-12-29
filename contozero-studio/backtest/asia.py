import sys, pandas as pd

f = sys.argv[1]
d = pd.read_csv(f, sep=';', header=None, names=['t', 'o', 'h', 'l', 'c', 'v'])
d['t'] = pd.to_datetime(d['t'], format='%Y%m%d %H%M%S') + pd.Timedelta(hours=6)  # EST fisso -> ora italiana (CET)
d = d.set_index('t')[['o', 'h', 'l', 'c']]
agg = {'o': 'first', 'h': 'max', 'l': 'min', 'c': 'last'}
m5 = d.resample('5min').agg(agg).dropna()
m15 = d.resample('15min').agg(agg).dropna()


def zones(day, ah, al):
    """Zone M15 segnate alla chiusura dell'Asia (prima delle 8), dai 3 giorni precedenti."""
    end = day + pd.Timedelta(hours=8)
    z = m15[(m15.index >= end - pd.Timedelta(days=4)) & (m15.index < end)]
    sup, dem = [], []
    rows = list(z.itertuples())
    for i in range(len(rows) - 1):
        a, b = rows[i], rows[i + 1]
        later = z[z.index > b.Index]
        if a.c > a.o and b.c < b.o and a.l > ah:  # ultima long prima di una short, sopra i massimi Asia
            if not (later.c > a.h).any():  # non già rotta prima delle 8
                sup.append((a.l, a.h))
        if a.c < a.o and b.c > b.o and a.h < al:
            if not (later.c < a.l).any():
                dem.append((a.l, a.h))
    sup.sort()
    dem.sort(reverse=True)
    return sup, dem


def run_trade(t0, side, entry, tgt, stp):
    after = d[d.index > t0]
    for t, r in after.iterrows():
        if side == 'S':
            if r.h >= stp: return 'STOP', t
            if r.l <= tgt: return 'TARGET', t
        else:
            if r.l <= stp: return 'STOP', t
            if r.h >= tgt: return 'TARGET', t
    return 'APERTO', None


days = sorted(set(d.index.normalize()))
for day in days:
    if day.weekday() >= 5: continue
    asia = d[(d.index >= day) & (d.index < day + pd.Timedelta(hours=8))]
    if len(asia) < 300: continue
    ah, al = asia.h.max(), asia.l.min()
    fr = d[(d.index >= day + pd.Timedelta(hours=8)) & (d.index < day + pd.Timedelta(hours=9))]
    lvl_h, lvl_l = ah, al
    note = []
    if len(fr) and fr.h.max() > ah: lvl_h = fr.h.max(); note.append('Francoforte prende i massimi')
    if len(fr) and fr.l.min() < al: lvl_l = fr.l.min(); note.append('Francoforte prende i minimi')
    sup, dem = zones(day, ah, al)
    s5 = m5[(m5.index >= day + pd.Timedelta(hours=9)) & (m5.index < day + pd.Timedelta(hours=23))]
    took_h = 'massimi' in ' '.join(note)
    took_l = 'minimi' in ' '.join(note)
    swept = None  # lato con chiusura M5 oltre
    zs = None; touched = False; res = None
    for t, r in s5.iterrows():
        if r.h > ah: took_h = True
        if r.l < al: took_l = True
        if swept is None:
            if r.c > lvl_h: swept, zs = 'S', [z for z in sup]
            elif r.c < lvl_l: swept, zs = 'L', [z for z in dem]
            if swept is None:
                if took_h and took_l: res = ('nessun setup', 'presi tutti e due i lati senza conferma'); break
                continue
        # dopo la presa: zona, poi prima candela a favore
        if swept == 'S' and took_l or swept == 'L' and took_h:
            res = ('nessun setup', 'altro lato preso prima dell\'entrata'); break
        while zs:
            lo, hi = zs[0]
            if swept == 'S':
                if r.h >= lo: touched = True
                if r.c > hi: zs.pop(0); touched = False; continue
                if touched and r.c < r.o:
                    e = r.c; tg = al; sp = e + (e - tg) / 2
                    out, tt = run_trade(t + pd.Timedelta(minutes=5), 'S', e, tg, sp)
                    res = (f'SHORT {t:%H:%M}', f'{out}' + (f' ({tt:%d %H:%M})' if tt is not None else ''))
            else:
                if r.l <= hi: touched = True
                if r.c < lo: zs.pop(0); touched = False; continue
                if touched and r.c > r.o:
                    e = r.c; tg = ah; sp = e - (tg - e) / 2
                    out, tt = run_trade(t + pd.Timedelta(minutes=5), 'L', e, tg, sp)
                    res = (f'LONG {t:%H:%M}', f'{out}' + (f' ({tt:%d %H:%M})' if tt is not None else ''))
            break
        if res: break
        if not zs:
            res = ('nessun setup', 'nessuna zona M15 valida oltre il livello'); break
    if res is None: res = ('nessun setup', 'nessuna presa con chiusura M5' if swept is None else 'zona non toccata / niente candela a favore')
    print(f'{day:%a %d/%m}  {res[0]:<14} {res[1]:<34} {"; ".join(note)}  [zone S:{len(sup)} D:{len(dem)}]')
