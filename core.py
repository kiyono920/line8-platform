# -*- coding: utf-8 -*-
"""
上海地铁8号线客流分析平台 —— 数据访问与指标计算核心
数据源：2015-04-01 ~ 2015-04-23 共 23 天 AFC 刷卡记录（已清洗为预聚合 parquet）
"""
import os
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import streamlit as st

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("LINE8_DATA_DIR", BASE_DIR / "data"))

LINE_NAME = "上海地铁8号线"
DATE_START, DATE_END = "2015-04-01", "2015-04-23"

# 线路站点顺序（市光路 → 沈杜公路），序号从 1 开始
STATIONS = [
    "市光路", "嫩江路", "翔殷路", "黄兴公园", "延吉中路", "黄兴路", "江浦路",
    "鞍山新村", "四平路", "曲阳路", "虹口足球场", "西藏北路", "中兴路", "曲阜路",
    "人民广场", "大世界", "老西门", "陆家浜路", "西藏南路", "中华艺术宫", "耀华路",
    "成山路", "杨思", "凌兆新村", "芦恒路", "浦江镇", "江月路", "联航路", "沈杜公路",
]
STATION_POS = {f"8号线{s}": i + 1 for i, s in enumerate(STATIONS)}
POS_STATION = {v: k for k, v in STATION_POS.items()}

# 清明假期（2015 年清明 4 月 4—6 日）
HOLIDAY = ["2015-04-04", "2015-04-05", "2015-04-06"]

# 数据规模与清洗口径（用于数据管理页展示）
DATA_SCALE = {
    "原始记录": 20_763_017,
    "进站记录（金额=0）": 10_355_167,
    "出站记录（金额>0）": 10_407_850,
    "线内完整行程": 3_504_064,
    "线内行程占进站比": "33.8%",
    "剔除同站进出": 319_791,
    "站点数": 29,
    "天数": 23,
    "文件数": 23,
    "原始数据体积": "1.19 GB",
}

PEAK_AM = (7, 9)      # 早高峰 7:00—9:00（两小时）
PEAK_PM = (17, 19)    # 晚高峰 17:00—19:00


def _sql_path(p: Path) -> str:
    return str(p).replace("\\", "/")


@st.cache_resource(show_spinner="正在加载客流数据…")
def get_con() -> duckdb.DuckDBPyConnection:
    """建立只读 duckdb 内存库，视图指向 parquet 文件（秒级响应）"""
    con = duckdb.connect()
    for name in ["station_day", "hour_profile", "od_day"]:
        f = DATA_DIR / f"{name}.parquet"
        if f.exists():
            con.execute(f"CREATE VIEW {name} AS SELECT * FROM read_parquet('{_sql_path(f)}')")
    # trips 以紧凑格式存储（日期序号 + 当日秒数），此处还原为常规列
    f = DATA_DIR / "trips.parquet"
    if f.exists():
        con.execute(f"""
            CREATE VIEW trips AS
            SELECT strftime(DATE '2015-04-01' + d_idx, '%Y-%m-%d') AS date,
                   CAST(DATE '2015-04-01' + d_idx AS TIMESTAMP) + to_seconds(o_sec) AS o_ts,
                   CAST(DATE '2015-04-01' + d_idx AS TIMESTAMP) + to_seconds(d_sec) AS d_ts,
                   o, d, CAST(d_sec - o_sec AS INTEGER) AS dur
            FROM read_parquet('{_sql_path(f)}')
        """)
    con.execute("CREATE TABLE pos(name VARCHAR, p INTEGER)")
    con.executemany("INSERT INTO pos VALUES (?, ?)", list(STATION_POS.items()))
    con.execute("""
        CREATE VIEW trips_p AS
        SELECT t.*, o.p AS o_pos, d.p AS d_pos
        FROM trips t
        JOIN pos o ON o.name = t.o
        JOIN pos d ON d.name = t.d
    """)
    return con


def data_ready() -> bool:
    return all((DATA_DIR / f"{n}.parquet").exists() for n in ["station_day", "hour_profile", "od_day"])


@st.cache_data(show_spinner=False)
def day_types() -> pd.DataFrame:
    d = pd.date_range(DATE_START, DATE_END, freq="D")
    df = pd.DataFrame({"date": d.strftime("%Y-%m-%d"), "weekday": d.dayofweek})
    df["日类型"] = np.where(df["date"].isin(HOLIDAY), "清明假期",
                            np.where(df["weekday"] >= 5, "普通周末", "工作日"))
    return df


def dates_of(kind: str) -> list[str]:
    dt = day_types()
    if kind in ("全期", "全部"):
        return dt["date"].tolist()
    return dt.loc[dt["日类型"] == kind, "date"].tolist()


@st.cache_data(show_spinner=False)
def daily_total() -> pd.DataFrame:
    con = get_con()
    df = con.execute("""
        SELECT date, SUM(entries) AS 进站量, SUM(exits) AS 出站量
        FROM station_day GROUP BY date ORDER BY date
    """).fetchdf()
    return df.merge(day_types(), on="date", how="left")


@st.cache_data(show_spinner=False)
def station_table(kind: str = "工作日") -> pd.DataFrame:
    con = get_con()
    ds = dates_of(kind)
    in_list = ",".join(f"'{d}'" for d in ds)
    df = con.execute(f"""
        SELECT station, SUM(entries)/{len(ds)} AS 日均进站, SUM(exits)/{len(ds)} AS 日均出站
        FROM station_day WHERE date IN ({in_list}) GROUP BY station
    """).fetchdf()
    df["站名"] = df["station"].str.replace("8号线", "", regex=False)
    df["序号"] = df["station"].map(STATION_POS)
    return df.sort_values("序号").reset_index(drop=True)


@st.cache_data(show_spinner=False)
def hour_curve(kind: str = "工作日") -> pd.DataFrame:
    con = get_con()
    ds = dates_of(kind)
    in_list = ",".join(f"'{d}'" for d in ds)
    return con.execute(f"""
        SELECT hr, SUM(entries)/{len(ds)} AS 进站量, SUM(exits)/{len(ds)} AS 出站量
        FROM hour_profile WHERE date IN ({in_list}) GROUP BY hr ORDER BY hr
    """).fetchdf()


@st.cache_data(show_spinner=False)
def station_hour_matrix(kind: str = "工作日") -> pd.DataFrame:
    con = get_con()
    ds = dates_of(kind)
    in_list = ",".join(f"'{d}'" for d in ds)
    df = con.execute(f"""
        SELECT station, hr, SUM(entries)/{len(ds)} AS 进站量
        FROM hour_profile WHERE date IN ({in_list}) GROUP BY station, hr
    """).fetchdf()
    df["站名"] = df["station"].str.replace("8号线", "", regex=False)
    df["序号"] = df["station"].map(STATION_POS)
    return df


@st.cache_data(show_spinner=False)
def od_matrix(kind: str = "工作日", top: int | None = None) -> pd.DataFrame:
    con = get_con()
    ds = dates_of(kind)
    in_list = ",".join(f"'{d}'" for d in ds)
    df = con.execute(f"""
        SELECT o, d, SUM(trips) AS 行程量 FROM od_day
        WHERE date IN ({in_list}) GROUP BY o, d ORDER BY 行程量 DESC
    """).fetchdf()
    df["o_站"] = df["o"].str.replace("8号线", "", regex=False)
    df["d_站"] = df["d"].str.replace("8号线", "", regex=False)
    df["o_pos"] = df["o"].map(STATION_POS)
    df["d_pos"] = df["d"].map(STATION_POS)
    if top:
        df = df.head(top)
    return df


@st.cache_data(show_spinner=False)
def segment_flow(kind: str = "全期", hr_from: int = 7, hr_to: int = 9) -> pd.DataFrame:
    """按站点顺序累计各区间断面客流：时段内行程量按天平均（与论文口径一致）"""
    con = get_con()
    ds = dates_of(kind)
    in_list = ",".join(f"'{d}'" for d in ds)
    df = con.execute(f"""
        WITH t AS (
            SELECT o_pos, d_pos, date, CAST(strftime(o_ts, '%H') AS INTEGER) AS hr
            FROM trips_p
            WHERE date IN ({in_list})
              AND CAST(strftime(o_ts, '%H') AS INTEGER) >= {hr_from}
              AND CAST(strftime(o_ts, '%H') AS INTEGER) < {hr_to}
        ),
        seg AS (SELECT unnest(range(least(o_pos, d_pos), greatest(o_pos, d_pos))) AS s,
                       CASE WHEN o_pos < d_pos THEN '上行' ELSE '下行' END AS dir
                FROM t)
        SELECT s, dir, COUNT(*)/{len(ds)} AS 断面客流
        FROM seg GROUP BY s, dir ORDER BY s
    """).fetchdf()
    df["区间"] = df["s"].map(lambda x: f"{STATIONS[x - 1]}—{STATIONS[x]}")
    return df


@st.cache_data(show_spinner=False)
def metrics() -> dict:
    """4 类 13 项核心指标（与论文/结果说明同一口径：空间类指标按 23 天全期日均）"""
    con = get_con()
    wd = dates_of("工作日")
    q = lambda ds: ",".join(f"'{d}'" for d in ds)

    daily = daily_total()
    wd_daily = daily.loc[daily["日类型"] == "工作日"]
    wk_daily = daily.loc[daily["日类型"] == "普通周末"]
    hol_daily = daily.loc[daily["日类型"] == "清明假期"]

    # 高峰小时系数、两个两小时高峰占比（工作日）
    peak = con.execute(f"""
        WITH per AS (SELECT date, hr, SUM(entries) AS e FROM hour_profile
                     WHERE date IN ({q(wd)}) GROUP BY date, hr),
             tot AS (SELECT date, SUM(e) AS t FROM per GROUP BY date)
        SELECT p.date,
               MAX(CASE WHEN p.hr = 8 THEN p.e END)/t.t AS 最大小时占比,
               SUM(CASE WHEN p.hr IN (7,8) THEN p.e ELSE 0 END)/t.t AS 早高峰占比,
               SUM(CASE WHEN p.hr IN (17,18) THEN p.e ELSE 0 END)/t.t AS 晚高峰占比
        FROM per p JOIN tot t ON p.date = t.date GROUP BY p.date, t.t
    """).fetchdf()

    # 空间集中度（23 天全期日均）
    all_st = station_table("全期").sort_values("日均进站", ascending=False).reset_index(drop=True)
    vals = all_st["日均进站"].values.astype(float)
    n = len(vals)
    asc = np.sort(vals)
    gini = float(2 * np.sum(np.arange(1, n + 1) * asc) / (n * asc.sum()) - (n + 1) / n)
    p = vals / vals.sum()
    ent = float(-(p * np.log(p)).sum() / np.log(n))
    imb = float((vals.max() - vals.min()) / vals.mean())

    # 早高峰进站/出站比（工作日 7—9 时，含 9 时）
    pair = con.execute(f"""
        SELECT SUM(CASE WHEN hr BETWEEN 7 AND 9 THEN entries ELSE 0 END) AS 进,
               SUM(CASE WHEN hr BETWEEN 7 AND 9 THEN exits ELSE 0 END) AS 出
        FROM hour_profile WHERE date IN ({q(wd)})
    """).fetchdf().iloc[0]

    # 断面客流（早高峰上行，23 天全期口径）
    seg = segment_flow("全期", *PEAK_AM)
    up = seg[seg["dir"] == "上行"].sort_values("断面客流", ascending=False)
    seg_max, seg_min = float(up["断面客流"].max()), float(up["断面客流"].min())
    seg_name_max = up.iloc[0]["区间"]
    seg_name_min = up.iloc[-1]["区间"]
    seg_imb = float((seg_max - seg_min) / up["断面客流"].mean())

    # OD
    od = od_matrix("全期")
    od_total = float(od["行程量"].sum())
    top10 = float(od["行程量"].head(10).sum() / od_total) * 100

    return {
        "工作日日均进站": int(round(wd_daily["进站量"].mean())),
        "普通周末日均进站": int(round(wk_daily["进站量"].mean())),
        "清明日均进站": int(round(hol_daily["进站量"].mean())),
        "清明相对降幅": round((hol_daily["进站量"].mean() / wd_daily["进站量"].mean() - 1) * 100, 1),
        "单日最高": int(daily["进站量"].max()),
        "单日最高日期": str(daily.loc[daily["进站量"].idxmax(), "date"]),
        "单日最低": int(daily["进站量"].min()),
        "高峰小时系数": round(float(peak["最大小时占比"].mean()) * 100, 1),
        "早高峰两小时占比": round(float(peak["早高峰占比"].mean()) * 100, 1),
        "晚高峰两小时占比": round(float(peak["晚高峰占比"].mean()) * 100, 1),
        "站点基尼": round(gini, 3),
        "信息熵均衡度": round(ent, 3),
        "站点首位度": round(float(vals[0] / vals[1]), 2),
        "TOP3站点占比": round(float(vals[:3].sum() / vals.sum()) * 100, 1),
        "最大最小站比": round(float(vals[0] / vals[-1]), 1),
        "站点不均衡系数": round(imb, 2),
        "早高峰进出比": round(float(pair["进"] / pair["出"]), 2),
        "断面不均衡系数": round(seg_imb, 2),
        "最大断面": seg_name_max,
        "最大断面客流": int(round(seg_max)),
        "最小断面": seg_name_min,
        "最小断面客流": int(round(seg_min)),
        "TOP10_OD占比": round(top10, 1),
        "最大OD": f"{od['o_站'].iloc[0]}→{od['d_站'].iloc[0]}",
        "最大OD行程量": int(od["行程量"].iloc[0]),
    }
