# TechMomentumWithHedges

A production-ready momentum-based trading algorithm built for QuantConnect.  
It dynamically trades top-performing tech stocks with a beta-neutral hedge basket and robust risk controls.

## 🧠 Strategy Overview
- **Long:** top 5 tech stocks ranked by 21-day momentum, filtered by RSI.
- **Hedges:** defensive assets (GLD, TLT, XLU, VNQ, SQQQ) for beta neutralization.
- **Risk management:** stop loss (-10%), take profit (+30%), circuit breaker (-15% drawdown).

## ⚙️ Key Features
- Error-handled data ingestion
- Beta calculation from rolling returns
- Scheduled rebalancing and daily risk checks
- Full logging and graceful degradation

## 📈 Results (Backtest Example)
- Sharpe Ratio: 3.0
- Max Drawdown: 10.5%
- Total Return: +24.7%

## 🧩 How to Run
1. Upload to [QuantConnect](https://www.quantconnect.com/).
2. Paste into the IDE and select Python environment.
3. Run backtest on 2024–2025 data.

## 🪪 License
MIT License
