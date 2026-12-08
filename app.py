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

st.set_page_config(page_title="Aktierankaren Pro", page_icon="📈", layout="centered")

# --- Databas för Sparlistan ---
DB_FILE = "watchlist.json"

def load_watchlist():
    if os.path.exists(DB_FILE):
        with open(DB_FILE, "r") as f:
            try:
                data = json.load(f)
                if isinstance(data, dict):
                    return list(data.keys())
                return data
            except Exception:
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
    except Exception:
        return []

# --- Jämförelseindex (OMXS30 / S&P 500) ---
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
    except Exception:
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
    if num is None or pd.isna(num):
        return "Saknas"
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
    pos_words = [
        'up', 'higher', 'jump', 'surge', 'buy', 'growth', 'profit', 'beat',
        'bull', 'upgrade', 'high', 'dividend', 'upp', 'köp', 'vinst',
        'höjer', 'stiger', 'lyfter', 'rekord', 'soar', 'strong'
    ]
    neg_words = [
        'down', 'lower', 'fall', 'drop', 'plunge', 'sell', 'loss', 'miss',
        'bear', 'downgrade', 'low', 'lawsuit', 'ner', 'sälj', 'förlust',
        'sänker', 'ras', 'rasar', 'stämning', 'böter', 'slump', 'shrink', 'weak'
    ]

    pos_score = sum(
        1 for w in pos_words
        if f" {w} " in f" {title_lower} "
        or title_lower.startswith(f"{w} ")
        or title_lower.endswith(f" {w}")
    )
    neg_score = sum(
        1 for w in neg_words
        if f" {w} " in f" {title_lower} "
        or title_lower.startswith(f"{w} ")
        or title_lower.endswith(f" {w}")
    )

    if pos_score > neg_score:
        return "positive"
    elif neg_score > pos_score:
        return "negative"
    return "neutral"

def get_label(value, metric_type):
    if value is None or pd.isna(value):
        return "(Saknas)"
    if metric_type == 'pe':
        if value < 15:
            return "(Bra 🟢)"
        elif value <= 25:
            return "(Medel 🟡)"
        return "(Dålig 🔴)"
    elif metric_type == 'peg':
        if value < 1.0:
            return "(Bra 🟢)"
        elif value <= 1.5:
            return "(Medel 🟡)"
        return "(Dålig 🔴)"
    elif metric_type == 'div':
        if value > 0.03:
            return "(Bra 🟢)"
        elif value > 0:
            return "(Medel 🟡)"
        return "(Dålig 🔴)"
    elif metric_type == 'rsi':
        if value < 30:
            return "(Bra/Översåld 🟢)"
        elif value <= 70:
            return "(Medel 🟡)"
        return "(Dålig/Överköpt 🔴)"
    elif metric_type == 'trend':
        if value > 0:
            return "(Bra 🟢)"
        return "(Dålig 🔴)"
    elif metric_type == 'roe':
        if value >= 0.15:
            return "(Stark 🟢)"
        elif value >= 0.08:
            return "(Medel 🟡)"
        return "(Svag 🔴)"
    elif metric_type == 'margin':
        if value >= 0.15:
            return "(Hög 🟢)"
        elif value >= 0.05:
            return "(Medel 🟡)"
        return "(Låg 🔴)"
    elif metric_type == 'debt':
        if value < 80:
            return "(Låg 🟢)"
        elif value <= 150:
            return "(Medel 🟡)"
        return "(Hög 🔴)"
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
        if pe < 15:
            positives.append("Låg värdering (P/E under 15).")
        elif pe > 30:
            risks.append("Mycket hög värdering (P/E över 30).")
    if pe is not None and forward_pe is not None and not pd.isna(pe) and not pd.isna(forward_pe) and pe > 0 and forward_pe > 0:
        if forward_pe < pe * 0.85:
            positives.append(f"Vinsten väntas växa kraftigt (Forward P/E {round(forward_pe, 1)} vs P/E {round(pe, 1)}).")
        elif forward_pe > pe * 1.15:
            risks.append(f"Vinsten väntas minska framöver (Forward P/E {round(forward_pe, 1)} är högre än P/E {round(pe, 1)}).")
    if peg is not None and not pd.isna(peg) and peg > 0:
        if peg < 1.0:
            positives.append("Bolaget växer snabbt mot prislappen (PEG under 1.0).")
        elif peg > 2.0:
            risks.append("Tillväxttakten motiverar kanske inte prislappen (PEG över 2.0).")
    if roe is not None and not pd.isna(roe) and roe >= 0.20:
        positives.append(f"Hög kapitalavkastning (ROE {round(roe * 100, 1)}%).")
    if debt_to_equity is not None and not pd.isna(debt_to_equity) and debt_to_equity > 200:
        risks.append(f"Hög skuldsättning (Debt/Equity {round(debt_to_equity, 0)}%).")
    if div is not None and not pd.isna(div) and div > 0.03:
        positives.append(f"Hög direktavkastning ({round(div * 100, 1)}%).")
    elif div is None or pd.isna(div) or div == 0:
        risks.append("Ger ingen utdelning.")
    if ma50 is not None and ma200 is not None and not pd.isna(ma50) and not pd.isna(ma200):
        if ma50 > ma200:
            positives.append("Teknisk styrka: Långsiktig uppåttrend (Golden Cross).")
        else:
            risks.append("Teknisk svaghet: Långsiktig nedåttrend.")
    if rsi is not None and not pd.isna(rsi):
        if rsi < 30:
            positives.append("Kortsiktigt översåld. Kan finnas köpläge.")
        elif rsi > 70:
            risks.append("Kortsiktigt överköpt. Risk för tillfällig rekyl.")
    if beta is not None and not pd.isna(beta) and beta > 1.3:
        risks.append("Hög volatilitet (Beta över 1.3). Svänger mer än börsen.")
    if not positives:
        positives.append("Hittar inga utmärkande styrkor.")
    if not risks:
        risks.append("Hittar inga uppenbara röda flaggor.")
    return positives, risks

def calculate_score_100(pe, peg, dividend, recommendation, rsi, macd_diff, ma50, ma200):
    score = 0
    details = {}

    if pe is not None and not pd.isna(pe) and pe > 0:
        if pe < 15:
            score += 15
            details['P/E'] = "15 p"
        elif 15 <= pe <= 25:
            score += 7
            details['P/E'] = "7 p"
        else:
            details['P/E'] = "0 p"
    else:
        details['P/E'] = "0 p"

    if peg is not None and not pd.isna(peg) and peg > 0:
        if peg < 1.0:
            score += 15
            details['PEG'] = "15 p"
        elif 1.0 <= peg <= 1.5:
            score += 7
            details['PEG'] = "7 p"
        else:
            details['PEG'] = "0 p"
    else:
        details['PEG'] = "0 p"

    if recommendation and isinstance(recommendation, str):
        rec = recommendation.lower()
        if 'strong_buy' in rec:
            score += 20
            details['Analytiker'] = "20 p"
        elif 'buy' in rec:
            score += 15
            details['Analytiker'] = "15 p"
        elif 'hold' in rec:
            score += 5
            details['Analytiker'] = "5 p"
        else:
            details['Analytiker'] = "0 p"
    else:
        details['Analytiker'] = "0 p"

    if macd_diff is not None and not pd.isna(macd_diff):
        if macd_diff > 0:
            score += 15
            details['MACD'] = "15 p"
        else:
            details['MACD'] = "0 p"
    else:
        details['MACD'] = "0 p"

    if ma50 is not None and ma200 is not None and not pd.isna(ma50) and not pd.isna(ma200):
        if ma50 > ma200:
            score += 15
            details['Golden Cross'] = "15 p"
        else:
            details['Golden Cross'] = "0 p"
    else:
        details['Golden Cross'] = "0 p"

    if rsi is not None and not pd.isna(rsi):
        if rsi < 30:
            score += 10
            details['RSI'] = "10 p"
        elif 30 <= rsi <= 70:
            score += 5
            details['RSI'] = "5 p"
        else:
            details['RSI'] = "0 p"
    else:
        details['RSI'] = "0 p"

    if dividend is not None and not pd.isna(dividend) and dividend > 0:
        score += 10
        details['Utdelning'] = "10 p"
    else:
        details['Utdelning'] = "0 p"

    return score, details

def safe_val(val):
    if pd.isna(val):
        return None
    return float(val)

def get_next_earnings_date(ticker, info):
    today = date.today()
    try:
        cal = ticker.calendar
        if isinstance(cal, dict) and 'Earnings Date' in cal:
            dates = cal['Earnings Date']
            if isinstance(dates, list) and len(dates) > 0:
                d = dates[0]
                if isinstance(d, datetime):
                    d = d.date()
                if isinstance(d, date) and d >= today:
                    return d
    except Exception:
        pass
    try:
        ts = info.get('earningsTimestamp') or info.get('earningsTimestampStart')
        if ts:
            d = datetime.fromtimestamp(ts).date()
            if d >= today:
                return d
    except Exception:
        pass
    return None

def compute_historical_scores(hist_5y_data, current_pe, current_peg, dividend, recommendation):
    if hist_5y_data is None or hist_5y_data.empty or len(hist_5y_data) < 200:
        return None

    hist = hist_5y_data.tail(520).copy()
    delta = hist['Close'].diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
    rs = gain / loss
    hist['RSI'] = 100 - (100 / (1 + rs))

    exp1 = hist['Close'].ewm(span=12, adjust=False).mean()
    exp2 = hist['Close'].ewm(span=26, adjust=False).mean()
    hist['MACD_Diff'] = (exp1 - exp2) - (exp1 - exp2).ewm(span=9, adjust=False).mean()
    hist['MA50'] = hist['Close'].rolling(window=50).mean()
    hist['MA200'] = hist['Close'].rolling(window=200).mean()

    try:
        monthly_data = hist.resample('ME').last().tail(12)
    except Exception:
        monthly_data = hist.resample('M').last().tail(12)

    current_price = safe_val(hist['Close'].iloc[-1])
    eps = current_price / current_pe if (current_price and current_pe and current_pe > 0) else None

    swe_months = {
        1: "Januari", 2: "Februari", 3: "Mars", 4: "April",
        5: "Maj", 6: "Juni", 7: "Juli", 8: "Augusti",
        9: "September", 10: "Oktober", 11: "November", 12: "December"
    }
    history_dict = {}

    for dt, row in monthly_data.iterrows():
        close_price = safe_val(row['Close'])
        if not close_price:
            continue
        hist_pe = close_price / eps if eps else None
        hist_div = (dividend * current_price) / close_price if (dividend and current_price) else None
        hist_peg = current_peg * (hist_pe / current_pe) if (current_peg and current_pe and current_pe > 0 and hist_pe) else None
        s, _ = calculate_score_100(
            hist_pe, hist_peg, hist_div, recommendation,
            safe_val(row['RSI']), safe_val(row['MACD_Diff']),
            safe_val(row['MA50']), safe_val(row['MA200'])
        )
        month_str = f"{swe_months[dt.month]} '{str(dt.year)[-2:]}"
        history_dict[month_str] = s

    return history_dict

# --- Huvudfunktion med CENTRAL CACHE ---
@st.cache_data(ttl=300, show_spinner=False)
def fetch_stock_data(ticker_symbol):
    ticker = yf.Ticker(ticker_symbol)

    try:
        hist_5y_data = ticker.history(period="5y")
    except Exception:
        hist_5y_data = pd.DataFrame()

    info = {}
    info_limited = False
    try:
        raw_info = ticker.info
        if isinstance(raw_info, dict) and len(raw_info) > 1:
            info = raw_info
        else:
            info_limited = True
    except Exception:
        info_limited = True

    if hist_5y_data.empty and not info:
        return None

    pe = info.get('trailingPE', None)
    forward_pe = info.get('forwardPE', None)
    peg = info.get('pegRatio', info.get('trailingPegRatio', None))
    div = info.get('dividendYield', None)
    beta = info.get('beta', None)
    recommendation = info.get('recommendationKey', None)
    target_price = info.get('targetMeanPrice', None)

    roe = info.get('returnOnEquity', None)
    profit_margin = info.get('profitMargins', None)
    debt_to_equity = info.get('debtToEquity', None)
    rev_growth = info.get('revenueGrowth', None)
    fcf = info.get('freeCashflow', None)
    short_pct = info.get('shortPercentOfFloat', None)

    current_price = info.get('currentPrice') or info.get('regularMarketPrice') or info.get('previousClose')
    currency = info.get('currency', 'SEK' if ticker_symbol.upper().endswith('.ST') else 'USD')

    week52_high = info.get('fiftyTwoWeekHigh', None)
    week52_low = info.get('fiftyTwoWeekLow', None)
    next_earnings = get_next_earnings_date(ticker, info) if not info_limited else None

    news = {'positive': [], 'negative': [], 'neutral': []}
    try:
        raw_news = ticker.news[:15]
        for n in raw_news:
            title = n.get('title') or n.get('headline')
            if not title:
                continue
            sentiment = analyze_news_sentiment(title)
            if sentiment == 'positive' and len(news['positive']) < 2:
                news['positive'].append(n)
            elif sentiment == 'negative' and len(news['negative']) < 2:
                news['negative'].append(n)
            elif sentiment == 'neutral' and len(news['neutral']) < 3:
                news['neutral'].append(n)
    except Exception:
        pass

    hist_5y_df = pd.DataFrame()
    if not hist_5y_data.empty and 'Close' in hist_5y_data.columns:
        df_tmp = hist_5y_data[['Close']].copy()
        df_tmp['MA50'] = df_tmp['Close'].rolling(window=50).mean()
        df_tmp['MA200'] = df_tmp['Close'].rolling(window=200).mean()
        df_tmp = df_tmp.reset_index()
        df_tmp.columns = ['Datum', 'Pris', 'MA50', 'MA200']
        hist_5y_df = df_tmp

    hist_1y = hist_5y_data.tail(252) if not hist_5y_data.empty else pd.DataFrame()
    rsi = macd_diff = ma50 = ma200 = lower_band = upper_band = rvol = stock_1y_ret = None

    if not hist_1y.empty and len(hist_1y) >= 20:
        if 'Volume' in hist_1y.columns:
            avg_vol_20 = safe_val(hist_1y['Volume'].tail(20).mean())
            latest_vol = safe_val(hist_1y['Volume'].iloc[-1])
            if avg_vol_20 and avg_vol_20 > 0 and latest_vol is not None:
                rvol = latest_vol / avg_vol_20

        first_1y = safe_val(hist_1y['Close'].iloc[0])
        last_1y = safe_val(hist_1y['Close'].iloc[-1])
        if first_1y and first_1y > 0 and last_1y:
            stock_1y_ret = ((last_1y - first_1y) / first_1y) * 100

    if not hist_5y_data.empty and len(hist_5y_data) >= 200:
        delta = hist_5y_data['Close'].diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rsi = safe_val((100 - (100 / (1 + gain / loss))).iloc[-1])

        exp1 = hist_5y_data['Close'].ewm(span=12, adjust=False).mean()
        exp2 = hist_5y_data['Close'].ewm(span=26, adjust=False).mean()
        macd = exp1 - exp2
        macd_diff = safe_val((macd - macd.ewm(span=9, adjust=False).mean()).iloc[-1])
        ma50 = safe_val(hist_5y_data['Close'].rolling(window=50).mean().iloc[-1])
        ma200 = safe_val(hist_5y_data['Close'].rolling(window=200).mean().iloc[-1])

        ma20 = hist_5y_data['Close'].rolling(window=20).mean()
        std20 = hist_5y_data['Close'].rolling(window=20).std()
        lower_band = safe_val((ma20 - 2 * std20).iloc[-1])
        upper_band = safe_val((ma20 + 2 * std20).iloc[-1])

    if current_price is None and not hist_5y_data.empty and 'Close' in hist_5y_data.columns:
        current_price = safe_val(hist_5y_data['Close'].iloc[-1])

    if not hist_1y.empty and 'Close' in hist_1y.columns:
        if week52_high is None:
            week52_high = safe_val(hist_1y['Close'].max())
        if week52_low is None:
            week52_low = safe_val(hist_1y['Close'].min())

    is_swedish = ticker_symbol.upper().endswith(".ST")
    benchmark_name, benchmark_1y_ret = get_benchmark_1y_return(is_swedish)

    score, breakdown = calculate_score_100(pe, peg, div, recommendation, rsi, macd_diff, ma50, ma200)
    positives, risks = generate_insights(pe, forward_pe, peg, div, rsi, ma50, ma200, beta, roe, debt_to_equity)
    historical_scores = compute_historical_scores(hist_5y_data, pe, peg, div, recommendation)

    fetch_time = datetime.now().strftime("%H:%M:%S")

    return {
        'info': info, 'info_limited': info_limited, 'score': score, 'breakdown': breakdown,
        'pe': pe, 'forward_pe': forward_pe, 'peg': peg, 'div': div, 'rsi': rsi, 'ma50': ma50, 'ma200': ma200,
        'roe': roe, 'profit_margin': profit_margin, 'debt_to_equity': debt_to_equity,
        'rev_growth': rev_growth, 'fcf': fcf, 'short_pct': short_pct, 'rvol': rvol,
        'stock_1y_ret': stock_1y_ret, 'benchmark_name': benchmark_name, 'benchmark_1y_ret': benchmark_1y_ret,
        'positives': positives, 'risks': risks, 'lower_band': lower_band, 'upper_band': upper_band,
        'target_price': target_price, 'current_price': current_price, 'currency': currency,
        'week52_high': week52_high, 'week52_low': week52_low, 'next_earnings': next_earnings,
        'hist_5y_df': hist_5y_df, 'historical_scores': historical_scores, 'ticker': ticker_symbol, 'news': news,
        'fetch_time': fetch_time
    }

# --- RENDERING FUNKTION FÖR ANALYS ---
def show_full_analysis(data, ticker, context_key):
    curr_price = data.get('current_price')
    curr_sym = data.get('currency', '')

    if data.get('info_limited'):
        st.info("ℹ️ Yahoo Finance begränsade tillfälligt vissa nyckeltal (t.ex. P/E). Teknisk analys, graf och köpstege visas som vanligt.")

    if curr_price:
        st.subheader(f"Dagens pris: {round(curr_price, 2)} {curr_sym}")
        st.caption(f"🕒 Siffrorna hämtades från börsen: {data.get('fetch_time', 'Okänt')}")

        if data.get('target_price'):
            target = data['target_price']
            upside = ((target - curr_price) / curr_price) * 100
            up_color = "green" if upside > 0 else "red"
            sign = "+" if upside > 0 else ""
            st.markdown(
                f"**Prognos om 1 år (Analytiker):** {round(target, 2)} {curr_sym} "
                f"(<span style='color:{up_color}'>{sign}{round(upside, 1)}%</span>)",
                unsafe_allow_html=True
            )
        else:
            st.markdown("**Prognos om 1 år:** Saknas")

    next_earnings = data.get('next_earnings')
    if next_earnings:
        days_left = (next_earnings - date.today()).days
        date_str = next_earnings.strftime("%Y-%m-%d")
        if 0 <= days_left <= 14:
            st.warning(f"⚠️ **Rapportvarning:** Nästa kvartalsrapport är om **{days_left} dagar** ({date_str}). Räkna med kraftiga kurssvängningar!")
        elif days_left > 14:
            st.caption(f"📅 Nästa kvartalsrapport: {date_str} (om {days_left} dagar)")

    score = data['score']
    color = "green" if score >= 75 else "orange" if score >= 50 else "red"
    st.markdown(f"<h1 style='text-align: center; color: {color}; font-size: 80px;'>{score} / 100</h1>", unsafe_allow_html=True)

    stamp_title, stamp_type, stamp_desc = get_action_stamp(score, curr_price, data.get('ma200'), data.get('rsi'))
    if stamp_type == "success":
        st.success(f"**{stamp_title}** — {stamp_desc}")
    elif stamp_type == "error":
        st.error(f"**{stamp_title}** — {stamp_desc}")
    else:
        st.warning(f"**{stamp_title}** — {stamp_desc}")

    w52_high = data.get('week52_high')
    w52_low = data.get('week52_low')
    if curr_price and w52_high and w52_low and w52_high > w52_low:
        st.markdown("### 🏷️ 52-veckors Rea-mätare")
        pos = min(max((curr_price - w52_low) / (w52_high - w52_low), 0.0), 1.0)
        dist_from_high = ((curr_price - w52_high) / w52_high) * 100
        st.progress(pos)
        c_low, c_mid, c_high = st.columns([2, 3, 2])
        with c_low:
            st.caption(f"Lägsta: **{round(w52_low, 2)}**")
        with c_mid:
            st.markdown(f"<div style='text-align:center; font-size:14px;'><b>{round(dist_from_high, 1)}%</b> från årshögsta</div>", unsafe_allow_html=True)
        with c_high:
            st.markdown(f"<div style='text-align:right; font-size:12px; color:gray;'>Högsta: <b>{round(w52_high, 2)}</b></div>", unsafe_allow_html=True)

    st.markdown("### 💡 Insikter om aktien")
    col_pos, col_neg = st.columns(2)
    with col_pos:
        st.success("**Möjligheter:**\n" + "\n".join([f"- {p}" for p in data['positives']]))
    with col_neg:
        st.error("**Risker:**\n" + "\n".join([f"- {r}" for r in data['risks']]))

    st.markdown("### 🎯 Tekniska Prisnivåer (Köp/Sälj)", help=METRIC_HELP['bollinger'])
    col_buy, col_sell = st.columns(2)
    with col_buy:
        if data['lower_band']:
            st.success(f"**🟢 Köp-stöd:**\n\nRunt **{round(data['lower_band'], 2)} {curr_sym}**")
        else:
            st.success("**🟢 Köp-stöd:** Data saknas")
    with col_sell:
        if data['upper_band']:
            st.error(f"**🔴 Sälj-motstånd:**\n\nRunt **{round(data['upper_band'], 2)} {curr_sym}**")
        else:
            st.error("**🔴 Sälj-motstånd:** Data saknas")

    # --- KÖPSTEGE (DCA-PLAN VID DIPP) ---
    dca_steps = build_dca_plan(curr_price, data.get('lower_band'), data.get('ma200'), w52_low)
    if dca_steps:
        st.markdown("### 🪜 Köpstege vid dipp (DCA-plan)", help=METRIC_HELP['dca'])
        planned_amount = st.number_input(
            "Planerad total investering (t.ex. i kr):",
            min_value=100,
            max_value=10000000,
            value=10000,
            step=1000,
            key=f"dca_amount_{context_key}_{ticker}"
        )
        dca_rows = []
        total_shares = 0.0
        for s in dca_steps:
            belopp = planned_amount * s['andel']
            total_shares += belopp / s['pris']
            diff_pct = ((s['pris'] - curr_price) / curr_price) * 100
            diff_str = f"{round(diff_pct, 1)}%" if diff_pct < -0.1 else "Idag"
            belopp_str = f"{int(round(belopp)):,} kr".replace(",", " ")
            dca_rows.append({
                "Steg": s['steg'],
                "Köp-pris": f"{round(s['pris'], 2)} {curr_sym} ({diff_str})",
                "Andel": f"{int(s['andel'] * 100)}%",
                "Belopp": belopp_str,
                "Nivå / Anledning": s['anledning']
            })
        st.table(pd.DataFrame(dca_rows))
        if total_shares > 0:
            avg_price = planned_amount / total_shares
            gav_discount = ((avg_price - curr_price) / curr_price) * 100
            st.caption(f"💡 **Snittpris (GAV) om alla 3 stegen går in:** **{round(avg_price, 2)} {curr_sym}** ({round(gav_discount, 1)}% lägre än dagens pris).")

    # --- PROFFSDATA MED ?-FÖRKLARINGAR ---
    st.markdown("### 💼 Proffsdata: Kvalitet, Tillväxt & Marknad")
    p_col1, p_col2 = st.columns(2)
    with p_col1:
        st.markdown("**Kvalitet & Skuldsättning**")
        roe_val = f"{round(data['roe'] * 100, 1)}%" if data.get('roe') is not None else "-"
        st.markdown(f"**ROE (Kapitalavk.):** {roe_val} {get_label(data.get('roe'), 'roe')}", help=METRIC_HELP['roe'])

        m_val = f"{round(data['profit_margin'] * 100, 1)}%" if data.get('profit_margin') is not None else "-"
        st.markdown(f"**Vinstmarginal:** {m_val} {get_label(data.get('profit_margin'), 'margin')}", help=METRIC_HELP['margin'])

        d_val = f"{round(data['debt_to_equity'], 1)}%" if data.get('debt_to_equity') is not None else "-"
        st.markdown(f"**Skuldsättning (D/E):** {d_val} {get_label(data.get('debt_to_equity'), 'debt')}", help=METRIC_HELP['debt'])

    with p_col2:
        st.markdown("**Tillväxt & Trading-signaler**")
        rg = data.get('rev_growth')
        if rg is not None:
            rg_sign = "+" if rg > 0 else ""
            rg_str = f"{rg_sign}{round(rg * 100, 1)}%"
        else:
            rg_str = "Saknas"
        st.markdown(f"**Omsättningstillväxt:** {rg_str}", help=METRIC_HELP['rev_growth'])
        st.markdown(f"**Fritt kassaflöde (FCF):** {format_large_number(data.get('fcf'), curr_sym)}", help=METRIC_HELP['fcf'])

        rvol = data.get('rvol')
        if rvol is not None:
            rvol_tag = "🔥 Hög aktivitet" if rvol >= 1.5 else "Normal" if rvol >= 0.7 else "Låg"
            st.markdown(f"**Relativ volym (RVOL):** {round(rvol, 2)}x ({rvol_tag})", help=METRIC_HELP['rvol'])
        else:
            st.markdown("**Relativ volym (RVOL):** Saknas", help=METRIC_HELP['rvol'])

        sp = data.get('short_pct')
        sp_str = f"{round(sp * 100, 2)}%" if sp is not None else "Saknas"
        st.markdown(f"**Blankningsgrad:** {sp_str}", help=METRIC_HELP['short'])

    s_ret = data.get('stock_1y_ret')
    b_ret = data.get('benchmark_1y_ret')
    b_name = data.get('benchmark_name', 'Index')
    if s_ret is not None and b_ret is not None:
        diff = s_ret - b_ret
        s_sign = "+" if s_ret > 0 else ""
        b_sign = "+" if b_ret > 0 else ""
        if diff >= 0:
            st.info(
                f"⚖️ **Slår börsen (1 år):** Aktien är **{s_sign}{round(s_ret, 1)}%** "
                f"jämfört med {b_name} (**{b_sign}{round(b_ret, 1)}%**) → **+{round(diff, 1)} procentenheter** bättre."
            )
        else:
            st.info(
                f"⚖️ **Efter börsen (1 år):** Aktien är **{s_sign}{round(s_ret, 1)}%** "
                f"jämfört med {b_name} (**{b_sign}{round(b_ret, 1)}%**) → **{round(diff, 1)} procentenheter** svagare."
            )

    st.markdown("### 📰 Nyheter & Varningsklockor")
    has_news = False
    if data['news']['positive']:
        has_news = True
        st.success("**🟢 Positiva Nyheter:**")
        for n in data['news']['positive']:
            t = n.get('title') or n.get('headline')
            lnk = n.get('link', '#')
            st.markdown(f"- [{t}]({lnk})")
    if data['news']['negative']:
        has_news = True
        st.error("**🔴 Negativa Nyheter:**")
        for n in data['news']['negative']:
            t = n.get('title') or n.get('headline')
            lnk = n.get('link', '#')
            st.markdown(f"- [{t}]({lnk})")
    if data['news']['neutral']:
        has_news = True
        st.info("**⚪ Övriga aktuella nyheter:**")
        for n in data['news']['neutral']:
            t = n.get('title') or n.get('headline')
            lnk = n.get('link', '#')
            st.markdown(f"- [{t}]({lnk})")
    if not has_news:
        st.write("Hittade inga aktuella nyheter för tillfället.")

    # --- UPPDELNING AV DATA MED ?-FÖRKLARINGAR ---
    st.markdown("### 📊 Uppdelning av data")
    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Faktorer")
        pe_str = round(data['pe'], 2) if data['pe'] else '-'
        fpe_str = round(data['forward_pe'], 2) if data.get('forward_pe') else '-'
        peg_str = round(data['peg'], 2) if data['peg'] else '-'
        div_str = round(data['div'] * 100, 2) if data['div'] else 0
        rsi_str = round(data['rsi'], 0) if data['rsi'] else '-'
        trend_val = (data['ma50'] - data['ma200']) if (data['ma50'] and data['ma200']) else None

        st.markdown(f"**P/E (Idag):** {pe_str} {get_label(data['pe'], 'pe')}", help=METRIC_HELP['pe'])
        st.markdown(f"**Forward P/E (Nästa år):** {fpe_str} {get_label(data.get('forward_pe'), 'pe')}", help=METRIC_HELP['forward_pe'])
        st.markdown(f"**PEG:** {peg_str} {get_label(data['peg'], 'peg')}", help=METRIC_HELP['peg'])
        st.markdown(f"**Utdelning:** {div_str}% {get_label(data['div'], 'div')}", help=METRIC_HELP['div'])
        st.markdown(f"**RSI (14):** {rsi_str} {get_label(data['rsi'], 'rsi')}", help=METRIC_HELP['rsi'])
        st.markdown(f"**Trend:** {get_label(trend_val, 'trend')}", help=METRIC_HELP['trend'])
    with col2:
        st.subheader("Poäng (Totalt)")
        for k, v in data['breakdown'].items():
            st.write(f"**{k}:** {v}")

    st.markdown("---")
    st.markdown("### 📅 Poänghistorik")
    if data['historical_scores']:
        hist_df = pd.DataFrame({
            'Månad': list(data['historical_scores'].keys()),
            'Poäng': list(data['historical_scores'].values())
        })
        bar_chart = alt.Chart(hist_df).mark_bar(color='#2ecc71').encode(
            x=alt.X('Månad', sort=None, title=''),
            y=alt.Y('Poäng', scale=alt.Scale(domain=[0, 100]))
        )
        st.altair_chart(bar_chart, use_container_width=True)

    st.markdown("### 📈 Kursutveckling (5 år), MA50 & MA200")
    df_5y = data.get('hist_5y_df')
    if df_5y is not None and not df_5y.empty:
        df_melted = df_5y.melt('Datum', var_name='Linje', value_name='Värde').dropna()
        chart = alt.Chart(df_melted).mark_line().encode(
            x=alt.X('Datum:T', title=''),
            y=alt.Y('Värde:Q', title=f'Pris ({curr_sym})', scale=alt.Scale(zero=False)),
            color=alt.Color(
                'Linje:N',
                scale=alt.Scale(domain=['Pris', 'MA50', 'MA200'], range=['#3498db', '#2ecc71', '#e67e22']),
                legend=alt.Legend(title="")
            ),
            tooltip=['Datum:T', 'Linje:N', alt.Tooltip('Värde:Q', format='.2f')]
        )
        st.altair_chart(chart, use_container_width=True)

# --- Callback Funktioner ---
def set_analyze_winner(ticker):
    st.session_state.winner_to_analyze = ticker

def clear_analyze_winner():
    st.session_state.winner_to_analyze = None

# --- Session State ---
if 'current_ticker' not in st.session_state:
    st.session_state.current_ticker = None
if 'stock_data' not in st.session_state:
    st.session_state.stock_data = None
if 'watchlist_data' not in st.session_state:
    st.session_state.watchlist_data = {}
if 'search_options' not in st.session_state:
    st.session_state.search_options = []
if 'toplist_results' not in st.session_state:
    st.session_state.toplist_results = []
if 'winners_list' not in st.session_state:
    st.session_state.winners_list = []
if 'winner_to_analyze' not in st.session_state:
    st.session_state.winner_to_analyze = None

tab1, tab2, tab3, tab4 = st.tabs(["🔍 Sök & Analysera", "⭐ Min Sparlista", "🏆 Top listan", "🚀 Vinnarna"])

# --- FLIK 1: Sök & Analysera ---
with tab1:
    st.title("📈 Aktierankaren")
    if st.button("🔄 Rensa appens minne (Hämta allt live igen)"):
        st.cache_data.clear()
        st.success("Minnet är rensat! Nästa sökning hämtas helt live.")

    with st.form("search_form"):
        name_query = st.text_input("1. Sök företagsnamn eller ticker:", "")
        search_submitted = st.form_submit_button("Sök i registret")
        if search_submitted and name_query:
            with st.spinner("Letar upp aktien..."):
                st.session_state.search_options = search_ticker_by_name(name_query)

    if st.session_state.search_options:
        selected_option = st.selectbox("2. Välj rätt aktie från listan:", st.session_state.search_options)
        ticker_to_analyze = selected_option.split(" - ")[0]
        if st.button("Hämta Ranking", type="primary"):
            with st.spinner(f"Analyserar {ticker_to_analyze}..."):
                st.session_state.current_ticker = ticker_to_analyze
                data = fetch_stock_data(ticker_to_analyze)
                if data:
                    st.session_state.stock_data = data
                else:
                    st.error("Kunde tyvärr inte hämta data för denna aktie just nu.")

    if st.session_state.current_ticker and st.session_state.stock_data:
        data = st.session_state.stock_data
        ticker = st.session_state.current_ticker
        st.markdown("---")
        st.header(data['info'].get('shortName') or data['info'].get('longName') or ticker)

        watchlist = load_watchlist()
        if ticker not in watchlist:
            if st.button("⭐ Spara till Watchlist", key="save_btn_search"):
                watchlist.append(ticker)
                save_watchlist(watchlist)
                st.success(f"{ticker} sparades i din lista!")
                st.rerun()
        else:
            st.info("⭐ Sparad i din Watchlist")

        show_full_analysis(data, ticker, "search")

# --- FLIK 2: Min Sparlista ---
with tab2:
    st.title("⭐ Min Sparlista")
    watchlist = load_watchlist()
    if len(watchlist) == 0:
        st.write("Din sparlista är tom.")
    else:
        if st.button("🔄 Uppdatera alla poäng", key="update_all"):
            st.cache_data.clear()
            for ticker_symbol in watchlist:
                with st.spinner(f"Hämtar data för {ticker_symbol}..."):
                    data = fetch_stock_data(ticker_symbol)
                    if data:
                        st.session_state.watchlist_data[ticker_symbol] = data

        st.markdown("---")
        for ticker in watchlist:
            col_name, col_score, col_del = st.columns([5, 3, 1])
            data = st.session_state.watchlist_data.get(ticker)
            with col_name:
                if data:
                    price_str = f" | {round(data['current_price'], 2)} {data.get('currency', '')}" if data.get('current_price') else ""
                    st.markdown(f"**{ticker}** - {data['info'].get('shortName', '')}{price_str}")
                else:
                    st.markdown(f"**{ticker}**")
            with col_score:
                if data:
                    score = data['score']
                    color = "green" if score >= 75 else "orange" if score >= 50 else "red"
                    st.markdown(f"<span style='color:{color}; font-weight:bold; font-size:18px;'>{score} / 100</span>", unsafe_allow_html=True)
                else:
                    st.markdown("*(Inte uppdaterad)*")
            with col_del:
                if st.button("❌", key=f"del_{ticker}"):
                    watchlist.remove(ticker)
                    save_watchlist(watchlist)
                    if ticker in st.session_state.watchlist_data:
                        del st.session_state.watchlist_data[ticker]
                    st.rerun()
            if data:
                with st.expander("Visa insikter & Prisnivåer"):
                    if data.get('target_price') and data.get('current_price'):
                        upside = ((data['target_price'] - data['current_price']) / data['current_price']) * 100
                        sign = "+" if upside > 0 else ""
                        st.markdown(f"**Prognos om 1 år:** {round(data['target_price'], 2)} {data.get('currency', '')} ({sign}{round(upside, 1)}%)")
                    col_pos, col_neg = st.columns(2)
                    with col_pos:
                        st.success("\n".join([f"- {p}" for p in data['positives']]))
                        if data['lower_band']:
                            st.write(f"**Köp-stöd:** ~{round(data['lower_band'], 2)}")
                    with col_neg:
                        st.error("\n".join([f"- {r}" for r in data['risks']]))
                        if data['upper_band']:
                            st.write(f"**Sälj-motstånd:** ~{round(data['upper_band'], 2)}")
                    pe_s = round(data['pe'], 2) if data['pe'] else '-'
                    fpe_s = round(data['forward_pe'], 2) if data.get('forward_pe') else '-'
                    peg_s = round(data['peg'], 2) if data['peg'] else '-'
                    div_s = round(data['div'] * 100, 2) if data['div'] else 0
                    st.write(f"**Snabbfakta:** P/E: {pe_s} | Fwd P/E: {fpe_s} | PEG: {peg_s} | Utdelning: {div_s}%")
            st.markdown("---")

# --- FLIK 3: Top Listan ---
with tab3:
    st.title("🏆 Top listan")
    exchange_choice = st.selectbox(
        "Vilken marknad vill du scanna?",
        ["Stockholmsbörsen (Top 25)", "Nasdaq US (Top 25 Tech)"],
        key="toplist_select"
    )

    if st.button("🔍 Scanna Marknaden (Tar ca 15 sekunder)", type="primary"):
        st.cache_data.clear()
        tickers_to_scan = STHLM_TICKERS if "Stockholm" in exchange_choice else NASDAQ_TICKERS
        my_bar = st.progress(0, text="Skannar bolagen...")
        results = []
        for i, ticker in enumerate(tickers_to_scan):
            data = fetch_stock_data(ticker)
            if data:
                results.append(data)
            time.sleep(0.5)
            my_bar.progress((i + 1) / len(tickers_to_scan), text=f"Analyserar {ticker} ({i + 1}/{len(tickers_to_scan)})...")

        top_10 = sorted(results, key=lambda x: x['score'], reverse=True)[:10]
        st.session_state.toplist_results = top_10
        my_bar.empty()
        st.success("Skanning klar!")

    if st.session_state.toplist_results:
        st.markdown(f"### 🔥 Topp 10: {exchange_choice}")
        watchlist = load_watchlist()
        for rank, data in enumerate(st.session_state.toplist_results, 1):
            ticker = data['ticker']
            score = data['score']
            name = data['info'].get('shortName') or data['info'].get('longName') or ticker
            color = "green" if score >= 75 else "orange" if score >= 50 else "red"

            with st.container():
                price_str = f" | {round(data['current_price'], 2)} {data.get('currency', '')}" if data.get('current_price') else ""
                st.markdown(f"#### #{rank} | {name} ({ticker}){price_str}")

                col1, col2, col3 = st.columns([2, 4, 2])
                with col1:
                    st.markdown(f"<h2 style='color: {color}; margin-top:0;'>{score}/100</h2>", unsafe_allow_html=True)
                with col2:
                    pe_t = round(data['pe'], 1) if data['pe'] else '-'
                    rsi_t = round(data['rsi'], 0) if data['rsi'] else '-'
                    st.write(f"**P/E:** {pe_t} | **RSI:** {rsi_t}")
                    trend_val = (data['ma50'] - data['ma200']) if (data['ma50'] and data['ma200']) else None
                    st.write(f"**Trend:** {get_label(trend_val, 'trend').replace('(', '').replace(')', '')}")
                with col3:
                    if ticker not in watchlist:
                        if st.button("⭐ Spara", key=f"top_{ticker}"):
                            watchlist.append(ticker)
                            save_watchlist(watchlist)
                            st.success("Sparad!")
                            st.rerun()
                    else:
                        st.markdown("⭐ *Sparad*")

                with st.expander(f"📊 Visa hela analysen för {name}"):
                    show_full_analysis(data, ticker, f"top_list_{ticker}")
                st.markdown("---")

# --- FLIK 4: Vinnarna ---
with tab4:
    st.title("🚀 Vinnarna (Momentum)")

    if st.session_state.winner_to_analyze:
        ticker = st.session_state.winner_to_analyze
        st.button("⬅️ Tillbaka till Vinnarlistan", on_click=clear_analyze_winner, type="primary")
        st.markdown("---")

        with st.spinner(f"Hämtar djupanalys för {ticker}..."):
            try:
                data = fetch_stock_data(ticker)
                if data:
                    st.header(data['info'].get('shortName') or data['info'].get('longName') or ticker)
                    watchlist = load_watchlist()
                    if ticker not in watchlist:
                        if st.button("⭐ Spara till Watchlist", key="save_btn_winner"):
                            watchlist.append(ticker)
                            save_watchlist(watchlist)
                            st.success(f"{ticker} sparades i din lista!")
                            st.rerun()
                    else:
                        st.info("⭐ Sparad i din Watchlist")

                    show_full_analysis(data, ticker, f"winner_view_{ticker}")
                else:
                    st.error("Kunde tyvärr inte hämta djupdata för denna aktie just nu.")
            except Exception:
                st.error("Ett tekniskt fel uppstod vid hämtningen från Yahoo Finance. Försök med en annan aktie!")

    else:
        st.write("Skanna snabbt 50 stora bolag för att se vilka som ökat mest i värde de senaste 3 månaderna.")
        winner_market = st.selectbox(
            "Vilken marknad vill du scanna efter vinnare?",
            ["Sverige", "Nasdaq"],
            key="winner_select"
        )

        if st.button("Hämta Vinnare (3 månader)"):
            with st.spinner("Skannar prisutvecklingen (tar ca 2-3 sekunder)..."):
                st.session_state.winners_list = get_top_winners(winner_market)

        if st.session_state.winners_list:
            st.markdown("### 🔥 Topp 30 (Högst avkastning 3 mån)")
            st.markdown("---")

            for rank, (ticker, pct) in enumerate(st.session_state.winners_list, 1):
                col1, col2, col3 = st.columns([1, 4, 3])
                with col1:
                    st.markdown(f"### #{rank}")
                with col2:
                    st.markdown(f"**{ticker}**<br>🟢 Upp {round(pct, 1)}%", unsafe_allow_html=True)
                with col3:
                    st.button(
                        "📊 Analysera",
                        key=f"btn_analyze_{ticker}",
                        on_click=set_analyze_winner,
                        args=(ticker,),
                        use_container_width=True
                    )
                st.markdown("---")
