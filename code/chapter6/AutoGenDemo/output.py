"""比特币价格实时看板（Streamlit）。

运行方式: streamlit run output.py
注意：这是 Streamlit 应用，用 `python output.py` 跑不会有任何界面。
"""

from datetime import datetime, timedelta, timezone

import requests
import streamlit as st

API_URL = (
    "https://api.coingecko.com/api/v3/simple/price"
    "?ids=bitcoin&vs_currencies=usd&include_24hr_change=true"
)
CST = timezone(timedelta(hours=8))  # 中国标准时间 UTC+8


@st.cache_data(ttl=60, show_spinner=False)
def get_bitcoin_price():
    """返回 (当前价格, 24h 涨跌幅百分比)；失败时返回 (None, None)。

    用 ttl=60 做缓存，避免每次重跑都打外部接口；点刷新按钮时清缓存。
    """
    try:
        response = requests.get(API_URL, timeout=10)
        response.raise_for_status()
        data = response.json()["bitcoin"]
        return data["usd"], data["usd_24h_change"]
    except (requests.RequestException, KeyError, ValueError) as exc:
        st.error(f"获取价格失败: {exc}")
        return None, None


st.title("实时比特币价格")
st.subheader("获取最新的比特币价格信息及其 24 小时价格变化趋势")

# 点击按钮本身就会让脚本从头重跑一遍，所以只需清缓存，不用再调 rerun。
# （原来的 st.experimental_rerun 在 Streamlit 1.67 已被移除，会直接报错）
if st.button("🔄 刷新价格"):
    st.cache_data.clear()

with st.spinner("加载中..."):
    current_price, change_pct = get_bitcoin_price()

if current_price is None:
    st.error("无法获取数据，请稍后重试。")
else:
    if change_pct is None:
        st.metric("当前价格 (USD)", f"${current_price:,.2f}")
    else:
        # 由涨跌幅反推 24 小时前的价格，得到涨跌额
        prev_price = current_price / (1 + change_pct / 100) if change_pct != -100 else current_price
        col_price, col_change = st.columns(2)
        col_price.metric(
            "当前价格 (USD)",
            f"${current_price:,.2f}",
            f"{change_pct:+.2f}%",
        )
        col_change.metric(
            "24 小时涨跌额 (USD)",
            f"{current_price - prev_price:+,.2f}",
        )
        st.metric("24 小时涨跌幅", f"{change_pct:+.2f}%")

    st.caption(f"更新时间：{datetime.now(CST):%Y-%m-%d %H:%M:%S} (UTC+8)")
