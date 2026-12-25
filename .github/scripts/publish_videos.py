#!/usr/bin/env python3
"""公開の時刻を過ぎた動画を、サイトの「近日公開」から YouTube の埋め込みに差し替える。

assets/videos.json に {"NN": {"id": YouTube の動画ID, "at": 公開の時刻}} を書いておく。
時刻ちょうどの切り替えは、見た人のブラウザで assets/site.js がやる（GitHub の自動実行も Mac も要らない）。
これは、同じ切り替えを HTML そのものにも書き込む道具（検索エンジンや JS が切ってある人向け）。
計算ページへの入り口（data-gate="NN" hidden）と、計算ページの「公開と同時に使えるように」のお知らせも外す。
トップの「新しい動画」は公開した新しい順に3本、残りは「すべて見る」の中へ並べ直し、「計算する」の分類ごとの件数と中身の名前も数え直す（同じことを site.js も見た人のブラウザでやる）。
Claude がサイトを触るたびに動かして commit・push する。何度動かしても同じ結果になる（済んだ回は何も変えない）。

  python3 .github/scripts/publish_videos.py          # 時刻を過ぎた回だけ
  python3 .github/scripts/publish_videos.py --dry    # 書き換えずに、どの回が対象かだけ出す
"""
import datetime, json, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
# 見ている人に出す番号は上げた順（01〜06 のあと、_SNS投稿/投稿の順番.json の順に 第7回・第8回…。2026-10-14 丸藤さん・2026-10-16 23〜33 を足して並べ直し）。
# URL やファイルは作った番号のまま。順番が変わったら、ここと assets/site.js の NO と各ページの番号・並びを直す
NO = {'07': 10, '08': 11, '09': 12, '10': 7, '11': 8, '12': 9, '13': 26, '14': 13, '15': 40, '16': 22, '17': 25, '18': 14, '19': 19, '20': 15, '21': 24, '22': 43, '23': 16, '24': 17, '25': 18, '26': 20, '27': 21, '28': 23, '29': 27, '30': 28, '31': 29, '32': 41, '33': 42, '34': 30, '35': 31, '36': 36, '37': 32, '38': 35, '39': 37, '40': 39, '41': 34, '42': 33, '43': 38, '44': 44, '45': 45, '46': 46, '47': 47, '48': 48, '49': 49, '50': 50, '51': 51, '52': 52, '53': 53, '54': 54, '55': 55, '56': 56, '57': 57, '58': 58, '61': 59, '59': 60, '60': 61, '63': 62, '62': 63, '64': 64, '65': 65, '66': 66, '67': 67, '68': 68}
COMMENT = '<!-- 公開したら YouTube の埋め込みに差し替える -->'


def iframe(vid, title):
    return (f'<iframe src="https://www.youtube-nocookie.com/embed/{vid}" title="{title}" loading="lazy" '
            'allow="accelerometer; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share" '
            'referrerpolicy="strict-origin-when-cross-origin" allowfullscreen '
            'style="display:block;width:100%;height:100%;border:0"></iframe>')


def edit(path, fn):
    p = ROOT / path
    old = p.read_text(encoding='utf-8')
    new = fn(old)
    if new != old:
        p.write_text(new, encoding='utf-8')
        print('  書き換え:', path)


def top(html, nn):
    # トップの動画の並び：その回のカードから「近日公開」の札を外す
    return re.sub(rf'(<a class="vid" href="douga/{nn}/">.*?)<span class="tag">近日公開</span>',
                  r'\1', html, count=1)


def douga_list(html, nn, vid):
    # 動画の一覧：その回のカードのサムネを埋め込みに、「近日公開」の札を外す
    m = re.search(rf'<li class="ep card" id="ep{nn}">.*?</li>', html, re.S)
    if not m:
        sys.exit(f'douga/index.html に ep{nn} が無い')
    block = m.group(0)
    n = NO.get(nn, int(nn))
    block = re.sub(rf'{re.escape(COMMENT)}\s*<img [^>]*>', iframe(vid, f'第{n}回の動画'), block)
    block = block.replace('<span class="tag tag-soon">近日公開</span>', '')
    return html[:m.start()] + block + html[m.end():]


def douga_page(html, nn, vid):
    # 文字版のページ：上の動画の場所を埋め込みに、下の一言を YouTube へのリンクに
    n = NO.get(nn, int(nn))
    html = re.sub(rf'{re.escape(COMMENT)}\s*(<div class="video__frame">)\s*<img [^>]*>\s*<span class="video__badge">[^<]*</span>',
                  lambda m: f'{m.group(1)}\n          {iframe(vid, f"第{n}回の動画")}', html, count=1)
    html = re.sub(r'<figcaption>動画はまだ公開していません。.*?</figcaption>',
                  f'<figcaption><a href="https://youtu.be/{vid}" target="_blank" rel="noopener">YouTube で見る</a></figcaption>',
                  html, count=1, flags=re.S)
    return html


def ungate(html, nn):
    # 計算ページへの入り口を出し、計算ページのお知らせを消す
    html = html.replace(f'data-gate="{nn}" hidden', f'data-gate="{nn}"')
    return re.sub(rf'<main id="main" data-gate="{nn}" data-soon>\s*<div class="wrap soon-note">.*?</div><!-- /soon-note -->',
                  '<main id="main">', html, count=1, flags=re.S)


NEW = 3  # トップの「新しい動画」に出す本数（残りは「すべて見る」の中。site.js の NEW と合わせる）


def arrange(html, videos, now):
    # トップの動画の並び：公開した新しい順に NEW 本を上、残りを「すべて見る」の中、まだの回は hidden で最後に
    m = re.search(r'(<ul class="vids" id="vids-new">\n)(.*?)(      </ul>\n      <details class="fold" id="vids-more">\n.*?<ul class="vids vids--all">\n)(.*?)(        </ul>\n      </details>)', html, re.S)
    if not m:
        sys.exit('index.html に vids-new / vids-more が無い')
    cards = re.findall(r'<li[^>]*><a class="vid" href="douga/(\d{2,3})/">.*?</li>', m.group(2) + m.group(4))
    body = {nn: re.search(rf'<li[^>]*>(<a class="vid" href="douga/{nn}/">.*?</li>)', m.group(2) + m.group(4)).group(1) for nn in cards}
    at = lambda nn: datetime.datetime.fromisoformat(videos[nn]['at'])
    pub = sorted((nn for nn in cards if nn in videos and at(nn) <= now), key=at, reverse=True)
    rest = [nn for nn in cards if nn not in pub]
    top = ''.join(f'        <li>{body[nn]}\n' for nn in pub[:NEW])
    more = ''.join(f'          <li>{body[nn]}\n' for nn in pub[NEW:]) + ''.join(f'          <li hidden>{body[nn]}\n' for nn in rest)
    head = re.sub(r'<b class="fold__n">\d*</b>', f'<b class="fold__n">{len(pub[NEW:])}</b>', m.group(3))
    head = head.replace('<details class="fold" id="vids-more" hidden>', '<details class="fold" id="vids-more">')
    if not pub[NEW:]:
        head = head.replace('<details class="fold" id="vids-more">', '<details class="fold" id="vids-more" hidden>')
    return html[:m.start()] + m.group(1) + top + head + more + m.group(5) + html[m.end():]


def cats(html):
    # 「計算する」の分類ごとに、使える（hidden でない）計算の件数と名前を書き込む
    def one(m):
        block = m.group(0)
        names = re.findall(r'<li data-gate="\d{2,3}"><a class="calc"[^>]*>.*?<span class="calc__name">([^<]*)</span>', block)
        block = re.sub(r'<span class="cat__ex">[^<]*</span>', f'<span class="cat__ex">{"／".join(names)}</span>', block, count=1)
        block = re.sub(r'<span class="cat__n">.*?</span></summary>', f'<span class="cat__n"><b>{len(names)}</b>件</span></summary>', block, count=1)
        return block
    return re.sub(r'<details class="cat" id="cat-[a-z]+">.*?</details>', one, html, flags=re.S)


def main():
    dry = '--dry' in sys.argv
    now = datetime.datetime.now(datetime.timezone.utc)
    videos = json.loads((ROOT / 'assets' / 'videos.json').read_text(encoding='utf-8'))
    for nn, v in sorted(videos.items()):
        at = datetime.datetime.fromisoformat(v['at'])
        if at > now:
            print(f'{nn}: まだ（{v["at"]}）')
            continue
        print(f'{nn}: 公開済み → 反映')
        if dry:
            continue
        edit('index.html', lambda h: top(h, nn))
        edit('douga/index.html', lambda h: douga_list(h, nn, v['id']))
        edit(f'douga/{nn}/index.html', lambda h: douga_page(h, nn, v['id']))
        for p in sorted(ROOT.glob('**/index.html')):
            if f'data-gate="{nn}"' in p.read_text(encoding='utf-8'):
                edit(str(p.relative_to(ROOT)), lambda h: ungate(h, nn))
    if not dry:
        edit('index.html', lambda h: cats(arrange(h, videos, now)))


if __name__ == '__main__':
    main()
