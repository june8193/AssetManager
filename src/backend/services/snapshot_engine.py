"""스냅샷 산출, 증권/은행 정산 차액 계산 및 원자적 영속화를 전담하는 딥 도메인 엔진 모듈입니다."""

from dataclasses import dataclass
from typing import List, Optional, Dict, Any
from datetime import date, timedelta
from sqlalchemy.orm import Session, joinedload

from ..models import Account, Asset, Transaction, AccountSnapshot, ExchangeRate
from ..schemas import (
    TransactionSchema,
    SnapshotPreviewSchema,
    BrokerageCalculateRequest,
    BrokerageCalculateResponse,
    BrokerageSaveAccountRequest,
    BrokerageSaveRequest,
    BankCalculateRequest,
    BankCalculateResponse,
    BankSaveAccountRequest,
    BankSaveRequest,
    UnifiedSaveRequest,
    SnapshotRecalculateRequest,
    SnapshotRecalculateResponse,
    SnapshotRecalculateItemDiff,
)
from ..market import MarketDataProvider, create_default_market_provider
from .ledger_engine import LedgerEngine, LedgerState
from .portfolio_valuation import DEFAULT_USD_KRW_RATE, PortfolioValuation
from .ledger_errors import (
    DomainEntityNotFoundError,
    DomainRuleViolationError,
    InvalidDomainInputError,
    RequiredSystemAssetMissingError,
)
from .transaction_service import TransactionService



@dataclass(frozen=True)
class _AssetContext:
    """스냅샷 정산·저장 과정에서 공유하는 자산 마스터 및 기준 통화 식별자 묶음입니다."""

    asset_map: Dict[int, Asset]
    asset_by_ticker: Dict[str, Asset]
    krw_asset_id: Optional[int]
    usd_asset_id: Optional[int]


class SnapshotEngine:
    """스냅샷 미리보기, 정산 계산 및 단일 DB 트랜잭션 영속화를 캡슐화한 딥 도메인 엔진 클래스입니다."""

    def __init__(self, db: Session, provider: Optional[MarketDataProvider] = None):
        """SnapshotEngine 인스턴스를 초기화합니다.
        
        Args:
            db (Session): 데이터베이스 세션.
            provider (Optional[MarketDataProvider]): 마켓 데이터 프로바이더 (생략 시 기본 생성).
        """
        self.db = db
        self.provider = provider or create_default_market_provider(db)
        self.transaction_service = TransactionService(db)
        self.valuation = PortfolioValuation(db, provider=self.provider)

    async def _calculate_non_cash_valuation(
        self,
        account_id: Optional[int],
        exchange_rate: float
    ) -> float:
        """비현금 자산(주식 등)의 실시간 평가액(KRW 환산)을 계산합니다.
        
        Args:
            account_id (Optional[int]): 특정 계좌 ID (None이면 전체 계좌 대상).
            exchange_rate (float): USD/KRW 환율.
            
        Returns:
            float: 원화 환산 비현금 자산 총 평가액.
        """
        val_result = await self.valuation.evaluate(
            account_id=account_id,
            exchange_rate=exchange_rate,
            include_cash=False,
            is_current=True,
        )
        return val_result.total_valuation_krw

    async def _calculate_projected_non_cash_valuation(
        self,
        account_id: int,
        exchange_rate: float,
        projected_state: LedgerState,
        asset_by_ticker: Dict[str, Asset],
        as_of: date,
    ) -> float:
        """신규 거래(BUY/SELL)가 합산된 시뮬레이션 포지션의 비현금 실시간 평가액(KRW 환산)을 계산합니다."""
        account = self.db.query(Account).filter(Account.id == account_id).first()
        if not account:
            return 0.0
        val_result = await self.valuation.evaluate_states(
            accounts=[account],
            states_by_account={account.id: projected_state},
            asset_by_ticker=asset_by_ticker,
            as_of=as_of,
            exchange_rate=float(exchange_rate),
            include_cash=False,
            is_current=True,
        )
        return val_result.total_valuation_krw

    def _create_transaction_from_schema(
        self,
        tx_schema: TransactionSchema,
        asset_id: int,
        preserve_zero_quantity: bool = False,
    ) -> Transaction:
        """TransactionSchema 객체로부터 DB Transaction 모델 인스턴스를 생성합니다.

        Args:
            tx_schema (TransactionSchema): 트랜잭션 스키마.
            asset_id (int): 대상 자산 ID.
            preserve_zero_quantity (bool): 비현금 자산(배당/세금 등)의 quantity=0 값을 보존할지 여부.

        Returns:
            Transaction: DB에 삽입할 Transaction 인스턴스.
        """
        data = tx_schema.model_dump(exclude=TransactionSchema.NON_DB_FIELDS)

        data['asset_id'] = asset_id
        if not preserve_zero_quantity and data['quantity'] == 0 and data['total_amount'] != 0:
            data['quantity'] = data['total_amount']
        return Transaction(**data)

    def _build_asset_context(
        self,
        krw_asset_id: Optional[int] = None,
        usd_asset_id: Optional[int] = None,
        asset_map: Optional[Dict[int, Asset]] = None,
    ) -> _AssetContext:
        """자산 맵과 기준 통화(KRW/USD) ID를 묶은 _AssetContext를 구성합니다.

        Args:
            krw_asset_id (Optional[int]): 명시된 원화 자산 ID (생략 시 티커 "KRW" 기준 해석).
            usd_asset_id (Optional[int]): 명시된 달러 자산 ID (생략 시 티커 "USD" 기준 해석).
            asset_map (Optional[Dict[int, Asset]]): 사전 조회된 자산 ID -> Asset 맵 (생략 시 DB 조회).

        Returns:
            _AssetContext: 정산·저장 공용 자산 컨텍스트.
        """
        resolved_map = asset_map if asset_map is not None else {a.id: a for a in self.db.query(Asset).all()}
        by_ticker = {a.ticker: a for a in resolved_map.values()}
        resolved_krw_id = krw_asset_id if krw_asset_id is not None else (by_ticker["KRW"].id if "KRW" in by_ticker else None)
        resolved_usd_id = usd_asset_id if usd_asset_id is not None else (by_ticker["USD"].id if "USD" in by_ticker else None)
        return _AssetContext(
            asset_map=resolved_map,
            asset_by_ticker=by_ticker,
            krw_asset_id=resolved_krw_id,
            usd_asset_id=resolved_usd_id,
        )

    def _resolve_and_validate_tx(
        self,
        tx_schema: TransactionSchema,
        account_id: int,
        asset_ctx: _AssetContext,
    ) -> tuple[TransactionSchema, Asset, Optional[List[Transaction]]]:
        """신규 거래(증권/은행 공통)의 자산 ID를 해석(asset_id==0 레거시 폴백만 허용)하고 거래 서비스 규칙으로 검증합니다.

        Args:
            tx_schema (TransactionSchema): 검증할 거래 스키마.
            account_id (int): 출발 계좌 식별자.
            asset_ctx (_AssetContext): 자산 맵 및 KRW/USD 기준 자산 컨텍스트.

        Returns:
            tuple[TransactionSchema, Asset, Optional[List[Transaction]]]:
                해석된 거래 스키마, 대상 Asset 모델, TRANSFER인 경우 생성된 거래 쌍(아니면 None).

        Raises:
            InvalidDomainInputError: 음수 자산 ID 또는 잘못된 입력 지정 시.
            DomainRuleViolationError: 지원하지 않는 통화 또는 거래 유형별 불변식 위반 시.
            DomainEntityNotFoundError: 자산 미존재 시.
            RequiredSystemAssetMissingError: 레거시 폴백 시 필수 기준 현금 자산(KRW/USD)이 DB에 없을 때.
        """
        if tx_schema.asset_id > 0:
            resolved_asset_id = tx_schema.asset_id
        elif tx_schema.asset_id == 0:
            if tx_schema.currency == 'KRW' and asset_ctx.krw_asset_id is not None:
                resolved_asset_id = asset_ctx.krw_asset_id
            elif tx_schema.currency == 'USD' and asset_ctx.usd_asset_id is not None:
                resolved_asset_id = asset_ctx.usd_asset_id
            elif tx_schema.currency not in ('KRW', 'USD'):
                raise DomainRuleViolationError(f"지원하지 않는 통화입니다: {tx_schema.currency}")
            else:
                raise RequiredSystemAssetMissingError("데이터베이스에서 KRW 또는 USD 자산을 찾을 수 없습니다.")
        else:
            raise InvalidDomainInputError(f"유효하지 않은 자산 식별자입니다: asset_id={tx_schema.asset_id}")

        resolved_schema = (
            tx_schema
            if tx_schema.asset_id == resolved_asset_id
            else tx_schema.model_copy(update={"asset_id": resolved_asset_id})
        )

        asset = asset_ctx.asset_map.get(resolved_asset_id)
        if not asset:
            raise DomainEntityNotFoundError(f"자산을 찾을 수 없습니다: asset_id={resolved_asset_id}")

        if resolved_schema.type == "TRANSFER":
            pair_txs, _ = self.transaction_service.build_transfer_pair_from_schema(
                resolved_schema, source_account_id=account_id, asset_id=resolved_asset_id
            )
            return resolved_schema, asset, pair_txs

        self.transaction_service.validate_and_extract_transaction_data(resolved_schema)
        return resolved_schema, asset, None

    def _resolve_and_project_state(
        self,
        account_id: int,
        snapshot_date: date,
        new_transactions: List[TransactionSchema],
    ) -> tuple[_AssetContext, List[TransactionSchema], LedgerState]:
        """신규 거래를 검증·해석한 뒤 기준일 기준 통합 원장 시뮬레이션 상태를 반환합니다.

        Args:
            account_id (int): 대상 계좌 식별자.
            snapshot_date (date): 정산 기준 일자.
            new_transactions (List[TransactionSchema]): 반영할 신규 거래 목록.

        Returns:
            tuple[_AssetContext, List[TransactionSchema], LedgerState]:
                (자산 컨텍스트, 해석된 신규 거래 목록, 시뮬레이션 원장 상태).

        Raises:
            LedgerDomainError: 신규 거래의 자산 해석 또는 유형별 검증 실패 시.
        """
        asset_ctx = self._build_asset_context()
        resolved_new_txs = [
            self._resolve_and_validate_tx(tx_schema, account_id, asset_ctx)[0]
            for tx_schema in new_transactions
        ]
        projected_state = LedgerEngine.get_positions(
            self.db,
            account_id=account_id,
            as_of=snapshot_date,
            extra_transactions=resolved_new_txs,
        )
        return asset_ctx, resolved_new_txs, projected_state


    async def preview(self, snapshot_date: date, exchange_rate: float) -> List[SnapshotPreviewSchema]:
        """실시간 시세 및 거래 원장을 기반으로 계좌별 스냅샷 미리보기를 산출합니다.
        
        Args:
            snapshot_date (date): 스냅샷 기준 일자.
            exchange_rate (float): 적용 환율 (USD/KRW).
            
        Returns:
            List[SnapshotPreviewSchema]: 계좌별 미리보기 리스트.
        """
        active_accounts = self.db.query(Account).filter(Account.is_active.is_(True)).all()
        val_result = await self.valuation.evaluate(
            exchange_rate=exchange_rate,
            is_current=True,
        )

        previews = []
        for acc in active_accounts:
            acc_val = val_result.by_account.get(acc.id)
            val_krw = acc_val.total_valuation_krw if acc_val else 0.0
            current_cash_krw = acc_val.cash_valuation_krw if acc_val else 0.0

            # 2. 직전 스냅샷 조회
            last_snapshot = self.db.query(AccountSnapshot).filter(
                AccountSnapshot.account_id == acc.id,
                AccountSnapshot.snapshot_date < snapshot_date
            ).order_by(AccountSnapshot.snapshot_date.desc()).first()

            last_date = last_snapshot.snapshot_date if last_snapshot else date(1970, 1, 1)

            # 3. 기간 내 입출금 집계
            txs = self.db.query(Transaction).filter(
                Transaction.account_id == acc.id,
                Transaction.transaction_date > last_date,
                Transaction.transaction_date <= snapshot_date
            ).all()

            period_deposit_krw = LedgerEngine.calculate_net_deposits(txs, usd_rate=exchange_rate)

            last_valuation = last_snapshot.total_valuation if last_snapshot else 0.0
            total_profit = val_krw - last_valuation - period_deposit_krw

            period_profit = total_profit
            base_assets = last_valuation + period_deposit_krw
            calculated_return_rate = (period_profit / base_assets * 100) if base_assets != 0 else 0.0

            # 정합성 검증 (은행/예금 계좌에서 비정상 수익 발생 감지)
            integrity_warnings = []
            if acc.account_type == 'BANK' and abs(period_profit) > 0.01:
                integrity_warnings.append(
                    f"[{acc.alias or acc.name}] 매매손익이 없는 은행 계좌에서 기간 수익({round(period_profit):,}원)이 발생했습니다. 입출금 또는 이자/세금 내역 누락 여부를 확인해주세요."
                )

            previews.append(SnapshotPreviewSchema(
                account_id=acc.id,
                account_name=acc.alias or acc.name,
                snapshot_date=snapshot_date,
                period_deposit=period_deposit_krw,
                total_valuation=val_krw,
                total_profit=total_profit,
                period_profit=period_profit,
                calculated_return_rate=round(calculated_return_rate, 2),
                current_cash=current_cash_krw,
                integrity_warnings=integrity_warnings
            ))

        return previews

    async def calculate_brokerage(self, req: BrokerageCalculateRequest) -> BrokerageCalculateResponse:
        """증권 계좌의 이론상 현금 잔액을 계산하고 실제 잔액과의 차액(배당/수수료 등)을 산출합니다.
        
        Args:
            req (BrokerageCalculateRequest): 계산 요청 정보.
            
        Returns:
            BrokerageCalculateResponse: 이론 잔액 및 차액 산출 결과.
        """
        # 1. 자산 컨텍스트 로드, 신규 거래 검증(레거시 asset_id==0 폴백 포함) 및 통합 원장 리플레이
        asset_ctx, resolved_new_txs, projected_state = self._resolve_and_project_state(
            req.account_id, req.snapshot_date, req.new_transactions
        )
        asset_by_ticker = asset_ctx.asset_by_ticker

        theoretical_krw = projected_state.cash_krw
        theoretical_usd = projected_state.cash_usd
        
        # 3. 차액 계산
        diff_krw = req.current_krw - theoretical_krw
        diff_usd = req.current_usd - theoretical_usd

        # 4. 마지막 스냅샷 이후의 기존 트랜잭션 조회
        last_snapshot = self.db.query(AccountSnapshot).filter(
            AccountSnapshot.account_id == req.account_id,
            AccountSnapshot.snapshot_date < req.snapshot_date
        ).order_by(AccountSnapshot.snapshot_date.desc()).first()
        
        last_date = last_snapshot.snapshot_date if last_snapshot else date(1970, 1, 1)
        
        existing_transactions = self.db.query(Transaction).options(joinedload(Transaction.asset)).filter(
            Transaction.account_id == req.account_id,
            Transaction.transaction_date > last_date,
            Transaction.transaction_date <= req.snapshot_date
        ).order_by(Transaction.transaction_date.desc()).all()
        
        # 5. 기간 입금액 및 원화 환산액 집계 (기존 + 신규 통합 순회, 기간 범위 엄격 적용)
        all_txs = list(existing_transactions) + resolved_new_txs
        period_deposit = LedgerEngine.calculate_net_deposits(
            all_txs,
            start_date=last_date,
            end_date=req.snapshot_date,
            usd_rate=req.exchange_rate,
        )

        # 6. 비현금 자산 평가액(신규 매수·매도 수량 반영) 및 기간 수익 계산
        non_cash_valuation = await self._calculate_projected_non_cash_valuation(
            req.account_id,
            req.exchange_rate,
            projected_state=projected_state,
            asset_by_ticker=asset_by_ticker,
            as_of=req.snapshot_date,
        )
        total_valuation = (req.current_krw + req.current_usd * req.exchange_rate) + non_cash_valuation
        last_valuation = last_snapshot.total_valuation if last_snapshot else 0.0
        period_profit = total_valuation - last_valuation - period_deposit

        # 7. 정합성 경고 산출
        integrity_warnings = []
        if abs(diff_krw) > 0.01:
            integrity_warnings.append(
                f"원화 차액({round(diff_krw):,}원)이 감지되었습니다. 예수금 보정 거래(CASH_ADJUSTMENT)가 생성됩니다."
            )
        if abs(diff_usd) > 0.01:
            integrity_warnings.append(
                f"달러 차액(${round(diff_usd, 2):,})이 감지되었습니다. 예수금 보정 거래(CASH_ADJUSTMENT)가 생성됩니다."
            )

        return BrokerageCalculateResponse(
            theoretical_krw=theoretical_krw,
            theoretical_usd=theoretical_usd,
            diff_krw=diff_krw,
            diff_usd=diff_usd,
            total_valuation=total_valuation,
            existing_transactions=existing_transactions,
            period_deposit=period_deposit,
            period_profit=period_profit,
            integrity_warnings=integrity_warnings
        )

    async def calculate_bank(self, req: BankCalculateRequest) -> BankCalculateResponse:
        """은행 계좌의 예상 잔액 및 유형별 합계를 산출합니다.
        
        Args:
            req (BankCalculateRequest): 은행 계산 요청 정보.
            
        Returns:
            BankCalculateResponse: 잔액 및 유형별 집계 결과.

        Raises:
            LedgerDomainError: 신규 거래의 자산 해석 또는 유형별·이체 검증 실패 시.
        """
        _, resolved_new_txs, projected_state = self._resolve_and_project_state(
            req.account_id, req.snapshot_date, req.new_transactions
        )
        final_balance = projected_state.cash_krw

        last_snapshot = self.db.query(AccountSnapshot).filter(
            AccountSnapshot.account_id == req.account_id,
            AccountSnapshot.snapshot_date < req.snapshot_date
        ).order_by(AccountSnapshot.snapshot_date.desc()).first()
        
        last_date = last_snapshot.snapshot_date if last_snapshot else date(1970, 1, 1)
        
        existing_transactions = self.db.query(Transaction).filter(
            Transaction.account_id == req.account_id,
            Transaction.transaction_date > last_date,
            Transaction.transaction_date <= req.snapshot_date
        ).order_by(Transaction.transaction_date.desc()).all()
        
        total_deposit = 0.0
        total_withdraw = 0.0
        total_interest = 0.0
        total_tax = 0.0
        total_adjustment = 0.0

        all_txs = list(existing_transactions) + resolved_new_txs
        period_txs = [
            tx
            for tx in all_txs
            if last_date < tx.transaction_date <= req.snapshot_date
        ]
        for tx in period_txs:
            t_type = tx.type
            amount = tx.total_amount
            
            if t_type in ['DEPOSIT', 'INITIAL_BALANCE']:
                total_deposit += amount
            elif t_type in ['WITHDRAW', 'TRANSFER']:
                total_withdraw += amount
            elif t_type == 'INTEREST':
                total_interest += amount
            elif t_type == 'TAX':
                total_tax += amount
            elif t_type == 'CASH_ADJUSTMENT':
                total_adjustment += amount
                
        period_deposit = LedgerEngine.calculate_net_deposits(
            all_txs,
            start_date=last_date,
            end_date=req.snapshot_date,
            usd_rate=1.0,
            include_initial_balance=True,
        )
        last_valuation = last_snapshot.total_valuation if last_snapshot else 0.0
        period_profit = final_balance - last_valuation - period_deposit

        # 정합성 경고 산출
        integrity_warnings = []
        if abs(period_profit) > 0.01:
            integrity_warnings.append(
                f"은행 계좌에서 기간 수익({round(period_profit):,}원)이 발생했습니다. 이자/세금 외 입출금 누락 여부를 확인해주세요."
            )
                
        return BankCalculateResponse(
            theoretical_krw=final_balance,
            existing_transactions=existing_transactions,
            total_deposit=total_deposit,
            total_withdraw=total_withdraw,
            total_interest=total_interest,
            total_tax=total_tax,
            total_adjustment=total_adjustment,
            period_deposit=period_deposit,
            period_profit=period_profit,
            integrity_warnings=integrity_warnings
        )


    def _save_exchange_rate(self, target_date: date, rate: float):
        """환율 레코드를 저장하거나 갱신합니다.
        
        Args:
            target_date (date): 대상 일자.
            rate (float): USD/KRW 환율.
        """
        existing_rate = self.db.query(ExchangeRate).filter(
            ExchangeRate.date == target_date,
            ExchangeRate.currency == "USD"
        ).first()
        
        if existing_rate:
            existing_rate.rate = rate
        else:
            self.db.add(ExchangeRate(date=target_date, currency="USD", rate=rate))

    def _apply_new_transactions(
        self,
        account_id: int,
        new_transactions: List[TransactionSchema],
        asset_ctx: _AssetContext,
    ) -> None:
        """증권/은행 공통으로 신규 거래를 검증·해석한 뒤 DB 세션에 추가합니다.

        Args:
            account_id (int): 대상 계좌 식별자.
            new_transactions (List[TransactionSchema]): 반영할 신규 거래 목록.
            asset_ctx (_AssetContext): 자산 맵 및 KRW/USD 기준 자산 컨텍스트.

        Raises:
            InvalidDomainInputError: 음수 자산 ID 또는 잘못된 입력 지정 시.
            DomainRuleViolationError: 지원하지 않는 통화 또는 거래 유형/이체 불변식 위반 시.
            DomainEntityNotFoundError: 자산 미존재 시.
            RequiredSystemAssetMissingError: 레거시 폴백 시 필수 기준 현금 자산(KRW/USD)이 DB에 없을 때.
        """
        for tx_schema in new_transactions:
            resolved_schema, asset, transfer_pair = self._resolve_and_validate_tx(
                tx_schema, account_id, asset_ctx
            )

            if transfer_pair is not None:
                self.db.add_all(transfer_pair)
            else:
                is_cash_asset = asset.major_category == "현금"
                self.db.add(
                    self._create_transaction_from_schema(
                        resolved_schema,
                        asset.id,
                        preserve_zero_quantity=not is_cash_asset,
                    )
                )

    def _process_brokerage_accounts(
        self,
        snapshot_date: date,
        accounts: List[BrokerageSaveAccountRequest],
        asset_ctx: _AssetContext,
    ):
        """증권 계좌의 신규 거래 및 잔고 보정 내역(CASH_ADJUSTMENT)을 삽입합니다.

        asset_id > 0인 신규 거래는 자산 식별자·target_asset_id·수량·단가·환율을 그대로 보존하며
        거래 서비스의 검증 규칙을 통과한 뒤 저장합니다. asset_id == 0 레거시 요청에 대해서만
        통화(KRW/USD) 기준 현금 자산으로 폴백합니다.
        이체(TRANSFER) 거래의 경우 출발 계좌(WITHDRAW)와 도착 계좌(DEPOSIT) 쌍을 원자적으로 생성합니다.

        Args:
            snapshot_date (date): 기준 일자.
            accounts (List[BrokerageSaveAccountRequest]): 증권 계좌 저장 요청 목록.
            asset_ctx (_AssetContext): 자산 맵 및 KRW/USD 기준 자산 컨텍스트.

        Raises:
            LedgerDomainError: 지원하지 않는 통화, 자산 미존재, 또는 거래 유형/이체 검증 실패 시.
        """
        for acc_req in accounts:
            self._apply_new_transactions(
                acc_req.account_id,
                acc_req.new_transactions,
                asset_ctx,
            )
            
            # 차액 보정 저장
            if abs(acc_req.diff_krw) > 0.01:
                self.db.add(Transaction(
                    account_id=acc_req.account_id,
                    asset_id=asset_ctx.krw_asset_id,
                    transaction_date=snapshot_date,
                    type="CASH_ADJUSTMENT",
                    quantity=acc_req.diff_krw,
                    price=1.0,
                    total_amount=acc_req.diff_krw,
                    currency="KRW"
                ))
                
            if abs(acc_req.diff_usd) > 0.01:
                self.db.add(Transaction(
                    account_id=acc_req.account_id,
                    asset_id=asset_ctx.usd_asset_id,
                    transaction_date=snapshot_date,
                    type="CASH_ADJUSTMENT",
                    quantity=acc_req.diff_usd,
                    price=1.0,
                    total_amount=acc_req.diff_usd,
                    currency="USD"
                ))

    def _process_bank_accounts(
        self,
        accounts: List[BankSaveAccountRequest],
        krw_asset_id: Optional[int] = None,
        asset_ctx: Optional[_AssetContext] = None,
    ):
        """은행 계좌의 신규 거래 내역을 검증하고 삽입합니다.

        asset_id > 0인 신규 거래는 증권 경로와 동일하게 거래 서비스 검증 규칙을 통과하며,
        asset_id == 0 레거시 요청에 대해서만 통화(KRW/USD) 기준 현금 자산으로 폴백합니다.
        이체(TRANSFER) 거래의 경우 출발 계좌(WITHDRAW)와 도착 계좌(DEPOSIT) 쌍을 원자적으로 생성합니다.

        Args:
            accounts (List[BankSaveAccountRequest]): 은행 계좌 저장 요청 목록.
            krw_asset_id (Optional[int]): 원화 자산 ID (asset_ctx 미전달 시 사용).
            asset_ctx (Optional[_AssetContext]): 사전 구성된 자산 컨텍스트 (생략 시 생성).

        Raises:
            LedgerDomainError: 지원하지 않는 통화, 자산 미존재, 또는 거래 유형/이체 검증 실패 시.
        """
        resolved_ctx = asset_ctx if asset_ctx is not None else self._build_asset_context(krw_asset_id=krw_asset_id)

        for acc_req in accounts:
            self._apply_new_transactions(
                acc_req.account_id,
                acc_req.new_transactions,
                resolved_ctx,
            )

    def _update_bank_previews(
        self,
        previews: List[SnapshotPreviewSchema],
        bank_accounts_req: List[BankSaveAccountRequest]
    ):
        """사용자가 지정한 은행 계좌 총 평가액을 바탕으로 기간 수익을 재계산합니다.
        
        Args:
            previews (List[SnapshotPreviewSchema]): 스냅샷 미리보기 리스트.
            bank_accounts_req (List[BankSaveAccountRequest]): 은행 계좌 요청 목록.
        """
        bank_valuation_map = {acc.account_id: acc.total_valuation for acc in bank_accounts_req if acc.total_valuation is not None}
        if not bank_valuation_map:
            return

        for p in previews:
            if p.account_id in bank_valuation_map:
                p.total_valuation = bank_valuation_map[p.account_id]
                
                last_snapshot = self.db.query(AccountSnapshot).filter(
                    AccountSnapshot.account_id == p.account_id,
                    AccountSnapshot.snapshot_date < p.snapshot_date
                ).order_by(AccountSnapshot.snapshot_date.desc()).first()
                
                last_valuation = last_snapshot.total_valuation if last_snapshot else 0.0
                p.total_profit = p.total_valuation - last_valuation - p.period_deposit
                p.period_profit = p.total_profit
                
                base_assets = last_valuation + p.period_deposit
                p.calculated_return_rate = round((p.period_profit / base_assets * 100), 2) if base_assets != 0 else 0.0

    def _generate_intermediate_snapshots(
        self,
        snapshot_date: date,
        exchange_rate: Optional[float] = None
    ) -> List[AccountSnapshot]:
        """저장 대상 기준일(snapshot_date) 이전의 최신 스냅샷(T_last)부터 snapshot_date - 1일까지 누락된 모든 날짜의 스냅샷을 연속 자동 생성합니다.
        
        Args:
            snapshot_date (date): 저장 대상 기준 일자 (T_today).
            exchange_rate (Optional[float]): 기본 적용 환율.
            
        Returns:
            List[AccountSnapshot]: 생성된 중간 날짜 스냅샷 리스트.
        """
        last_snap = (
            self.db.query(AccountSnapshot)
            .filter(AccountSnapshot.snapshot_date < snapshot_date)
            .order_by(AccountSnapshot.snapshot_date.desc())
            .first()
        )
        if not last_snap:
            return []

        t_last = last_snap.snapshot_date
        days_diff = (snapshot_date - t_last).days
        if days_diff <= 1:
            return []

        target_dates = [t_last + timedelta(days=i) for i in range(1, days_diff)]
        active_accounts = self.db.query(Account).filter(Account.is_active.is_(True)).all()
        if not active_accounts:
            return []

        intermediate_snapshots: List[AccountSnapshot] = []
        default_fx = exchange_rate if exchange_rate is not None else DEFAULT_USD_KRW_RATE

        for target_date in target_dates:
            # 멱등성을 위해 target_date의 기존 스냅샷 정리
            self.db.query(AccountSnapshot).filter(
                AccountSnapshot.snapshot_date == target_date
            ).delete(synchronize_session=False)

            val_result = self.valuation.evaluate_sync(
                as_of=target_date,
                default_exchange_rate=default_fx,
            )
            current_usd_rate = val_result.exchange_rate

            for acc in active_accounts:
                acc_val = val_result.by_account.get(acc.id)
                total_valuation = acc_val.total_valuation_krw if acc_val else 0.0

                # 4. 직전 스냅샷 조회
                prev_snapshot = (
                    self.db.query(AccountSnapshot)
                    .filter(
                        AccountSnapshot.account_id == acc.id,
                        AccountSnapshot.snapshot_date < target_date
                    )
                    .order_by(AccountSnapshot.snapshot_date.desc())
                    .first()
                )
                prev_date = prev_snapshot.snapshot_date if prev_snapshot else date(1970, 1, 1)
                last_valuation = prev_snapshot.total_valuation if prev_snapshot else 0.0

                # 5. 기간 입출금 집계
                period_txs = (
                    self.db.query(Transaction)
                    .filter(
                        Transaction.account_id == acc.id,
                        Transaction.transaction_date > prev_date,
                        Transaction.transaction_date <= target_date
                    )
                    .all()
                )
                period_deposit_krw = LedgerEngine.calculate_net_deposits(period_txs, usd_rate=current_usd_rate)

                # 6. 기간 수익 산출
                total_profit = total_valuation - last_valuation - period_deposit_krw

                snap = AccountSnapshot(
                    account_id=acc.id,
                    snapshot_date=target_date,
                    period_deposit=period_deposit_krw,
                    total_valuation=total_valuation,
                    total_profit=total_profit
                )
                self.db.add(snap)
                intermediate_snapshots.append(snap)

            # 다음 일자 계산 시 방금 생성한 스냅샷을 참조할 수 있도록 flush
            self.db.flush()

        return intermediate_snapshots

    def _persist_snapshots(self, previews: List[SnapshotPreviewSchema]) -> List[AccountSnapshot]:
        """미리보기 데이터를 바탕으로 특정 일자의 스냅샷을 DB에 삽입합니다 (커밋 없이 add만 수행).
        
        Args:
            previews (List[SnapshotPreviewSchema]): 스냅샷 미리보기 리스트.
            
        Returns:
            List[AccountSnapshot]: 생성된 스냅샷 인스턴스 리스트.
        """
        saved = []
        for p in previews:
            self.db.query(AccountSnapshot).filter(
                AccountSnapshot.account_id == p.account_id,
                AccountSnapshot.snapshot_date == p.snapshot_date
            ).delete()

            new_snap = AccountSnapshot(
                account_id=p.account_id,
                snapshot_date=p.snapshot_date,
                period_deposit=p.period_deposit,
                total_valuation=p.total_valuation,
                total_profit=p.total_profit
            )
            self.db.add(new_snap)
            saved.append(new_snap)
        return saved

    def save_snapshots(self, previews: List[SnapshotPreviewSchema], commit: bool = True) -> List[AccountSnapshot]:
        """미리보기 데이터를 바탕으로 직전 일자와의 갭에 대해 연속 스냅샷을 산출하고 교체 저장합니다.
        
        Args:
            previews (List[SnapshotPreviewSchema]): 저장할 스냅샷 미리보기 리스트.
            commit (bool): DB 커밋 여부.
            
        Returns:
            List[AccountSnapshot]: 저장된 스냅샷 모델 인스턴스 리스트 (중간 생성분 포함).
        """
        if not previews:
            return []

        try:
            snapshot_date = previews[0].snapshot_date
            intermediate_snaps = self._generate_intermediate_snapshots(snapshot_date)
            today_snaps = self._persist_snapshots(previews)
            all_snaps = intermediate_snaps + today_snaps

            if commit:
                self.db.commit()
                for snap in all_snaps:
                    self.db.refresh(snap)
            return all_snaps
        except Exception:
            if commit:
                self.db.rollback()
            raise

    def _load_validated_asset_context(self, require_usd: bool = True) -> _AssetContext:
        """자산 마스터를 1회 조회해 컨텍스트를 구성하고 필수 현금 자산(KRW/선택적 USD) 존재를 검증합니다.

        Args:
            require_usd (bool): USD 자산을 필수로 요구할지 여부.

        Returns:
            _AssetContext: 필수 현금 자산 검증이 완료된 공용 자산 컨텍스트.

        Raises:
            RequiredSystemAssetMissingError: 필수 현금 자산이 데이터베이스에 존재하지 않을 때.
        """
        asset_ctx = self._build_asset_context()

        if require_usd:
            if asset_ctx.krw_asset_id is None or asset_ctx.usd_asset_id is None:
                raise RequiredSystemAssetMissingError("데이터베이스에서 KRW 또는 USD 자산을 찾을 수 없습니다.")
        elif asset_ctx.krw_asset_id is None:
            raise RequiredSystemAssetMissingError("데이터베이스에서 KRW 자산을 찾을 수 없습니다.")

        return asset_ctx

    async def _execute_atomic_save(
        self,
        snapshot_date: date,
        exchange_rate: Optional[float],
        bank_accounts: Optional[List[BankSaveAccountRequest]] = None,
        brokerage_accounts: Optional[List[BrokerageSaveAccountRequest]] = None,
        require_usd: bool = True,
    ) -> List[AccountSnapshot]:
        """현금 자산 조회 → 거래 반영 → 중간 스냅샷 → 프리뷰 → 영속화 → 커밋/롤백을 단일 트랜잭션으로 수행합니다.

        Args:
            snapshot_date (date): 저장 대상 기준 일자.
            exchange_rate (Optional[float]): 명시 환율 (None이면 기준일 기준 DB 환율 조회).
            bank_accounts (Optional[List[BankSaveAccountRequest]]): 은행 계좌 저장 요청 목록.
            brokerage_accounts (Optional[List[BrokerageSaveAccountRequest]]): 증권 계좌 저장 요청 목록.
            require_usd (bool): USD 자산 필수 여부.

        Returns:
            List[AccountSnapshot]: 영속화된 계좌 스냅샷 목록 (중간 생성분 포함).

        Raises:
            RequiredSystemAssetMissingError: 필수 자산(KRW/USD)이 데이터베이스에 존재하지 않을 때.
            LedgerDomainError: 신규 거래 검증 또는 자산 해석 실패 시.
        """
        asset_ctx = self._load_validated_asset_context(require_usd=require_usd or bool(brokerage_accounts))

        try:
            if exchange_rate is not None:
                effective_rate = exchange_rate
                self._save_exchange_rate(snapshot_date, effective_rate)
            else:
                effective_rate = self.valuation.resolve_exchange_rate_sync(snapshot_date)

            if bank_accounts:
                self._process_bank_accounts(bank_accounts, asset_ctx=asset_ctx)
            if brokerage_accounts:
                self._process_brokerage_accounts(snapshot_date, brokerage_accounts, asset_ctx=asset_ctx)
            self.db.flush()

            # 1. 직전 스냅샷부터 어제까지 중간 날짜 연속 스냅샷 자동 산출 및 DB 반영
            intermediate_snaps = self._generate_intermediate_snapshots(snapshot_date, effective_rate)

            # 2. 오늘 날짜 스냅샷 미리보기 산출 (중간 스냅샷이 flush되어 직전 스냅샷으로 적용됨)
            previews = await self.preview(snapshot_date, effective_rate)
            if bank_accounts:
                self._update_bank_previews(previews, bank_accounts)

            # 3. 오늘 날짜 스냅샷 삽입
            today_snaps = self._persist_snapshots(previews)
            all_snaps = intermediate_snaps + today_snaps

            # 4. 단일 DB 트랜잭션 원자적 일괄 커밋
            self.db.commit()
            for snap in all_snaps:
                self.db.refresh(snap)
            return all_snaps
        except Exception:
            self.db.rollback()
            raise

    async def save_unified(self, req: UnifiedSaveRequest) -> List[AccountSnapshot]:
        """환율 기록, 정산 보정 거래, 중간 날짜 연속 스냅샷 및 오늘 스냅샷을 단일 트랜잭션으로 원자적 커밋합니다.
        
        Args:
            req (UnifiedSaveRequest): 통합 저장 요청 정보.
            
        Returns:
            List[AccountSnapshot]: 영속화된 계좌 스냅샷 목록.
            
        Raises:
            RequiredSystemAssetMissingError: 필수 자산(KRW, USD)이 존재하지 않는 경우.
            LedgerDomainError: 신규 거래 검증 또는 자산 해석 실패 시.
        """
        return await self._execute_atomic_save(
            snapshot_date=req.snapshot_date,
            exchange_rate=req.exchange_rate,
            bank_accounts=req.bank_accounts,
            brokerage_accounts=req.brokerage_accounts,
            require_usd=True,
        )

    async def save_brokerage(self, req: BrokerageSaveRequest) -> List[AccountSnapshot]:
        """증권 계좌 전용 스냅샷 및 중간 날짜 연속 스냅샷을 원자적으로 저장합니다.
        
        Args:
            req (BrokerageSaveRequest): 증권 스냅샷 저장 요청 정보.
            
        Returns:
            List[AccountSnapshot]: 영속화된 계좌 스냅샷 목록.
            
        Raises:
            RequiredSystemAssetMissingError: 필수 자산(KRW, USD)이 존재하지 않는 경우.
            LedgerDomainError: 신규 거래 검증 또는 자산 해석 실패 시.
        """
        return await self._execute_atomic_save(
            snapshot_date=req.snapshot_date,
            exchange_rate=req.exchange_rate,
            brokerage_accounts=req.accounts,
            require_usd=True,
        )

    async def save_bank(self, req: BankSaveRequest) -> List[AccountSnapshot]:
        """은행 계좌 전용 스냅샷 및 중간 날짜 연속 스냅샷을 원자적으로 저장합니다.
        
        Args:
            req (BankSaveRequest): 은행 스냅샷 저장 요청 정보.
            
        Returns:
            List[AccountSnapshot]: 영속화된 계좌 스냅샷 목록.
            
        Raises:
            RequiredSystemAssetMissingError: 원화 자산(KRW) 미존재 또는 USD 레거시(asset_id=0) 요청 시 USD 자산 미존재.
            LedgerDomainError: 신규 거래 검증 또는 자산 해석 실패 시.
        """
        return await self._execute_atomic_save(
            snapshot_date=req.snapshot_date,
            exchange_rate=None,
            bank_accounts=req.accounts,
            require_usd=False,
        )

    def get_snapshots(self) -> List[AccountSnapshot]:
        """전체 자산 스냅샷 목록을 최신순으로 조회합니다.
        
        Returns:
            List[AccountSnapshot]: 최신순 스냅샷 모델 목록.
        """
        return self.db.query(AccountSnapshot).order_by(AccountSnapshot.snapshot_date.desc()).all()

    def get_latest_snapshot_date(self) -> Optional[date]:
        """가장 최근에 기록된 스냅샷 날짜를 조회합니다.
        
        Returns:
            Optional[date]: 가장 최근 스냅샷 날짜 (없으면 None).
        """
        latest_snapshot = self.db.query(AccountSnapshot).order_by(AccountSnapshot.snapshot_date.desc()).first()
        return latest_snapshot.snapshot_date if latest_snapshot else None

    def delete_snapshots_by_date(self, snapshot_date: date) -> bool:
        """지정된 날짜의 모든 계좌 스냅샷 데이터 및 관련 보정 거래를 삭제합니다.
        
        Args:
            snapshot_date (date): 삭제할 스냅샷 기준 일자.
            
        Returns:
            bool: 삭제 성공 여부.
        """
        exists = self.db.query(AccountSnapshot).filter(AccountSnapshot.snapshot_date == snapshot_date).first()
        if not exists:
            return False

        self.delete_snapshots_batch([snapshot_date])
        return True

    def delete_snapshots_batch(self, snapshot_dates: List[date]) -> int:
        """지정된 날짜 목록의 모든 계좌 스냅샷 데이터 및 관련 보정 거래(CASH_ADJUSTMENT)를 일괄 삭제합니다.
        
        Args:
            snapshot_dates (List[date]): 삭제할 스냅샷 기준 일자 목록.
            
        Returns:
            int: 삭제된 스냅샷 레코드 수.
        """
        if not snapshot_dates:
            return 0

        self.db.query(Transaction).filter(
            Transaction.transaction_date.in_(snapshot_dates),
            Transaction.type == "CASH_ADJUSTMENT"
        ).delete(synchronize_session=False)

        deleted_count = self.db.query(AccountSnapshot).filter(
            AccountSnapshot.snapshot_date.in_(snapshot_dates)
        ).delete(synchronize_session=False)

        return deleted_count

    def _calculate_bank_period_metrics(
        self,
        period_txs: List[Transaction],
        usd_rate: float = 1.0,
    ) -> tuple[float, float]:
        """은행 계좌 기간 거래 내역으로부터 (순입출금, 기간수익)을 산출합니다."""
        total_int = sum(tx.total_amount for tx in period_txs if tx.type == "INTEREST")
        total_tx = sum(tx.total_amount for tx in period_txs if tx.type == "TAX")
        total_adj = sum(tx.total_amount for tx in period_txs if tx.type == "CASH_ADJUSTMENT")

        period_deposit = LedgerEngine.calculate_net_deposits(period_txs, usd_rate=usd_rate)
        period_profit = total_int - total_tx + total_adj
        return period_deposit, period_profit

    async def recalculate(self, req: SnapshotRecalculateRequest) -> SnapshotRecalculateResponse:
        """원장 거래 내역을 기반으로 과거 스냅샷의 입출금 및 기간 수익을 일괄 재산출합니다.
        
        Args:
            req (SnapshotRecalculateRequest): 재계산 요청 정보 (from_date, account_id, dry_run).
            
        Returns:
            SnapshotRecalculateResponse: 재계산 평가 결과 및 전/후 차액 diff 목록.
        """
        # 1. 대상 계좌 목록 조회
        acc_query = self.db.query(Account)
        if req.account_id:
            acc_query = acc_query.filter(Account.id == req.account_id)
        accounts = acc_query.all()

        diffs: List[SnapshotRecalculateItemDiff] = []
        total_evaluated = 0
        total_updated = 0

        # 2. 계좌별로 과거부터 최신순으로 스냅샷 순회
        for acc in accounts:
            snapshots = (
                self.db.query(AccountSnapshot)
                .filter(AccountSnapshot.account_id == acc.id)
                .order_by(AccountSnapshot.snapshot_date.asc())
                .all()
            )
            if not snapshots:
                continue

            prev_snap: Optional[AccountSnapshot] = None

            for snap in snapshots:
                is_target = True
                if req.from_date and snap.snapshot_date < req.from_date:
                    is_target = False

                if is_target:
                    total_evaluated += 1

                # 직전 스냅샷 일자
                start_date = prev_snap.snapshot_date if prev_snap else None
                end_date = snap.snapshot_date

                # 기간 내 거래 내역 조회
                period_txs = self.transaction_service.get_period_transactions(acc.id, start_date, end_date)

                new_period_deposit = 0.0
                new_period_profit = 0.0
                new_total_valuation = snap.total_valuation

                if prev_snap is None:
                    # 첫 스냅샷은 시작 기준점이므로 기존 스냅샷 값 유지
                    new_period_deposit = snap.period_deposit or 0.0
                    new_period_profit = snap.total_profit or 0.0
                else:
                    current_usd_rate = self.valuation.resolve_exchange_rate_sync(end_date)
                    if acc.account_type == "BANK":
                        new_period_deposit, new_period_profit = self._calculate_bank_period_metrics(
                            period_txs, usd_rate=current_usd_rate
                        )
                    else:
                        new_period_deposit = LedgerEngine.calculate_net_deposits(
                            period_txs, usd_rate=current_usd_rate
                        )
                        prev_val = prev_snap.total_valuation or 0.0
                        new_period_profit = (snap.total_valuation or 0.0) - (prev_val + new_period_deposit)

                if is_target:
                    old_dep = snap.period_deposit or 0.0
                    old_profit = snap.total_profit or 0.0
                    diff_dep = new_period_deposit - old_dep
                    diff_profit = new_period_profit - old_profit
                    diff_val = 0.0

                    is_changed = abs(diff_dep) > 0.01 or abs(diff_profit) > 0.01

                    if is_changed:
                        total_updated += 1
                        if not req.dry_run:
                            snap.period_deposit = new_period_deposit
                            snap.total_profit = new_period_profit

                    diffs.append(
                        SnapshotRecalculateItemDiff(
                            snapshot_id=snap.id,
                            account_id=acc.id,
                            account_name=acc.name,
                            account_type=acc.account_type,
                            snapshot_date=snap.snapshot_date,
                            old_period_deposit=old_dep,
                            new_period_deposit=new_period_deposit,
                            diff_period_deposit=diff_dep,
                            old_period_profit=old_profit,
                            new_period_profit=new_period_profit,
                            diff_period_profit=diff_profit,
                            old_total_valuation=snap.total_valuation or 0.0,
                            new_total_valuation=new_total_valuation,
                            diff_total_valuation=diff_val,
                            is_changed=is_changed
                        )
                    )

                prev_snap = snap

        if not req.dry_run and total_updated > 0:
            self.db.commit()


        summary_msg = (
            f"[Dry Run] {total_evaluated}개 스냅샷 검토 완료, {total_updated}개 변경 대상 감지"
            if req.dry_run
            else f"{total_evaluated}개 스냅샷 검토 완료, {total_updated}개 스냅샷 갱신 완료"
        )

        return SnapshotRecalculateResponse(
            total_snapshots_evaluated=total_evaluated,
            total_snapshots_updated=total_updated,
            dry_run=req.dry_run,
            diffs=diffs,
            summary_message=summary_msg
        )

