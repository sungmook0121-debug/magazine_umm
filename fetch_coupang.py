import os
import hmac
import hashlib
import json
import time
import urllib.parse
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import requests

ACCESS_KEY = os.environ["COUPANG_ACCESS_KEY"]
SECRET_KEY = os.environ["COUPANG_SECRET_KEY"]
DOMAIN = "https://api-gateway.coupang.com"

# 월별 시즌 키워드 (한국 시간 기준 현재 월로 자동 선택)
SEASON_KEYWORDS = {
    1: ["새해 선물", "핫팩", "가습기", "전기방석", "수면잠옷", "다이어리"],
    2: ["발렌타인 선물", "핫팩", "가습기", "전기요", "졸업 선물", "수면잠옷"],
    3: ["새학기 준비물", "미세먼지 마스크", "공기청정기 필터", "봄 자켓", "도시락통", "텀블러"],
    4: ["봄나들이 돗자리", "미세먼지 마스크", "선크림", "캠핑 의자", "텀블러", "꽃가루"],
    5: ["어버이날 선물", "선크림", "캠핑 용품", "휴대용 선풍기", "돗자리", "텀블러"],
    6: ["휴대용 선풍기", "제습기", "선크림", "쿨매트", "물놀이 용품", "아이스박스"],
    7: ["휴대용 선풍기", "쿨매트", "물놀이 용품", "선크림", "제습제", "아이스박스"],
    8: ["휴대용 선풍기", "쿨매트", "물놀이 용품", "선크림", "제습제", "캠핑 용품"],
    9: ["추석 선물", "가을 자켓", "캠핑 용품", "텀블러", "도시락통", "이불"],
    10: ["가을 캠핑", "전기방석", "가습기", "수면잠옷", "핫팩", "이불"],
    11: ["수능 선물", "핫팩", "가습기", "전기방석", "수면잠옷", "창문 방풍비닐"],
    12: ["창문 방풍비닐", "가습기", "전기방석", "수면잠옷", "핫팩", "연말 선물"],
}

MIN_PRICE = 20000         # 2만 원 이상
MAX_PRICE = 39900         # 3.99만 원 이하
MAX_NEW_PER_RUN = 10      # 하루 최대 추가 상품 수
MAX_TOTAL = 60            # 페이지에 남길 최대 상품 수 (게시한 상품은 제외하고 정리)
DATA_FILE = "products.json"


def generate_hmac(method, url_path, query, secret_key, access_key):
    dt = datetime.now(timezone.utc).strftime("%y%m%dT%H%M%SZ")
    message = dt + method + url_path + query
    signature = hmac.new(
        secret_key.encode("utf-8"),
        message.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"CEA algorithm=HmacSHA256, access-key={access_key}, signed-date={dt}, signature={signature}"


def search_products(keyword, limit=10):
    method = "GET"
    url_path = "/v2/providers/affiliate_open_api/apis/openapi/products/search"
    query = f"keyword={urllib.parse.quote(keyword)}&limit={limit}"
    auth = generate_hmac(method, url_path, query, SECRET_KEY, ACCESS_KEY)
    res = requests.get(
        f"{DOMAIN}{url_path}?{query}",
        headers={"Authorization": auth},
        timeout=15,
    )
    res.raise_for_status()
    data = res.json().get("data", {})
    if isinstance(data, dict):
        return data.get("productData", [])
    return data or []


def main():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            existing = json.load(f)
    else:
        existing = []

    existing_ids = {item["productId"] for item in existing}
    next_no = max((item["no"] for item in existing), default=0) + 1
    today_kst = datetime.now(ZoneInfo("Asia/Seoul"))
    keywords = SEASON_KEYWORDS[today_kst.month]
    added = 0

    for keyword in keywords:
        if added >= MAX_NEW_PER_RUN:
            break
        try:
            items = search_products(keyword)
        except Exception as e:
            print(f"[{keyword}] 호출 실패: {e}")
            continue

        for item in items:
            if added >= MAX_NEW_PER_RUN:
                break
            pid = item.get("productId")
            price = item.get("productPrice", 999999)
            is_rocket = item.get("isRocket", False)
            if pid in existing_ids or not is_rocket:
                continue
            if price < MIN_PRICE or price > MAX_PRICE:
                continue

            existing.append({
                "no": next_no,
                "productId": pid,
                "category": keyword,
                "name": item.get("productName", ""),
                "price": price,
                "image": item.get("productImage", ""),
                "url": item.get("productUrl", ""),
                "isRocket": is_rocket,
                "posted": False,
                "updatedAt": today_kst.strftime("%Y-%m-%d"),
            })
            existing_ids.add(pid)
            next_no += 1
            added += 1

        time.sleep(1)

    # 오래된 미게시 상품 정리: 게시한 상품은 항상 남기고, 나머지는 최신순으로 MAX_TOTAL까지만 유지
    posted = [item for item in existing if item.get("posted")]
    unposted = sorted(
        (item for item in existing if not item.get("posted")),
        key=lambda item: item["no"],
        reverse=True,
    )
    keep_unposted = unposted[:max(MAX_TOTAL - len(posted), 0)]
    existing = sorted(posted + keep_unposted, key=lambda item: item["no"])

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(existing, f, ensure_ascii=False, indent=2)

    print(f"신규 상품 {added}개 추가 완료 (총 {len(existing)}개, 게시 상품 {len(posted)}개 유지)")


if __name__ == "__main__":
    main()
