 Crypto Market Dashboard

A real-time cryptocurrency analytics dashboard built using FastAPI, SQLite, JavaScript, HTML, CSS, and CoinGecko API.

 Features
 Live cryptocurrency market data
 Top 10 crypto assets
 Price and volume analytics
 Trading strategy signals
 Moving average strategy engine
 Auto-refresh scheduler
 Interactive charts using Chart.js
 FastAPI backend APIs
 SQLite database storage

 Technologies Used
 Python
 FastAPI
 SQLModel
 APScheduler
 SQLite
 NumPy
 Pandas
 JavaScript
 HTML/CSS
 Chart.js

 API Endpoints
 /markets
 /prices
 /history
 /analytics
 /strategy/run
/strategy/results
 /refresh

 How to Run

 Backend
bash
pip install -r requirements.txt
python -m uvicorn main:app --reload
