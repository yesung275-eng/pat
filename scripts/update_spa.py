"""
파핏 SPA 브랜드 상품 자동 업데이트 (하루 한 번)
- ZARA, UNIQLO(+GU), 무신사에 입점한 SPA 브랜드(스파오, 탑텐, 미쏘, 무신사 스탠다드, 에잇세컨즈 등)의
  공개 상품 목록을 읽어서 spa.json으로 저장해요. 앱은 이걸로 명품/연예인 아이템의 듀프를 찾아요.
- 사이트에 부담 주지 않게 요청 사이에 쉬고, 막힌 곳(H&M, COS, MANGO)은 건드리지 않아요.
- 어떤 브랜드를 못 읽으면 그 브랜드는 어제 데이터를 그대로 둬요.
"""
import json, re, time, datetime
import requests

KST = datetime.timezone(datetime.timedelta(hours=9))
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
      "Accept": "application/json", "Accept-Language": "ko-KR,ko;q=0.9"}
DELAY = 1.0
S = requests.Session()


def get_json(url, **kw):
    for i in range(3):
        try:
            r = S.get(url, headers=UA, timeout=30, **kw)
            r.raise_for_status()
            time.sleep(DELAY)
            return r.json()
        except Exception as e:
            print("  retry", i + 1, url[:90], e)
            time.sleep(3 * (i + 1))
    return None


def clean(s):
    return re.sub(r"\s+", " ", (s or "")).strip()


# ---------------- ZARA ----------------
ZARA_WANT = re.compile(r"코트|패딩|자켓|재킷|블레이저|니트|팬츠|진|데님|티셔츠|탑|셔츠|스커트|쇼츠|스웨터|가디건|원피스|스웨트|후드|슈즈|백|액세서리|주얼리|향수|수트|피케|부츠|로퍼|스니커즈|베스트")
ZARA_SKIP = re.compile(r"SALE|신상품|컬렉션|SPECIAL|ZARA HOME|기프트|매장|채용|안내|ABOUT|TRAVEL|지속가능|언더웨어|양말|ATHLETICZ|베스트셀러|추천")


def zara_categories():
    d = get_json("https://www.zara.com/kr/ko/categories?ajax=true")
    if not d:
        return []
    out = []

    def walk(nodes, section):
        for n in nodes:
            sec = n.get("sectionName") or section
            name = n.get("name") or ""
            if sec in ("WOMAN", "MAN") and ZARA_WANT.search(name) and not ZARA_SKIP.search(name):
                cid = n.get("redirectCategoryId") or (n["id"] if not n.get("subcategories") else None)
                if cid:
                    out.append((sec, cid, name))
                else:
                    for s in n.get("subcategories") or []:
                        if ZARA_WANT.search(s.get("name") or "") or s.get("name") in ("모두 보기",):
                            out.append((sec, s.get("redirectCategoryId") or s["id"], s.get("name")))
                    continue
            walk(n.get("subcategories") or [], sec)

    walk(d.get("categories", []), None)
    seen, res = set(), []
    for sec, cid, name in out:
        if (sec, cid) not in seen:
            seen.add((sec, cid))
            res.append((sec, cid, name))
    return res


ZARA_CAP = 90  # 카테고리당 앞쪽(대표) 상품만


def zara():
    items, seen = [], set()
    cats = zara_categories()
    print("ZARA 카테고리", len(cats), [c[2] for c in cats])
    for sec, cid, cname in cats:
        d = get_json(f"https://www.zara.com/kr/ko/category/{cid}/products?ajax=true")
        if not d:
            continue
        got = 0
        for g in d.get("productGroups", []):
            for e in g.get("elements", []):
                for c in e.get("commercialComponents") or []:
                    try:
                        seo = c.get("seo") or {}
                        pid = seo.get("seoProductId")
                        if not pid or pid in seen or not c.get("price") or got >= (300 if "향수" in cname else ZARA_CAP):
                            continue
                        col = ((c.get("detail") or {}).get("colors") or [{}])[0]
                        xm = (col.get("xmedia") or c.get("xmedia") or [{}])[0]
                        img = (xm.get("extraInfo") or {}).get("deliveryUrl") or ""
                        img = img.replace("https://static.zara.net/assets/public/", "").split("?")[0]
                        img = img.rsplit("/", 1)[0] if img.endswith(".jpg") else img
                        price = int(c["price"]) // (100 if c["price"] > 10_000_000 else 1)
                        seen.add(pid)
                        got += 1
                        items.append(["Z", "ZARA", clean(c.get("name")), price, img, pid,
                                      clean(col.get("name")), "W" if sec == "WOMAN" else "M", clean(cname)])
                    except Exception as ex:
                        print("  zara skip", ex)
    return items


# ---------------- UNIQLO (+GU) ----------------
UQ_TERMS = ["재킷", "블레이저", "코트", "트렌치", "패딩", "다운", "플리스", "니트", "스웨터", "가디건", "셔츠", "블라우스",
            "티셔츠", "폴로", "원피스", "스커트", "팬츠", "진", "데님", "슬랙스", "스웨트", "후드", "베스트",
            "가방", "백", "모자", "머플러", "슈즈", "로퍼", "부츠", "벨트", "트위드", "레더", "캐시미어", "리넨"]


def uniqlo():
    items, seen = [], set()
    for t in UQ_TERMS:
        for off in (0, 100):
            d = get_json("https://www.uniqlo.com/kr/api/commerce/v5/ko/products",
                         params={"q": t, "limit": 100, "offset": off, "httpFailure": "true"})
            res = ((d or {}).get("result") or {})
            lst = res.get("items") or []
            for it in lst:
                pid = it.get("productId")
                if not pid or pid in seen:
                    continue
                pr = it.get("prices") or {}
                price = ((pr.get("promo") or {}).get("value")) or ((pr.get("base") or {}).get("value")) or 0
                rep = it.get("representativeColorDisplayCode")
                cols = it.get("colors") or []
                cname = next((c.get("name") for c in cols if c.get("displayCode") == rep), cols[0].get("name") if cols else "")
                main = (it.get("images") or {}).get("main") or {}
                im = (main.get(rep) or (list(main.values())[0] if main else {})).get("image", "")
                m = re.search(r"UQ/ST3/kr/imagesgoods/(\d+)/item/krgoods_(\w+?)_\1_3x4\.jpg", im)
                im = f"{m.group(1)}|{m.group(2)}" if m else im.replace("https://image.uniqlo.com/", "")
                name = clean(it.get("name"))
                if re.match(r"^(GU\s*)?(GIRLS|BOYS|KIDS|BABY|TODDLER)", name):
                    seen.add(pid)
                    continue
                brand = "GU" if name.startswith("GU") else "UNIQLO"
                name = re.sub(r"^GU\s*", "", name)
                g = (it.get("genderName") or "").upper()
                seen.add(pid)
                items.append(["U", brand, name, int(price), im, pid, cname,
                              "W" if "WOMEN" in g else "M" if "MEN" in g else "U", t])
            if len(lst) < 100:
                break
    return items


# ---------------- 무신사 입점 SPA ----------------
MS_BRANDS = ["spao", "topten", "mixxo", "musinsastandard", "musinsastandardwoman", "8seconds", "whoau", "roem",
             "giordano", "gap", "polham", "basichouse"]
MS_PAGES = 6  # 브랜드당 인기순 60개 x 6페이지


def musinsa():
    items, seen = [], set()
    for b in MS_BRANDS:
        url = f"https://api.musinsa.com/api2/dp/v2/plp/goods?gf=A&sortCode=POPULAR&brand={b}&page=1&size=60&caller=FLAGSHIP"
        n = 0
        for _ in range(MS_PAGES):
            d = get_json(url)
            data = (d or {}).get("data") or {}
            for x in data.get("list") or []:
                no = x.get("goodsNo")
                if not no or no in seen or x.get("isSoldOut"):
                    continue
                seen.add(no)
                th = (x.get("thumbnail") or "").replace("https://image.msscdn.net/images/goods_img/", "")
                m = re.match(r"(\d{8})/(\d+)/\2_(\d+)_500\.jpg$", th)
                th = f"{m.group(1)}|{m.group(3)}" if m else th
                g = x.get("displayGenderCode") or "U"
                items.append(["M", x.get("brandName") or b, re.sub(r"\s*_[A-Z0-9-]{6,}$", "", clean(x.get("goodsName"))), int(x.get("finalPrice") or x.get("price") or 0),
                              th, str(no), "", "W" if g == "F" else "M" if g == "M" else "U",
                              clean(x.get("displayCategoryDepth2Name") or x.get("displayCategoryDepth1Name"))])
                n += 1
            nxt = (data.get("pagination") or {}).get("nextPageUrl")
            if not nxt or not (data.get("pagination") or {}).get("hasNext"):
                break
            url = nxt
        print(f"  무신사 {b}: {n}")
    return items


def main():
    try:
        old = json.load(open("spa.json", encoding="utf-8"))
    except Exception:
        old = {"items": []}
    old_by = {}
    for it in old.get("items", []):
        old_by.setdefault(it[0], []).append(it)
    out = []
    for key, fn in (("Z", zara), ("U", uniqlo), ("M", musinsa)):
        try:
            got = fn()
        except Exception as e:
            print("FAIL", key, e)
            got = []
        print(key, "->", len(got))
        if len(got) < 30 and old_by.get(key):
            print("  KEEP 어제 데이터", key, len(old_by[key]))
            got = old_by[key]
        out += got
    if len(out) < 100:
        print("KEEP 전체 유지")
        return
    res = {"updated": datetime.datetime.now(KST).strftime("%Y-%m-%d %H:%M"),
           "img": {"Z": "https://static.zara.net/assets/public/", "U": "https://image.uniqlo.com/",
                   "M": "https://image.msscdn.net/images/goods_img/"},
           "url": {"Z": "https://www.zara.com/kr/ko/x-p{}.html", "U": "https://www.uniqlo.com/kr/ko/products/{}",
                   "M": "https://www.musinsa.com/products/{}"},
           "items": out}
    json.dump(res, open("spa.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("saved", len(out))
    for it in out[:3] + out[-3:]:
        print("  ", it)


if __name__ == "__main__":
    main()
