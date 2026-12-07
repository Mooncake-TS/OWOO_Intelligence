from pathlib import Path
import ast
ROOT=Path(__file__).resolve().parents[1]
def test_v251_active_route_and_no_warehouse_chart():
    theme=ast.parse((ROOT/'theme_screen.py').read_text())
    assert any(isinstance(n,ast.ImportFrom) and n.module=='core.executive_view_v251' and any(a.name=='render_executive' for a in n.names) for n in ast.walk(theme))
    view=(ROOT/'core/executive_view_v251.py').read_text()
    assert 'V2.5.1' in view and 'render_sales_comparisons(st,d,x,year,months)' in view
    assert 'render_warehouse_and_monthly' not in view
    charts=(ROOT/'core/executive_charts_v251.py').read_text()
    assert '창고별 상품 배분' not in charts and 'warehouse_figure' not in charts
    assert '매장별 판매금액 · 전년 대비' in charts and '월별 판매수량 · 전년 대비' in charts
    assert 'TEST v2.5.1' in (ROOT/'app.py').read_text()
