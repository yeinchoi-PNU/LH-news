# 시·도 연구원 채용 게시판 직접 수집
# 잡알리오에 올라오지 않는 지방 연구원(시·도 출연 연구원)의 홈페이지 채용 게시판을 읽습니다.
# 게시판마다 '목록 주소'와 '글 주소 모양'만 적어 두면, 같은 방식으로 제목·등록일을 뽑고
# 새 글은 본문을 한 번 읽어 접수 마감일과 내용(관심 분야 판단용)을 가져옵니다.
#
# 각 사이트의 robots.txt(자동 수집 허용 규칙)를 확인해, 수집을 막아 둔 곳은 넣지 않았습니다.
#   - 전남연구원: 모든 자동 수집 금지 → 사이트 탭에 바로가기 링크만
#   - 울산연구원: 채용 게시판 경로(/uss/) 수집 금지 → 바로가기 링크만
#   - 대구정책연구원·경북연구원: 사이트 보안 인증서 설정 문제로 안전하게 접속할 수 없어 → 바로가기 링크만

import re
import urllib.parse

from collect import clean, get

# 이름, 목록 주소, 글 링크 모양(정규식: <a ...> 태그 안에서 찾고 괄호 부분을 꺼냄), 글 주소 틀
#   글 주소 틀이 None 이면 꺼낸 부분을 그대로 (목록 주소 기준) 주소로 씁니다.
#   글을 자바스크립트로 여는 사이트는 꺼낸 글 번호를 {id} 자리에 넣어 주소를 만듭니다.
Q = r"(?:&#39;|')"   # 따옴표
BOARDS = [
    ("서울연구원", "https://www.si.re.kr/bbs/list.do?key=2024100071",
     rf"goView\({Q}(\d+){Q}", "https://www.si.re.kr/bbs/view.do?key=2024100071&pstSn={id}"),
    ("경기연구원", "https://www.gri.re.kr/web/contents/recruits01.do",
     rf"fn_goView\({Q}(\d+){Q}", "https://www.gri.re.kr/web/contents/recruits01.do?schM=view&id={id}"),
    ("인천연구원", "https://www.ii.re.kr/base/board/list?boardManagementNo=50&menuLevel=3&menuNo=75",
     r'href="([^"]*/base/board/read\?boardManagementNo=50&(?:amp;)?boardNo=\d+[^"]*)"', None),
    ("부산연구원", "https://www.bdi.re.kr/www/board/1",
     r'href="(/www/boardview/1/\d+)"', None),
    ("광주연구원", "https://gji.re.kr/?contentId=8e296a067a37563370ded05f5a3bf3ec",
     r'href="(\?contentId=8e296a067a37563370ded05f5a3bf3ec&(?:amp;)?command=view&(?:amp;)?wr_id=\d+)', None),
    ("대전연구원", "https://www.dji.re.kr/board.es?mid=a10304000000&bid=0012",
     r'href="(/board\.es\?mid=a10304000000&(?:amp;)?bid=0012&(?:amp;)?act=view&(?:amp;)?list_no=\d+)', None),
    ("강원연구원", "https://www.gi.re.kr/Home/H30000/H30200/H30201/boardList",
     r'href="(boardView\?board_key=\d+)"', None),
    ("충북연구원", "https://www.cri.re.kr/bbs/board.php?bo_table=0404",
     r'href="([^"]*board\.php\?bo_table=0404&(?:amp;)?wr_id=\d+)', None),
    ("충남연구원", "https://www.cni.re.kr/main/board/list.do?no=36&baNo=8",
     r'href="(view\.do\?boNo=\d+&(?:amp;)?no=36&(?:amp;)?baNo=8)"', None),
    ("전북연구원", "https://www.jthink.kr/2022/inner.php?sMenu=F2100",
     r'href="(inner\.php\?sMenu=F2100&(?:amp;)?mode=view&(?:amp;)?no=\d+)', None),
    ("경남연구원", "https://www.gni.re.kr/0000057",
     rf"goRead\({Q}([\w-]+){Q}", "https://www.gni.re.kr/0000057?postid={id}&mode=READ"),
    ("제주연구원", "https://www.jri.re.kr/skyboard/recruitment",
     r"""href=["']([^"']*/skyboard/recruitment/\d+)""", None),
]
# 자동 수집하지 않는 곳: 사이트에서 바로가기 링크로만 보여줍니다.
MANUAL = [
    ("전남연구원", "https://www.jni.re.kr", "사이트가 자동 수집을 막아 둠"),
    ("울산연구원", "https://www.uri.re.kr/contPage.do?menuNo=3040000", "채용 게시판 자동 수집을 막아 둠"),
    ("대구정책연구원", "https://www.dpi.re.kr", "보안 인증서 문제로 자동 접속 불가"),
    ("경북연구원", "https://www.gdi.re.kr", "보안 인증서 문제로 자동 접속 불가"),
]

# 제목에 이 말이 있어야 채용 공고로 보고, 아래 말이 있으면 결과 안내 글로 보고 뺍니다.
JOB_WORDS = ["채용", "모집", "초빙", "공개채용"]
NOT_JOB = ["합격자", "결과", "발표", "지원자 현황", "면접대상자", "면접 대상자", "서류전형", "입찰", "견적", "용역",
           "친인척", "취소", "연기", "안내", "평가위원", "공모전", "교육생", "참가자", "체험단", "인턴십 수료",
           "원장 공개모집", "원장 초빙", "임원", "이사 모집", "감사 모집", "과정 정보 공개", "현황"]

DATE = r"(20\d\d)\s*[.\-/년]\s*(\d{1,2})\s*[.\-/월]\s*(\d{1,2})"
PERIOD_WORDS = r"(접수\s*기간|접수기한|원서\s*접수|서류\s*접수|접수\s*일시|모집\s*기간|공고\s*기간|채용\s*기간|지원서\s*접수|접\s*수)"


def ymd(m):
    return f"{int(m[0]):04d}-{int(m[1]):02d}-{int(m[2]):02d}"


RANGE = DATE + r"[^~∼～]{0,25}[~∼～]\s*(?:(20\d\d)\s*[.\-/년]\s*)?(\d{1,2})\s*[.\-/월]\s*(\d{1,2})"


def find_range(text):
    m = re.search(RANGE, text)
    if not m:
        return "", ""
    g = m.groups()
    return ymd(g[0:3]), ymd((g[3] or g[0], g[4], g[5]))


def fetch_board(name, url, pattern, template):
    page = get(url)
    anchors = [(m, re.search(pattern, m.group(1))) for m in re.finditer(r"<a\b([^>]*)>(.*?)</a>", page, re.S)]
    hits = [(m, p) for m, p in anchors if p]
    out, seen = [], set()
    for n, (m, p) in enumerate(hits):
        key = p.group(1).replace("&amp;", "&")
        link = template.format(id=key) if template else urllib.parse.urljoin(url, key)
        title = clean(m.group(2))
        tag = re.search(r'title=["\']([^"\']+)["\']', m.group(1))
        if tag and (len(title) < 6 or title.endswith("...")) and len(clean(tag.group(1))) > len(title) - 3:
            title = clean(tag.group(1))
        title = re.sub(DATE + r"\.?\s*$", "", title).strip()
        if link in seen or len(title) < 6:
            continue
        # 이 링크부터 다음 링크 전까지(목록의 한 줄)에서 접수기간이나 첫 날짜를 찾습니다.
        stop = hits[n + 1][0].start() if n + 1 < len(hits) else m.end() + 1500
        near = clean(page[m.start():min(stop, m.end() + 1500)])
        start, end = find_range(near)
        d = re.search(DATE, near) or re.search(r"\b(\d{2})[.\-](\d{2})[.\-](\d{2})\b", near)
        posted = ""
        if d:
            y = d.group(1)
            posted = ymd((y if len(y) == 4 else "20" + y, d.group(2), d.group(3)))
        seen.add(link)
        out.append({"org": name, "title": title, "link": link, "posted": start or posted, "start": start, "end": end})
    return out


def is_job(title):
    return any(w in title for w in JOB_WORDS) and not any(w in title for w in NOT_JOB)


def fetch_post(link, title):
    # 본문에서 접수 기간(시작~마감)과 본문 일부를 찾습니다.
    text = clean(re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", get(link), flags=re.S | re.I))
    pos = text.find(title[:15])
    body = text[pos:pos + 6000] if pos >= 0 else text
    # '접수기간' 같은 말 뒤에 나오는 기간을 먼저 찾고, 없으면 본문의 첫 기간을 씁니다.
    m = re.search(PERIOD_WORDS + r"[^0-9]{0,30}(" + RANGE + ")", body)
    start, end = find_range(m.group(2)) if m else find_range(body[:3000])
    return {"start": start, "end": end, "qual": body[:1500]}
