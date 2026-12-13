"""决赛计分台 —— 8 个学院的理论知识竞赛累加计分。"""

from __future__ import annotations

import csv
import hmac
import html
import io
import json
import os
import threading
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import streamlit as st

# ---------------------------------------------------------------------------
# 基础配置
# ---------------------------------------------------------------------------

APP_TITLE = "决赛计分台"
DATA_FILE = Path(__file__).parent / "data" / "scores.json"
STATE_LOCK = threading.Lock()
CN_TZ = timezone(timedelta(hours=8))

COLLEGES = [
    {"name": "资源与环境学院", "players": ["申雨科", "詹昊扬"]},
    {"name": "公共管理学院", "players": ["翁茵", "曾文佳"]},
    {"name": "动物科学技术学院、动物医学院", "players": ["陈宇航", "仝哲"]},
    {"name": "文法学院", "players": ["刘睿", "刘子涵"]},
    {"name": "园艺林学学院", "players": ["田姿灿", "张梦琪"]},
    {"name": "生命科学技术学院", "players": ["黄炯恩", "李婉莹"]},
    {"name": "经济管理学院", "players": ["王宵坤", "汪雨露"]},
    {"name": "化学学院", "players": ["王熙斌", "姚羿帆"]},
]
COLLEGE_NAMES = [c["name"] for c in COLLEGES]
COLLEGE_BY_NAME = {c["name"]: c for c in COLLEGES}

st.set_page_config(
    page_title=APP_TITLE,
    page_icon="🏆",
    layout="wide",
    initial_sidebar_state="expanded",
)


# ---------------------------------------------------------------------------
# 数据读写
# ---------------------------------------------------------------------------


def now_cn() -> str:
    return datetime.now(CN_TZ).strftime("%Y-%m-%d %H:%M:%S")


def as_int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def default_state() -> dict[str, Any]:
    return {
        "version": 1,
        "base_revision": 0,
        "base": {name: 0 for name in COLLEGE_NAMES},
        "events": [],
        "updated_at": "",
    }


def normalize_state(raw: Any) -> dict[str, Any]:
    state = default_state()
    if not isinstance(raw, dict):
        return state

    base = raw.get("base", {})
    if isinstance(base, dict):
        for name in COLLEGE_NAMES:
            state["base"][name] = as_int(base.get(name, 0))

    state["base_revision"] = as_int(raw.get("base_revision", 0))
    state["updated_at"] = str(raw.get("updated_at", "") or "")

    events = raw.get("events", [])
    if isinstance(events, list):
        for item in events:
            if not isinstance(item, dict):
                continue
            college = item.get("college")
            if college not in COLLEGE_BY_NAME:
                continue
            delta = as_int(item.get("delta", 0))
            if delta == 0:
                continue
            state["events"].append(
                {
                    "id": str(item.get("id") or uuid.uuid4().hex[:8]),
                    "college": college,
                    "delta": delta,
                    "created_at": str(item.get("created_at", "") or ""),
                }
            )
    return state


def load_state() -> dict[str, Any]:
    if not DATA_FILE.exists():
        return default_state()
    try:
        with DATA_FILE.open("r", encoding="utf-8") as f:
            return normalize_state(json.load(f))
    except (OSError, json.JSONDecodeError):
        return default_state()


def save_state(state: dict[str, Any]) -> None:
    with STATE_LOCK:
        DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
        state["updated_at"] = now_cn()
        tmp_file = DATA_FILE.with_suffix(".json.tmp")
        with tmp_file.open("w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
        os.replace(tmp_file, DATA_FILE)


def totals_of(state: dict[str, Any]) -> dict[str, int]:
    totals = {name: as_int(state["base"].get(name, 0)) for name in COLLEGE_NAMES}
    for event in state["events"]:
        totals[event["college"]] += as_int(event["delta"])
    return totals


def rank_map(totals: dict[str, int]) -> dict[str, int]:
    return {
        name: 1 + sum(1 for other in totals.values() if other > total)
        for name, total in totals.items()
    }


def last_event_for(state: dict[str, Any], college: str) -> dict[str, Any] | None:
    for event in reversed(state["events"]):
        if event["college"] == college:
            return event
    return None


# ---------------------------------------------------------------------------
# 小工具
# ---------------------------------------------------------------------------


def set_flash(kind: str, message: str) -> None:
    st.session_state["_flash"] = (kind, message)


def show_flash() -> None:
    item = st.session_state.pop("_flash", None)
    if not item:
        return
    kind, message = item
    getattr(st, kind)(message)


def configured_password() -> str:
    try:
        return str(st.secrets.get("APP_PASSWORD", "") or "").strip()
    except Exception:
        return ""


def csv_bytes(state: dict[str, Any]) -> bytes:
    totals = totals_of(state)
    ranks = rank_map(totals)
    rows = sorted(
        COLLEGES,
        key=lambda c: (ranks[c["name"]], -totals[c["name"]], COLLEGE_NAMES.index(c["name"])),
    )
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["排名", "学院", "参赛选手", "初始分", "累计加减", "当前总分"])
    for college in rows:
        name = college["name"]
        base = as_int(state["base"].get(name, 0))
        total = totals[name]
        writer.writerow(
            [
                ranks[name],
                name,
                "、".join(college["players"]),
                base,
                total - base,
                total,
            ]
        )
    return buffer.getvalue().encode("utf-8-sig")


def json_bytes(state: dict[str, Any]) -> bytes:
    return json.dumps(state, ensure_ascii=False, indent=2).encode("utf-8")


def stat_cards_html(
    leaders: list[str], max_total: int, event_count: int, updated_at: str
) -> str:
    if len(leaders) == 1:
        leader_text = leaders[0]
    elif len(leaders) > 1:
        leader_text = f"{len(leaders)} 院并列"
    else:
        leader_text = "—"
    updated_text = updated_at[5:16] if len(updated_at) >= 16 else "—"
    return f"""
    <div class="stats">
      <div class="stat">
        <div class="label">当前领先</div>
        <div class="value small">{html.escape(leader_text)}</div>
      </div>
      <div class="stat">
        <div class="label">最高总分</div>
        <div class="value">{max_total} <span class="value-unit">分</span></div>
      </div>
      <div class="stat">
        <div class="label">计分记录</div>
        <div class="value">{event_count} <span class="value-unit">笔</span></div>
      </div>
      <div class="stat">
        <div class="label">最后更新</div>
        <div class="value small">{html.escape(updated_text)}</div>
      </div>
    </div>
    """


def leaderboard_html(state: dict[str, Any]) -> str:
    totals = totals_of(state)
    ranks = rank_map(totals)
    ordered = sorted(
        COLLEGE_NAMES,
        key=lambda name: (ranks[name], -totals[name], COLLEGE_NAMES.index(name)),
    )
    rows = []
    for name in ordered:
        rank = ranks[name]
        base = as_int(state["base"].get(name, 0))
        total = totals[name]
        row_class = "first" if rank == 1 else ""
        medal = {1: "🥇", 2: "🥈", 3: "🥉"}.get(rank, str(rank))
        rows.append(
            f"""
            <tr class="{row_class}">
              <td class="rank-cell">{medal}</td>
              <td class="college-cell">{html.escape(name)}</td>
              <td class="num">{base}</td>
              <td class="num change">{total - base:+d}</td>
              <td class="num total-cell">{total}</td>
            </tr>
            """
        )
    return f"""
    <div class="table-wrap">
      <table class="lb">
        <thead>
          <tr>
            <th class="rank-cell">名次</th>
            <th>学院</th>
            <th class="num">初始</th>
            <th class="num">累计</th>
            <th class="num">总分</th>
          </tr>
        </thead>
        <tbody>{''.join(rows)}</tbody>
      </table>
    </div>
    """


def history_html(events: list[dict[str, Any]]) -> str:
    rows = []
    for event in reversed(events[-50:]):
        delta = as_int(event["delta"])
        cls = "pos" if delta > 0 else "neg"
        created = str(event.get("created_at", ""))
        time_text = created[5:16] if len(created) >= 16 else created
        rows.append(
            f"""
            <tr>
              <td class="time-cell">{html.escape(time_text)}</td>
              <td>{html.escape(event["college"])}</td>
              <td class="num change {cls}">{delta:+d}</td>
            </tr>
            """
        )
    return f"""
    <div class="table-wrap">
      <table class="history">
        <thead>
          <tr><th>时间</th><th>学院</th><th class="num">分值</th></tr>
        </thead>
        <tbody>{''.join(rows)}</tbody>
      </table>
    </div>
    """


# ---------------------------------------------------------------------------
# 样式
# ---------------------------------------------------------------------------


def inject_css() -> None:
    st.markdown(
        """
        <style>
        html, body, [class*="css"] {
            font-family: "Microsoft YaHei", "PingFang SC", "Noto Sans SC",
                         "Source Han Sans SC", system-ui, -apple-system, sans-serif;
        }
        .stApp {
            background:
                radial-gradient(circle at 12% 0%, rgba(37, 99, 235, .10), transparent 36%),
                radial-gradient(circle at 88% 8%, rgba(14, 165, 233, .08), transparent 32%),
                linear-gradient(180deg, #f8fafc 0%, #f1f5f9 100%);
        }
        [data-testid="stHeader"] { background: transparent; }
        .block-container {
            max-width: 1180px;
            padding-top: 1.6rem;
            padding-bottom: 3rem;
        }
        .hero {
            position: relative;
            overflow: hidden;
            padding: 1.45rem 1.65rem;
            border-radius: 24px;
            background: linear-gradient(120deg, #0f172a 0%, #1e3a8a 58%, #2563eb 100%);
            color: #fff;
            box-shadow: 0 18px 42px rgba(30, 58, 138, .20);
            margin-bottom: 1.1rem;
        }
        .hero:after {
            content: "";
            position: absolute;
            right: -80px;
            top: -100px;
            width: 300px;
            height: 300px;
            border-radius: 50%;
            background: rgba(255, 255, 255, .08);
        }
        .hero .eyebrow {
            font-size: .72rem;
            font-weight: 700;
            letter-spacing: .18em;
            color: #93c5fd;
            text-transform: uppercase;
        }
        .hero h1 {
            margin: .18rem 0 .3rem;
            font-size: 2.15rem;
            line-height: 1.2;
            letter-spacing: -.02em;
        }
        .hero p {
            margin: 0;
            color: #dbeafe;
            font-size: .95rem;
        }
        .stats {
            display: grid;
            grid-template-columns: repeat(4, minmax(0, 1fr));
            gap: .75rem;
            margin: 1rem 0 1.25rem;
        }
        .stat {
            background: rgba(255, 255, 255, .88);
            border: 1px solid rgba(148, 163, 184, .25);
            border-radius: 16px;
            padding: .85rem 1rem;
            box-shadow: 0 5px 18px rgba(15, 23, 42, .045);
        }
        .stat .label {
            font-size: .76rem;
            font-weight: 700;
            color: #64748b;
            letter-spacing: .04em;
            margin-bottom: .25rem;
        }
        .stat .value {
            font-size: 1.55rem;
            font-weight: 800;
            color: #0f172a;
            line-height: 1.15;
            letter-spacing: -.02em;
        }
        .stat .value.small {
            font-size: .98rem;
            line-height: 1.35;
            overflow-wrap: anywhere;
        }
        .stat .value-unit { font-size: .8rem; font-weight: 600; color: #64748b; }
        section.main div[data-testid="stVerticalBlockBorderWrapper"] {
            background: rgba(255, 255, 255, .88);
            border: 1px solid rgba(148, 163, 184, .24);
            border-radius: 18px;
            box-shadow: 0 7px 24px rgba(15, 23, 42, .05);
        }
        div[data-testid="stForm"] {
            border: none;
            padding: 0;
        }
        div.stButton > button,
        div.stFormSubmitButton > button,
        div.stDownloadButton > button {
            border-radius: 11px;
            font-weight: 700;
        }
        [data-testid="stNumberInput"] input {
            font-size: 1.05rem;
            font-weight: 700;
        }
        .card-head {
            display: flex;
            align-items: flex-start;
            justify-content: space-between;
            gap: .7rem;
            margin-bottom: .2rem;
        }
        .college-name {
            font-size: 1.02rem;
            font-weight: 800;
            color: #0f172a;
            line-height: 1.35;
        }
        .players {
            margin-top: .22rem;
            font-size: .76rem;
            color: #64748b;
        }
        .badge {
            flex: 0 0 auto;
            background: #eff6ff;
            color: #1d4ed8;
            border: 1px solid #bfdbfe;
            border-radius: 999px;
            padding: .23rem .58rem;
            font-size: .72rem;
            font-weight: 800;
            white-space: nowrap;
        }
        .badge.gold {
            background: #fffbeb;
            color: #b45309;
            border-color: #fde68a;
        }
        .badge.muted {
            background: #f8fafc;
            color: #94a3b8;
            border-color: #e2e8f0;
        }
        .total-line {
            display: flex;
            align-items: baseline;
            gap: .28rem;
            margin: .55rem 0 .1rem;
        }
        .total {
            font-size: 2.7rem;
            line-height: 1;
            font-weight: 900;
            letter-spacing: -.045em;
            color: #0f172a;
        }
        .total.leader { color: #b45309; }
        .unit { font-size: .86rem; font-weight: 700; color: #64748b; }
        .meta-line {
            font-size: .77rem;
            color: #64748b;
            margin-bottom: .65rem;
        }
        .dot { color: #cbd5e1; padding: 0 .18rem; }
        .input-hint {
            font-size: .74rem;
            font-weight: 700;
            color: #64748b;
            margin: .15rem 0 .3rem;
        }
        .section-title {
            margin: 1.35rem 0 .35rem;
            font-size: 1.2rem;
            font-weight: 900;
            color: #0f172a;
            letter-spacing: -.01em;
        }
        .section-sub {
            margin: 0 0 .75rem;
            font-size: .82rem;
            color: #64748b;
        }
        .table-wrap {
            overflow-x: auto;
            border-radius: 16px;
            border: 1px solid rgba(148, 163, 184, .24);
            background: rgba(255, 255, 255, .9);
            box-shadow: 0 7px 24px rgba(15, 23, 42, .04);
        }
        table.lb, table.history {
            width: 100%;
            border-collapse: collapse;
            font-size: .88rem;
        }
        table.lb th, table.history th {
            text-align: left;
            font-size: .72rem;
            letter-spacing: .06em;
            color: #64748b;
            background: #f8fafc;
            padding: .72rem .9rem;
            border-bottom: 1px solid #e2e8f0;
            white-space: nowrap;
        }
        table.lb td, table.history td {
            padding: .7rem .9rem;
            border-bottom: 1px solid #f1f5f9;
            color: #334155;
        }
        table.lb tr:last-child td, table.history tr:last-child td { border-bottom: none; }
        table.lb tr.first td { background: linear-gradient(90deg, #fffbeb, #fffdf5); }
        .rank-cell { width: 54px; text-align: center !important; font-weight: 800; }
        .college-cell { font-weight: 700; color: #0f172a !important; }
        .num { text-align: right !important; white-space: nowrap; }
        .change.pos { color: #047857; font-weight: 800; }
        .change.neg { color: #be123c; font-weight: 800; }
        .total-cell { font-size: 1rem; font-weight: 900; color: #0f172a !important; }
        .time-cell { color: #94a3b8 !important; white-space: nowrap; font-size: .8rem; }
        .footer {
            margin-top: 1.5rem;
            text-align: center;
            color: #94a3b8;
            font-size: .74rem;
        }
        div[data-testid="stExpander"] {
            border-radius: 14px;
            background: rgba(255, 255, 255, .72);
        }
        @media (max-width: 900px) {
            .hero { padding: 1.15rem 1.2rem; }
            .hero h1 { font-size: 1.65rem; }
            .stats { grid-template-columns: repeat(2, minmax(0, 1fr)); }
            .total { font-size: 2.3rem; }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def hero_html() -> None:
    st.markdown(
        """
        <div class="hero">
          <div class="eyebrow">线下理论知识竞赛 · 决赛</div>
          <h1>🏆 决赛计分台</h1>
          <p>8 个学院 · 输入分值即累加 · 自动生成排名</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# 登录（可选，仅当 Streamlit Secrets 设置了 APP_PASSWORD 时启用）
# ---------------------------------------------------------------------------

inject_css()
hero_html()
show_flash()

password = configured_password()
if password and not st.session_state.get("_authenticated"):
    st.markdown(
        '<div class="section-sub">请输入访问密码后进入计分台。</div>',
        unsafe_allow_html=True,
    )
    with st.form("login_form"):
        entered = st.text_input("访问密码", type="password", placeholder="请输入访问密码")
        login = st.form_submit_button("进入计分台", type="primary", use_container_width=True)
    if login:
        if hmac.compare_digest(entered, password):
            st.session_state["_authenticated"] = True
            st.rerun()
        else:
            st.error("密码不正确，请重试。")
    st.stop()


# ---------------------------------------------------------------------------
# 主体
# ---------------------------------------------------------------------------

state = load_state()
totals = totals_of(state)
ranks = rank_map(totals)
max_total = max(totals.values()) if totals else 0
leaders = [name for name in COLLEGE_NAMES if totals[name] == max_total]
all_zero = max_total == 0 and all(value == 0 for value in totals.values())

st.markdown(
    stat_cards_html(leaders, max_total, len(state["events"]), state.get("updated_at", "")),
    unsafe_allow_html=True,
)

# 初始分设置 ---------------------------------------------------------------
initial_setup_pending = (
    not state["events"] and all(as_int(value) == 0 for value in state["base"].values())
)
with st.expander("① 设置各学院初始分（默认 0）", expanded=initial_setup_pending):
    st.caption("设置后点击“保存初始分”。修改初始分不会清除已经录入的加减分。")
    base_revision = as_int(state.get("base_revision", 0))
    with st.form(f"base_form_{base_revision}"):
        base_cols = st.columns(2)
        new_base: dict[str, int] = {}
        for index, college in enumerate(COLLEGES):
            name = college["name"]
            with base_cols[index % 2]:
                new_base[name] = st.number_input(
                    name,
                    value=as_int(state["base"].get(name, 0)),
                    step=1,
                    format="%d",
                    key=f"base_{base_revision}_{index}",
                )
        save_base = st.form_submit_button(
            "保存初始分", type="primary", use_container_width=True
        )
    if save_base:
        state["base"] = {name: as_int(new_base.get(name, 0)) for name in COLLEGE_NAMES}
        state["base_revision"] = base_revision + 1
        save_state(state)
        set_flash("success", "初始分已保存，当前总分已重新计算。")
        st.rerun()

# 计分卡片 -----------------------------------------------------------------
st.markdown('<div class="section-title">② 输入数字累加</div>', unsafe_allow_html=True)
st.markdown(
    '<div class="section-sub">正数加分，负数扣分；每次输入后点击“累加”。</div>',
    unsafe_allow_html=True,
)

grid = st.columns(2, gap="large")
for index, college in enumerate(COLLEGES):
    name = college["name"]
    total = totals[name]
    base = as_int(state["base"].get(name, 0))
    rank = ranks[name]
    last_event = last_event_for(state, name)

    if all_zero:
        badge_text = "待开始"
        badge_class = "badge muted"
    elif rank == 1:
        badge_text = "🥇 第 1 名"
        badge_class = "badge gold"
    else:
        badge_text = f"第 {rank} 名"
        badge_class = "badge"

    last_text = f"最近 {last_event['delta']:+d}" if last_event else "暂无记录"
    leader_class = " leader" if rank == 1 and not all_zero else ""

    with grid[index % 2]:
        with st.container(border=True):
            st.markdown(
                f"""
                <div class="card-head">
                  <div>
                    <div class="college-name">{html.escape(name)}</div>
                    <div class="players">{html.escape(' · '.join(college['players']))}</div>
                  </div>
                  <div class="{badge_class}">{badge_text}</div>
                </div>
                <div class="total-line">
                  <span class="total{leader_class}">{total}</span>
                  <span class="unit">分</span>
                </div>
                <div class="meta-line">
                  初始 {base}
                  <span class="dot">·</span>
                  累计 {total - base:+d}
                  <span class="dot">·</span>
                  {last_text}
                </div>
                """,
                unsafe_allow_html=True,
            )

            with st.form(f"score_form_{index}", clear_on_submit=True):
                delta = st.number_input(
                    "本次分值",
                    value=None,
                    step=1,
                    format="%d",
                    placeholder="输入数字，如 10 或 -5",
                    label_visibility="collapsed",
                    key=f"delta_{index}",
                )
                submitted = st.form_submit_button(
                    "累加", type="primary", use_container_width=True
                )

            if submitted:
                if delta is None:
                    st.warning("请先输入一个数字。")
                elif int(delta) == 0:
                    st.warning("请输入非 0 的分数。")
                else:
                    state["events"].append(
                        {
                            "id": uuid.uuid4().hex[:8],
                            "college": name,
                            "delta": int(delta),
                            "created_at": now_cn(),
                        }
                    )
                    save_state(state)
                    set_flash("success", f"{name} 已累加 {int(delta):+d} 分。")
                    st.rerun()

            if st.button(
                "↩ 撤销该学院上一笔",
                key=f"undo_{index}",
                disabled=last_event is None,
                use_container_width=True,
            ):
                target = last_event_for(state, name)
                if target:
                    state["events"] = [
                        event
                        for event in state["events"]
                        if event.get("id") != target.get("id")
                    ]
                    save_state(state)
                    set_flash("info", f"已撤销 {name} 的 {target['delta']:+d} 分。")
                st.rerun()

# 实时排名 -----------------------------------------------------------------
st.markdown('<div class="section-title">实时排名</div>', unsafe_allow_html=True)
st.markdown(leaderboard_html(state), unsafe_allow_html=True)

# 计分记录 -----------------------------------------------------------------
with st.expander(f"📜 计分记录（共 {len(state['events'])} 笔）", expanded=False):
    if not state["events"]:
        st.caption("暂无计分记录。")
    else:
        st.markdown(history_html(state["events"]), unsafe_allow_html=True)
        if len(state["events"]) > 50:
            st.caption("仅显示最近 50 条记录。")

# 侧边栏 -------------------------------------------------------------------
with st.sidebar:
    st.markdown("### 🎛️ 计分控制台")
    st.caption("数据自动保存在应用服务器；刷新页面不会丢失。")
    if st.button("🔄 刷新数据", use_container_width=True):
        st.rerun()

    if password:
        if st.button("退出登录", use_container_width=True):
            st.session_state.pop("_authenticated", None)
            st.rerun()

    st.divider()
    st.markdown("#### 数据导出")
    export_date = datetime.now(CN_TZ).strftime("%Y-%m-%d")
    st.download_button(
        "下载 CSV 成绩表",
        data=csv_bytes(state),
        file_name=f"决赛计分_{export_date}.csv",
        mime="text/csv",
        use_container_width=True,
    )
    st.download_button(
        "下载 JSON 备份",
        data=json_bytes(state),
        file_name=f"决赛计分备份_{export_date}.json",
        mime="application/json",
        use_container_width=True,
    )

    st.divider()
    st.markdown("#### 导入备份")
    uploaded = st.file_uploader("选择 JSON 备份文件", type=["json"])
    if uploaded is not None:
        if st.button("确认导入并覆盖", use_container_width=True):
            try:
                raw = json.loads(uploaded.getvalue().decode("utf-8-sig"))
                restored = normalize_state(raw)
                restored["base_revision"] = (
                    as_int(state.get("base_revision", 0)) + 1
                )
                save_state(restored)
                set_flash("success", "备份已导入，当前计分数据已更新。")
                st.rerun()
            except (UnicodeDecodeError, json.JSONDecodeError):
                st.error("文件不是有效的 JSON 备份。")

    st.divider()
    st.markdown("#### 选手名单")
    for college in COLLEGES:
        st.caption(f"**{college['name']}**  \n{' · '.join(college['players'])}")

    st.divider()
    with st.expander("⚠️ 危险操作"):
        confirmed = st.checkbox("我确认要执行清零操作", key="danger_confirm")
        if st.button(
            "清空加减分（保留初始分）",
            disabled=not confirmed,
            use_container_width=True,
        ):
            state["events"] = []
            save_state(state)
            set_flash("info", "已清空所有加减分记录，初始分保留。")
            st.rerun()
        if st.button(
            "全部归零（初始分也清零）",
            disabled=not confirmed,
            use_container_width=True,
        ):
            fresh = default_state()
            fresh["base_revision"] = as_int(state.get("base_revision", 0)) + 1
            save_state(fresh)
            set_flash("info", "所有数据已恢复为零。")
            st.rerun()

st.markdown(
    '<div class="footer">总分 = 初始分 + 所有累加数字 · 数据自动保存</div>',
    unsafe_allow_html=True,
)
