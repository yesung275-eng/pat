"""
파핏 신작 영화 자동 업데이트
- 위키백과의 '올해 세계 흥행 TOP 10'과 '올해 한국 박스오피스 1위 영화' 표에서 영화를 가져와요.
  (그래서 다들 아는 영화만 들어와요. 최근 1년 안에 개봉한 영화만.)
- 애플 음악(아이튠즈)에서 그 영화의 공식 OST를 찾아, 미리듣기가 되는 영화만 넣어요.
- 장르로 파핏의 4가지 무드(WO, WN, CO, CN) 중 하나를 정해요.
- 결과를 movies.json에 저장해요. 실패하면 예전 파일을 그대로 둬요.
"""
import json, re, time, datetime
import requests

UA = {"User-Agent": "pafit-movie-bot/1.0 (https://yesung275-eng.github.io/pat/)"}
KST = datetime.timezone(datetime.timedelta(hours=9))
TODAY = datetime.datetime.now(KST).date()
SINCE = TODAY - datetime.timedelta(days=460)
MAX_MOVIES = 16

OST_RE = re.compile(r"original motion picture|motion picture soundtrack|original score|from the motion picture|"
                    r"songs from the motion picture|music from the motion picture|original soundtrack|\bost\b|영화", re.I)

def norm(s):
    return re.sub(r"[^0-9a-z가-힣]", "", (s or "").lower())

def mood_of(genres):
    g = genres.lower()
    if re.search(r"horror|crime|thriller|noir|gangster|war film|psycholog|slasher|heist", g):
        return "CO"
    if re.search(r"science fiction|superhero|cyberpunk|action|spy", g):
        return "CN"
    if re.search(r"romance|romantic|musical|animat|comedy|family|teen|fairy", g):
        return "WN"
    return "WO"

WIKI = "https://en.wikipedia.org/w/api.php"
WD = "https://www.wikidata.org/w/api.php"

def get_json(url, params, tries=3):
    for i in range(tries):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=30)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            print("  retry", i + 1, url, e)
            time.sleep(3 * (i + 1))
    return {}

def wikitext(page):
    d = get_json(WIKI, {"action": "parse", "page": page, "prop": "wikitext", "format": "json", "redirects": 1})
    return d.get("parse", {}).get("wikitext", {}).get("*", "")

LINK_RE = re.compile(r"''\s*\[\[([^\]|#]+)(?:\|[^\]]*)?\]\]")

def popular_titles():
    """올해 세계 흥행 TOP 10 + 올해 한국 박스오피스 1위 영화 (위키백과 표)"""
    years = [TODAY.year] + ([TODAY.year - 1] if TODAY.month <= 3 else [])
    titles = []
    for y in years:
        txt = wikitext(f"{y} in film")
        i = txt.find("Highest-grossing films")
        j = txt.find("|}", i)
        if i >= 0 and j > i:
            titles += LINK_RE.findall(txt[i:j])
        txt = wikitext(f"List of {y} box office number-one films in South Korea")
        i = txt.find("{|")
        j = txt.rfind("|}")
        if i >= 0 and j > i:
            titles += LINK_RE.findall(txt[i:j])
    out, seen = [], set()
    for t in titles:
        t = t.strip()
        if t and t not in seen:
            seen.add(t)
            out.append(t)
    return out

FILM_TYPES = {"Q11424", "Q202866", "Q29168811", "Q24869"}  # 영화, 애니메이션 영화

def claim_ids(ent, p):
    return [c["mainsnak"].get("datavalue", {}).get("value", {}).get("id") for c in ent.get("claims", {}).get(p, [])]

def film_info(titles):
    films = []
    for k in range(0, len(titles), 40):
        d = get_json(WD, {"action": "wbgetentities", "sites": "enwiki", "titles": "|".join(titles[k:k + 40]),
                          "props": "sitelinks|labels|claims", "languages": "en|ko", "format": "json", "redirects": "yes"})
        for e in d.get("entities", {}).values():
            if "missing" in e or "ko" not in e.get("labels", {}) or not FILM_TYPES & set(claim_ids(e, "P31")):
                continue
            dates = [c["mainsnak"].get("datavalue", {}).get("value", {}).get("time", "")[1:11]
                     for c in e.get("claims", {}).get("P577", [])]
            dates = sorted(x for x in dates if x[:4].isdigit())
            if not dates or dates[0] < SINCE.isoformat() or dates[0] > TODAY.isoformat():
                continue
            wiki = e["sitelinks"]["enwiki"]["title"]
            lab = e.get("labels", {})
            en = lab.get("en", {}).get("value") or re.sub(r"\s*\((\d{4} )?film\)$", "", wiki)
            films.append({"en": en, "ko": lab.get("ko", {}).get("value") or en, "wiki": wiki, "first": dates[0],
                          "kr": "Q884" in claim_ids(e, "P495"), "genre_ids": [g for g in claim_ids(e, "P136") if g]})
    gids = sorted({g for f in films for g in f["genre_ids"]})
    names = {}
    for k in range(0, len(gids), 50):
        d = get_json(WD, {"action": "wbgetentities", "ids": "|".join(gids[k:k + 50]), "props": "labels",
                          "languages": "en", "format": "json"})
        for gid, e in d.get("entities", {}).items():
            names[gid] = e.get("labels", {}).get("en", {}).get("value", "")
    for f in films:
        f["genres"] = "|".join(names.get(g, "") for g in f.pop("genre_ids"))
    return films

JUNK_RE = re.compile(r"sped|slowed|cover|trailer|karaoke|tribute|헌정|lofi|lo-fi|piano version|8-bit|remix|instrumental version|inspired by|music box|lullaby", re.I)

def itunes(term):
    try:
        r = requests.get("https://itunes.apple.com/search",
                         params={"term": term, "entity": "song", "limit": 50, "country": "US"},
                         headers=UA, timeout=20)
        r.raise_for_status()
        res = r.json().get("results", [])
    except Exception:
        res = []
    time.sleep(1.0)
    return res

QUOTE_RE = re.compile(r"[\'\"“‘]([^\'\"”’]+)[\'\"”’]")

def other_film(col, key):
    # 앨범 이름 안에 다른 영화 제목이 따옴표로 들어 있으면 그 영화 OST예요
    return any(norm(q) and key not in norm(q) and norm(q) not in key for q in QUOTE_RE.findall(col))

def find_ost(en, ko, korean, year):
    """공식 OST 앨범(앨범 이름이 영화 제목으로 시작)에서만 곡을 골라요."""
    titles = [t for t in ([ko] if korean else [en]) if t]
    for title in titles:
        key = norm(title)
        if len(key) < 2:
            continue
        for term in (title + " soundtrack", title + " original motion picture soundtrack", title + " OST"):
            hits = []
            for x in itunes(term):
                col, trk = x.get("collectionName", ""), x.get("trackName", "")
                if not x.get("previewUrl") or JUNK_RE.search(col) or JUNK_RE.search(trk):
                    continue
                if not norm(col).startswith(key):
                    continue
                if not (OST_RE.search(col) or (korean and "ost" in col.lower())):
                    continue
                if other_film(col, key):
                    continue
                y = int((x.get("releaseDate") or "0000")[:4] or 0)
                if y < year - 1 and not re.search(r"songs from|music from", col, re.I):
                    continue
                hits.append(x)
            if hits:
                hits.sort(key=lambda x: (0 if "(from" in x.get("trackName", "").lower() else 1, x.get("trackNumber", 99)))
                h = hits[0]
                return h["artistName"], h["trackName"]
    return None

def main():
    try:
        old = json.load(open("movies.json", encoding="utf-8"))
    except Exception:
        old = {"movies": []}
    titles = popular_titles()
    print("흥행작 후보:", titles)
    films = film_info(titles) if titles else []
    seen, movies = set(), []
    for f in films:
        k = norm(f["wiki"])
        if k in seen:
            continue
        seen.add(k)
        ost = find_ost(f["en"], f["ko"], f["kr"], int(f["first"][:4]))
        if not ost:
            print("skip (OST 없음):", f["ko"], "/", f["en"])
            continue
        mood = mood_of(f["genres"])
        movies.append([f["en"], f["ko"], int(f["first"][:4]), f["wiki"], ost[0], ost[1], mood, f["first"]])
        print(f"OK   {f['ko']} ({f['first']}) {mood} - {ost[0]} / {ost[1]}")
        if len(movies) >= MAX_MOVIES:
            break
    if len(movies) < 3 and old.get("movies"):
        print("KEEP 찾은 영화가 너무 적어서 예전 목록을 유지해요")
        return
    out = {"updated": datetime.datetime.now(KST).strftime("%Y-%m-%d %H:%M"), "movies": movies}
    json.dump(out, open("movies.json", "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print("updated", out["updated"], len(movies), "편")

if __name__ == "__main__":
    main()
