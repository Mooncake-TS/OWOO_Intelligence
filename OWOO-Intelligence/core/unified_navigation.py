"""Navigation registry. Historical screens are labelled experimental."""
THEME = ('전체 현황','월 상세','매장별','사업계획 분석','예측 발주','데이터 상태','매장 요약','상품별 수불 분석')
INTEL = ('거래처 흐름 분석','수영복 판매 분석','매장별 종합 실적 분석','매입 적절성 분석')
LEGACY = ('종합현황','거래처별 분석','상품별 분석','매장별 분석','재고 건전성','매입 후 판매율','창고이동 분석','부족상품·긴급발주','재고 재배치','매입 적절성 검토','AI 매출예측·사업계획','재고수불 검증','데이터 품질','설정 및 개발계획')
GROUPS = {'매장 운영 · THEME': THEME, '심층 분석 · INTELLIGENCE': INTEL, '고급 분석 · 이전 기능(시험)': LEGACY}
def screen_file(group, screen):
    if group not in GROUPS or screen not in GROUPS[group]:
        raise ValueError('Unknown screen')
    return 'theme_screen.py' if group == '매장 운영 · THEME' else 'intelligence_screen.py'
