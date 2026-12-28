import json
import os
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))

# 공공데이터포털 '행정안전부_대한민국 공공서비스(혜택) 정보' API 엔드포인트
API_BASE = "https://api.odcloud.kr/api/gov24/v3/serviceList"

# GitHub Secrets 또는 환경변수에 등록한 인증키(Encoding 또는 Decoding 키)
SERVICE_KEY = os.environ.get("PUBLIC_DATA_API_KEY", "").strip()

# 육아·출산·어린이집 관련 필터 키워드
TARGET_KEYWORDS = (
    "출산", "산후", "육아", "양육", "어린이집", "보육",
    "기저귀", "분유", "첫만남", "아동수당", "부모급여", "아이돌봄", "영유아"
)


def classify_region(org_name: str):
    """소관기관명에서 시/도(region)와 시·군·구(subRegion)를 분리합니다."""
    if not org_name:
        return "전국", "전국 공통"
    if "경기도" in org_name:
        parts = org_name.replace("경기도", "").strip().split()
        return "경기", parts[0] if parts else "경기도 전체"
    if "서울특별시" in org_name:
        parts = org_name.replace("서울특별시", "").strip().split()
        return "서울", parts[0] if parts else "서울시 전체"
    if "인천광역시" in org_name:
        parts = org_name.replace("인천광역시", "").strip().split()
        return "인천", parts[0] if parts else "인천시 전체"
    return "전국", "전국 공통"


def classify_category(title: str, summary: str) -> str:
    """서비스명과 요약 문구를 바탕으로 카테고리를 자동 분류합니다."""
    text = f"{title} {summary}"
    if any(k in text for k in ("출산", "산후", "출생")):
        return "출산/산후"
    if any(k in text for k in ("어린이집", "보육", "유치원")):
        return "어린이집/보육"
    if any(k in text for k in ("돌봄", "대여", "기저귀", "분유")):
        return "돌봄/대여"
    return "바우처/수당"


def fetch_benefits(max_pages: int = 5, per_page: int = 100):
    """보조금24 API에서 공공서비스 목록을 가져와 육아·출산 혜택만 필터링합니다."""
    if not SERVICE_KEY:
        print("[안내] PUBLIC_DATA_API_KEY 환경변수가 설정되지 않았습니다.")
        return []

    items = []
    seen_ids = set()

    for page in range(1, max_pages + 1):
        params = urllib.parse.urlencode({
            "page": page,
            "perPage": per_page,
            "serviceKey": SERVICE_KEY,
        })
        url = f"{API_BASE}?{params}"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="ignore"))
        except Exception as e:
            print(f"[경고] API 요청 실패 (page {page}): {e}")
            break

        rows = data.get("data", [])
        if not rows:
            break

        for row in rows:
            svc_id = str(row.get("서비스ID") or "").strip()
            title = str(row.get("서비스명") or "").strip()
            summary = str(row.get("서비스목적요약") or "").strip()
            if not svc_id or not title or svc_id in seen_ids:
                continue

            # 육아·출산 키워드가 포함된 항목만 추출
            if not any(kw in f"{title} {summary}" for kw in TARGET_KEYWORDS):
                continue

            seen_ids.add(svc_id)
            org_name = str(row.get("소관기관명") or "").strip()
            region, sub_region = classify_region(org_name)
            detail_url = str(row.get("상세조회URL") or "https://www.gov.kr/").strip()

            items.append({
                "id": f"gov-{svc_id}",
                "region": region,
                "subRegion": sub_region,
                "category": classify_category(title, summary),
                "title": title,
                "amount": str(row.get("지원내용") or "상세 페이지 확인").strip()[:60],
                "target": str(row.get("지원대상") or summary or "상세 페이지 확인").strip()[:80],
                "deadline": str(row.get("신청기한") or "상시 신청 / 지자체 공고 확인").strip()[:40],
                "url": detail_url,
            })

    return items


def main():
    now_str = datetime.now(KST).strftime("%Y-%m-%d %H:%M KST")
    items = fetch_benefits()

    if not items:
        print("[유지] 수집된 데이터가 없어 기존 benefits.json을 유지합니다.")
        return

    output = {
        "updatedAt": now_str,
        "count": len(items),
        "items": items,
    }
    with open("benefits.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"benefits.json 생성 완료: {len(items)}건 ({now_str})")


if __name__ == "__main__":
    main()
