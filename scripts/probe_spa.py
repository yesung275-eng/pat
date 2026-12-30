"""SPA 브랜드 상품 데이터를 GitHub 서버에서 읽을 수 있는지 확인하는 테스트 (결과만 출력)"""
import requests, time
H = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
     "Accept": "application/json, text/html;q=0.9", "Accept-Language": "ko-KR,ko;q=0.9"}
URLS = {
 "UNIQLO api": "https://www.uniqlo.com/kr/api/commerce/v5/ko/products?q=%EC%9E%AC%ED%82%B7&limit=3&offset=0&httpFailure=true",
 "ZARA categories": "https://www.zara.com/kr/ko/categories?ajax=true",
 "ZARA search": "https://www.zara.com/itxrest/1/search/store/11716/query?query=blazer&locale=ko_KR&deviceType=desktop&catalogue=1&warehouse=1&section=WOMAN&offset=0&limit=5",
 "H&M ko_kr": "https://www2.hm.com/ko_kr/ladies/shop-by-product/view-all.html",
 "H&M api": "https://api.hm.com/search-services/v1/ko_kr/listing/resultpage?pageSource=PLP&page=1&sort=RELEVANCE&pageId=/ladies/shop-by-product/view-all&page-size=5",
 "COS": "https://www.cos.com/ko-kr/women/view-all",
 "MANGO": "https://shop.mango.com/kr/ko/c/women/new-now_56b5c5ed",
 "MUSINSA spao": "https://api.musinsa.com/api2/dp/v1/plp/goods?brand=spao&sortCode=POPULAR&page=1&size=5&caller=BRAND",
 "MUSINSA search": "https://api.musinsa.com/api2/dp/v1/plp/goods?keyword=%ED%83%91%ED%85%90&sortCode=POPULAR&page=1&size=5&caller=SEARCH",
 "SPAO mall": "https://www.spao.com/",
 "TOPTEN mall": "https://www.topten10mall.com/",
 "8SECONDS ssf": "https://www.ssfshop.com/8Seconds/main",
 "GAP": "https://www.ssfshop.com/GAP/main",
 "NEWS rss": "https://news.google.com/rss/search?q=%EC%A0%9C%EB%8B%88+%EC%B0%A9%EC%9A%A9&hl=ko&gl=KR&ceid=KR:ko",
}
for k, u in URLS.items():
    try:
        r = requests.get(u, headers=H, timeout=25)
        print(f"{k:16} {r.status_code} {r.headers.get('content-type','')[:30]:30} {len(r.content):8} {r.text[:160]!r}")
    except Exception as e:
        print(f"{k:16} ERR {e}")
    time.sleep(1)
