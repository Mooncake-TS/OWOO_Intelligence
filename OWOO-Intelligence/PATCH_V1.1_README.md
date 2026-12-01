# OWOO Intelligence V1.1 — Light / Slate Blue

V1.0에 적용하는 디자인 전용 패치입니다. 14개 메뉴, 필터, 계산식, 원본 자료, 라이브러리 및 캐시 정책은 변경하지 않습니다.

## 적용
1. 기존 `OWOO-Intelligence/app.py`가 있는 폴더에 압축을 풉니다. app.py와 .streamlit/config.toml을 덮어씁니다.
2. GitHub Desktop Changes에서 두 코드/설정 파일과 안내서만 변경되었는지 확인합니다.
3. `V1.1 Light UI Refresh`로 Commit 후 Push origin 합니다.
4. Streamlit 화면을 새로고침합니다. 테마가 바뀌지 않으면 앱 재시작 및 사이트 테마 Light 설정을 확인하세요. 저장소 최상위에 별도 테마 설정이 있는 경우도 확인합니다.

## 디자인
- 화이트 사이드바, 연한 블루 선택 상태, 작은 브랜드 마크
- 밝은 슬레이트 배경, 화이트 KPI 카드, 얇은 경계선, 절제된 그림자
- 블루 계열 그래프와 일관된 본문 타이포그래피
- 기존 위젯과 반응형 여백 유지

## 검증 범위
Python 구문, TOML, CSS 파싱 및 변경 범위 확인. 실제 Streamlit 브라우저 렌더링은 미검증입니다. Streamlit 버전에 따라 CSS 선택자의 동작이 달라질 수 있습니다. 원본 데이터 또는 GitHub 설정은 수정하지 않았습니다.
