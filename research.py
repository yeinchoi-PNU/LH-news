# 부서 작업물 찾기 (공고 → 그 부서 사람들이 낸 보고서 제목)
# 1) 기관 조직도(직원 검색)에서 공고가 올라온 부서와 그 부서 사람들의 담당 업무를 읽고
# 2) 기관 발간물(연구보고서·정기 간행물) 목록에서 그 부서 사람이 책임 연구자인 최근 작업물 3개를 골라
# 3) data/research.js 에 저장합니다. (PDF는 내려받지 않고 제목·날짜·링크만)
#
# 쓰는 곳
#   - 내 PC: serve.py 로 사이트를 열고 버튼을 누르면 바로 찾아서 보여줍니다.
#   - GitHub 사이트: 버튼 → '[조사]' 요청 글 → 다음 PC 수집(run_collect.bat) 때 python research.py 가 처리
#
# 기관마다 조직도·발간물 페이지 모양이 달라서, 기관별 '찾는 방법(ADAPTERS)'을 하나씩 붙입니다.

import json
import re
import urllib.request
from collections import Counter
from datetime import datetime

from collect import DATA, KST, UA, clean, get, read_js, write_js

REPO = "yeinchoi-PNU/LH-news"
N_WORKS = 3          # 보여줄 작업물 수
MAX_PAGES = 8        # 발간물 목록을 몇 쪽까지 훑을지 (1쪽 = 10개)
INDEX = DATA / "research.js"


def log(msg):
    print(f"{datetime.now(KST):%H:%M:%S} [부서 작업물] {msg}")


def squash(s):
    return re.sub(r"[\s·ㆍ・.\-]", "", s or "")


# ─────────────────────────────────────────────
# 공통: 부서 고르기 → 그 부서 사람이 쓴 작업물 고르기
# 기관별 함수는 ① 부서 목록 ② 발간물 목록을 읽는 방법만 알려 줍니다.
#   부서: {"name", "desc"(소개 글), "staff": {이름: {"title": 직위, "duty": 담당 업무}}, "works": (부서 페이지에 작업물 목록이 따로 있으면)}
#   발간물 목록: [(이름표, 쪽 번호 → [{"title","date","authors":[...],"link"}] 를 돌려주는 함수)]
# ─────────────────────────────────────────────
STOP = {"통해", "문제", "전망", "구현", "제도", "구성되어", "구성", "이루어져", "담당하는", "정책", "지원", "연구", "관련", "업무", "사업", "수행", "분야", "담당", "총괄", "기타", "및", "등", "위한",
        "채용", "공고", "모집", "직원", "연구원", "연구직", "계약직", "위촉", "공개", "대체", "인력", "년도", "제",
        "연구분야", "협의", "신설", "변경", "관리", "운영", "행사", "기획", "조사", "분석", "센터장", "실장"}


def person(name):
    # '이지혜A', '한지혜 B' 처럼 동명이인 표시를 떼어 냅니다.
    return re.sub(r"\s*[A-Za-z]$", "", (name or "").strip())


def core(name):
    # '인구정책연구실' → '인구정책', '대전도시재생지원센터' → '도시재생'
    c = re.sub(r"^(대전|서울)\s*", "", name)
    c = re.sub(r"(연구실|연구센터|연구단|지원센터|센터|본부|랩|LAB|팀|실)$", "", c.replace(" ", ""))
    return c if len(c) >= 2 else ""


def ready(d):
    # 부서 상세(소개·직원·작업물)는 필요할 때만 읽습니다 (부서가 많은 기관에서 빠르게)
    if "load" in d:
        d.update(d.pop("load")())
    d.setdefault("desc", ""); d.setdefault("staff", {})
    return d


def words(text):
    # 조사를 떼고, '하며·합니다·위한' 같은 서술어는 버려 명사 위주로 남깁니다.
    out = set()
    for w in re.findall(r"[가-힣A-Za-z]{2,}", text or ""):
        if re.search(r"(다|며|고|여|는|한|된|될|하게|으로써|에게)$", w):
            continue
        w = re.sub(r"(에서|으로|에는|에도|과의|와의|을|를|은|의|에|와|과|등)$", "", w)
        if len(w) >= 6: w = re.sub(r"로$", "", w)
        if len(w) >= 2 and w not in STOP and w not in {"서울", "대전", "서울시", "시민", "도시의", "다양"}:
            out.add(w)
    return out


def pick_depts(job, depts):
    """공고 제목 → 채용분야 → 공고 본문 순서로 부서 이름을 찾고, 없으면 내용이 가장 비슷한 부서를 고릅니다."""
    for src in (job.get("title", ""), " ".join(job.get("positions") or []), job.get("qual", "")):
        s = squash(src)
        hits = [d for d in depts if squash(d["name"]) in s or (core(d["name"]) and len(core(d["name"])) >= 3 and core(d["name"]) in s)]
        if 0 < len(hits) <= 3:     # 너무 많이 걸리면 메뉴 글자를 읽은 것이라 무시
            return [ready(d) for d in hits], "부서 이름"
    research = [d for d in map(ready, depts) if d["staff"] or d.get("works") or d.get("desc")]
    qual = job.get("qual", "")
    m = re.search(r"(채용분야|모집분야|모집 분야|채용 분야|세부전공)", qual)   # 기관 소개 같은 상투 문구는 빼고
    qual = qual[m.start():m.start() + 800] if m else qual[:800]
    want = words(" ".join([job.get("title", ""), " ".join(job.get("positions") or []), qual]))
    def score(d):
        have = words(d.get("desc", "") + " " + " ".join(p["duty"] for p in d["staff"].values()))
        return len(want & have)
    best = max(research, key=score, default=None)
    if best and score(best) >= 2:
        return [best], "공고 내용과 비슷한 부서"
    return [], ""


def find_works(depts, sources):
    staff = {person(n): p for d in depts for n, p in d["staff"].items()}
    works = [w for d in depts for w in d.get("works", []) if not staff or any(person(a) in staff for a in w["authors"])]
    if len(works) < N_WORKS and staff:
        for label, page_fn in sources:
            found = 0
            for page in range(1, MAX_PAGES + 1):
                items = page_fn(page)
                for w in items:
                    if any(person(a) in staff for a in w["authors"]):
                        works.append({**w, "kind": w.get("kind", label)})
                        found += 1
                if found >= N_WORKS or not items:
                    break
    if not works:   # 사람으로 못 찾으면(예: 직원 명단이 없는 센터) 부서 주제어가 제목에 든 작업물
        keys = [core(d["name"]) for d in depts if core(d["name"])]
        for label, page_fn in sources:
            for page in range(1, MAX_PAGES + 1):
                items = page_fn(page)
                works += [{**w, "kind": w.get("kind", label)} for w in items if any(k in w["title"] for k in keys)]
                if len(works) >= N_WORKS or not items:
                    break
    seen, out = set(), []
    for w in sorted(works, key=lambda w: w.get("date", ""), reverse=True):
        if w["link"] in seen:
            continue
        seen.add(w["link"])
        who = [a for a in w["authors"] if person(a) in staff]
        out.append({"title": w["title"], "kind": w.get("kind", ""), "date": w.get("date", ""), "link": w["link"],
                    "writer": ", ".join(f"{person(a)} {staff[person(a)].get('title', '')}".strip() for a in who[:2])
                              or ", ".join(w["authors"][:2]),
                    "duty": "; ".join(staff[person(a)]["duty"] for a in who[:2] if staff[person(a)].get("duty"))[:120]})
    return out[:N_WORKS]


def summarize(job, depts, sources):
    chosen, how = pick_depts(job, depts)
    if not chosen:
        return {"status": "no_dept", "message": "공고에서 부서를 알아내지 못했어요 (부서 이름이 공고문 첨부에만 있는 경우)"}
    staff = {n: p for d in chosen for n, p in d["staff"].items()}
    duties = [p["duty"].strip() for p in staff.values() if (p.get("duty") or "").strip()]
    names = " ".join(d["name"] for d in chosen)
    counts = Counter(w for t in duties or [d.get("desc", "") for d in chosen] for w in words(t) if w not in names)
    return {"status": "ok", "dept": " · ".join(d["name"] for d in chosen), "how": how, "staff": len(staff),
            "keywords": [w for w, _ in counts.most_common(10)],
            "duties": list(dict.fromkeys(duties))[:6] or [d["desc"][:150] for d in chosen if d.get("desc")],
            "works": find_works(chosen, sources)}


def cached(fn):
    memo = {}
    def wrap(*a):
        if a not in memo:
            memo[a] = fn(*a)
        return memo[a]
    return wrap


# ─────────────────────────────────────────────
# 건축공간연구원 (AURI)
# ─────────────────────────────────────────────
AURI = "https://www.auri.re.kr"


def auri_list(ptype, mid, label):
    @cached
    def page(n):
        html = get(f"{AURI}/publication/list.es?mid={mid}&publication_type={ptype}&nPage={n}")
        out = []
        for it in re.findall(r"<li>(.*?)</li>\s*(?=<li>|</ul>)", html, re.S):
            w = re.search(r'class="writer">(.*?)</span>', it, re.S)
            t = re.search(r'<strong class="title">(.*?)</strong>', it, re.S)
            pid = re.search(r"publication_id=(\d+)", it)
            if not (w and t and pid):
                continue
            d = re.search(r'class="date">\s*<b>\s*([\d.]+)', it)
            out.append({"title": clean(t.group(1)), "kind": label, "date": d.group(1).replace(".", "-") if d else "",
                        "authors": [a for a in re.split(r"[,·/ ]+", clean(w.group(1))) if a],
                        "link": f"{AURI}/publication/view.es?mid={mid}&publication_type={ptype}&publication_id={pid.group(1)}"})
        return out
    return (label, page)


def auri(job):
    groups = json.loads(get(f"{AURI}/organization/api.es"))["list"]
    depts = [{"name": g["groupName"], "desc": "",
              "staff": {u["staff_nm"]: {"title": u.get("stat_nm") or "", "duty": u.get("business") or ""}
                        for u in g["users"] if u.get("staff_nm")}}
             for g in groups if g["groupName"] != "건축공간연구원"]
    sources = [auri_list("research", "a10312000000", "연구보고서"), auri_list("brief", "a10313000000", "AURI brief")]
    return summarize(job, depts, sources)


# ─────────────────────────────────────────────
# 서울연구원
# ─────────────────────────────────────────────
SI = "https://www.si.re.kr"


def si_list(key, label):
    @cached
    def page(n):
        html = get(f"{SI}/bbs/list.do?key={key}&pageIndex={n}")
        marks = list(re.finditer(r"goView\('(\d+)'\)\">(.*?)</a>", html, re.S))
        out, seen = [], set()
        for i, m in enumerate(marks):
            if m.group(1) in seen:
                continue
            seen.add(m.group(1))
            chunk = clean(html[m.end():marks[i + 1].start() if i + 1 < len(marks) else m.end() + 3000])
            a = re.search(r"저자\s*(.+?)\s*(등록일|발행일|조회수|주제|$)", chunk)
            d = re.search(r"(20\d\d-\d\d-\d\d)", chunk)
            out.append({"title": clean(m.group(2)), "kind": label, "date": d.group(1) if d else "",
                        "authors": [x.strip() for x in re.split(r"[,·]", a.group(1)) if x.strip()] if a else [],
                        "link": f"{SI}/bbs/view.do?key={key}&pstSn={m.group(1)}"})
        return out
    return (label, page)


def si_dept(path, name):
    html = get(SI + path.replace("&amp;", "&"))
    text = clean(html)
    i = text.rfind(name, 0, text.find("직급, 이름"))
    desc = text[i + len(name):text.find("직급, 이름")].strip() if i >= 0 else ""
    staff = {}
    for row in re.findall(r"<tr data-res=.*?</tr>", html, re.S):
        t = re.search(r'data-content="직급">(.*?)</td>', row, re.S)
        n = re.search(r'data-content="이름">(.*?)</td>', row, re.S)
        if t and n and clean(n.group(1)):
            staff[clean(n.group(1))] = {"title": clean(t.group(1).replace("<br>", " ")), "duty": ""}
    return {"name": name, "desc": desc[:600], "staff": staff}


def seoul(job):
    chart = get(f"{SI}/content.do?key=2502210002")
    links = dict((clean(n), p) for p, n in re.findall(r'href="(/org/chart\.do\?[^"]+)"[^>]*>(.*?)</a>', chart, re.S))
    depts = [{"name": n, "load": (lambda p=p, n=n: si_dept(p, n))} for n, p in links.items() if n and n != "직원찾기"]
    sources = [si_list("2024100039", "연구보고서"), si_list("2024100154", "정책리포트")]
    return summarize(job, depts, sources)


# ─────────────────────────────────────────────
# 대전연구원
# ─────────────────────────────────────────────
DJI = "https://www.dji.re.kr"


def dji_rows(html, label):
    out = []
    for row in re.findall(r"<tr>(.*?)</tr>", html, re.S):
        a = re.search(r'href="([^"]*act=view[^"]*list_no=\d+[^"]*)"[^>]*>(.*?)</a>', row, re.S)
        au = re.search(r'class="author">(.*?)</td>', row, re.S)
        if not (a and au):
            continue
        d = re.search(r'class="date">(.*?)</td>', row, re.S)
        out.append({"title": clean(a.group(2)), "kind": label, "date": clean(d.group(1)) if d else "",
                    "authors": [x.strip() for x in re.split(r"[,·/]", clean(au.group(1))) if x.strip()],
                    "link": DJI + a.group(1).replace("&amp;", "&").split("&nPage")[0]})
    return out


def dji_dept(mid, name):
    req = urllib.request.Request(f"{DJI}/menu.es?mid={mid}", headers=UA)
    with urllib.request.urlopen(req, timeout=20) as res:
        html = res.read().decode("utf-8", "replace")
    text = clean(html)
    desc = ""
    m = re.search(r"연구분야\s+(.*?)\s+구성원", text[text.find("연구현황"):] if "연구현황" in text else text)
    if m:
        desc = m.group(1)
    elif name in text:   # 센터: 소개 글
        i = text.rfind(name, 0, len(text) - 200)
        desc = text[i:i + 600]
    staff = {}
    table = html[html.find("담당분야"):html.find("연구현황", html.find("담당분야"))] if "담당분야" in html else ""
    for row in re.findall(r"<tr>(.*?)</tr>", table, re.S):
        tds = [clean(t) for t in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        if len(tds) >= 3 and tds[0]:
            staff[tds[0]] = {"title": tds[1], "duty": tds[2]}
    return {"name": name, "desc": desc[:600], "staff": staff, "works": dji_rows(html, "부서 연구현황")}


def daejeon(job):
    home = get(f"{DJI}/")
    links = dict((clean(n), mid) for mid, n in re.findall(r'href="/menu\.es\?mid=(a102\d+)"[^>]*>(.*?)</a>', home, re.S))
    depts = [{"name": n, "load": (lambda m=mid, n=n: dji_dept(m, n))} for n, mid in links.items() if n and n != "사무처"]
    @cached
    def reports(n):
        return dji_rows(get(f"{DJI}/board.es?mid=a10101000000&bid=0001&nPage={n}"), "연구보고서")
    return summarize(job, depts, [("연구보고서", reports)])


# ─────────────────────────────────────────────
# 한국보건사회연구원 (KIHASA)
# ─────────────────────────────────────────────
KH = "https://www.kihasa.re.kr"


def kh_list(path, label):
    @cached
    def page(n):
        html = re.sub(r' data-v-\w+(="")?', "", get(f"{KH}{path}/list?page={n}"))
        out, seen = [], set()
        for m in re.finditer(rf'<span class="title"><a href="({re.escape(path)}/view\?[^"]+)">(.*?)</a></span>\s*<div class="detail">(.*?)</div>', html, re.S):
            link = KH + m.group(1).replace("&amp;", "&")
            if link in seen:
                continue
            seen.add(link)
            ps = [clean(p) for p in re.findall(r"<p>(.*?)</p>", m.group(3), re.S)]
            d = next((p for p in ps if re.fullmatch(r"20\d\d(-\d\d-\d\d)?", p)), "")
            out.append({"title": clean(m.group(2)), "kind": label, "date": d, "link": link,
                        "authors": [x.strip() for x in re.split(r"[,·]", ps[0]) if x.strip()] if ps else []})
        return out
    return (label, page)


def kihasa(job):
    org = get(f"{KH}/institute/organization")
    links = dict((clean(n), i) for i, n in re.findall(r'organization\?id=(\d+)"[^>]*>(.*?)</a>', org, re.S))
    def load(i):
        html = re.sub(r' data-v-\w+(="")?', "", get(f"{KH}/institute/organization?id={i}"))
        staff = {}
        for row in re.findall(r"<tr>(.*?)</tr>", html, re.S):
            tds = [clean(t) for t in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
            if len(tds) >= 6 and tds[2]:
                staff[tds[2]] = {"title": tds[1], "duty": tds[5].replace("연구분야:", "").strip()}
        return {"staff": staff}
    depts = [{"name": n, "load": (lambda i=i: load(i))} for n, i in links.items()
             if n and n != "명예연구위원" and not (n.endswith("팀") and "데이터" not in n)]
    sources = [kh_list("/publish/report/research", "연구보고서"), kh_list("/publish/regular/hsw", "보건복지포럼")]
    return summarize(job, depts, sources)


ADAPTERS = {"건축공간연구원": auri, "서울연구원": seoul, "대전연구원": daejeon, "한국보건사회연구원": kihasa}


# ─────────────────────────────────────────────
def lookup(job):
    """공고 하나의 부서 작업물을 찾아 저장하고 결과를 돌려줍니다."""
    fn = ADAPTERS.get(job.get("org", ""))
    if not fn:
        result = {"status": "unsupported", "message": f"{job.get('org', '이 기관')}은 아직 찾는 방법이 없어요. "
                                                      f"지원하는 기관: {', '.join(ADAPTERS)}"}
    else:
        try:
            result = fn(job)
        except Exception as e:
            result = {"status": "error", "message": f"찾는 중 오류: {e}"}
    result["date"] = datetime.now(KST).strftime("%Y-%m-%d")
    if result["status"] != "error":
        index = read_js(INDEX, "window.RESEARCH = ") or {}
        index[job["link"]] = result
        write_js(INDEX, "window.RESEARCH = ", index)
    return result


def find_job(link):
    jobs = (read_js(DATA / "jobs.js", "window.JOBS = ") or {}).get("jobs", [])
    return next((j for j in jobs if j["link"] == link), None)


def github_requests():
    # GitHub 사이트에서 버튼으로 올린 '[조사]' 요청 글 (공개 저장소라 로그인 없이 읽힘)
    url = f"https://api.github.com/repos/{REPO}/issues?state=open&per_page=50"
    req = urllib.request.Request(url, headers={**UA, "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=20) as res:
        issues = json.load(res)
    links = []
    for it in issues:
        m = re.search(r"공고 링크:\s*(\S+)", it.get("body") or "")
        if "pull_request" not in it and it["title"].startswith("[조사]") and m:
            links.append(m.group(1))
    return links


def main():
    try:
        links = github_requests()
    except Exception as e:
        log(f"요청 목록을 읽지 못했어요: {e}")
        return
    done = read_js(INDEX, "window.RESEARCH = ") or {}
    todo = [l for l in links if l not in done]
    log(f"요청 {len(links)}건 중 새로 찾을 것 {len(todo)}건")
    for link in todo:
        job = find_job(link)
        if not job:
            log(f"  공고 목록에 없는 링크라 건너뜀: {link}")
            continue
        r = lookup(job)
        log(f"  {job['org']} · {job['title'][:30]} → {r['status']} {len(r.get('works', []))}건")


if __name__ == "__main__":
    main()
