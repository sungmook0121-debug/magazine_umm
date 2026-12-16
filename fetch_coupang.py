import os
import hmac
import hashlib
import json
import time
from datetime import datetime, timezone
import requests

ACCESS_KEY = os.environ["COUPANG_ACCESS_KEY"]
SECRET_KEY = os.environ["COUPANG_SECRET_KEY"]
DOMAIN = "https://api-gateway.coupang.com"

# 수집할 카테고리 (원하는 카테고리만 남기거나 수정 가능)
CATEGORIES = {
    "1014": "생활용품",
    "1012": "식품",
    "1013": "주방용품",
    "1015": "홈인테리어",
    "1010": "뷰티",
}

MAX_PRICE = 30000        # 3만 원 이하 필터
MAX_NEW_PER_RUN = 10     # 하루 최대 추가 상품 수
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


def fetch_best_products(cat_id):
    method = "GET"
    url_path = f"/v2/providers/affiliate_open_api/apis/openapi/v1/products/bestcategories/{cat_id}"
    query = "limit=20&imageSize=512x512"
    auth = generate_hmac(method, url_path, query, SECRET_KEY, ACCESS_KEY)

    res = requests.get(
        f"{DOMAIN}{url_path}?{query}",
        headers={"Authorization": auth},
        timeout=15,
    )
    res.raise_for_status()
    return res.json().get("data", [])


def main():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            existing = json.load(f)
    else:
        existing = []

    existing_ids = {item["productId"] for item in existing}
    next_no = max((item["no"] for item in existing), default=0) + 1
    added = 0

    for cat_id, cat_name in CATEGORIES.items():
        if added >= MAX_NEW_PER_RUN:
            break
        try:
            items = fetch_best_products(cat_id)
        except Exception as e:
            print(f"[{cat_name}] 호출 실패: {e}")
            continue

        for item in items:
            if added >= MAX_NEW_PER_RUN:
                break
            pid = item.get("productId")
            price = item.get("productPrice", 999999)
            is_rocket = item.get("isRocket", False)

            if pid in existing_ids or price <= 0 or price > MAX_PRICE or not is_rocket:
                continue

            existing.append({
                "no": next_no,
                "productId": pid,
                "category": cat_name,
                "name": item.get("productName", ""),
                "price": price,
                "image": item.get("productImage", ""),
                "url": item.get("productUrl", ""),
                "isRocket": is_rocket,
                "updatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            })
            existing_ids.add(pid)
            next_no += 1
            added += 1

        time.sleep(1)

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(existing, f, ensure_ascii=False, indent=2)
    print(f"신규 상품 {added}개 추가 완료 (총 {len(existing)}개)")


if __name__ == "__main__":
    main()
