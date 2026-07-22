import re
from urllib.parse import urlparse, parse_qs

import requests
import streamlit as st

# ---------------------------------------------------------
# 기본 설정값
# ---------------------------------------------------------
# 예시 링크 1: 딥마인드 다큐 (영어 댓글)
EXAMPLE_URL_1 = "https://youtu.be/d95J8yzvjbQ?si=LfL5DLwCL8Pk077r"
# 예시 링크 2: 2002 월드컵 추억 (한국어 댓글)
EXAMPLE_URL_2 = "https://youtu.be/I9vK5EVTt0U?si=NEZ8L7MRuNvrzINa"

st.set_page_config(page_title="유튜브 댓글 분석기", page_icon="💬")

st.title("💬 유튜브 댓글 분석기")
st.caption("영상 링크를 넣으면 인기 댓글을 최대 100개까지 가져와서 보여줍니다.")

# ---------------------------------------------------------
# 입력창에 쓸 값을 세션 상태(session_state)에 미리 저장해 둡니다.
# 이렇게 해야 예시 버튼을 눌렀을 때 입력창 내용을 바꿀 수 있습니다.
# ---------------------------------------------------------
if "url_input" not in st.session_state:
    st.session_state.url_input = EXAMPLE_URL_1


def _set_example_1():
    """예시 1 버튼을 누르면 입력창 값을 예시 1 링크로 바꿉니다."""
    st.session_state.url_input = EXAMPLE_URL_1


def _set_example_2():
    """예시 2 버튼을 누르면 입력창 값을 예시 2 링크로 바꿉니다."""
    st.session_state.url_input = EXAMPLE_URL_2


# ---------------------------------------------------------
# 예시 버튼 두 개를 나란히 배치
# ---------------------------------------------------------
col1, col2 = st.columns(2)
with col1:
    st.button("예시 1 · 딥마인드 다큐(영어 댓글)", on_click=_set_example_1, use_container_width=True)
with col2:
    st.button("예시 2 · 2002 월드컵 추억(한국어 댓글)", on_click=_set_example_2, use_container_width=True)

# ---------------------------------------------------------
# 유튜브 링크 입력창
# key="url_input" 을 지정해서 위 버튼들이 값을 바꿀 수 있게 합니다.
# ---------------------------------------------------------
video_url = st.text_input("유튜브 영상 링크를 붙여넣어 주세요", key="url_input")


# ---------------------------------------------------------
# 링크에서 영상 ID를 뽑아내는 함수
# youtu.be/영상ID  형태와
# youtube.com/watch?v=영상ID  형태를 모두 처리합니다.
# si= 같은 뒤에 붙는 다른 값들은 자동으로 무시됩니다(쿼리 파라미터라서).
# ---------------------------------------------------------
def extract_video_id(url: str):
    if not url:
        return None

    try:
        parsed = urlparse(url.strip())
    except Exception:
        return None

    host = parsed.netloc.lower()

    # 짧은 링크: https://youtu.be/영상ID
    if "youtu.be" in host:
        video_id = parsed.path.lstrip("/")
        return video_id if video_id else None

    # 일반 링크: https://www.youtube.com/watch?v=영상ID
    if "youtube.com" in host:
        query = parse_qs(parsed.query)
        if "v" in query and query["v"]:
            return query["v"][0]
        # /embed/영상ID, /shorts/영상ID 같은 형태도 혹시 몰라 처리
        match = re.search(r"/(embed|shorts)/([^/?]+)", parsed.path)
        if match:
            return match.group(2)

    return None


# ---------------------------------------------------------
# YouTube Data API v3 로 댓글을 가져오는 함수
# part=snippet, order=relevance(좋아요 많은 순 위주로 반환) 로 요청합니다.
# ---------------------------------------------------------
def fetch_comments(video_id: str, api_key: str, max_results: int = 100):
    """
    성공하면 (댓글 리스트, None) 을 반환하고,
    실패하면 (None, 에러메시지) 를 반환합니다.
    댓글 리스트의 각 항목은 {"댓글": 텍스트, "좋아요": 숫자} 형태입니다.
    """
    endpoint = "https://www.googleapis.com/youtube/v3/commentThreads"
    params = {
        "part": "snippet",
        "videoId": video_id,
        "order": "relevance",
        "maxResults": max_results,
        "key": api_key,
    }

    try:
        response = requests.get(endpoint, params=params, timeout=10)
    except requests.exceptions.RequestException:
        return None, "인터넷 연결에 문제가 있거나 유튜브 서버에 연결할 수 없습니다. 잠시 후 다시 시도해 주세요."

    if response.status_code != 200:
        # 유튜브 API가 보내주는 에러 메시지를 최대한 활용해 안내합니다.
        try:
            error_reason = response.json()["error"]["errors"][0]["reason"]
        except Exception:
            error_reason = ""

        if error_reason == "commentsDisabled":
            return None, "이 영상은 댓글 기능이 꺼져 있어서 댓글을 가져올 수 없어요."
        elif error_reason == "videoNotFound":
            return None, "영상을 찾을 수 없어요. 링크가 올바른지 다시 확인해 주세요."
        elif response.status_code == 403:
            return None, "API 키 문제이거나 하루 사용량을 초과했을 수 있어요. secrets 설정을 확인해 주세요."
        else:
            return None, f"댓글을 가져오는 중 오류가 발생했어요. (상태 코드: {response.status_code})"

    data = response.json()
    items = data.get("items", [])

    if not items:
        return None, "가져올 수 있는 댓글이 없어요."

    comments = []
    for item in items:
        snippet = item["snippet"]["topLevelComment"]["snippet"]
        comments.append({
            "댓글": snippet.get("textOriginal", ""),
            "좋아요": snippet.get("likeCount", 0),
        })

    return comments, None


# ---------------------------------------------------------
# 실제 동작 부분
# ---------------------------------------------------------
video_id = extract_video_id(video_url)

if not video_id:
    st.warning("유효한 유튜브 링크가 아니에요. 링크를 다시 확인해 주세요.")
else:
    # secrets에 저장해 둔 API 키 불러오기
    api_key = st.secrets.get("YOUTUBE_API_KEY")

    if not api_key:
        st.error("YOUTUBE_API_KEY가 secrets에 설정되어 있지 않아요. 스트림릿 클라우드의 Secrets 설정을 확인해 주세요.")
    else:
        with st.spinner("댓글을 가져오는 중이에요..."):
            comments, error_message = fetch_comments(video_id, api_key, max_results=100)

        if error_message:
            st.error(error_message)
        else:
            # 좋아요 많은 순으로 정렬
            comments_sorted = sorted(comments, key=lambda c: c["좋아요"], reverse=True)

            # 가져온 댓글 개수를 큰 지표 카드로 표시
            st.metric("가져온 댓글 개수", f"{len(comments_sorted)}개")

            # 댓글 목록을 표로 표시
            st.dataframe(comments_sorted, use_container_width=True)
