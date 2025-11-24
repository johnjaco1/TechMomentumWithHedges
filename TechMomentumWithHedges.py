from AlgorithmImports import *

class TechMomentumWithHedges(QCAlgorithm):
    """
    Production-ready momentum strategy with defensive engineering
    - Long top momentum tech stocks (dynamic universe)
    - Beta-neutral hedge basket
    - Full error handling and data validation
    - Graceful degradation on data issues
    """

    def Initialize(self):
        self.SetStartDate(2024, 10, 1)
        self.SetCash(1_000_000)
        self.SetBenchmark("SPY")
        self.SetWarmUp(21)  # Warm up indicators with historical data (works in backtest AND live)

        # Core tech universe (will be validated dynamically)
        self.tech_tickers = ["NVDA","AMD","PLTR","TSLA","MSFT","GOOGL","META","AVGO","ARM","SNOW"]
        self.hedge_tickers = ["GLD","TLT","XLU","VNQ","SQQQ"]

        # Add SPY first for scheduling
        self.spy = self.AddEquity("SPY", Resolution.Daily).Symbol

        # Dynamic symbol tracking (handles delistings gracefully)
        self.tech_symbols = {}
        self.hedge_symbols = {}
        self.all_symbols = {}

        # Add securities with error handling
        self._initialize_securities()

        # Indicators - only created for successfully added securities
        self.mom = {}
        self.rsi = {}
        self._initialize_indicators()

        # Beta calculation
        self.returns = {}
        self.last_price = {}
        self._initialize_returns_tracking()

        # Risk management
        self.entry_prices = {}
        self.peak_value = self.Portfolio.TotalPortfolioValue
        self.circuit_breaker = False
        self.min_valid_stocks = 3  # Minimum stocks needed to trade

        # Schedule with error handling
        try:
            self.Schedule.On(self.DateRules.Every(DayOfWeek.Monday), self.TimeRules.AfterMarketOpen("SPY", 10), self.Rebalance)
            self.Schedule.On(self.DateRules.Today, self.TimeRules.AfterMarketOpen("SPY", 1), self.Rebalance)
            self.Schedule.On(self.DateRules.EveryDay("SPY"), self.TimeRules.AfterMarketOpen("SPY", 60), self.RiskCheck)
        except Exception as e:
            self.Debug(f"Scheduling error: {e}")

        self.Debug(f"Initialized with {len(self.tech_symbols)} tech stocks and {len(self.hedge_symbols)} hedges")

    def _initialize_securities(self):
        """Add securities with error handling"""
        for ticker in self.tech_tickers:
            try:
                symbol = self.AddEquity(ticker, Resolution.Daily).Symbol
                self.tech_symbols[ticker] = symbol
                self.all_symbols[ticker] = symbol
            except Exception as e:
                self.Debug(f"Failed to add {ticker}: {e}")
        for ticker in self.hedge_tickers:
            try:
                symbol = self.AddEquity(ticker, Resolution.Daily).Symbol
                self.hedge_symbols[ticker] = symbol
                self.all_symbols[ticker] = symbol
            except Exception as e:
                self.Debug(f"Failed to add hedge {ticker}: {e}")

    def _initialize_indicators(self):
        """Initialize indicators only for valid securities"""
        for ticker, symbol in self.tech_symbols.items():
            try:
                self.mom[ticker] = self.MOMP(symbol, 21, Resolution.Daily)
                self.rsi[ticker] = self.RSI(symbol, 14, MovingAverageType.Wilders, Resolution.Daily)
            except Exception as e:
                self.Debug(f"Failed to create indicators for {ticker}: {e}")

    def _initialize_returns_tracking(self):
        """Initialize return tracking for beta calculation"""
        for ticker in list(self.all_symbols.keys()) + ["SPY"]:
            self.returns[ticker] = RollingWindow[float](60)
            self.last_price[ticker] = None

    def OnData(self, data):
        """Update returns with comprehensive error handling"""
        for ticker, symbol in self.all_symbols.items():
            try:
                if not self.Securities[symbol].HasData:
                    continue
                price = self.Securities[symbol].Close
                if price <= 0:
                    continue
                prev_price = self.last_price.get(ticker)
                if prev_price is not None and prev_price > 0:
                    ret = (price - prev_price) / prev_price
                    if abs(ret) < 0.5:
                        self.returns[ticker].Add(ret)
                self.last_price[ticker] = price
            except Exception:
                continue

        try:
            if self.Securities[self.spy].HasData:
                spy_price = self.Securities[self.spy].Close
                if spy_price > 0:
                    prev_spy = self.last_price.get("SPY")
                    if prev_spy is not None and prev_spy > 0:
                        ret = (spy_price - prev_spy) / prev_spy
                        if abs(ret) < 0.5:
                            self.returns["SPY"].Add(ret)
                    self.last_price["SPY"] = spy_price
        except Exception:
            pass

    def GetBeta(self, ticker):
        """Calculate beta with full error handling"""
        try:
            rw_t = self.returns.get(ticker)
            rw_spy = self.returns.get("SPY")
            if rw_t is None or rw_spy is None:
                return 1.0
            n = min(rw_t.Count, rw_spy.Count)
            if n < 20:
                return 1.0
            r_t = [rw_t[i] for i in range(n)]
            r_spy = [rw_spy[i] for i in range(n)]
            mean_t = sum(r_t) / n
            mean_spy = sum(r_spy) / n
            cov = sum((r_t[i] - mean_t) * (r_spy[i] - mean_spy) for i in range(n))
            var_spy = sum((r_spy[i] - mean_spy) ** 2 for i in range(n))
            if var_spy <= 0:
                return 1.0
            beta = cov / var_spy
            if beta < -2 or beta > 5:
                return 1.0
            return beta
        except Exception:
            return 1.0

    def Rebalance(self):
        """Rebalance with comprehensive error handling and validation"""
        try:
            current_value = self.Portfolio.TotalPortfolioValue
            if current_value > self.peak_value:
                self.peak_value = current_value
                self.circuit_breaker = False
            drawdown = (self.peak_value - current_value) / self.peak_value
            if drawdown > 0.15:
                if not self.circuit_breaker:
                    self.Debug(f"⚠️ CIRCUIT BREAKER: {drawdown*100:.1f}% drawdown")
                    self.circuit_breaker = True
                return

            scores = {}
            for ticker in self.tech_symbols.keys():
                try:
                    if ticker not in self.mom or ticker not in self.rsi:
                        continue
                    if not self.mom[ticker].IsReady or not self.rsi[ticker].IsReady:
                        continue
                    mom_val = self.mom[ticker].Current.Value
                    rsi_val = self.rsi[ticker].Current.Value
                    if mom_val is None or rsi_val is None:
                        continue
                    if mom_val > 0 and 40 < rsi_val < 75:
                        scores[ticker] = mom_val
                except Exception as e:
                    self.Debug(f"Error scoring {ticker}: {e}")
                    continue

            if len(scores) < self.min_valid_stocks:
                self.Debug(f"Only {len(scores)} valid stocks - need {self.min_valid_stocks} minimum. Holding positions.")
                return

            top = sorted(scores, key=scores.get, reverse=True)[:5]
            tech_ratio, hedge_ratio = 0.6, 0.4
            target = {}
            weight_per_tech = tech_ratio / len(top)
            for ticker in top:
                target[ticker] = weight_per_tech

            beta_tech = 0.0
            for ticker in top:
                try:
                    beta_tech += target[ticker] * self.GetBeta(ticker)
                except Exception:
                    continue

            valid_hedges = []
            for ticker in self.hedge_symbols.keys():
                try:
                    symbol = self.hedge_symbols[ticker]
                    if self.Securities[symbol].HasData and self.Securities[symbol].Price > 0:
                        valid_hedges.append(ticker)
                except Exception:
                    continue

            if len(valid_hedges) == 0:
                self.Debug("No valid hedges available")
                valid_hedges = []

            if len(valid_hedges) > 0:
                weight_per_hedge = hedge_ratio / len(valid_hedges)
                for ticker in valid_hedges:
                    target[ticker] = weight_per_hedge
                if "SQQQ" in valid_hedges:
                    try:
                        beta_sqqq = self.GetBeta("SQQQ")
                        if abs(beta_sqqq) > 0.01:
                            delta = -beta_tech / beta_sqqq
                            target["SQQQ"] = max(0, min(0.12, target["SQQQ"] + delta))
                        hedge_sum = sum(target.get(h, 0) for h in valid_hedges)
                        if hedge_sum > 0:
                            for h in valid_hedges:
                                target[h] = target.get(h, 0) * (hedge_ratio / hedge_sum)
                    except Exception as e:
                        self.Debug(f"Beta adjustment error: {e}")

            successful_trades = 0
            failed_trades = 0
            for ticker in list(self.tech_symbols.keys()) + list(self.hedge_symbols.keys()):
                try:
                    if ticker in self.tech_symbols:
                        symbol = self.tech_symbols[ticker]
                    elif ticker in self.hedge_symbols:
                        symbol = self.hedge_symbols[ticker]
                    else:
                        continue
                    new_weight = target.get(ticker, 0)
                    current = 0.0
                    if self.Portfolio[symbol].Invested:
                        current = self.Portfolio[symbol].HoldingsValue / current_value
                    if abs(new_weight - current) > 0.03:
                        if not self.Securities[symbol].HasData:
                            failed_trades += 1
                            continue
                        price = self.Securities[symbol].Price
                        if price <= 0:
                            failed_trades += 1
                            continue
                        self.SetHoldings(symbol, new_weight)
                        successful_trades += 1
                        if ticker in self.tech_symbols and new_weight > current:
                            self.entry_prices[ticker] = price
                except Exception as e:
                    self.Debug(f"Trade execution error for {ticker}: {e}")
                    failed_trades += 1
                    continue

            final_beta = beta_tech
            if len(valid_hedges) > 0:
                try:
                    final_beta += sum(target.get(h, 0) * self.GetBeta(h) for h in valid_hedges)
                except Exception:
                    pass
            self.Debug(f"Rebalance: {len(top)} tech | Beta: {beta_tech:.2f}→{final_beta:.2f} | Trades: {successful_trades} ok, {failed_trades} failed")
        except Exception as e:
            self.Debug(f"Critical rebalance error: {e}")

    def RiskCheck(self):
        """Daily risk checks with error handling"""
        try:
            for ticker in self.tech_symbols.keys():
                try:
                    symbol = self.tech_symbols[ticker]
                    if not self.Portfolio[symbol].Invested:
                        continue
                    entry = self.entry_prices.get(ticker)
                    if not entry or entry <= 0:
                        continue
                    if not self.Securities[symbol].HasData:
                        continue
                    price = self.Securities[symbol].Price
                    if price <= 0:
                        continue
                    pnl = (price - entry) / entry
                    if pnl < -0.10:
                        self.Liquidate(symbol)
                        self.Debug(f"Stop loss: {ticker} at {pnl*100:.1f}%")
                        if ticker in self.entry_prices:
                            del self.entry_prices[ticker]
                    elif pnl > 0.30:
                        qty = self.Portfolio[symbol].Quantity
                        if qty > 0:
                            sell_qty = int(qty * 0.3)
                            if sell_qty > 0:
                                self.MarketOrder(symbol, -sell_qty)
                                self.Debug(f"Take profit: {ticker} at {pnl*100:.1f}%")
                except Exception:
                    continue
        except Exception as e:
            self.Debug(f"Risk check error: {e}")

    def OnEndOfAlgorithm(self):
        """Final summary with error handling"""
        try:
            final_value = self.Portfolio.TotalPortfolioValue
            ret = (final_value / 1_000_000 - 1) * 100
            max_dd = (1 - final_value / self.peak_value) * 100
            self.Debug("=" * 50)
            self.Debug(f"Final Return: {ret:.1f}%")
            self.Debug(f"Max Drawdown: {max_dd:.1f}%")
            self.Debug(f"Final Value: ${final_value:,.0f}")
            self.Debug("=" * 50)
        except Exception as e:
            self.Debug(f"End summary error: {e}")
