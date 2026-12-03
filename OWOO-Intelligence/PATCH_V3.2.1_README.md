# V3.2.1 — Streamlit module version hotfix

V3.2에서 변경된 app.py가 이전 flow_view.py 및 supplier_flow.py와 함께 실행되는 경우를 방지합니다. 화면 캡처에는 이전 선택 라벨과 이전 flow_view.py 줄 번호가 표시되며, 새로운 app.py는 grouped_scope=True를 전달합니다. 실제 서버 TypeError 원문은 가려져 있으므로 서버 로그로 확정하지는 못했습니다.

- app.py의 render 및 flow_cached 호출을 신규 core/flow_view_v321.py 및 core/supplier_flow_v321.py로 명시적으로 연결합니다. 두 모듈은 core/analysis_scope_v321.py를 사용합니다.
- V3.2와 동일한 분석 로직, 디자인, 실재고 및 통합상품 분류를 유지합니다. 버전/데이터 캐시 키만 3.2.1로 갱신합니다.
- V3.2 누적 패치 전체를 포함합니다. 원본 데이터와 설정 파일은 미포함입니다.
- 기존 86개 테스트와 신규 앱 호출 경로 회귀 테스트 1개, 총 87개 통과. 신규 테스트는 구버전 supplier_flow가 이미 import된 상태를 재현해 앱의 실제 flow_cached 함수 본문을 실행합니다. Streamlit/Altair가 설치되어 있지 않아 실제 UI 및 배포 서버 실행은 검증하지 못했습니다.

적용: app.py가 위치한 OWOO-Intelligence 폴더에 압축을 풀고 모두 덮어쓰기. GitHub Desktop Changes에서 app.py 및 core/flow_view_v321.py, core/supplier_flow_v321.py, core/analysis_scope_v321.py를 포함한 변경 파일 전부 선택 후 Commit/Push. Streamlit 관리 메뉴의 Reboot app 실행 후 사이드바 버전 V3.2.1과 선택 라벨 '거래처 / 통합상품 선택' 확인. 필요시 데이터 다시 읽기. 동일 오류 재발 시 Manage app 로그에서 실제 TypeError 문구 확인.
