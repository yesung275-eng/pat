"""
파핏 신작 영화 자동 업데이트
- 위키데이터에서 최근 1년 안에 개봉한 화제작(여러 나라 위키백과에 문서가 많은 영화)을 찾아요.
- 한국 영화는 기준을 낮춰서 같이 찾아요.
- 애플 음악(아이튠즈)에서 그 영화의 공식 OST를 찾아, 미리듣기가 되는 영화만 넣어요.
- 장르로 파핏의 4가지 무드(WO, WN, CO, CN) 중 하나를 정해요.
- 결과를 movies.json에 저장해요. 실패하면 예전 파일을 그대로 둬요.
"""
import json, re, time, datetime
import requests

UA = {"User-Agent": "pafit-movie-bot/1.0 (https://yesung275-eng.github.io/pat/)"}
KST = datetime.timezone(datetime.timedelta(hours=9))
TODAY = datetime.datetime.now(KST).date()
SINCE = TODAY - datetime.timedelta(days=365)
MAX_MOVIES = 24

QUERY = """
SELECT ?f ?en ?ko ?art ?links (MIN(?d) AS ?first) (GROUP_CONCAT(DISTINCT ?gl; separator="|") AS ?genres) ?kr WHERE {
  ?f wdt:P31 wd:Q11424; wdt:P577 ?d; wikibase:sitelinks ?links.
  ?art schema:about ?f; schema:isPartOf <https://en.wikipedia.org/>.
  OPTIONAL { ?f rdfs:label ?en FILTER(lang(?en) = "en") }
  OPTIONAL { ?f rdfs:label ?ko FILTER(lang(?ko) = "ko") }
  OPTIONAL { ?f wdt:P136 ?g. ?g rdfs:label ?gl FILTER(lang(?gl) = "en") }
  BIND(EXISTS { ?f wdt:P495 wd:Q884 } AS ?kr)
  FILTER(?links >= 12)
}
GROUP BY ?f ?en ?ko ?art ?links ?kr
HAVING (MIN(?d) >= "%s"^^xsd:dateTime && MIN(?d) <= "%s"^^xsd:dateTime && (?links >= 35 || ?kr))
ORDER BY DESC(?links)
LIMIT 80
""" % (SINCE.isoformat() + "T00:00:00Z", TODAY.isoformat() + "T23:59:59Z")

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

def wikidata():
    r = requests.get("https://query.wikidata.org/sparql", params={"query": QUERY, "format": "json"},
                     headers=UA, timeout=90)
    r.raise_for_status()
    out = []
    for b in r.json()["results"]["bindings"]:
        wiki = requests.utils.unquote(b["art"]["value"].split("/wiki/")[1]).replace("_", " ")
        en = b.get("en", {}).get("value") or re.sub(r"\s*\((\d{4} )?film\)$", "", wiki)
        ko = b.get("ko", {}).get("value") or en
        out.append({"en": en, "ko": ko, "wiki": wiki, "first": b["first"]["value"][:10],
                    "links": int(b["links"]["value"]), "genres": b.get("genres", {}).get("value", ""),
                    "kr": b.get("kr", {}).get("value") == "true"})
    return out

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
    titles = [t for t in ([ko, en] if korean else [en]) if t]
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

def peak_views(wiki_host, title):
    """최근 1년 중 가장 많이 본 달의 위키백과 조회수 (유명한 정도)"""
    if not title:
        return 0
    start = (TODAY - datetime.timedelta(days=365)).strftime("%Y%m01")
    end = TODAY.strftime("%Y%m%d")
    url = ("https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/%s/all-access/user/%s/monthly/%s00/%s00"
           % (wiki_host, requests.utils.quote(title.replace(" ", "_"), safe=""), start, end))
    try:
        r = requests.get(url, headers=UA, timeout=20)
        return max([i["views"] for i in r.json().get("items", [])] or [0])
    except Exception:
        return 0

def ko_title(wiki):
    try:
        r = requests.get("https://www.wikidata.org/w/api.php", headers=UA, timeout=20,
                         params={"action": "wbgetentities", "sites": "enwiki", "titles": wiki,
                                 "props": "sitelinks", "format": "json"})
        for e in r.json().get("entities", {}).values():
            return e.get("sitelinks", {}).get("kowiki", {}).get("title")
    except Exception:
        return None

# 한국 사람들도 다 아는 영화만: 영어 위키 한 달 500만 회 이상, 또는 한국어 위키 한 달 8000회 이상
EN_MIN, KO_MIN = 5_000_000, 8_000

def famous(f):
    en = peak_views("en.wikipedia", f["wiki"])
    if en >= EN_MIN:
        return True
    ko = peak_views("ko.wikipedia", ko_title(f["wiki"]))
    print(f"     조회수 en {en:,} / ko {ko:,}")
    return ko >= KO_MIN

def main():
    try:
        old = json.load(open("movies.json", encoding="utf-8"))
    except Exception:
        old = {"movies": []}
    try:
        films = wikidata()
    except Exception as e:
        print("KEEP 위키데이터를 못 읽었어요:", e)
        return
    seen, movies = set(), []
    for f in films:
        k = norm(f["wiki"])
        if k in seen:
            continue
        seen.add(k)
        if not famous(f):
            print("skip (덜 유명함):", f["ko"], "/", f["en"])
            continue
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
