from sqlalchemy.orm import Session
from ..market import MarketDataProvider
from ..models import TargetRatio
from .portfolio_valuation import PortfolioValuation
from typing import Dict, List, Any, Optional


class RatioService:
    """자산 배분 비중 및 리밸런싱을 계산하는 서비스 클래스입니다."""

    def __init__(self, db: Session, provider: Optional[MarketDataProvider] = None):
        self.db = db
        self.valuation = PortfolioValuation(db, provider=provider)

    async def get_hierarchy(self) -> List[Dict[str, Any]]:
        """계층형 데이터 구조(Major > Sub > Stock)를 반환합니다.
        
        Returns:
            List[Dict[str, Any]]: 계층형 데이터
        """
        # 1. 현재 자산 현황 가져오기 (대시보드 요약 전체 대신 PortfolioValuation 직접 소비)
        val_result = await self.valuation.evaluate(require_cash_asset=True)
        current_total = val_result.total_valuation_krw
        
        # 2. 목표 비중 설정 가져오기
        target_ratios = self.db.query(TargetRatio).all()
        major_targets = {r.category_name: r for r in target_ratios if r.category_type == "major"}
        sub_targets = {r.category_name: r for r in target_ratios if r.category_type == "sub"}
        stock_targets = {r.category_name: r for r in target_ratios if r.category_type == "stock"}

        # 3. 자산들을 major > sub 로 그룹화 (PortfolioValuation.by_ticker는 이미 계좌별 합산 완료)
        asset_tree: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
        for tv in val_result.by_ticker.values():
            major_cat = tv.major_category
            sub_cat = tv.sub_category
            asset_tree.setdefault(major_cat, {}).setdefault(sub_cat, []).append({
                "ticker": tv.ticker,
                "name": tv.name,
                "quantity": tv.quantity,
                "price": tv.price,
                "valuation_krw": tv.valuation_krw,
                "category_name": tv.ticker,
                "category_type": "stock",
                "accounts": list(tv.accounts),
            })

        # 4. 최종 트리 구성
        hierarchy = []
        all_major_names = set(major_targets.keys()) | set(asset_tree.keys())
        
        for major_name in all_major_names:
            major_target = major_targets.get(major_name)
            major_asset_data = asset_tree.get(major_name, {})
            
            # 대분류의 총 가치 계산
            major_current_value = sum(
                sum(a["valuation_krw"] for a in sub_assets)
                for sub_assets in major_asset_data.values()
            )
            
            major_node = {
                "category_name": major_name,
                "category_type": "major",
                "target_percentage": major_target.target_percentage if major_target else 0.0,
                "current_value": major_current_value,
                "current_ratio": (major_current_value / current_total * 100.0) if current_total > 0 else 0.0,
                "children": []
            }
            
            # 중분류 (해당 대분류 하위의 목표 비중 또는 현재 자산)
            all_sub_names = {name for name, r in sub_targets.items() if r.parent_category == major_name} | set(major_asset_data.keys())
            
            for sub_name in all_sub_names:
                sub_target = sub_targets.get(sub_name)
                sub_assets = major_asset_data.get(sub_name, [])
                
                sub_current_value = sum(a["valuation_krw"] for a in sub_assets)
                
                # 각 종목의 현재 비중 및 목표 비중 계산
                for asset in sub_assets:
                    asset["current_ratio"] = (asset["valuation_krw"] / sub_current_value * 100.0) if sub_current_value > 0 else 0.0
                    
                    # DB에서 해당 종목의 목표 비중 조회
                    stock_target = stock_targets.get(asset["ticker"])
                    if stock_target:
                        asset["target_percentage"] = stock_target.target_percentage
                    else:
                        # DB에 없으면 현재 비중을 기본값으로 사용
                        asset["target_percentage"] = asset["current_ratio"]

                sub_node = {
                    "category_name": sub_name,
                    "category_type": "sub",
                    "target_percentage": sub_target.target_percentage if sub_target else 0.0,
                    "current_value": sub_current_value,
                    "current_ratio": (sub_current_value / major_current_value * 100.0) if major_current_value > 0 else 0.0,
                    "children": sorted(sub_assets, key=lambda x: x["valuation_krw"], reverse=True)
                }
                major_node["children"].append(sub_node)
            
            # 중분류 정렬 (평가액 순)
            major_node["children"].sort(key=lambda x: x["current_value"], reverse=True)
            hierarchy.append(major_node)
            
        # 대분류 정렬 (평가액 순)
        hierarchy.sort(key=lambda x: x["current_value"], reverse=True)
        
        return hierarchy

    async def calculate_rebalancing(self, additional_cash: float = 0.0) -> Dict[str, Any]:
        """목표 비중과 현재 자산을 비교하여 리밸런싱 가이드를 계산합니다.
        
        Args:
            additional_cash (float): 추가로 투자할 금액 (KRW)

        Returns:
            Dict[str, Any]: 리밸런싱 계산 결과
                - total_valuation (float): 현재 총 평가액
                - total_target (float): 목표 총액 (현재 + 추가 투자금)
                - major_results (List[Dict]): 대분류별 계산 결과
                - sub_results (List[Dict]): 중분류별 계산 결과
        """
        # 1. 현재 자산 현황 가져오기 (대시보드 요약 전체 대신 PortfolioValuation 직접 소비)
        val_result = await self.valuation.evaluate(require_cash_asset=True)
        current_total = val_result.total_valuation_krw
        total_target = current_total + additional_cash

        # 카테고리별 현재액 맵핑 (편의용)
        major_current_map = {cat: cv.value_krw for cat, cv in val_result.by_category.items()}
        sub_current_map = {
            sub_cat: sub_val
            for cv in val_result.by_category.values()
            for sub_cat, sub_val in cv.sub_categories.items()
        }

        # 2. 목표 비중 설정 가져오기
        target_ratios = self.db.query(TargetRatio).all()
        major_targets = [r for r in target_ratios if r.category_type == "major"]
        sub_targets = [r for r in target_ratios if r.category_type == "sub"]

        # 3. 대분류 계산
        major_results = []
        major_target_amt_map = {} # 대분류명 -> 목표 금액 (중분류 계산용)

        for tr in major_targets:
            current_amt = major_current_map.get(tr.category_name, 0.0)
            target_amt = total_target * (tr.target_percentage / 100.0)
            major_target_amt_map[tr.category_name] = target_amt
            
            major_results.append({
                "category": tr.category_name,
                "current_amt": current_amt,
                "current_ratio": (current_amt / current_total * 100.0) if current_total > 0 else 0.0,
                "target_percentage": tr.target_percentage,
                "target_amt": target_amt,
                "diff_amt": target_amt - current_amt
            })

        # 4. 중분류 계산
        sub_results = []
        for tr in sub_targets:
            current_amt = sub_current_map.get(tr.category_name, 0.0)
            
            # 중분류는 해당 대분류 목표 금액의 비율로 계산
            parent_target_amt = major_target_amt_map.get(tr.parent_category, 0.0)
            target_amt = parent_target_amt * (tr.target_percentage / 100.0)
            
            sub_results.append({
                "category": tr.category_name,
                "parent_category": tr.parent_category,
                "current_amt": current_amt,
                "current_ratio": (current_amt / parent_target_amt * 100.0) if parent_target_amt > 0 else 0.0,
                "target_percentage": tr.target_percentage,
                "target_amt": target_amt,
                "diff_amt": target_amt - current_amt
            })

        return {
            "total_valuation": current_total,
            "total_target": total_target,
            "additional_cash": additional_cash,
            "major_results": major_results,
            "sub_results": sub_results
        }

    def update_target_ratios(self, ratios: List[Dict[str, Any]]):
        """목표 비중 설정을 업데이트하거나 생성(Upsert)하며, 목록에 없는 항목은 삭제합니다."""
        # 1. 현재 DB에 저장된 모든 목표 비중 가져오기
        existing_targets = self.db.query(TargetRatio).all()
        existing_map = {(t.category_name, t.category_type): t for t in existing_targets}
        
        # 2. 업데이트 또는 추가된 항목 처리
        processed_keys = set()
        for r in ratios:
            key = (r["category_name"], r["category_type"])
            processed_keys.add(key)
            
            if key in existing_map:
                target = existing_map[key]
                target.target_percentage = r["target_percentage"]
                target.parent_category = r.get("parent_category")
                target.mode = r.get("mode", "absolute")
            else:
                new_target = TargetRatio(
                    category_name=r["category_name"],
                    category_type=r["category_type"],
                    target_percentage=r["target_percentage"],
                    parent_category=r.get("parent_category"),
                    mode=r.get("mode", "absolute")
                )
                self.db.add(new_target)
        
        # 3. 목록에 없는 항목 삭제
        for key, target in existing_map.items():
            if key not in processed_keys:
                self.db.delete(target)
        
        self.db.commit()


def serialize_asset_ratios(data: Dict[str, Any]) -> Dict[str, Any]:
    """리밸런싱 비중 결과를 MCP·텔레그램 공용 스키마로 정규화합니다.

    대분류 항목(``major_results``)에도 ``parent_category: None`` 키를 보장해
    기존 응답 스키마 계약을 유지합니다.

    Args:
        data: ``RatioService.calculate_rebalancing`` 반환 딕셔너리

    Returns:
        정규화된 자산 비중 및 리밸런싱 딕셔너리
    """
    major_results = [
        {
            "category": item.get("category", "미분류"),
            "parent_category": None,
            "current_amt": float(item.get("current_amt", 0.0) or 0.0),
            "current_ratio": float(item.get("current_ratio", 0.0) or 0.0),
            "target_percentage": float(item.get("target_percentage", 0.0) or 0.0),
            "target_amt": float(item.get("target_amt", 0.0) or 0.0),
            "diff_amt": float(item.get("diff_amt", 0.0) or 0.0),
        }
        for item in data.get("major_results", [])
    ]
    sub_results = [
        {
            "category": item.get("category", "미분류"),
            "parent_category": item.get("parent_category"),
            "current_amt": float(item.get("current_amt", 0.0) or 0.0),
            "current_ratio": float(item.get("current_ratio", 0.0) or 0.0),
            "target_percentage": float(item.get("target_percentage", 0.0) or 0.0),
            "target_amt": float(item.get("target_amt", 0.0) or 0.0),
            "diff_amt": float(item.get("diff_amt", 0.0) or 0.0),
        }
        for item in data.get("sub_results", [])
    ]
    return {
        "total_valuation": float(data.get("total_valuation", 0.0) or 0.0),
        "total_target": float(data.get("total_target", 0.0) or 0.0),
        "additional_cash": float(data.get("additional_cash", 0.0) or 0.0),
        "major_results": major_results,
        "sub_results": sub_results,
    }
