#!/usr/bin/env python3
"""Every screenshot and icon on the site, from what the stores actually carry.

CatchCatch is not out yet, so it comes from ProjectH/store/screenshots — LISTING.md
there records that those files match App Store Connect by MD5. The others come from
Apple's public lookup, per storefront, so a page in Japanese shows the Japanese
listing rather than whatever was on disk.

Writes assets/shots/<slug>-<lang>-<n>.jpg, assets/icons/<slug>.jpg and assets/shots.js.
The sizes in shots.js are what let the page reserve each image's room before it has
loaded: the lower blocks arrive later without moving anything the reader is looking at.

    /usr/bin/python3 tools/make_shots.py                  # everything (the python that has Pillow)
    /usr/bin/python3 tools/make_shots.py orbit-sweeper    # one game, the rest untouched
"""
import io, json, pathlib, re, subprocess, sys, urllib.request
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT, ICONS = ROOT / 'assets/shots', ROOT / 'assets/icons'
PROJH = ROOT.parent / 'ProjectH'
PROJZ = ROOT.parent / 'ProjectZ'
LANGS = {'ko': 'kr', 'ja': 'jp', 'en': 'us'}

# pick: store order, 1-based. Space Fighter's first two are its opening crawl —
# black at thumbnail size. block: which two stand in the game's block on the first
# page; CatchCatch's first is the hero directly above it, so it starts one later.
GAMES = {
    'catch-catch':   {'block': [2, 3]},
    'echo-step':     {'id': 6800201050},
    'prism-dash':    {'id': 6804239811},
    'skydiver':      {'id': 6800593167},
    'invader-z':     {'id': 1438003963, 'langs': ['en']},   # one set for every storefront
    'space-fighter': {'id': 6789585845, 'langs': ['en'], 'pick': [3, 4]},
    # Apple's lookup answers nothing for this one by id, only by bundle id. Korean
    # carries the English set, so Korean pages show English, as the store does.
    'orbit-sweeper': {'bundle': 'me.energypotion.ss', 'langs': ['en', 'ja']},
    # Not public on either store when added (2026-12-21: sent for review 12-13, both
    # released by hand). Taken from ProjectZ's main as committed, not its working tree:
    # that is the set the consoles hold, and the checkout may be on another branch.
    'robot-baseball': {'git': (PROJZ, 'origin/main')},
}

def git_png(repo, ref, path):
    return Image.open(io.BytesIO(subprocess.run(
        ['git', '-C', str(repo), 'show', f'{ref}:{path}'], capture_output=True, check=True).stdout))

def git_ls(repo, ref, path):
    return sorted(subprocess.run(['git', '-C', str(repo), 'ls-tree', '--name-only', ref, path + '/'],
                                 capture_output=True, text=True, check=True).stdout.split())

def fetch(url):
    return urllib.request.urlopen(url, timeout=40).read()

def save(im, path):
    im = im.convert('RGB')
    box = (1200, 1200) if im.width > im.height else (840, 840)
    im.thumbnail(box, Image.LANCZOS)
    im.save(path, quality=82, optimize=True, progressive=True)
    return [im.width, im.height]

def lookup(cfg, country):
    key = f"bundleId={cfg['bundle']}" if 'bundle' in cfg else f"id={cfg['id']}"
    d = json.loads(fetch(f'https://itunes.apple.com/lookup?{key}&country={country}'))
    return d['results'][0]

def main(only):
    """With slugs named, only those games are fetched again and every other game's
    files and sizes stay as they are; with none, everything is rebuilt."""
    OUT.mkdir(parents=True, exist_ok=True); ICONS.mkdir(parents=True, exist_ok=True)
    manifest = {}
    if only:
        old = (ROOT / 'assets/shots.js').read_text()
        manifest = json.loads(old[old.index('{'):old.rindex('}') + 1])
    for old in OUT.glob('*.jpg'):
        if not only or old.name.rsplit('-', 2)[0] in only:
            old.unlink()
    for slug, cfg in GAMES.items():
        if only and slug not in only:
            continue
        langs, dims = cfg.get('langs', list(LANGS)), []
        for lang in langs:
            if slug == 'catch-catch':
                sources = [Image.open(p) for p in
                           sorted((PROJH / 'store/screenshots/ios63' / lang).glob('*.png'))]
            elif 'git' in cfg:
                sources = [git_png(*cfg['git'], p) for p in
                           git_ls(*cfg['git'], f'store/screenshots/ios63/{lang}') if p.endswith('.png')]
            else:
                urls = lookup(cfg, LANGS[lang])['screenshotUrls']
                pick = cfg.get('pick', range(1, len(urls) + 1))
                sources = [Image.open(io.BytesIO(fetch(re.sub(r'/[^/]+$', '/1600x0w.jpg', urls[i - 1]))))
                           for i in pick]
            if slug == 'catch-catch':
                # The phone is wider than the game: the first frame has a blank band down
                # each side. As the hero those bands only make the picture smaller.
                w, h = sources[0].size
                sources[0] = sources[0].crop((int(w * .152), 0, int(w * .848), h))
            sizes = [save(im, OUT / f'{slug}-{lang}-{n}.jpg') for n, im in enumerate(sources, 1)]
            dims = dims or sizes
            assert sizes == dims, (slug, lang, 'storefronts disagree on shape', sizes, dims)
        manifest[slug] = {'langs': langs, 'block': cfg.get('block', [1, 2]), 'dims': dims}

        if slug == 'catch-catch':
            icon = Image.open(PROJH / 'CatchCatch/Resources/Assets.xcassets/AppIcon.appiconset/Icon-1024.png')
        elif 'git' in cfg:
            icon = git_png(*cfg['git'], 'proj.ios_mac/ios/Images.xcassets/AppIcon.appiconset/Icon-1024.png')
        else:
            icon = Image.open(io.BytesIO(fetch(lookup(cfg, 'kr')['artworkUrl512'])))
        icon.convert('RGB').resize((112, 112), Image.LANCZOS).save(ICONS / f'{slug}.jpg', quality=85, optimize=True)
        print(slug, langs, dims)

    manifest = {s: manifest[s] for s in GAMES if s in manifest}   # page order
    (ROOT / 'assets/shots.js').write_text(
        '/* Written by tools/make_shots.py. Do not edit. */\nconst SHOTS = '
        + json.dumps(manifest, separators=(',', ':')) + ';\n')

main(set(sys.argv[1:]))
