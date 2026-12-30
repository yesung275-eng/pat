"""
파핏 셀럽 '요즘 입은 옷' 자동 업데이트 (하루 한 번)
- 앱에 있는 셀럽(index.html의 CELEB_DB)마다 구글 뉴스에서 최근 2주 '착용' 기사 제목을 읽어요.
- 제목에 셀럽 이름 + 브랜드 + 아이템 종류가 같이 있으면 '요즘 입은 옷'으로 저장해요.
  예) "제니, 샤넬 트위드 재킷 입고 출국" -> 제니 / CHANEL / 트위드 재킷
- 사진은 가져오지 않고(저작권) 기사 링크만 저장해요. 앱은 이 아이템과 닮은 듀프를 자동으로 찾아요.
- 잘못 뽑힌 건 celebs_block.json에 적으면 다음부터 빠져요(매주 검수).
"""
import json, re, time, datetime, html
from email.utils import parsedate_to_datetime
from urllib.parse import quote
import xml.etree.ElementTree as ET
import requests

KST = datetime.timezone(datetime.timedelta(hours=9))
NOW = datetime.datetime.now(KST)
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"}
KEEP_DAYS = 21
PER_CELEB = 6

# (정규식, 표시 이름)
BRANDS = [
    (r"샤넬|chanel", "CHANEL"), (r"디올|dior", "DIOR"), (r"루이 ?비통|louis vuitton", "LOUIS VUITTON"), (r"구찌|gucci", "GUCCI"),
    (r"프라다|prada", "PRADA"), (r"미우미우|miu ?miu", "MIU MIU"), (r"셀린느|셀린|celine", "CELINE"), (r"생 ?로랑|입생로랑|saint laurent|ysl", "SAINT LAURENT"),
    (r"발렌시아가|balenciaga", "BALENCIAGA"), (r"보테가 ?베네타|보테가|bottega", "BOTTEGA VENETA"), (r"로에베|loewe", "LOEWE"), (r"에르메스|hermes|hermès", "HERMÈS"),
    (r"버버리|burberry", "BURBERRY"), (r"펜디|fendi", "FENDI"), (r"지방시|givenchy", "GIVENCHY"), (r"발렌티노|valentino", "VALENTINO"),
    (r"톰 ?브라운|thom browne", "THOM BROWNE"), (r"마르지엘라|margiela", "MAISON MARGIELA"), (r"아크네|acne", "ACNE STUDIOS"), (r"르메르|lemaire", "LEMAIRE"),
    (r"자크뮈스|jacquemus", "JACQUEMUS"), (r"맥퀸|mcqueen", "ALEXANDER MCQUEEN"), (r"까르띠에|cartier", "CARTIER"), (r"티파니|tiffany", "TIFFANY & CO."),
    (r"불가리|bvlgari|bulgari", "BVLGARI"), (r"반클리프|van cleef", "VAN CLEEF & ARPELS"), (r"쇼메|chaumet", "CHAUMET"), (r"롤렉스|rolex", "ROLEX"),
    (r"오메가|omega", "OMEGA"), (r"나이키|nike", "NIKE"), (r"아디다스|adidas", "ADIDAS"), (r"뉴발란스|new balance", "NEW BALANCE"),
    (r"아식스|asics", "ASICS"), (r"컨버스|converse", "CONVERSE"), (r"살로몬|salomon", "SALOMON"), (r"오니츠카|onitsuka", "ONITSUKA TIGER"),
    (r"아미 ?파리|ami paris|아미(?= ?(하트|로고|니트|가디건|셔츠|맨투맨|카디건))", "AMI"), (r"메종 ?키츠네|kitsune", "MAISON KITSUNÉ"), (r"마르니|marni", "MARNI"), (r"질 ?샌더|jil sander", "JIL SANDER"),
    (r"더 ?로우|the row", "THE ROW"), (r"마뗑킴|matin kim", "MATIN KIM"), (r"마르디 ?메크르디|mardi mercredi", "MARDI MERCREDI"),
    (r"스탠드오일|stand oil", "STAND OIL"), (r"아더에러|ader error", "ADER ERROR"), (r"랄프 ?로렌|ralph lauren", "RALPH LAUREN"),
    (r"라코스테|lacoste", "LACOSTE"), (r"칼하트|carhartt", "CARHARTT"), (r"스투시|stussy", "STÜSSY"), (r"슈프림|supreme", "SUPREME"),
    (r"꼼데가르송|comme des", "COMME DES GARÇONS"), (r"이세이 ?미야케|issey miyake", "ISSEY MIYAKE"), (r"오프화이트|off-?white", "OFF-WHITE"),
    (r"캘빈 ?클라인|calvin klein", "CALVIN KLEIN"), (r"젠틀 ?몬스터|gentle monster", "GENTLE MONSTER"), (r"골든 ?구스|golden goose", "GOLDEN GOOSE"),
    (r"토즈|tod's", "TOD'S"), (r"페라가모|ferragamo", "FERRAGAMO"), (r"지미 ?추|jimmy choo", "JIMMY CHOO"), (r"루부탱|louboutin", "CHRISTIAN LOUBOUTIN"),
    (r"몽클레르|moncler", "MONCLER"), (r"아크테릭스|arc'?teryx", "ARC'TERYX"), (r"노스페이스|north face", "THE NORTH FACE"), (r"파타고니아|patagonia", "PATAGONIA"),
    (r"마리떼|marithe", "MARITHÉ FRANÇOIS GIRBAUD"), (r"시스템옴므|시스템(?!\w)", "SYSTEM"), (r"타임옴므|더 ?캐시미어", "TIME"), (r"코스(?=\s|,|$)", "COS"),
    (r"자라|zara", "ZARA"), (r"유니클로|uniqlo", "UNIQLO"), (r"렉토|recto", "RECTO"), (r"로우클래식|low classic", "LOW CLASSIC"), (r"키르시|kirsh", "KIRSH"),
    (r"모스키노|moschino", "MOSCHINO"), (r"베르사체|versace", "VERSACE"), (r"돌체|dolce", "DOLCE&GABBANA"), (r"마크 ?제이콥스|marc jacobs", "MARC JACOBS"),
    (r"코치|coach", "COACH"), (r"로저 ?비비에|roger vivier", "ROGER VIVIER"), (r"알라이아|alaïa|alaia", "ALAÏA"), (r"막스 ?마라|max ?mara", "MAX MARA"),
    (r"띠어리|theory", "THEORY"), (r"앤더슨 ?벨|andersson bell", "ANDERSSON BELL"), (r"레이밴|ray-?ban", "RAY-BAN"), (r"스와로브스키|swarovski", "SWAROVSKI"),
]
BRANDS = [(re.compile(p, re.I), n) for p, n in BRANDS]

# 아이템 종류 (앞의 꾸밈말 1~2개까지 같이 가져옴) -> (앱 카테고리)
KINDS = [
    (r"트위드 ?(재킷|자켓)", "outer"), (r"트렌치 ?코트|트렌치", "coat"), (r"레더 ?(재킷|자켓)|가죽 ?(재킷|자켓)|라이더 ?재킷", "outer"),
    (r"블레이저", "outer"), (r"재킷|자켓|점퍼|블루종|봄버", "outer"), (r"패딩|다운 ?재킷|푸퍼", "down"), (r"코트", "coat"),
    (r"가디건|카디건", "cardigan"), (r"니트|스웨터", "knit"), (r"후드|후디", "hood"), (r"셔츠|블라우스", "shirt"), (r"티셔츠|맨투맨|탑|베스트", "top"),
    (r"원피스|드레스", "dress"), (r"스커트|치마", "skirt"), (r"청바지|데님 ?팬츠|(?<![가-힣])진(?=\s|$)|팬츠|바지|슬랙스|쇼츠", "pants"),
    (r"숄더백|토트백|크로스백|호보백|미니백|버킷백|클러치|백팩|가방|(?<=\s)백(?=\s|$)", "bag"),
    (r"스니커즈|운동화|로퍼|부츠|힐|샌들|플랫|메리제인|슬리퍼|뮬|구두", "shoes"),
    (r"선글라스|안경|아이웨어", "eyewear"), (r"볼캡|모자|비니|버킷햇|베레모", "hat"),
    (r"목걸이|네크리스|귀걸이|이어링|반지|팔찌|브로치|주얼리", "acc"), (r"시계|워치", "watch"), (r"향수", "perfume"),
]
KINDS = [(re.compile(r"((?:[가-힣A-Za-z0-9]+\s){0,2}?)(" + p + r")", re.I), ck) for p, ck in KINDS]
STOP_MOD = re.compile(r"^(입고|들고|신고|쓰고|착용|공항|패션|룩|화보|일상|근황|여신|미모|완벽|매력|분위기|시크|러블리|청순|우아|과감|파격|역대급|그녀의|제니의|올블랙|올화이트)$")
PARTICLE = re.compile(r"(서|에서|에|로|으로|와|과|의|도|는|은|이|가|를|을|까지|부터|처럼|만)$|[…·,.!?\"'“”‘’]")
CELEB_ROW = re.compile(r"\['([^']+)','([^']*)','(WOE|WOS|WNE|WNS|COE|COS|CNE|CNS)','[^']*','[^']*'(?:,'([^']*)')?\]")


def celebs():
    s = open("index.html", encoding="utf-8").read()
    i = s.index("const CELEB_DB=[")
    j = s.index("];", i)
    out = []
    for ko, en, t, grp in CELEB_ROW.findall(s[i:j]):
        g = re.findall(r"[가-힣]{2,}", grp or "")
        out.append((ko, en, g[0] if g else ""))
    # 매주 검수 때 추가하는 셀럽
    try:
        names = {o[0] for o in out}
        for r in json.load(open("celebs_extra.json", encoding="utf-8")):
            if r and r[0] not in names:
                g = re.findall(r"[가-힣]{2,}", (r[5] if len(r) > 5 else "") or "")
                out.append((r[0], r[1] if len(r) > 1 else r[0], g[0] if g else ""))
    except Exception as e:
        print("celebs_extra.json 못 읽음:", e)
    return out


def news(q):
    url = "https://news.google.com/rss/search?q=" + quote(q) + "&hl=ko&gl=KR&ceid=KR:ko"
    for i in range(3):
        try:
            r = requests.get(url, headers=UA, timeout=25)
            r.raise_for_status()
            root = ET.fromstring(r.content)
            items = []
            for it in root.iter("item"):
                title = html.unescape(it.findtext("title") or "")
                src = it.findtext("source") or ""
                title = re.sub(r"\s+-\s+" + re.escape(src) + r"\s*$", "", title) if src else title
                try:
                    d = parsedate_to_datetime(it.findtext("pubDate")).astimezone(KST)
                except Exception:
                    d = NOW
                items.append((title, it.findtext("link") or "", d, src))
            time.sleep(1.2)
            return items
        except Exception as e:
            print("  retry", i + 1, q, e)
            time.sleep(4 * (i + 1))
    return []


def name_in(title, name):
    # "진"이 "사진" 안에서 잡히지 않게: 이름 앞뒤가 다른 글자가 아니어야 해요(조사는 허용)
    return re.search(r"(?<![가-힣A-Za-z])" + re.escape(name) + r"(?=$|[^가-힣A-Za-z]|이|가|은|는|의|도|와|과|을|를|로|에|까지|처럼)", title) is not None


def parse(title, name):
    if not name_in(title, name):
        return None
    brands = [n for re_, n in BRANDS if re_.search(title)]
    if not brands:
        return None
    # 셀럽 이름이 브랜드 이름에 들어 있는 경우(예: 자크뮈스) 그 브랜드는 빼요
    brands = [b for b in brands if name.replace(" ", "") not in b.replace(" ", "")] or brands
    # 브랜드 바로 뒤에 나오는 아이템을 우선 (예: "프라다 ... 스니커즈")
    bpos = min(m.start() for r, n in BRANDS if n == brands[0] for m in [r.search(title)] if m)
    best = None
    for re_, ck in KINDS:
        for m in re_.finditer(title):
            if m.start(2) < bpos:
                continue
            if best is None or m.start(2) < best[0].start(2):
                best = (m, ck)
            break
    if not best:
        for re_, ck in KINDS:
            m = re_.search(title)
            if m:
                best = (m, ck)
                break
    if not best:
        return None
    m, ck = best
    mods = [w for w in (m.group(1) or "").split() if not STOP_MOD.match(w) and not PARTICLE.search(w) and not any(r.search(w) for r, _ in BRANDS) and name not in w]
    item = " ".join(mods[-1:] + [m.group(2)]).strip()
    return brands[0], item, ck


def main():
    try:
        block = json.load(open("celebs_block.json", encoding="utf-8"))
    except Exception:
        block = []
    blocked = {tuple(b[:3]) for b in block if isinstance(b, list)} | {b for b in block if isinstance(b, str)}
    try:
        old = json.load(open("celebs.json", encoding="utf-8")).get("items", {})
    except Exception:
        old = {}
    out, found = {}, 0
    since = NOW - datetime.timedelta(days=KEEP_DAYS)
    for ko, en, grp in celebs():
        q = (f"{grp} {ko}" if grp else f'"{ko}"') + " (착용 OR 패션 OR 공항 OR 룩 OR 입고 OR 들고) when:14d"
        got, seen = [], set()
        for title, link, d, src in news(q):
            if d < since:
                continue
            p = parse(title, ko)
            if not p:
                continue
            b, item, ck = p
            key = (ko, b, item)
            if key in blocked or link in blocked or (b, item) in seen:
                continue
            seen.add((b, item))
            got.append([b, item, ck, link, d.strftime("%Y-%m-%d"), title[:90], src[:30]])
        # 예전에 찾은 것 중 아직 3주 안 된 것도 유지
        for e in old.get(ko, []):
            if len(e) >= 5 and e[4] >= since.strftime("%Y-%m-%d") and (e[0], e[1]) not in seen and (ko, e[0], e[1]) not in blocked:
                seen.add((e[0], e[1]))
                got.append(e)
        got.sort(key=lambda e: e[4], reverse=True)
        if got:
            out[ko] = got[:PER_CELEB]
            found += len(out[ko])
            print(f"{ko}: " + " / ".join(f"{e[0]} {e[1]}" for e in out[ko]))
    res = {"updated": NOW.strftime("%Y-%m-%d %H:%M"), "items": out}
    json.dump(res, open("celebs.json", "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print("saved", len(out), "celebs,", found, "items")


if __name__ == "__main__":
    main()
