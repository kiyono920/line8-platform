# -*- coding: utf-8 -*-
"""
上海地铁8号线客流分析与可视化平台
运行：python -m streamlit run app.py
"""
import io

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import core as C

st.set_page_config(page_title="上海地铁8号线客流分析平台", page_icon="🚇", layout="wide")

TYPE_COLOR = {
    "工作日": "#2f6db3", "普通周末": "#e67e22", "清明假期": "#c0392b",
}
PALETTE = px.colors.qualitative.Set2


# ---------------------------------------------------------------- 公共组件
def require_data():
    if not C.data_ready():
        st.error("未找到数据文件。请先在平台目录下运行 `python 准备数据.py`，"
                 "或设置环境变量 LINE8_DATA_DIR 指向数据目录。")
        st.stop()


def line_chart(x, y_list, labels, title, color_map=None, xlabel="", ylabel="人次"):
    fig = go.Figure()
    for y, lab in zip(y_list, labels):
        col = (color_map or {}).get(lab)
        fig.add_trace(go.Scatter(x=x, y=y, name=lab, mode="lines+markers" if len(x) < 40 else "lines",
                                 line=dict(color=col, width=2)))
    fig.update_layout(title=title, xaxis_title=xlabel, yaxis_title=ylabel,
                      hovermode="x unified", height=420, margin=dict(l=10, r=10, t=48, b=10),
                      legend=dict(orientation="h", y=-0.18))
    return fig


def line_map(df, value_col, title, unit="人次/日"):
    """按线路顺序绘制的站点串线图"""
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=df["序号"], y=[0] * len(df), mode="lines",
                             line=dict(color="#9aa7b4", width=4), showlegend=False))
    fig.add_trace(go.Scatter(
        x=df["序号"], y=[0] * len(df), mode="markers",
        marker=dict(size=(df[value_col] / df[value_col].max() * 30 + 9),
                    color=df[value_col], colorscale="Blues", showscale=True,
                    colorbar=dict(title=unit, len=.65, thickness=12)),
        hovertext=[f"{r['站名']}：{r[value_col]:,.0f} {unit}" for _, r in df.iterrows()],
        hoverinfo="text", showlegend=False,
    ))
    for i, (_, r) in enumerate(df.iterrows()):
        fig.add_annotation(x=r["序号"], y=-0.09 if i % 2 == 0 else -0.34, text=r["站名"],
                           showarrow=False, textangle=-90, font=dict(size=9, color="#333"),
                           xanchor="center", yanchor="top")
    fig.update_layout(title=title, height=430, margin=dict(l=10, r=70, t=60, b=10),
                      yaxis=dict(visible=False, range=[-0.78, 0.28]),
                      xaxis=dict(title="站点序号（市光路 → 沈杜公路）", showgrid=False,
                                 zeroline=False, range=[0.4, 29.6]))
    fig.update_xaxes(tickmode="array", tickvals=list(range(1, 30, 2)))
    return fig


def download(df: pd.DataFrame, name: str, key: str, fmt="csv"):
    if fmt == "csv":
        buf = io.StringIO()
        df.to_csv(buf, index=False, encoding="utf-8-sig")
        data, mime, ext = buf.getvalue(), "text/csv", "csv"
    else:
        buf = io.BytesIO()
        df.to_excel(buf, index=False, sheet_name="数据")
        data, mime, ext = buf.getvalue(), "application/vnd.ms-excel", "xlsx"
    st.download_button(f"导出 {name}.{ext}", data, file_name=f"{name}.{ext}",
                       mime=mime, key=key)


# ---------------------------------------------------------------- 侧栏
require_data()

st.sidebar.title("🚇 上海地铁8号线")
st.sidebar.caption("客流分析与可视化平台 · 2015年4月")
page = st.sidebar.radio("功能模块", [
    "① 数据管理", "② 客流查询", "③ 线路与站点", "④ 时间序列",
    "⑤ 客流热力图", "⑥ OD流向图", "⑦ 统计报表",
])
st.sidebar.divider()
st.sidebar.caption("数据：23 天 · 29 站 · 2,076 万条刷卡记录")
st.sidebar.caption("清洗后线内完整行程 350.4 万次")


# ---------------------------------------------------------------- ① 数据管理
if page == "① 数据管理":
    st.title("数据管理")
    st.caption("AFC 原始数据概况、清洗口径与基础数据集，支持导出。")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("原始记录", f"{C.DATA_SCALE['原始记录'] / 1e4:,.0f} 万条")
    c2.metric("线内完整行程", f"{C.DATA_SCALE['线内完整行程'] / 1e4:,.2f} 万次")
    c3.metric("线路站点", f"{C.DATA_SCALE['站点数']} 座")
    c4.metric("统计天数", f"{C.DATA_SCALE['天数']} 天")

    st.subheader("1. 数据源与字段")
    st.markdown("""
    - 数据来源：上海地铁 8 号线 AFC 刷卡记录，`SPTCC-20150401 ~ 20150423-Line8.csv`，共 23 个文件
    - 原始编码：GB18030，无表头，单文件约 50 MB，合计 1.19 GB
    - 字段（7 项）：卡号、日期、时间、车站、交通方式、金额、优惠标识
    """)
    st.dataframe(pd.DataFrame({
        "字段": ["卡号", "日期", "时间", "车站", "交通方式", "金额", "优惠标识"],
        "含义": ["IC 卡编号（脱敏）", "交易日期", "交易时刻", "交易车站（含线路前缀）",
                 "交通方式编码", "交易金额（元）", "优惠类型"],
        "清洗后类型": ["int64", "date", "time", "string", "string", "float", "string"],
    }), width="stretch", hide_index=True)

    st.subheader("2. 清洗口径")
    st.markdown("""
    1. **进出站判定**：金额 = 0 记为进站，金额 > 0 记为出站（上海地铁出站扣费）。
    2. **行程配对**：按（卡号，日期）分组，取紧邻的“进站 → 出站”配对。
    3. **异常剔除**：行程时长 < 2 分钟或 > 4 小时剔除。
    4. **同站进出剔除**：同一车站进出的记录不属于线内有效行程，剔除 31.98 万条。
    5. **结果**：线内完整行程 350.41 万次，占进站量 33.8%（其余为跨线出行，本线只见一端）。
    """)
    st.info("说明：跨线乘客在本线数据中只出现一端（进站或出站），因此线内可配对的行程只占进站量的三分之一，"
            "这与单线数据的固有局限一致，指标计算均以线内完整行程或进出站记录为口径。")

    st.subheader("3. 基础数据集")
    con = C.get_con()
    tabs = st.tabs(["站点日客流", "分时客流", "OD 日矩阵", "线内行程"])
    with tabs[0]:
        df = con.execute("SELECT * FROM station_day ORDER BY date, station").fetchdf()
        st.caption(f"station_day · {len(df):,} 行（29 站 × 23 天）")
        st.dataframe(df, width="stretch", hide_index=True, height=520)
        download(df, "站点日客流", "dl1", "xlsx")
    with tabs[1]:
        df = con.execute("SELECT * FROM hour_profile ORDER BY date, station, hr").fetchdf()
        st.caption(f"hour_profile · {len(df):,} 行（29 站 × 24 小时 × 23 天）")
        st.dataframe(df, width="stretch", hide_index=True, height=520)
        download(df, "分时客流", "dl_hour", "xlsx")
    with tabs[2]:
        df = con.execute("SELECT * FROM od_day ORDER BY date").fetchdf()
        st.caption(f"od_day · {len(df):,} 行（线内 OD 对 × 日期）")
        st.dataframe(df, width="stretch", hide_index=True, height=520)
        download(df, "OD日矩阵", "dl_od", "xlsx")
    with tabs[3]:
        st.caption("trips · 350.4 万条线内完整行程（进站、出站时刻与行程时长；卡号已脱敏）")
        df = con.execute("SELECT * FROM trips LIMIT 200").fetchdf()
        st.dataframe(df, width="stretch", hide_index=True)
        st.caption("完整行程数据量较大（约 16 MB），平台内通过预聚合表读取，必要时可导出到本地分析。")


# ---------------------------------------------------------------- ② 客流查询
elif page == "② 客流查询":
    st.title("客流查询")
    st.caption("按日期、站点、时段多维筛选，查看进出站明细并导出。")

    dc1, dc2, dc3 = st.columns([1.4, 1.4, 2])
    with dc1:
        rng = st.date_input("日期范围", value=(pd.Timestamp(C.DATE_START), pd.Timestamp(C.DATE_END)),
                            min_value=pd.Timestamp(C.DATE_START), max_value=pd.Timestamp(C.DATE_END))
    with dc2:
        kinds = st.multiselect("日类型", ["工作日", "普通周末", "清明假期"],
                               default=["工作日", "普通周末", "清明假期"])
    with dc3:
        sel_st = st.multiselect("站点（留空=全部）", C.STATIONS, default=[])

    if isinstance(rng, tuple) and len(rng) == 2:
        d0, d1 = pd.Timestamp(rng[0]).strftime("%Y-%m-%d"), pd.Timestamp(rng[1]).strftime("%Y-%m-%d")
    else:
        d0 = d1 = pd.Timestamp(rng).strftime("%Y-%m-%d")

    dt = C.day_types()
    keep_dates = dt.loc[(dt["date"] >= d0) & (dt["date"] <= d1) & (dt["日类型"].isin(kinds)), "date"].tolist()
    if not keep_dates:
        st.warning("所选条件下没有数据，请调整筛选。")
        st.stop()

    con = C.get_con()
    dl = ",".join(f"'{d}'" for d in keep_dates)
    df = con.execute(f"""
        SELECT date, station, entries AS 进站量, exits AS 出站量 FROM station_day
        WHERE date IN ({dl}) ORDER BY date, station
    """).fetchdf()
    df["站名"] = df["station"].str.replace("8号线", "", regex=False)
    if sel_st:
        df = df[df["站名"].isin(sel_st)]

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("筛选天数", f"{len(keep_dates)} 天")
    c2.metric("合计进站", f"{int(df['进站量'].sum()):,}")
    c3.metric("合计出站", f"{int(df['出站量'].sum()):,}")
    c4.metric("日均进站", f"{int(df.groupby('date')['进站量'].sum().mean()):,}")

    st.subheader("明细数据")
    st.dataframe(df[["date", "站名", "进站量", "出站量"]].rename(columns={"date": "日期"}),
                 width="stretch", hide_index=True)
    download(df[["date", "站名", "进站量", "出站量"]], "客流查询结果", "dl_query")

    st.subheader("各站汇总")
    agg = (df.groupby("站名")[["进站量", "出站量"]].sum()
           .assign(进出差=lambda x: x["进站量"] - x["出站量"])
           .sort_values("进站量", ascending=False).reset_index())
    st.dataframe(agg, width="stretch", hide_index=True)


# ---------------------------------------------------------------- ③ 线路与站点
elif page == "③ 线路与站点":
    st.title("线路与站点")
    st.caption("按线路顺序查看 29 座车站的客流规模，点选站点查看该站分时特征。")

    kind = st.radio("日类型", ["工作日", "普通周末", "清明假期"], horizontal=True)
    st_tab = C.station_table(kind)
    st.plotly_chart(line_map(st_tab, "日均进站", f"{kind}各站日均进站量"), width="stretch")

    c1, c2 = st.columns([1, 1.6])
    with c1:
        st.dataframe(
            st_tab[["序号", "站名", "日均进站", "日均出站"]].round(0).astype({"日均进站": int, "日均出站": int}),
            width="stretch", hide_index=True, height=560)
    with c2:
        pick = st.selectbox("查看站点", st_tab["站名"].tolist(), index=14)
        rows = C.station_hour_matrix(kind)
        s = rows[rows["站名"] == pick].sort_values("hr")
        all_h = C.hour_curve(kind)
        fig = go.Figure()
        fig.add_trace(go.Bar(x=s["hr"], y=s["进站量"], name="本站进站", marker_color="#2f6db3"))
        fig.add_trace(go.Scatter(x=all_h["hr"], y=all_h["进站量"] / 29, name="全站平均水平",
                                 line=dict(color="#e67e22", dash="dash")))
        fig.update_layout(title=f"{pick} 站分时进站量（{kind}）", height=380,
                          xaxis_title="时刻", yaxis_title="人次/日",
                          legend=dict(orientation="h", y=-0.2), margin=dict(l=10, r=10, t=48, b=10))
        st.plotly_chart(fig, width="stretch")

        peak = s.loc[s["进站量"].idxmax()]
        st.success(f"**{pick} 站**：日均进站 {int(st_tab.loc[st_tab['站名'] == pick, '日均进站'].iloc[0]):,} 人次，"
                   f"进站高峰在 {int(peak['hr'])}:00—{int(peak['hr']) + 1}:00（{int(peak['进站量']):,} 人次）。")


# ---------------------------------------------------------------- ④ 时间序列
elif page == "④ 时间序列":
    st.title("时间序列")
    st.caption("日客流变化、分时双高峰曲线，支持 15 分钟 / 1 小时粒度切换。")

    tab1, tab2, tab3 = st.tabs(["日客流序列", "分时曲线", "日期 × 小时"])
    with tab1:
        daily = C.daily_total()
        fig = go.Figure()
        for k, col in TYPE_COLOR.items():
            g = daily[daily["日类型"] == k]
            fig.add_trace(go.Bar(x=g["date"], y=g["进站量"], name=k, marker_color=col))
        fig.add_trace(go.Scatter(x=daily["date"], y=daily["进站量"], name="日进站量",
                                 mode="lines", line=dict(color="#555", width=1.2), showlegend=False))
        fig.update_layout(title="23 天日进站量（按日类型着色）", height=420, xaxis_title="日期",
                          yaxis_title="人次", margin=dict(l=10, r=10, t=48, b=10),
                          legend=dict(orientation="h", y=-0.18))
        st.plotly_chart(fig, width="stretch")

        m = C.metrics()
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("工作日日均", f"{m['工作日日均进站']:,}")
        c2.metric("普通周末日均", f"{m['普通周末日均进站']:,}")
        c3.metric("清明日均", f"{m['清明日均进站']:,}", f"{m['清明相对降幅']}%")
        c4.metric("单日最高", f"{m['单日最高']:,}", m["单日最高日期"])

    with tab2:
        kinds = st.multiselect("日类型", ["工作日", "普通周末", "清明假期"], default=["工作日"], key="ts_k")
        fig = go.Figure()
        for i, k in enumerate(kinds):
            hp = C.hour_curve(k)
            fig.add_trace(go.Bar(x=hp["hr"], y=hp["进站量"], name=f"{k}·进站",
                                 marker_color=TYPE_COLOR[k], opacity=.65, offsetgroup=str(i)))
            fig.add_trace(go.Scatter(x=hp["hr"], y=hp["出站量"], name=f"{k}·出站",
                                     mode="lines+markers", line=dict(color="#444", dash="dot")))
        fig.update_layout(title="分时进出站曲线", height=440, xaxis_title="时刻", yaxis_title="人次/日",
                          barmode="overlay", margin=dict(l=10, r=10, t=48, b=10),
                          legend=dict(orientation="h", y=-0.2))
        st.plotly_chart(fig, width="stretch")
        st.caption("早高峰 7:00—9:00、晚高峰 17:00—19:00 出现明显双峰，傍晚峰值低于早高峰，呈通勤潮汐形态。")

    with tab3:
        sel_d = st.select_slider("查看单日", options=C.day_types()["date"].tolist(), value="2015-04-08")
        con = C.get_con()
        s = con.execute(f"""
            SELECT hr, SUM(entries) AS 进站量, SUM(exits) AS 出站量
            FROM hour_profile WHERE date = '{sel_d}' GROUP BY hr ORDER BY hr
        """).fetchdf()
        fig = go.Figure()
        fig.add_trace(go.Bar(x=s["hr"], y=s["进站量"], name="进站", marker_color="#2f6db3"))
        fig.add_trace(go.Bar(x=s["hr"], y=s["出站量"], name="出站", marker_color="#e67e22"))
        fig.update_layout(title=f"{sel_d} 分时进出站量", height=400, xaxis_title="时刻",
                          yaxis_title="人次", margin=dict(l=10, r=10, t=48, b=10),
                          legend=dict(orientation="h", y=-0.2))
        st.plotly_chart(fig, width="stretch")


# ---------------------------------------------------------------- ⑤ 客流热力图
elif page == "⑤ 客流热力图":
    st.title("客流热力图")
    st.caption("站点 × 时段、日期 × 时段的客流强度分布，颜色越深客流越大。")

    kind = st.radio("日类型（站点×时段）", ["工作日", "普通周末", "清明假期"], horizontal=True)
    rows = C.station_hour_matrix(kind)
    piv = rows.pivot_table(index="站名", columns="hr", values="进站量", aggfunc="sum").fillna(0)
    piv = piv.reindex(columns=range(24), fill_value=0)
    order = [s for s in C.STATIONS if s in piv.index]
    piv = piv.loc[order]
    fig = go.Figure(go.Heatmap(z=piv.values, x=[f"{h}" for h in piv.columns], y=piv.index,
                               colorscale="YlOrRd", colorbar=dict(title="人次/日")))
    fig.update_layout(title=f"{kind} 各站分时进站热力图", height=760,
                      xaxis_title="时刻", yaxis_title="",
                      margin=dict(l=10, r=10, t=48, b=10))
    st.plotly_chart(fig, width="stretch")
    st.caption("工作日：两端居住型站点在 7—8 时出现深色带，中部人民广场、大世界一带在 18—19 时出现另一道深色带。")

    st.divider()
    st.subheader("日期 × 小时 全线热力图")
    con = C.get_con()
    d2 = con.execute("""
        SELECT date, hr, SUM(entries) AS 进站量 FROM hour_profile
        GROUP BY date, hr ORDER BY date, hr
    """).fetchdf()
    p2 = d2.pivot_table(index="date", columns="hr", values="进站量").fillna(0).reindex(columns=range(24), fill_value=0)
    fig2 = go.Figure(go.Heatmap(z=p2.values, x=[f"{h}" for h in p2.columns], y=p2.index,
                                colorscale="YlOrRd", colorbar=dict(title="人次")))
    fig2.update_layout(title="23 天 × 24 小时 全线进站热力图", height=620,
                       xaxis_title="时刻", yaxis_title="日期", margin=dict(l=10, r=10, t=48, b=10))
    st.plotly_chart(fig2, width="stretch")
    st.caption("4 月 6 日（清明最后一天）整行颜色明显变浅，是假期客流的直观体现。")


# ---------------------------------------------------------------- ⑥ OD流向图
elif page == "⑥ OD流向图":
    st.title("OD 流向图")
    st.caption("线内 OD 流向：弧线越粗客流越大，可查看单站流入/流出排名。")

    c1, c2 = st.columns([1, 3])
    with c1:
        kind = st.radio("日类型", ["工作日", "普通周末", "清明假期"], horizontal=True)
        topn = st.slider("显示 TOP 流向数", 10, 80, 30, step=10)
    od = C.od_matrix(kind, topn)

    fig = go.Figure()
    fig.add_trace(go.Scatter(x=list(range(1, 30)), y=[0] * 29, mode="markers",
                             marker=dict(size=9, color="#5b6b7c"), hoverinfo="skip",
                             showlegend=False))
    fig.add_trace(go.Scatter(x=list(range(1, 30)), y=[0] * 29, mode="lines",
                             line=dict(color="#9aa7b4", width=3), hoverinfo="skip", showlegend=False))
    mx = od["行程量"].max()
    for _, r in od.iterrows():
        x0, x1 = r["o_pos"], r["d_pos"]
        xs = np.linspace(x0, x1, 60)
        ys = np.sin(np.linspace(0, np.pi, 60)) * (abs(x1 - x0) / 29 * 0.9)
        fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", opacity=.55,
                                 line=dict(color="#2f6db3", width=max(1.5, r["行程量"] / mx * 10)),
                                 name=f"{r['o_站']}→{r['d_站']}（{int(r['行程量']):,}）",
                                 hoverinfo="name", showlegend=False))
    for i, (s, p) in enumerate(C.STATION_POS.items()):
        fig.add_annotation(x=p, y=-0.06 if i % 2 == 0 else -0.28, text=s.replace("8号线", ""),
                           showarrow=False, textangle=-90, font=dict(size=9, color="#333"),
                           xanchor="center", yanchor="top")
    fig.update_layout(title=f"{kind} TOP{topn} OD 流向（23 天累计）", height=560,
                      margin=dict(l=10, r=10, t=52, b=10),
                      yaxis=dict(visible=False, range=[-0.62, 0.98]),
                      xaxis=dict(visible=False, range=[0.4, 29.6]))
    st.plotly_chart(fig, width="stretch")

    st.subheader("流向明细")
    st.dataframe(od[["o_站", "d_站", "行程量"]].rename(columns={"o_站": "起点", "d_站": "终点"}),
                 width="stretch", hide_index=True)
    download(od[["o_站", "d_站", "行程量"]].rename(columns={"o_站": "起点", "d_站": "终点"}),
             "OD流向", "dl_od")

    st.divider()
    st.subheader("单站流入 / 流出")
    pick = st.selectbox("选择站点", C.STATIONS, index=14)
    full = C.od_matrix(kind)
    out = full[full["o_站"] == pick].groupby("d_站")["行程量"].sum().sort_values(ascending=False).head(10)
    inn = full[full["d_站"] == pick].groupby("o_站")["行程量"].sum().sort_values(ascending=False).head(10)
    c1, c2 = st.columns(2)
    with c1:
        f = px.bar(out[::-1], orientation="h", title=f"{pick} 出发 TOP10",
                   labels={"value": "行程量", "d_站": "终点"}, color_discrete_sequence=["#2f6db3"])
        f.update_layout(height=380, showlegend=False, margin=dict(l=10, r=10, t=48, b=10))
        st.plotly_chart(f, width="stretch")
    with c2:
        f = px.bar(inn[::-1], orientation="h", title=f"到达 {pick} TOP10",
                   labels={"value": "行程量", "o_站": "起点"}, color_discrete_sequence=["#e67e22"])
        f.update_layout(height=380, showlegend=False, margin=dict(l=10, r=10, t=48, b=10))
        st.plotly_chart(f, width="stretch")


# ---------------------------------------------------------------- ⑦ 统计报表
else:
    st.title("统计报表")
    st.caption("4 类核心指标汇总（客流规模、时间分布、空间分布、断面与 OD），可导出表格。")

    m = C.metrics()
    st.subheader("客流规模与波动")
    c1, c2, c3 = st.columns(3)
    c1.metric("工作日日均进站", f"{m['工作日日均进站']:,} 人次")
    c2.metric("普通周末日均", f"{m['普通周末日均进站']:,} 人次")
    c3.metric("清明日均", f"{m['清明日均进站']:,} 人次", f"{m['清明相对降幅']}%")

    st.subheader("时间分布")
    c1, c2, c3 = st.columns(3)
    c1.metric("高峰小时系数", f"{m['高峰小时系数']}%", "早 8:00—9:00")
    c2.metric("早高峰两小时占比", f"{m['早高峰两小时占比']}%", "7:00—9:00")
    c3.metric("晚高峰两小时占比", f"{m['晚高峰两小时占比']}%", "17:00—19:00")

    st.subheader("空间分布")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("站点基尼系数", m["站点基尼"])
    c2.metric("信息熵均衡度", m["信息熵均衡度"])
    c3.metric("站点首位度", m["站点首位度"])
    c4.metric("TOP3 站点占比", f"{m['TOP3站点占比']}%")

    st.subheader("断面与 OD")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("断面不均衡系数", m["断面不均衡系数"])
    c2.metric("最大断面客流", f"{m['最大断面客流']:,}", m["最大断面"], delta_color="off")
    c3.metric("TOP10 OD 占比", f"{m['TOP10_OD占比']}%", m["最大OD"])
    c4.metric("早高峰进站/出站比", m["早高峰进出比"])

    rep = pd.DataFrame([
        ("1 客流规模", "工作日日均进站量", f"{m['工作日日均进站']:,} 人次"),
        ("1 客流规模", "普通周末日均进站量", f"{m['普通周末日均进站']:,} 人次"),
        ("1 客流规模", "清明假期日均进站量", f"{m['清明日均进站']:,} 人次"),
        ("2 时间分布", "高峰小时系数", f"{m['高峰小时系数']}%"),
        ("2 时间分布", "早高峰两小时客流占比", f"{m['早高峰两小时占比']}%"),
        ("2 时间分布", "晚高峰两小时客流占比", f"{m['晚高峰两小时占比']}%"),
        ("3 空间分布", "站点基尼系数", m["站点基尼"]),
        ("3 空间分布", "信息熵均衡度", m["信息熵均衡度"]),
        ("3 空间分布", "站点首位度", m["站点首位度"]),
        ("3 空间分布", "TOP3 站点占比", f"{m['TOP3站点占比']}%"),
        ("3 空间分布", "最大/最小站点倍数", m["最大最小站比"]),
        ("3 空间分布", "站点不均衡系数", m["站点不均衡系数"]),
        ("4 断面与OD", "早高峰进站/出站比", m["早高峰进出比"]),
        ("4 断面与OD", "断面不均衡系数", m["断面不均衡系数"]),
        ("4 断面与OD", "最大断面（上行）", f"{m['最大断面']}（{m['最大断面客流']:,}）"),
        ("4 断面与OD", "最小断面（上行）", f"{m['最小断面']}（{m['最小断面客流']:,}）"),
        ("4 断面与OD", "TOP10 OD 占比", f"{m['TOP10_OD占比']}%"),
        ("4 断面与OD", "最大 OD 流向", f"{m['最大OD']}（{m['最大OD行程量']:,} 次）"),
    ], columns=["指标类别", "指标", "值"])
    rep["值"] = rep["值"].astype(str)
    st.dataframe(rep, width="stretch", hide_index=True)
    download(rep, "8号线客流指标报表", "dl_rep", "xlsx")

    st.subheader("站点排名")
    st_tab = C.station_table("工作日")
    st.dataframe(st_tab[["序号", "站名", "日均进站", "日均出站"]]
                 .sort_values("日均进站", ascending=False).round(0).reset_index(drop=True),
                 width="stretch", hide_index=True)
