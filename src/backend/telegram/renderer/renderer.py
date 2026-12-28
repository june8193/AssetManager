# -*- coding: utf-8 -*-
"""텔레그램 메시지 서식 렌더링 및 변환을 담당하는 모듈입니다.

수신된 자산 데이터를 모바일 화면에 최적화하여 표 서식 대신 불릿(•)과 이모지(💰, 📅, 📊, 🔍, 📝, 📈 등)
형태의 마크다운 서식으로 변환합니다.
"""

import collections
import datetime
from typing import Any

from ...config import RebalancingAlertConfig
from ...services.rebalancing_signal_service import BASE_STOCK_RATIO

_DEFAULT_REBALANCING_ALERT_CONFIG = RebalancingAlertConfig()


def _get(obj: Any, key: str, default: Any = None) -> Any:
    """딕셔너리 또는 모델 객체에서 키/속성 값을 일관되게 조회합니다.

    Args:
        obj: 조회 대상 딕셔너리 또는 모델 객체
        key: 조회할 키 또는 속성명
        default: 항목이 없을 때 반환할 기본값

    Returns:
        조회된 값 또는 ``default``
    """
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _get_int(obj: Any, key: str, default: int) -> int:
    """딕셔너리/객체에서 정수 값을 읽되, 0은 유효값으로 보존하고 None일 때만 기본값을 사용합니다.

    Args:
        obj: 조회 대상 딕셔너리 또는 모델 객체
        key: 조회할 키 또는 속성명
        default: 값이 None일 때 반환할 기본 정수값

    Returns:
        변환된 정수값 또는 ``default``
    """
    raw = _get(obj, key)
    return int(raw) if raw is not None else default


def _get_float(obj: Any, key: str, default: float) -> float:
    """딕셔너리/객체에서 실수 값을 읽되, 0.0은 유효값으로 보존하고 None일 때만 기본값을 사용합니다.

    Args:
        obj: 조회 대상 딕셔너리 또는 모델 객체
        key: 조회할 키 또는 속성명
        default: 값이 None일 때 반환할 기본 실수값

    Returns:
        변환된 실수값 또는 ``default``
    """
    raw = _get(obj, key)
    return float(raw) if raw is not None else default


class MessageRenderer:
    """도메인 모델 데이터를 텔레그램 규격 마크다운 메시지로 렌더링하는 클래스입니다."""

    @staticmethod
    def _format_currency_amount(
        price: float,
        total_amount: float,
        currency: str,
        exchange_rate: float | None = None,
        quantity: float | None = None,
    ) -> str:
        """통화별 단가, 총액 및 원화 환산 텍스트를 공통 포맷팅하는 헬퍼 함수입니다.

        Args:
            price: 거래 단가
            total_amount: 총 거래 금액
            currency: 통화 코드 (KRW, USD 등)
            exchange_rate: 적용 환율 (선택 사항)
            quantity: 매수/매도 수량 (선택 사항)

        Returns:
            포맷팅된 금액 및 환율 표시 문자열
        """
        currency_unit = "원" if currency == "KRW" else f" {currency}"

        exch_str = ""
        if currency != "KRW" and exchange_rate:
            krw_total = total_amount * exchange_rate
            exch_str = f" (환율 {exchange_rate:,.1f}원 | 원화 환산 {krw_total:,.0f}원)"

        if quantity is not None and quantity > 0:
            return f"\n  {quantity:,.2f}주 @ {price:,.2f}{currency_unit} | 총 {total_amount:,.2f}{currency_unit}{exch_str}"
        else:
            return f"\n  총 {total_amount:,.2f}{currency_unit}{exch_str}"

    @staticmethod
    def render_asset_summary(summary: Any) -> str:
        """통합 자산 현황 정보를 모바일 최적화 마크다운 메시지로 렌더링합니다.

        Args:
            summary: 자산 요약 응답 모델 객체 또는 딕셔너리

        Returns:
            마크다운 포맷의 자산 현황 및 기준 정보 메시지 문자열
        """
        total_val = _get(summary, "total_valuation_krw", 0.0)
        total_principal = _get(summary, "total_principal", 0.0)
        total_profit = _get(summary, "total_profit", 0.0)
        roi = _get(summary, "cumulative_roi", 0.0)
        profit_sign = "+" if total_profit >= 0 else ""

        summary_section = (
            "💰 **통합 자산 현황**\n"
            f"• 총 평가자산: {total_val:,.0f}원\n"
            f"• 총 투자원금: {total_principal:,.0f}원\n"
            f"• 누적 투자수익: {profit_sign}{total_profit:,.0f}원 ({roi:.1f}%)"
        )

        exch_info = _get(summary, "exchange_rate") or {}
        exch_date = exch_info.get("date", "알 수 없음")
        exch_rate = exch_info.get("rate", 1.0)
        price_date = _get(summary, "latest_price_date", "최근 데이터 없음")

        info_section = (
            "📅 **기준 정보**\n"
            f"• 환율 기준일: {exch_date} (적용 환율: {exch_rate:,.1f}원)\n"
            f"• 주가 기준일: {price_date} (최신 DB 가격 데이터 기준)"
        )

        return f"{summary_section}\n\n{info_section}"

    @staticmethod
    def render_asset_ratios(ratios: Any) -> str:
        """자산군별 비중 및 목표 비중 리밸런싱 정보를 마크다운 메시지로 렌더링합니다.

        Args:
            ratios: 자산군별 비중 및 리밸런싱 정보 모델 객체 또는 딕셔너리

        Returns:
            마크다운 포맷의 자산 비중 안내 메시지 문자열
        """
        major_items: list[str] = []
        for item in _get(ratios, "major_results", []):
            diff_amt = _get(item, "diff_amt", 0.0)
            diff_sign = "+" if diff_amt >= 0 else ""
            major_items.append(
                f"• {_get(item, 'category', '미분류')}: {_get(item, 'current_ratio', 0.0):.1f}% "
                f"({_get(item, 'current_amt', 0.0):,.0f}원) "
                f"[목표: {_get(item, 'target_percentage', 0.0):.1f}% | 차액: {diff_sign}{diff_amt:,.0f}원]"
            )
        major_section = "\n".join(major_items) if major_items else "• 등록된 대분류 비중 데이터가 없습니다."

        sub_groups: dict[str, list] = collections.defaultdict(list)
        for item in _get(ratios, "sub_results", []):
            parent = _get(item, "parent_category") or "기타"
            sub_groups[parent].append(item)

        sub_sections: list[str] = []
        for parent, items in sub_groups.items():
            sub_items = []
            for item in items:
                diff_amt = _get(item, "diff_amt", 0.0)
                diff_sign = "+" if diff_amt >= 0 else ""
                sub_items.append(
                    f"  - {_get(item, 'category', '미분류')}: {_get(item, 'current_ratio', 0.0):.1f}% "
                    f"({_get(item, 'current_amt', 0.0):,.0f}원) "
                    f"[목표: {_get(item, 'target_percentage', 0.0):.1f}% | 차액: {diff_sign}{diff_amt:,.0f}원]"
                )
            sub_sections.append(f"[{parent}]\n" + "\n".join(sub_items))
        sub_section = "\n\n".join(sub_sections) if sub_sections else "• 등록된 소분류 비중 데이터가 없습니다."

        return (
            "📊 **자산 대분류 비중 및 리밸런싱**\n"
            f"{major_section}\n\n"
            "🔍 **자산 소분류 비중 및 리밸런싱**\n"
            f"{sub_section}\n\n"
            "*(참고: 차액이 +이면 목표 대비 초과 상태, -이면 목표 대비 부족 상태를 뜻합니다.)*"
        )

    @staticmethod
    def render_transactions(tx_resp: Any, limit: int = 5) -> str:
        """최근 거래내역 목록을 모바일 최적화 마크다운 메시지로 렌더링합니다.

        Args:
            tx_resp: 거래 내역 목록 응답 모델 객체 또는 딕셔너리
            limit: 표시할 최대 거래 개수 (기본 5개)

        Returns:
            마크다운 포맷의 최근 거래내역 메시지 문자열
        """
        transactions = list(_get(tx_resp, "transactions", []))
        transactions.sort(
            key=lambda x: (_get(x, "transaction_date", ""), _get(x, "id") or 0),
            reverse=True,
        )
        recent_txs = transactions[:limit]

        if not recent_txs:
            return "📝 최근 거래 내역이 없습니다."

        type_map = {
            "BUY": "🔴 매수",
            "SELL": "🔵 매도",
            "DIVIDEND": "💰 배당",
            "DEPOSIT": "📥 입금",
            "WITHDRAW": "📤 출금",
            "INITIAL_BALANCE": "🏁 초기잔고",
            "INTEREST": "💵 이자",
            "TAX": "💸 세금",
            "CASH_ADJUSTMENT": "⚖️ 현금조정",
            "EXCHANGE": "💱 환전",
            "TRANSFER": "🔄 이체",
        }

        tx_items: list[str] = []
        for tx in recent_txs:
            date_str = _get(tx, "transaction_date", "")
            tx_type = _get(tx, "type", "")
            type_kor = type_map.get(tx_type, tx_type)
            account_display = _get(tx, "account_display_name")
            acc_display = f" | {account_display}" if account_display else ""

            asset_info = ""
            asset_name = _get(tx, "asset_name")
            if asset_name:
                asset_ticker = _get(tx, "asset_ticker")
                ticker_info = f" ({asset_ticker})" if asset_ticker else ""
                asset_info = f" - {asset_name}{ticker_info}"

            quantity = _get(tx, "quantity", 0.0)
            is_buy_sell = tx_type in ["BUY", "SELL"] and quantity > 0
            qty_param = quantity if is_buy_sell else None
            amt_str = MessageRenderer._format_currency_amount(
                price=_get(tx, "price", 0.0),
                total_amount=_get(tx, "total_amount", 0.0),
                currency=_get(tx, "currency", "KRW"),
                exchange_rate=_get(tx, "exchange_rate"),
                quantity=qty_param,
            )

            memo = _get(tx, "memo")
            memo_str = f" [{memo}]" if memo else ""
            tx_items.append(
                f"• [{date_str}] **{type_kor}**{acc_display}{asset_info}{memo_str}{amt_str}"
            )

        tx_section = "\n".join(tx_items)
        return f"📝 **최근 거래 내역 (최근 {len(recent_txs)}건)**\n{tx_section}"

    @staticmethod
    def render_yearly_stats(yearly_resp: Any) -> str:
        """연도별 자산 및 투자 수익 통계를 마크다운 메시지로 렌더링합니다.

        Args:
            yearly_resp: 연도별 자산 현황 통계 응답 모델 객체 또는 딕셔너리

        Returns:
            마크다운 포맷의 연도별 통계 메시지 문자열
        """
        stats = list(_get(yearly_resp, "stats", []))
        stats.sort(key=lambda x: _get(x, "year", 0), reverse=True)

        if not stats:
            return "📅 연도별 자산 통계 데이터가 없습니다."

        yearly_items: list[str] = []
        for y in stats:
            profit = _get(y, "profit", 0.0)
            increase = _get(y, "increase", 0.0)
            profit_sign = "+" if profit >= 0 else ""
            inc_sign = "+" if increase >= 0 else ""
            yearly_items.append(
                f"• **{_get(y, 'year', 0)}년**:\n"
                f"  - 기말 자산: {_get(y, 'assets', 0.0):,.0f}원 (전년비 {inc_sign}{increase:,.0f}원)\n"
                f"  - 투자 수익: {profit_sign}{profit:,.0f}원 ({_get(y, 'roi', 0.0):+.1f}%)\n"
                f"  - 순 투자금 추가액: {_get(y, 'contribution', 0.0):,.0f}원"
            )

        yearly_section = "\n".join(yearly_items)
        return f"📅 **연도별 자산 및 투자 수익 현황**\n{yearly_section}"

    @staticmethod
    def render_daily_stats(daily_resp: Any, days: int = 7) -> str:
        """일별 자산 스냅샷 통계를 마크다운 메시지로 렌더링합니다.

        Args:
            daily_resp: 일별 자산 현황 통계 응답 모델 객체 또는 딕셔너리
            days: 최근 조회 영업일 수 (기본 7일)

        Returns:
            마크다운 포맷의 일별 통계 메시지 문자열
        """
        stats = list(_get(daily_resp, "stats", []))
        stats.sort(key=lambda x: _get(x, "date", ""), reverse=True)

        if not stats:
            return "📈 일별 스냅샷 데이터가 없습니다."

        recent_daily = stats[:days]

        daily_items: list[str] = []
        for d in recent_daily:
            date_val = str(_get(d, "date", ""))
            try:
                dt = datetime.datetime.strptime(date_val, "%Y-%m-%d")
                weekday_map = ["월", "화", "수", "목", "금", "토", "일"]
                weekday_str = weekday_map[dt.weekday()]
                date_display = f"{date_val[5:]} ({weekday_str})"
            except Exception:
                date_display = date_val

            profit = _get(d, "profit", 0.0)
            contribution = _get(d, "contribution", 0.0)
            profit_sign = "+" if profit >= 0 else ""
            dep_str = f" | 입출금: {contribution:,.0f}원" if contribution != 0 else ""

            daily_items.append(
                f"• {date_display}: 자산 {_get(d, 'assets', 0.0):,.0f}원 | "
                f"수익 {profit_sign}{profit:,.0f}원 ({_get(d, 'roi', 0.0):+.2f}%){dep_str}"
            )

        daily_section = "\n".join(daily_items)
        return f"📈 **일별 자산 및 투자 수익 현황 (최근 {len(recent_daily)}영업일 스냅샷)**\n{daily_section}"

    @staticmethod
    def _extract_date_suffix(tx: Any) -> str:
        """거래 데이터에서 traded_at 정보를 추출하여 날짜 접미사 문자열을 반환합니다.

        Args:
            tx: 거래 정보 객체 또는 딕셔너리

        Returns:
            날짜 접미사 문자열 (예: " 📅 2026-08-14 23:15") 또는 빈 문자열
        """
        traded_at = tx.get("traded_at") if isinstance(tx, dict) else getattr(tx, "traded_at", None)
        return f" 📅 {traded_at}" if traded_at else ""

    @staticmethod
    def _format_sync_transaction_detail(tx: Any) -> tuple[str, str]:
        """동기화 거래 객체의 거래 유형 라벨과 상세 포맷 텍스트를 생성합니다.

        Args:
            tx: 거래 정보 객체 또는 딕셔너리

        Returns:
            tuple[str, str]: (유형 라벨, 상세 설명 문자열)
                예: ("[배당]", "배당금 입금 | 총 $50.22"), ("[매수]", "10주 @ 70,000원 (총 700,000원)")
        """
        if isinstance(tx, dict):
            tx_type = tx.get("type", "")
            currency = tx.get("currency", "KRW")
            tot_amt = tx.get("total_amount", tx.get("price", 0.0))
            price_val = tx.get("price", 0.0)
            qty = tx.get("quantity", 0.0)
        else:
            tx_type = getattr(tx, "type", "")
            currency = getattr(tx, "currency", "KRW")
            tot_amt = getattr(tx, "total_amount", getattr(tx, "price", 0.0))
            price_val = getattr(tx, "price", 0.0)
            qty = getattr(tx, "quantity", 0.0)

        is_usd = currency == "USD"
        tot_str = f"${tot_amt:,.2f}" if is_usd else f"{tot_amt:,.0f}원"

        if tx_type == "INTEREST":
            return "[배당]", f"배당금 입금 | 총 {tot_str}"

        if tx_type == "TAX":
            tax_name = "해외배당세" if is_usd else "배당세"
            return "[세금]", f"{tax_name} | 총 {tot_str}"

        t_name = "매수" if tx_type == "BUY" else ("매도" if tx_type == "SELL" else tx_type)
        if qty is not None and qty > 0:
            qty_str = f"{int(qty):,}주" if qty == int(qty) else f"{qty:,.2f}주"
        else:
            qty_str = "0주"

        price_str = f"${price_val:,.2f}" if is_usd else f"{price_val:,.0f}원"
        return f"[{t_name}]", f"{qty_str} @ {price_str} (총 {tot_str})"

    WEB_ASSETS_URL = "http://localhost:5173/assets"

    @classmethod
    def _render_sync_result_body(cls, result: Any, header_title: str) -> str:
        """키움 동기화 결과 공통 본문을 마크다운 메시지로 렌더링합니다.

        Args:
            result: 키움증권 동기화 결과 모델 또는 딕셔너리
            header_title: 메시지 상단 헤더 제목 텍스트

        Returns:
            마크다운 포맷의 메시지 문자열
        """
        if isinstance(result, dict):
            success_count = result.get("success_count", 0)
            pending_count = result.get("pending_count", 0)
            synced = result.get("synced_transactions", [])
            pending = result.get("unregistered_assets", [])
            failed = result.get("failed_accounts", [])
        else:
            success_count = result.success_count
            pending_count = result.pending_count
            synced = result.synced_transactions
            pending = result.unregistered_assets
            failed = result.failed_accounts

        lines = [f"🤖 **{header_title}**\n"]

        lines.append(f"✅ **성공적으로 저장된 거래 ({success_count}건)**")
        if success_count > 0:
            for tx in synced:
                asset_name = tx.get("asset_name") if isinstance(tx, dict) else getattr(tx, "asset_name", "")
                is_matched = tx.get("is_manual_matched") if isinstance(tx, dict) else getattr(tx, "is_manual_matched", False)
                tag, detail = cls._format_sync_transaction_detail(tx)
                tag_str = " [수동 매칭완료]" if is_matched else ""
                date_suffix = cls._extract_date_suffix(tx)
                lines.append(f"• {tag} {asset_name} | {detail}{tag_str}{date_suffix}")
        else:
            lines.append("• 새롭게 감지된 거래가 없습니다.")

        lines.append("")
        lines.append(f"⚠️ **자산 마스터 미등록으로 저장이 생략된 거래 ({pending_count}건)**")
        if pending_count > 0:
            lines.append(
                "아래 종목은 시스템 자산 목록에 등록되어 있지 않아 거래내역을 저장하지 못했습니다. "
                "웹에서 해당 자산을 추가 등록하신 후 `/sync` 명령어를 통해 재동기화해 주세요."
            )
            for tx in pending:
                name = tx.get("name") if isinstance(tx, dict) else getattr(tx, "name", "")
                ticker = tx.get("ticker") if isinstance(tx, dict) else getattr(tx, "ticker", "")
                tag, detail = cls._format_sync_transaction_detail(tx)
                date_suffix = cls._extract_date_suffix(tx)
                lines.append(f"• **{name} ({ticker})**\n  - 누락 거래: {tag} {detail}{date_suffix}")
        else:
            lines.append("• 미등록 스킵된 거래가 없습니다.")

        lines.append("")
        lines.append(f"👉 [웹에서 자산 등록하기]({cls.WEB_ASSETS_URL})")

        if failed:
            lines.append("")
            lines.append(f"⚠️ **동기화 실패 계좌 ({len(failed)}개)**")
            for fa in failed:
                acc_name = fa.get("account_name") if isinstance(fa, dict) else getattr(fa, "account_name", "")
                err_msg = fa.get("error") if isinstance(fa, dict) else getattr(fa, "error", "")
                lines.append(f"• 계좌 {acc_name}: {err_msg}")

        return "\n".join(lines)

    @classmethod
    def render_kiwoom_sync(cls, result: Any, days: int = 7) -> str:
        """키움증권 거래내역 수동 동기화 결과를 마크다운 메시지로 렌더링합니다.

        Args:
            result: 키움증권 동기화 결과 모델 또는 딕셔너리
            days: 동기화 처리 기간 (일 수, 기본값: 7일)

        Returns:
            마크다운 포맷의 동기화 결과 보고서 메시지 문자열
        """
        title = f"키움증권 거래내역 동기화 결과 (최근 {days}일)"
        return cls._render_sync_result_body(result, title)

    @classmethod
    def render_auto_sync_notification(cls, result: Any, market_name: str = "") -> str:
        """장 마감 자동 동기화 알림 메시지를 마크다운 형식으로 렌더링합니다.

        Args:
            result: 키움증권 동기화 결과 모델 또는 딕셔너리
            market_name: 마켓 명칭 (예: "국내장 마감", "미국장 마감", 기본값: "")

        Returns:
            마크다운 포맷의 자동 동기화 알림 메시지 문자열
        """
        title = f"{market_name} 자동 동기화 알림" if market_name else "장 마감 자동 동기화 알림"
        return cls._render_sync_result_body(result, title)

    @staticmethod
    def _format_market_metrics_lines(
        sp500_close: float | None,
        sp500_ath: float | None,
        mdd_pct: float | None,
        vix: float | None,
        recent_max_vix: float | None,
        vix_lookback_days: int,
    ) -> list[str]:
        """S&P 500(종가/ATH/MDD) 및 VIX(현재/최근 N거래일 최고) 객관적 수치 라인을 생성합니다.

        Args:
            sp500_close: S&P 500 최신 종가
            sp500_ath: S&P 500 누적 사상 최고가
            mdd_pct: 사상 최고가 대비 낙폭(%)
            vix: 최신 VIX 종가
            recent_max_vix: 최근 ``vix_lookback_days`` 거래일 최고 VIX
            vix_lookback_days: VIX 최고가 탐색 기간(거래일)

        Returns:
            포맷팅된 S&P 500 및 VIX 마크다운 불릿 라인 2개 리스트
        """
        if sp500_close is not None and sp500_ath is not None and mdd_pct is not None:
            sp500_line = f"• S&P 500: {sp500_close:,.2f} (ATH {sp500_ath:,.2f} / MDD {mdd_pct:.2f}%)"
        else:
            sp500_line = "• S&P 500: 데이터 없음"

        vix_str = f"{vix:.2f}" if vix is not None else "데이터 없음"
        recent_str = f"{recent_max_vix:.2f}" if recent_max_vix is not None else "데이터 없음"
        vix_line = f"• VIX: {vix_str} (최근 {vix_lookback_days}거래일 최고 {recent_str})"
        return [sp500_line, vix_line]

    @classmethod
    def render_rebalancing_alert(
        cls,
        event: Any,
        evaluation: Any,
        config: Any,
        portfolio_stock_ratio: float | None = None,
    ) -> str:
        """동적 리밸런싱 신호 알림 메시지를 객관적 수치만으로 마크다운 렌더링합니다.

        주관적 가이드 문구를 일절 포함하지 않고, 신호 유형·기준 미국 거래일·S&P 500(종가/ATH/MDD)·
        VIX(현재/최근 N거래일 최고)·연속 유지/안착 일수·목표 주식 비중 및 참고 주식 비중(조회 가능 시)만 표시합니다.

        Args:
            event: 발생한 SignalEvent 객체 또는 딕셔너리
            evaluation: 최신 SignalEvaluation 객체 또는 딕셔너리
            config: RebalancingAlertConfig 객체 또는 딕셔너리
            portfolio_stock_ratio: 현재 포트폴리오 참고 주식 비중(%). 조회 실패 시 None

        Returns:
            마크다운 포맷의 동적 리밸런싱 알림 메시지 문자열
        """
        event_type = _get(event, "event_type", "")
        stage = _get_int(event, "stage", 0)
        market_date = _get(event, "market_date")
        market_date_str = (
            market_date.isoformat() if isinstance(market_date, datetime.date) else str(market_date or "-")
        )
        target_ratio = _get_float(event, "target_stock_ratio", BASE_STOCK_RATIO)
        consecutive_days = _get_int(event, "consecutive_days", 0)

        stages = _get(config, "stages", []) or []
        stage_name = f"{stage}단계"
        for item in stages:
            if _get_int(item, "stage", -1) == stage:
                stage_name = str(_get(item, "name", stage_name))
                break

        lookback = _get_int(config, "vix_lookback_days", _DEFAULT_REBALANCING_ALERT_CONFIG.vix_lookback_days)
        confirm_days = _get_int(config, "confirm_days", _DEFAULT_REBALANCING_ALERT_CONFIG.confirm_days)
        recovery_confirm_days = _get_int(
            config, "recovery_confirm_days", _DEFAULT_REBALANCING_ALERT_CONFIG.recovery_confirm_days
        )

        if event_type == "RECOVERY_TRIGGERED":
            header = "♻️ **동적 리밸런싱 신호 — 7:3 환원 개시 조건 충족**"
            signal_label = "7:3 환원 개시 (RECOVERY_TRIGGERED)"
            days_line = f"• 연속 안착: {consecutive_days}거래일 (기준 {recovery_confirm_days}거래일)"
        elif event_type == "FEAR_CONFIRMED":
            header = f"🔔 **동적 리밸런싱 신호 — 공포 {stage}단계 유지 확정 ({stage_name})**"
            signal_label = f"공포 {stage}단계 확정 ({stage_name}, FEAR_CONFIRMED)"
            days_line = f"• 연속 유지: {consecutive_days}거래일 (기준 {confirm_days}거래일)"
        else:
            header = f"📢 **동적 리밸런싱 신호 — 공포 {stage}단계 최초 도달 ({stage_name})**"
            signal_label = f"공포 {stage}단계 최초 도달 ({stage_name}, FEAR_INITIAL)"
            days_line = f"• 연속 유지: {consecutive_days}거래일 (확정 기준 {confirm_days}거래일)"

        lines = [
            header,
            f"• 신호 유형: {signal_label}",
            f"• 기준 미국 거래일: {market_date_str}",
            *cls._format_market_metrics_lines(
                sp500_close=_get(evaluation, "latest_sp500_close"),
                sp500_ath=_get(evaluation, "sp500_ath"),
                mdd_pct=_get(evaluation, "mdd_pct"),
                vix=_get(evaluation, "latest_vix"),
                recent_max_vix=_get(evaluation, "recent_max_vix"),
                vix_lookback_days=lookback,
            ),
            days_line,
            f"• 목표 주식 비중: {target_ratio:.1f}%",
        ]
        if portfolio_stock_ratio is not None:
            lines.append(f"• 현재 참고 주식 비중: {portfolio_stock_ratio:.2f}%")
        return "\n".join(lines)

    @classmethod
    def render_rebalancing_signal_status(cls, status: dict[str, Any]) -> str:
        """텔레그램 /signal 명령어용 현재 시장 지표·국면·적용 기준 요약을 렌더링합니다.

        Args:
            status: ``get_rebalancing_signal_status`` 반환 딕셔너리

        Returns:
            마크다운 포맷의 리밸런싱 신호 현황 메시지 문자열
        """
        market_date = status.get("latest_market_date") or "-"
        lookback = _get_int(status, "vix_lookback_days", _DEFAULT_REBALANCING_ALERT_CONFIG.vix_lookback_days)
        phase_label = status.get("phase_label") or "데이터 없음"
        target_ratio = _get_float(status, "target_stock_ratio", BASE_STOCK_RATIO)
        consecutive_days = status.get("consecutive_days") or {}
        recovery_days = _get_int(status, "recovery_consecutive_days", 0)
        portfolio_ratio = status.get("portfolio_stock_ratio")

        thresholds = status.get("thresholds") or {}
        confirm_days = _get_int(thresholds, "confirm_days", _DEFAULT_REBALANCING_ALERT_CONFIG.confirm_days)
        cooldown_days = _get_int(
            thresholds, "initial_alert_cooldown_days", _DEFAULT_REBALANCING_ALERT_CONFIG.initial_alert_cooldown_days
        )
        recovery_mdd = _get_float(
            thresholds, "recovery_mdd_threshold", _DEFAULT_REBALANCING_ALERT_CONFIG.recovery_mdd_threshold
        )
        recovery_vix = _get_float(
            thresholds, "recovery_vix_threshold", _DEFAULT_REBALANCING_ALERT_CONFIG.recovery_vix_threshold
        )
        recovery_confirm_days = _get_int(
            thresholds, "recovery_confirm_days", _DEFAULT_REBALANCING_ALERT_CONFIG.recovery_confirm_days
        )
        check_time = thresholds.get("check_time") or _DEFAULT_REBALANCING_ALERT_CONFIG.check_time
        enabled_label = "활성" if thresholds.get("enabled", _DEFAULT_REBALANCING_ALERT_CONFIG.enabled) else "비활성"
        stages = thresholds.get("stages") or []

        consecutive_parts = [
            f"{stage_key}단계: {days}거래일"
            for stage_key, days in sorted(consecutive_days.items(), key=lambda kv: int(kv[0]))
        ]
        consecutive_line = ", ".join(consecutive_parts) if consecutive_parts else "데이터 없음"
        portfolio_line = (
            f"• 현재 참고 주식 비중: {portfolio_ratio:.2f}%"
            if portfolio_ratio is not None
            else "• 현재 참고 주식 비중: 조회 불가"
        )

        lines = [
            "📡 **동적 리밸런싱 신호 현황**",
            f"• 기준 미국 거래일: {market_date}",
            *cls._format_market_metrics_lines(
                sp500_close=status.get("sp500_close"),
                sp500_ath=status.get("sp500_ath"),
                mdd_pct=status.get("mdd_pct"),
                vix=status.get("vix"),
                recent_max_vix=status.get("recent_max_vix"),
                vix_lookback_days=lookback,
            ),
            f"• 판정 국면: {phase_label}",
            f"• 목표 주식 비중: {target_ratio:.1f}%",
            f"• 단계별 연속 유지: {consecutive_line} (확정 기준 {confirm_days}거래일)",
            f"• 환원 안착 연속: {recovery_days}/{recovery_confirm_days}거래일",
            portfolio_line,
            "",
            "📐 **적용 중인 기준 요약**",
        ]

        for stage_cfg in sorted(stages, key=lambda item: int(item.get("stage", 0))):
            s_num = int(stage_cfg.get("stage", 0))
            s_name = stage_cfg.get("name", f"{s_num}단계")
            s_mdd = float(stage_cfg.get("mdd_threshold", 0.0))
            s_vix = float(stage_cfg.get("vix_threshold", 0.0))
            s_target = float(stage_cfg.get("target_stock_ratio", 0.0))
            lines.append(
                f"• 공포 {s_num}단계 ({s_name}): MDD ≤ {s_mdd:.1f}% & VIX ≥ {s_vix:.1f} (최근 {lookback}거래일) → 목표 {s_target:.1f}%"
            )

        lines.append(
            f"• 7:3 환원 개시: MDD > {recovery_mdd:.1f}% & VIX < {recovery_vix:.1f} 연속 {recovery_confirm_days}거래일 → 목표 {BASE_STOCK_RATIO:.1f}%"
        )
        lines.append(
            f"• 알림 설정: {enabled_label} | 검사 시각 {check_time} KST (화~토) | 1단계 쿨다운 {cooldown_days}거래일"
        )
        return "\n".join(lines)




def render_asset_summary(summary: Any) -> str:
    """MessageRenderer.render_asset_summary의 단축 편의 함수입니다.

    Args:
        summary: 자산 요약 응답 모델 객체

    Returns:
        마크다운 포맷 문자열
    """
    return MessageRenderer.render_asset_summary(summary)


def render_asset_ratios(ratios: Any) -> str:
    """MessageRenderer.render_asset_ratios의 단축 편의 함수입니다.

    Args:
        ratios: 자산군별 비중 및 리밸런싱 모델 객체

    Returns:
        마크다운 포맷 문자열
    """
    return MessageRenderer.render_asset_ratios(ratios)


def render_transactions(tx_resp: Any, limit: int = 5) -> str:
    """MessageRenderer.render_transactions의 단축 편의 함수입니다.

    Args:
        tx_resp: 거래 내역 목록 응답 모델 객체
        limit: 표시할 최대 거래 개수 (기본 5개)

    Returns:
        마크다운 포맷 문자열
    """
    return MessageRenderer.render_transactions(tx_resp, limit=limit)


def render_yearly_stats(yearly_resp: Any) -> str:
    """MessageRenderer.render_yearly_stats의 단축 편의 함수입니다.

    Args:
        yearly_resp: 연도별 자산 현황 통계 응답 모델 객체

    Returns:
        마크다운 포맷 문자열
    """
    return MessageRenderer.render_yearly_stats(yearly_resp)


def render_daily_stats(daily_resp: Any, days: int = 7) -> str:
    """MessageRenderer.render_daily_stats의 단축 편의 함수입니다.

    Args:
        daily_resp: 일별 자산 현황 통계 응답 모델 객체
        days: 최근 조회 영업일 수 (기본 7일)

    Returns:
        마크다운 포맷 문자열
    """
    return MessageRenderer.render_daily_stats(daily_resp, days=days)


def render_kiwoom_sync(result: Any, days: int = 7) -> str:
    """MessageRenderer.render_kiwoom_sync의 단축 편의 함수입니다.

    Args:
        result: 키움증권 동기화 결과 모델 또는 딕셔너리
        days: 동기화 처리 기간 (일 수, 기본값: 7일)

    Returns:
        마크다운 포맷 문자열
    """
    return MessageRenderer.render_kiwoom_sync(result, days=days)


def render_auto_sync_notification(result: Any, market_name: str = "") -> str:
    """MessageRenderer.render_auto_sync_notification의 단축 편의 함수입니다.

    Args:
        result: 키움증권 동기화 결과 모델 또는 딕셔너리
        market_name: 마켓 명칭 (기본값: "")

    Returns:
        마크다운 포맷 문자열
    """
    return MessageRenderer.render_auto_sync_notification(result, market_name=market_name)


def render_rebalancing_alert(
    event: Any,
    evaluation: Any,
    config: Any,
    portfolio_stock_ratio: float | None = None,
) -> str:
    """MessageRenderer.render_rebalancing_alert의 단축 편의 함수입니다."""
    return MessageRenderer.render_rebalancing_alert(
        event=event,
        evaluation=evaluation,
        config=config,
        portfolio_stock_ratio=portfolio_stock_ratio,
    )


def render_rebalancing_signal_status(status: dict[str, Any]) -> str:
    """MessageRenderer.render_rebalancing_signal_status의 단축 편의 함수입니다."""
    return MessageRenderer.render_rebalancing_signal_status(status)

