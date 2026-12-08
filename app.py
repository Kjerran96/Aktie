import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import requests
import json
import os
import altair as alt
import time
from datetime import datetime, date

# --- Databas för Sparlistan ---
DB_FILE = "watchlist.json"

def load_watchlist():
    if os.path.exists(DB_FILE):
        with open(DB_FILE, "r") as f:
            try:
                data = json.load(f)
                if isinstance(data, dict): return list(data.keys())
                return data
            except:
                return []
    return []

def save_watchlist(watchlist):
    with open(DB_FILE, "w") as f:
        json.dump(watchlist, f)

# --- Förklaringar för nybörjare (visas vid klick/hover på ?-ikonen) ---
METRIC_HELP = {
    'pe': "P/E (Price/Earnings) visar hur många årsvinster du betalar för aktien. Lägre är ofta billigare (under 15 anses lågt), medan snabbväxande techbolag ofta har högre P/E.",
    'forward_pe': "Forward P/E baseras på den vinst analytikerna tror att bolaget gör nästa år. Om Forward P/E är lägre än dagens P/E betyder det att vinsten förväntas växa.",
    'peg': "PEG-talet jämför P/E-talet med bolagets vinsttillväxt. Under 1,0 betyder att aktien kan vara billig i förhållande till hur snabbt bolaget växer.",
    'div': "Direktavkastning visar hur många procent av aktiekursen bolaget delar ut i kontanter varje år. Över 3 % anses vara en bra utdelning.",
    'rsi': "RSI (Relative Strength Index, 0–100) mäter om aktien stigit eller fallit för snabbt. Under 30 = översåld (möjligt köpläge). Över 70 = överköpt (risk för rekyl).",
    'trend': "Jämför 50-dagars medelvärde (MA50) med 200-dagars (MA200). När MA50 ligger över MA200 (Golden Cross) är aktien i en stark långsiktig uppåttrend.",
    'roe': "ROE (Return on Equity) visar hur bra bolaget är på att skapa vinst av ägarnas pengar. Över 15 % tyder på ett mycket lönsamt kvalitetsbolag.",
    'margin': "Vinstmarginal visar hur många procent av varje försäljningskrona som blir kvar som ren vinst. Hög marginal (över 15 %) ger en bra buffert i sämre tider.",
    'debt': "Debt/Equity (Skuldsättningsgrad) visar hur mycket skulder bolaget har jämfört med eget kapital. Under 80 % är tryggt; över 150–200 % innebär högre risk vid höga räntor.",
    'rev_growth': "Omsättningstillväxt visar hur mycket bolagets totala försäljning har ökat (eller minskat) jämfört med året innan. Positiv tillväxt visar att efterfrågan ökar.",
    'fcf': "Fritt kassaflöde (Free Cash Flow) är de riktiga pengar som blir kvar i kassan efter alla utgifter och investeringar. Positivt kassaflöde behövs för utdelning och tillväxt.",
    'rvol': "Relativ volym jämför dagens handelsvolym med snittet de senaste 20 dagarna. Över 1,5x betyder att ovanligt många köper/säljer just nu (ofta stora investerare).",
    'short': "Blankningsgrad visar hur stor andel av aktierna som är lånade för att satsa på kursfall. Låg siffra är tryggare; hög siffra (över 10 %) innebär stor skepsis på marknaden.",
    'bollinger': "Räknas ut med Bollingerband (20 dagar). Köp-stöd är den nedre gränsen där aktien ofta studsar uppåt, och sälj-motstånd är taket där den ofta tar paus.",
    'dca': "Dollar Cost Averaging (köpstege) innebär att du delar upp ditt köp i flera steg (25% / 35% / 40%) och köper mer om aktien faller till viktiga tekniska nivåer. Det sänker ditt snittpris (GAV) och minskar risken att köpa på toppen."
}

# --- Listor för Skanning ---
STHLM_TICKERS = [
    "VOLV-B.ST", "INVE-B.ST", "ATCO-A.ST", "HM-B.ST", "SEB-A.ST", 
    "SHB-A.ST", "SWED-A.ST", "ERIC-B.ST", "ASSA-B.ST", "EVO.ST", 
    "HEXA-B.ST", "SAND.ST", "NIBE-B.ST", "SCA-B.ST", "TELIA.ST", 
    "ALFA.ST", "SKF-B.ST", "BOL.ST", "GETI-B.ST", "SINCH.ST",
    "KINV-B.ST", "LATB.ST", "EPI-A.ST", "INDU-C.ST", "SAAB-B.ST"
]

NASDAQ_TICKERS = [
    "AAPL", "MSFT", "GOOGL", "AMZN", "NVDA", "META", "TSLA", 
    "NFLX", "ADBE", "AMD", "INTC", "CSCO", "PEP", "AVGO", 
    "TXN", "QCOM", "COST", "AMGN", "INTU", "SBUX", "PYPL",
    "AMAT", "MU", "CRWD", "PANW"
]

STHLM_EXPANDED = STHLM_TICKERS + [
    "CAST.ST", "BALD-B.ST", "SBB-B.ST", "FABG.ST", "WALL-B.ST", 
    "NYF.ST", "DIOS.ST", "CORE-A.ST", "NP3.ST", "CATE.ST", 
    "SSAB-B.ST", "RESURS.ST", "FORTNOX.ST", "HMS.ST", "VITR.ST", 
    "MIPS.ST", "SECT-B.ST", "INSTAL.ST", "THULE.ST", "LIFCO-B.ST", 
    "AAK.ST", "AXFO.ST", "DOMETIC.ST", "HUFV-A.ST", "NENT.ST"
]

NASDAQ_EXPANDED = NASDAQ_TICKERS + [
    "SNOW", "PLTR", "DDOG", "ZM", "SQ", "UBER", "ROKU", "DOCU", 
    "TWLO", "PINS", "SHOP", "SPOT", "COIN", "DKNG", "HOOD", 
    "RBLX", "U", "AFRM", "PATH", "MDB", "NET", "OKTA", "TEAM", "WDAY", "MRVL"
]

# --- Sökmotor ---
@st.cache_data(ttl=3600, show_spinner=False)
def search_ticker_by_name(query):
    url = f"https://query2.finance.yahoo.com/v1/finance/search?q={query}&quotesCount=10"
    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
    try:
        resp = requests.get(url, headers=headers, timeout=10)
        data = resp.json()
        results = []
        for quote in data.get('quotes', []):
            symbol = quote.get('symbol')
            name = quote.get('shortname', quote.get('longname', 'Okänt namn'))
            exch = quote.get('exchDisp', 'Okänd börs')
            if symbol:
                results.append(f"{symbol} - {name} ({exch})")
        return results
    except:
        return []

# --- Jämförelseindex (OMXS30 / S&P 500) med egen cache ---
@st.cache_data(ttl=1800, show_spinner=False)
def get_benchmark_1y_return(is_swedish):
    idx_ticker = "^OMX" if is_swedish else "^GSPC"
    idx_name = "OMXS30" if is_swedish else "S&P 500"
    try:
        hist = yf.Ticker(idx_ticker).history(period="1y")
        if not hist.empty and len(hist) > 10:
            first = float(hist['Close'].iloc[0])
            last = float(hist['Close'].iloc[-1])
            if first > 0:
                return idx_name, ((last - first) / first) * 100
    except:
        pass
    return idx_name, None

# --- Blixtsnabb Pris-skanner för Vinnar-fliken ---
@st.cache_data(ttl=1800, show_spinner=False)
def get_top_winners(market):
    tickers = STHLM_EXPANDED if market == "Sverige" else NASDAQ_EXPANDED
    df = yf.download(tickers, period="3mo", progress=False)
    if 'Close' in df:
        df = df['Close']
    
    returns = {}
    for ticker in tickers:
        if ticker in df.columns:
            col_data = df[ticker].dropna()
            if len(col_data) > 0:
                first = col_data.iloc[0]
                last = col_data.iloc[-1]
                if first > 0:
                    ret = ((last - first) / first) * 100
                    returns[ticker] = float(ret)
                    
    sorted_tickers = sorted(returns.items(), key=lambda x: x[1], reverse=True)[:30]
    return sorted_tickers

# --- Hjälpfunktioner ---
def format_large_number(num, currency=""):
    if num is None or pd.isna(num): return "Saknas"
    abs_num = abs(num)
    sign = "-" if num < 0 else ""
    if abs_num >= 1e9:
        return f"{sign}{round(abs_num / 1e9, 2)} mdr {currency}".strip()
    elif abs_num >= 1e6:
        return f"{sign}{round(abs_num / 1e6, 1)} mn {currency}".strip()
    else:
        return f"{sign}{round(abs_num, 0)} {currency}".strip()

def build_dca_plan(curr_price, lower_band, ma200, week52_low):
    if not curr_price or curr_price <= 0:
        return []

    if lower_band and (curr_price * 0.85 <= lower_band < curr_price * 0.99):
        p1 = lower_band
        r1 = "Tekniskt stöd (Bollinger-botten)"
    else:
        p1 = curr_price
        r1 = "Dagens kurs (startpost)"

    if ma200 and (p1 * 0.75 <= ma200 <= p1 * 0.96):
        p2 = ma200
        r2 = "200-dagarslinjen (MA200)"
    else:
        p2 = p1 * 0.92
        r2 = "Dipp (-8 % från Steg 1)"

    if week52_low and (p2 * 0.75 <= week52_low <= p2 * 0.95):
        p3 = week52_low
        r3 = "Nära 52-veckors lägsta"
    else:
        p3 = p2 * 0.90
        r3 = "Djupare dipp (-10 % från Steg 2)"

    return [
        {"steg": "Steg 1", "pris": p1, "andel": 0.25, "anledning": r1},
        {"steg": "Steg 2", "pris": p2, "andel": 0.35, "anledning": r2},
        {"steg": "Steg 3", "pris": p3, "andel": 0.40, "anledning": r3},
    ]

def analyze_news_sentiment(title):
    title_lower = title.lower()
    pos_words = ['up', 'higher', 'jump', 'surge', 'buy', 'growth', 'profit', 'beat', 'bull', 'upgrade', 'high', 'dividend', 'upp', 'köp', 'vinst', 'höjer', 'stiger', 'lyfter', 'rekord', 'soar', 'strong']
    neg_words = ['down', 'lower', 'fall', 'drop', 'plunge', 'sell', 'loss', 'miss', 'bear', 'downgrade', 'low', 'lawsuit', 'ner', 'sälj', 'förlust', 'sänker', 'ras', 'rasar', 'stämning', 'böter', 'slump', 'shrink', 'weak']
    
    pos_score = sum(1 for w in pos_words if f" {w} " in f" {title_lower} " or title_lower.startswith(f"{w} ") or title_lower.endswith(f" {w}"))
    neg_score = sum(1 for w in neg_words if f" {w} " in f" {title_lower} " or title_lower.startswith(f"{w} ") or title_lower.endswith(f" {w}"))
    
    if pos_score > neg_score: return "positive"
    elif neg_score > pos_score: return "negative"
    else: return "neutral"

def get_label(value, metric_type):
    if value is None or pd.isna(value): return "(Saknas)"
    if metric_type == 'pe':
        if value < 15: return "(Bra 🟢)"
        elif value <= 25: return "(Medel 🟡)"
        else: return "(Dålig 🔴)"
    elif metric_type == 'peg':
        if value < 1.0: return "(Bra 🟢)"
        elif value <= 1.5: return "(Medel 🟡)"
        else: return "(Dålig 🔴)"
    elif metric_type == 'div':
        if value > 0.03: return "(Bra 🟢)" 
        elif value > 0: return "(Medel 🟡)"
        else: return "(Dålig 🔴)"
    elif metric_type == 'rsi':
        if value < 30: return "(Bra/Översåld 🟢)"
        elif value <= 70: return "(Medel 🟡)"
        else: return "(Dålig/Överköpt 🔴)"
    elif metric_type == 'trend':
        if value > 0: return "(Bra 🟢)"
        else: return "(Dålig 🔴)"
    elif metric_type == 'roe':
        if value >= 0.15: return "(Stark 🟢)"
        elif value >= 0.08: return "(Medel 🟡)"
        else: return "(Svag 🔴)"
    elif metric_type == 'margin':
        if value >= 0.15: return "(Hög 🟢)"
        elif value >= 0.05: return "(Medel 🟡)"
        else: return "(Låg 🔴)"
    elif metric_type == 'debt':
        if value < 80: return "(Låg 🟢)"
        elif value <= 150: return "(Medel 🟡)"
        else: return "(Hög 🔴)"
    return ""

def get_action_stamp(score, current_price, ma200, rsi):
    below_ma200 = (current_price is not None and ma200 is not None and current_price < ma200)
    overbought = (rsi is not None and rsi > 70)

    if score >= 70 and not below_ma200 and not overbought:
        return "🟢 BRA KÖPLÄGE", "success", "Hög poäng och stabil trend över 200-dagarslinjen."
    elif score < 45 or (below_ma200 and score < 60):
        return "🔴 UNDVIK / SÄLJ JUST NU", "error", "Låg poäng eller svag huvudtrend under 200-dagarslinjen."
    else:
        reason = "Överköpt (hög RSI) – invänta gärna en rekyl." if overbought else "Blandade signaler – håll under bevakning."
        return "🟡 AVVAKTA / BEVAKA", "warning", reason

def generate_insights(pe, forward_pe, peg, div, rsi, ma50, ma200, beta, roe, debt_to_equity):
    positives, risks = [], []
    if pe is not None and not pd.isna(pe) and pe > 0:
        if pe < 15: positives.append("Låg värdering (P/E under 15).")
        elif pe > 30: risks.append("Mycket hög värdering (P/E över 30).")
    if pe is not None and forward_pe is not None and not pd.isna(pe) and not pd.isna(forward_pe) and pe > 0 and forward_pe > 0:
        if forward_pe < pe * 0.85:)
            positives.append(f"Vinsten väntas växa kraftigt (Forward P/E {round(forward_pe, 1)} vs P/E {round(pe,)
