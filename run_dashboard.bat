@echo off
REM Chay dashboard theo doi gia laptop
if not exist data\laptop_prices.db python main.py seed
streamlit run app.py
