# 연구원 채용 공고 수집기
# (지방 시·도 연구원 홈페이지 채용 게시판은 local_boards.py 에서 읽어 함께 합칩니다)
# 공공기관 채용정보시스템(잡알리오, job.alio.go.kr)에서
#   ① 표준직무(NCS)가 '연구'인 공고, ② 근무분야가 '연구직'인 공고 중 '진행중'인 것을 모아
# 공고마다 상세 페이지(학력·고용형태·근무지·채용분야·응시자격)를 읽고
# 아래 '관심 기준'으로 적합도를 매겨 data/jobs.js 에 쌓습니다.
# 거르는 일은 사이트(연구원 채용 탭)에서 하므로, 여기서는 넓게 모읍니다.
#
# 실행 방법
#   python jobs.py         → 채용 공고만 따로 수집
#   (collect.py 로 오늘 뉴스를 모을 때도 함께 실행됩니다)

import re
import sys
import time
from datetime import datetime, timedelta

import local_boards
from collect import DATA, KST, clean, get, log, read_js, write_js

# ─────────────────────────────────────────────
# 관심 기준 (자유롭게 고치세요)
# ─────────────────────────────────────────────
# 관심 기관: 기관 이름에 이 말이 들어가면 '관심 기관'으로 표시하고 적합도에 +3
FAV_ORGS = ["국토연구원", "건축공간연구원", "한국토지주택공사", "토지주택연구원", "한국교통연구원",
            "한국환경연구원", "한국지방행정연구원", "한국개발연구원", "주택도시보증공사", "한국부동산원",
            "국토안전관리원", "한국농촌경제연구원", "한국보건사회연구원", "서울연구원", "경기연구원"]
# 관심 분야
#   공고 제목·채용분야에 나오면 단어마다 +2, 응시자격 글에만 나오면 +0.5 (합계 최대 +6)
FIELD_WORDS = ["도시", "주택", "주거", "부동산", "국토", "토지", "건축", "공간", "지역개발", "지역정책",
               "균형발전", "도시계획", "도시재생", "스마트시티", "교통", "인프라", "택지", "정비사업", "지리정보", "GIS",
               "고령자", "고령친화", "고령", "노인", "복지"]
# 내 학력: 공고 학력 조건에 이 중 하나라도 있으면 '지원 가능'으로 봅니다. (박사만 받는 공고 가려내기)
MY_EDU = ["학력무관", "대졸(4년)", "석사"]
# 제목에 이런 말이 있으면 아예 모으지 않습니다.
SKIP_WORDS = ["합격자", "결과 발표", "결과발표", "취소 공고", "면접 안내"]

# ─────────────────────────────────────────────
ALIO = "https://job.alio.go.kr"
QUERIES = {"NCS 연구": "detail_code=R600025", "연구직": "area=R8015"}
MAX_PAGES = 10            # 검색어마다 최대 몇 쪽까지 (1쪽 = 10건)
KEEP_DAYS = 60            # 마감 뒤 며칠까지 기록을 남길지 (사이트에서는 기본으로 숨김)
DETAIL_PAUSE = 0.3        # 상세 페이지를 읽을 때 쉬는 시간(초) — 사이트에 부담 주지 않도록


def fetch_list(query):
    out = []
    for page in range(1, MAX_PAGES + 1):
        page_html = get(f"{ALIO}/recruit.do?pageNo={page}&ing=2&{query}")
        rows = re.findall(r"<tr>(.*?)</tr>", page_html, re.S)
        found = 0
        for row in rows:
            m = re.search(r'href="/recruitview\.do\?idx=(\d+)"[^>]*>(.*?)</a>', row, re.S)
            if not m:
                continue
            tds = [clean(t) for t in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
            # 칸: 체크박스, 번호, 제목, 기관, 근무지, 고용형태, 등록일, 마감일(D-n), 상태
            out.append({"idx": int(m.group(1)), "title": clean(m.group(2)),
                        "org": tds[3] if len(tds) > 3 else ""})
            found += 1
        if found < 10:
            break
    return out


def field(page_html, name):
    m = re.search(rf"<th>\s*{re.escape(name)}\s*</th>\s*<td[^>]*>(.*?)</td>", page_html, re.S)
    return clean(m.group(1)) if m else ""


def section(page_html, name):
    m = re.search(rf"<h4>\s*{re.escape(name)}\s*</h4>\s*<p>(.*?)</p>", page_html, re.S)
    return clean(m.group(1).replace("<br/>", " ")) if m else ""


def to_date(s):
    # '26.12.14' 또는 '2026.12.14' → '2026-12-14'
    m = re.search(r"(\d{2,4})\.(\d{1,2})\.(\d{1,2})", s or "")
    if not m:
        return ""
    y = int(m.group(1))
    return f"{y + 2000 if y < 100 else y:04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"


def fetch_detail(idx):
    page_html = get(f"{ALIO}/recruitview.do?idx={idx}")
    period = field(page_html, "채용기간")
    start, _, end = period.partition("~")
    positions = [clean(p) for p in re.findall(r'class="interviewName"><span></span>(.*?)</th>', page_html, re.S)]
    return {
        "ncs": field(page_html, "표준직무(NCS)"),
        "edu": field(page_html, "학력정보"),
        "area": field(page_html, "근무분야"),
        "career": field(page_html, "채용구분"),
        "type": field(page_html, "고용형태"),
        "replace": field(page_html, "대체인력여부") == "예",
        "region": field(page_html, "근무지"),
        "headcount": field(page_html, "채용인원"),
        "start": to_date(start), "end": to_date(end),
        "posted": to_date(field(page_html, "등록일")),
        "positions": list(dict.fromkeys(p for p in positions if p))[:8],
        "qual": section(page_html, "응시자격")[:1500],
        "files": files(page_html),
    }


def files(page_html):
    # 공고문·직무기술서 첨부파일 링크 (부서·수행직무 알아보기 버튼에서 씁니다)
    out = []
    for label in ("공고문", "직무기술서"):
        m = re.search(rf"<th>\s*{label}\s*</th>\s*<td>(.*?)</td>", page_html, re.S)
        for href, name in re.findall(r'<a href="([^"]+)"[^>]*>(.*?)</a>', m.group(1) if m else "", re.S):
            out.append({"kind": label, "name": clean(name), "link": href})
    return out[:4]


def score(job):
    # 적합도 = 분야(최대 6) + 관심 기관 3 + 정규직·무기계약 1 − 학력 안 맞음 2
    head = job["title"] + " " + " ".join(job.get("positions", []))
    in_head = [w for w in FIELD_WORDS if w in head]
    in_qual = [w for w in FIELD_WORDS if w not in in_head and w in job.get("qual", "")]
    words = in_head + in_qual
    s = min(2 * len(in_head) + 0.5 * len(in_qual), 6)
    fav = any(o in job["org"] for o in FAV_ORGS)
    if fav:
        s += 3
    edu = job.get("edu", "")
    edu_ok = (not edu) or any(e in edu for e in MY_EDU)
    if not edu_ok:
        s -= 2
    if re.search(r"(?<!비)정규직|무기계약", job.get("type", "")):
        s += 1
    job.update({"fields": words, "head_fields": in_head, "fav": fav, "edu_ok": edu_ok, "score": round(s, 1)})
    return job


def update_jobs():
    path = DATA / "jobs.js"
    old = read_js(path, "window.JOBS = ") or {}
    by_idx = {j["idx"]: j for j in old.get("jobs", [])}
    today = datetime.now(KST).strftime("%Y-%m-%d")

    listed = {}
    for label, q in QUERIES.items():
        try:
            rows = fetch_list(q)
        except Exception as e:
            log(f"  ! 채용 목록({label}) 실패: {e}")
            continue
        log(f"채용 목록({label}): 진행중 {len(rows)}건")
        for r in rows:
            listed.setdefault(r["idx"], {**r, "via": []})["via"].append(label)

    new = 0
    for idx, r in listed.items():
        if any(w in r["title"] for w in SKIP_WORDS):
            continue
        job = by_idx.get(idx)
        if not job or not job.get("end") or "files" not in job:
            try:
                detail = fetch_detail(idx)
                time.sleep(DETAIL_PAUSE)
            except Exception as e:
                log(f"  ! 채용 상세 {idx} 실패: {e}")
                continue
            job = {"idx": idx, "link": f"{ALIO}/recruitview.do?idx={idx}", "found": today, **detail}
            new += 1
        job.update({"title": r["title"], "org": r["org"], "via": r["via"], "seen": today})
        by_idx[idx] = score(job)

    log(f"연구원 채용(잡알리오): 새로 {new}건, 지금 진행중 {len(listed)}건")
    update_local(by_idx, today)

    # 기준을 바꿨을 때 예전 공고에도 바로 반영되도록 점수를 다시 매기고, 오래 지난 공고는 지웁니다.
    cutoff = (datetime.now(KST) - timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d")
    jobs = [score(j) for j in by_idx.values() if (j.get("end") or j.get("posted") or j.get("seen", today)) >= cutoff]
    jobs.sort(key=lambda j: (j.get("posted", ""), str(j["idx"])), reverse=True)
    write_js(path, "window.JOBS = ", {
        "updated": datetime.now(KST).strftime("%Y-%m-%d %H:%M"),
        "source": "잡알리오 + 시·도 연구원 채용 게시판",
        "criteria": {"fav_orgs": FAV_ORGS, "field_words": FIELD_WORDS, "my_edu": MY_EDU},
        "manual": [{"org": o, "link": l, "why": w} for o, l, w in local_boards.MANUAL],
        "jobs": jobs,
    })
    log(f"연구원 채용: 저장 {len(jobs)}건")


# 시·도 연구원 채용 게시판 (local_boards.py)
REGION = {"서울": "서울", "경기": "경기", "인천": "인천", "부산": "부산", "광주": "광주", "대전": "대전",
          "강원": "강원", "충북": "충북", "충남": "충남", "전북": "전북", "경남": "경남", "제주": "제주"}
LOCAL_DAYS = 45   # 게시판에서 최근 며칠 안에 올라온 채용 글만 봅니다


def guess_type(title):
    if re.search(r"계약|기간제|위촉|비상임|초빙|대체|단기|일용|정원외|프로젝트", title):
        return "계약직(제목 기준)"
    if re.search(r"정규직|연구직|공개채용", title):
        return "정규직(제목 기준)"
    return ""


def guess_edu(text):
    if re.search(r"학력\s*(제한\s*)?무관|학력\s*제한\s*없", text):
        return "학력무관(본문 기준)"
    if re.search(r"석사\s*(이상|학위|급|소지|졸업|취득)", text):
        return "석사(본문 기준)"
    if re.search(r"박사\s*(학위\s*)?(소지|취득)", text) and "석사" not in text:
        return "박사(본문 기준)"
    return ""


def update_local(by_idx, today):
    since = (datetime.now(KST) - timedelta(days=LOCAL_DAYS)).strftime("%Y-%m-%d")
    new = found = 0
    for name, url, pattern, template in local_boards.BOARDS:
        try:
            rows = local_boards.fetch_board(name, url, pattern, template)
        except Exception as e:
            log(f"  ! {name} 채용 게시판 실패: {e}")
            continue
        rows = [r for r in rows if local_boards.is_job(r["title"]) and (not r["posted"] or r["posted"] >= since)]
        found += len(rows)
        for r in rows:
            key = r["link"]
            job = by_idx.get(key)
            if job:
                job["edu"] = guess_edu(job.get("qual", ""))
            else:
                try:
                    post = local_boards.fetch_post(r["link"], r["title"])
                    time.sleep(DETAIL_PAUSE)
                except Exception as e:
                    log(f"  ! {name} 글 읽기 실패: {e}")
                    post = {"start": "", "end": "", "qual": ""}
                job = {"idx": key, "link": key, "found": today, "positions": [],
                       "start": r["start"] or post["start"], "end": r["end"] or post["end"],
                       "qual": post["qual"], "edu": guess_edu(post["qual"])}
                new += 1
            job.update({"title": r["title"], "org": name, "via": ["지방연구원 게시판"], "seen": today,
                        "posted": r["posted"] or job.get("start", ""),
                        "region": next((v for k, v in REGION.items() if name.startswith(k)), ""),
                        "type": guess_type(r["title"]), "replace": "대체" in r["title"]})
            by_idx[key] = score(job)
    log(f"연구원 채용(지방연구원 게시판 {len(local_boards.BOARDS)}곳): 최근 채용 글 {found}건, 새로 {new}건")


if __name__ == "__main__":
    update_jobs()
    sys.exit(0)
