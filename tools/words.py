#!/usr/bin/env python3
"""単語カードに次の20語を足すための道具。使い方は 手順.md を見る。"""
import base64, html, io, json, os, re, subprocess, sys, time, urllib.parse, urllib.request, wave
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + '/'
W = os.environ.get('TANGO_WORK', os.path.expanduser('~/tango-work')) + '/'
os.makedirs(W, exist_ok=True)
API = 'http://localhost:50021'
VV = 'https://github.com/VOICEVOX/voicevox_engine/releases/download/{0}/voicevox_engine-linux-cpu-x64-{0}.7z.001'
POS = ['名詞', '動詞', 'い形容詞', 'な形容詞']
TH = ['自然・災害', '家・生活', '町・社会', '体・健康', '料理', '動作', '気持ち', '性格・様子']

def load():
    js = "const fs=require('fs');const f=new Function(fs.readFileSync('words.js','utf8')+fs.readFileSync('daily.js','utf8')+';return {BASE,EXTRA,DAILY}');console.log(JSON.stringify(f()))"
    return json.loads(subprocess.run(['node', '-e', js], cwd=R, capture_output=True, text=True, check=True).stdout)
def curl(u):
    return subprocess.run(['curl', '-sS', '-m', '40', '--retry', '3', '--retry-delay', '3', '-A', 'Mozilla/5.0', u], capture_output=True).stdout
def big(u): return re.sub(r'/s\d+[^/]*/', '/s800/', u)
def font(n):
    from PIL import ImageFont
    f = subprocess.run('fc-list :lang=ja file | head -1 | cut -d: -f1', shell=True, capture_output=True, text=True).stdout.strip()
    return ImageFont.truetype(f, n) if f else ImageFont.load_default()
def date_of(b):
    import datetime as D
    return D.date(2026, 12, 8) + D.timedelta(days=7 * b if b > 1 else 0)

def cmd_list():
    d = load(); b = max(c['b'] for c in d['EXTRA'])
    print('今ある単語（重ねないこと）:', ' '.join(c['k'] for c in d['BASE'] + d['EXTRA'] + d['DAILY']))
    last = [c for c in d['EXTRA'] if c['b'] == b]
    print(f'\n最後の回: 第{b}回 {date_of(b)}（{len(last)}語）→ 次は 第{b+1}回 {date_of(b+1)}')
    print('最後の回の見本:', json.dumps(last[0], ensure_ascii=False))

def cmd_search(qs):
    """いらすとやの候補を1語6枚まで並べた一覧画像を作る"""
    from PIL import Image, ImageDraw
    p = W + 'cand.json'; db = json.load(open(p)) if os.path.exists(p) else {}
    S = Image.new('RGB', (6 * 170 + 110, len(qs) * 185), 'white'); d = ImageDraw.Draw(S); F = font(14)
    for y, q in enumerate(qs):
        d.text((2, y * 185 + 70), q, fill='red', font=F)
        try: es = json.loads(curl('https://www.irasutoya.com/feeds/posts/summary?alt=json&max-results=25&q=' + urllib.parse.quote(q)))['feed'].get('entry', [])
        except Exception as e: print(q, '検索できない', e); continue
        r = [(html.unescape(e['title']['$t']), e.get('media$thumbnail', {}).get('url', '')) for e in es]
        r.sort(key=lambda t: -(q in t[0])); r = [t for t in r if t[1]][:6]; db[q] = r
        print(q, [f'{i}:{t[0]}' for i, t in enumerate(r)])
        for x, t in enumerate(r):
            try:
                im = Image.open(io.BytesIO(curl(re.sub(r'/s\d+[^/]*/', '/s300/', t[1])))).convert('RGBA'); im.thumbnail((160, 155)); S.paste(im, (110 + x * 170, y * 185), im); d.text((112 + x * 170, y * 185 + 160), str(x), fill='blue', font=F)
            except Exception as e: print('画像なし', q, x, e)
        time.sleep(.7)
    json.dump(db, open(p, 'w'), ensure_ascii=False); S.save(W + 'cand.png'); print('一覧:', W + 'cand.png')

def cmd_engine():
    """VOICEVOX を入れて起動する"""
    def up():
        try: return urllib.request.urlopen(API + '/version', timeout=3).read().decode()
        except Exception: return None
    if up(): print('起動済み', up()); return
    run = W + 'vv/linux-cpu-x64/run'
    if not os.path.exists(run):
        subprocess.run([sys.executable, '-m', 'pip', 'install', '--break-system-packages', '-q', 'py7zr'], check=True); import py7zr
        os.makedirs(W + 'vv', exist_ok=True)
        for v in ['0.26.2', '0.26.3', '0.26.1', '0.26.0', '0.25.2', '0.25.1', '0.25.0']:
            if subprocess.run(['curl', '-sL', '-f', '-o', W + 'vv/e.7z', VV.format(v)]).returncode == 0: break
        else: sys.exit('VOICEVOX をダウンロードできない')
        py7zr.SevenZipFile(W + 'vv/e.7z').extractall(W + 'vv'); os.remove(W + 'vv/e.7z'); os.chmod(run, 0o755)
    subprocess.Popen([run, '--port', '50021'], stdout=open(W + 'vv.log', 'w'), stderr=subprocess.STDOUT, start_new_session=True)
    for _ in range(60):
        if up(): print('起動', up()); return
        time.sleep(2)
    sys.exit('VOICEVOX が起動しない')

def post(p, b=b''):
    return urllib.request.urlopen(urllib.request.Request(API + p, data=b, headers={'Content-Type': 'application/json'}, method='POST')).read()
def query(t, accent=None):
    j = json.loads(post('/audio_query?speaker=30&text=' + urllib.parse.quote(t)))
    if accent: j['accent_phrases'] = json.loads(post('/accent_phrases?speaker=30&is_kana=true&text=' + urllib.parse.quote(accent))); j['kana'] = accent
    return j
def sent(w, t):
    """例文の音声データ。w['fix'] の [間違い, 正しい] で読みとアクセントを直す"""
    j = query(t); k = j['kana']
    for a, b in w.get('fix', []): k = k.replace(a, b)
    return j if k == j['kana'] else query(t, k)
def pcm(j):
    w = wave.open(io.BytesIO(post('/synthesis?speaker=30', json.dumps(j).encode()))); return w.readframes(w.getnframes())
def mp3(raw):
    return subprocess.run(['ffmpeg', '-loglevel', 'error', '-f', 's16le', '-ar', '24000', '-ac', '1', '-i', '-', '-b:a', '48k', '-f', 'mp3', '-'], input=raw, capture_output=True, check=True).stdout
def kata(s): return ''.join(chr(ord(c) + 96) if 'ぁ' <= c <= 'ゖ' else c for c in s)

def check(ws, d):
    have = {c['k'] for c in d['BASE'] + d['EXTRA'] + d['DAILY']}; er = []; ks = [w['k'] for w in ws]
    if len(ws) != 20: er.append(f'20語ではない（{len(ws)}語）')
    for w in ws:
        k = w['k']
        if k in have: er.append(k + ' はもうある')
        if ks.count(k) > 1: er.append(k + ' が2回ある')
        if w['lv'] not in ('N3', 'N2') or w['pos'] not in POS or w['th'] not in TH: er.append(k + ' の lv/pos/th が違う')
        if (w['pos'] == '動詞') != bool(w.get('masu')): er.append(k + ' の masu（動詞だけに必要）')
        if len(w['ex']) != 2: er.append(k + ' の例文は2つ')
        for e in w['ex']:
            if len(e) != 3 or e[2] not in e[0]: er.append(k + ' の例文の3つ目が文の中にない')
        if not all([w['y'], w['ko'], w['pt'], w.get('pic')]): er.append(k + ' に空の項目がある')
    if er: sys.exit('直すところ:\n' + '\n'.join(sorted(set(er))))

def cmd_readings(f):
    """音声の読みとアクセントを文字で出す（合成はしない）"""
    ws = json.load(open(f)); check(ws, load())
    for w in ws: print(w['k'], '|', query(kata(w['y']), w.get('accent'))['kana'], '|', ' / '.join(sent(w, e[0])['kana'] for e in w['ex']))

def cmd_build(f):
    """画像・音声・単語データをサイトに組み込む"""
    from PIL import Image, ImageDraw
    ws = json.load(open(f)); d = load(); check(ws, d)
    b = max(c['b'] for c in d['EXTRA']) + 1; n0 = max(c['n'] for c in d['BASE'] + d['EXTRA']) + 1
    assert n0 + 20 <= 1000, '番号が daily.js と重なる'
    db = json.load(open(W + 'cand.json')); S = Image.new('RGB', (5 * 330, 4 * 280), 'white'); dr = ImageDraw.Draw(S); F = font(20)
    ims, cards, au = {}, [], {}; gap = lambda s: b'\0\0' * int(24000 * s)
    for i, w in enumerate(ws):
        n = n0 + i; q, x = w['pic']; im = Image.open(io.BytesIO(curl(big(db[q][x][1])))).convert('RGBA'); im = im.crop(im.getchannel('A').getbbox())
        k = min(740 / im.width, 560 / im.height); im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
        o = Image.new('RGB', (800, 600), 'white'); o.paste(im, ((800 - im.width) // 2, (600 - im.height) // 2), im); ims[n] = o
        S.paste(o.resize((320, 240)), (i % 5 * 330, i // 5 * 280)); dr.text((i % 5 * 330 + 10, i // 5 * 280 + 245), f"{n} {w['k']}", fill='red', font=F)
        a = pcm(query(kata(w['y']), w.get('accent'))); e = [pcm(sent(w, t[0])) for t in w['ex']]
        au[f'w{n}'] = base64.b64encode(mp3(a)).decode(); au[f'x{n}'] = base64.b64encode(mp3(a + gap(.5) + e[0] + gap(.45) + e[1])).decode()
        cards.append({'b': b, **{t: w[t] for t in ('k', 'y', 'lv', 'pos', 'th', 'ko')}, 'masu': w.get('masu', ''), 'ex': w['ex'], 'pt': w['pt'], 'n': n, 'img': f'img/u/{n}.jpg'})
    # ここまで全部できてから、サイトのファイルを書き換える
    for n, o in ims.items(): o.save(f'{R}img/u/{n}.jpg', quality=88)
    P = R + 'audio/pack/'; I = json.load(open(P + 'i.json')); m = max(int(x[1:-5]) for x in os.listdir(P) if re.fullmatch(r'a\d+\.json', x)) + 1
    json.dump(au, open(f'{P}a{m}.json', 'w'), separators=(',', ':')); I.update({k: f'a{m}.json' for k in au}); json.dump(I, open(P + 'i.json', 'w'), separators=(',', ':'))
    s = open(R + 'words.js').read(); z = s.rindex('\n];'); open(R + 'words.js', 'w').write(s[:z] + ',\n' + ',\n'.join(json.dumps(c, ensure_ascii=False) for c in cards) + s[z:])
    t = open(R + 'index.html').read(); t = re.sub(r'(words\.js|i\.json)\?v=(\d+)', lambda x: f'{x[1]}?v={int(x[2]) + 1}', t); open(R + 'index.html', 'w').write(t)
    S.save(W + 'sheet.png'); print(f'第{b}回（{date_of(b)} 公開、{n0}〜{n0 + 19}）を組み込んだ。一覧: {W}sheet.png')

def cmd_test():
    """各回の公開日と、最後の回の画像・音声をブラウザで確かめる"""
    import http.server, threading, functools, datetime as D
    from playwright.sync_api import sync_playwright
    class H(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a): pass
    sv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(H, directory=R)); threading.Thread(target=sv.serve_forever, daemon=True).start(); u = f'http://127.0.0.1:{sv.server_port}/?date='
    d = load(); B = max(c['b'] for c in d['EXTRA']); cnt = {b: sum(c['b'] == b for c in d['EXTRA']) for b in range(1, B + 1)}; er = []
    with sync_playwright() as p:
        g = p.chromium.launch().new_page(viewport={'width': 390, 'height': 844}, service_workers='block')
        g.on('pageerror', lambda e: er.append(str(e))); g.on('response', lambda r: r.status >= 400 and er.append(r.url))
        for b in range(1, B + 1):
            for day, want in ((date_of(b) - D.timedelta(days=1), b - 1), (date_of(b), b)):
                g.goto(u + str(day)); got = g.evaluate('[released, CARDS.length]')
                if got != [want, len(d['BASE']) + sum(cnt[x] for x in range(1, want + 1))]: er.append(f'第{b}回 {day}: {got}')
        g.goto(u + str(date_of(B)))
        r = g.evaluate("""async () => { const L = CARDS.filter(c => c.b === released); let img = 0, au = 0; for (const c of L) { const i = new Image(); i.src = c.img; await i.decode(); img++; for (const t of 'wx') { const a = new Audio(await ensureClip(t + c.n)); await new Promise((r, j) => { a.onloadedmetadata = r; a.onerror = () => j(c.k); }); au++; } } return [L.length, img, au]; }""")
        if r != [20, 20, 40]: er.append(f'最後の回の 語・画像・音声: {r}')
    if er: sys.exit('問題あり:\n' + '\n'.join(er))
    print(f'問題なし。第1〜{B}回の公開日と、第{B}回の画像20・音声40。最後の公開日 {date_of(B)}')

if __name__ == '__main__':
    a = sys.argv[1:] or ['']
    if a[0] == 'search': cmd_search(a[1:])
    elif a[0] in ('list', 'engine', 'test'): globals()['cmd_' + a[0]]()
    elif a[0] in ('readings', 'build'): globals()['cmd_' + a[0]](a[1])
    else: print('list / search 語… / engine / readings 単語.json / build 単語.json / test')
