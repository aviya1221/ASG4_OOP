import csv, collections, re, sys
D = 'races/s14y2/grad'
c = sys.argv[1]
r = list(csv.DictReader(open(f'{D}/{c}_093559/replay.csv')))
t = collections.Counter(x['tier'] for x in r); m = collections.Counter(x['mode'] for x in r)
e = open(f'{D}/eval_{c}.txt').read()
fl = re.search(r'false locks: (\d+)', e).group(1); ob = re.findall(r'wrong locks (\d+) of', e)
print(f"{c:>12} 093559 tier0 {t['0']} hold {m['hold']} stop {m['stop']} | 204940 false {fl}/17 objects {ob[0]}/13 | 213331 objects {ob[1]}/39")
