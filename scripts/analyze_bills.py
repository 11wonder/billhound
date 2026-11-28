#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""微信支付 / 支付宝账单订阅分析器 1.0

用法：
    python analyze_bills.py "<微信账单.xlsx>" ["<支付宝明细.csv>"] [--out report.md]
"""

import argparse
import statistics
import sys

import pandas as pd

from merchants import (
    MONTH_KEYWORD,
    RECHARGE_KEYWORD,
    SUB_KEYWORD,
    YEAR_KEYWORD,
    CONSUMPTION_CATEGORIES,
    cancel_entry_for,
    gray_label,
    has_gray_keyword,
    is_masked,
    normalize,
)

WECHAT_TRANSFER_TYPES = {
    "转账", "二维码收款", "群收款", "零钱提现", "零钱充值", "微信红包", "转账到银行卡",
}

WECHAT_COLS = [
    "交易时间", "交易类型", "交易对方", "商品", "收支", "金额",
    "支付方式", "状态", "交易单号", "商户单号", "备注",
]
ALIPAY_COLS = [
    "交易时间", "交易分类", "交易对方", "对方账号", "商品说明", "收支", "金额",
    "收付款方式", "交易状态", "交易订单号", "商家订单号", "备注", "空",
]


def parse_wechat(path):
    raw = pd.read_excel(path, header=None, dtype=str)
    hdr = None
    for i in range(len(raw)):
        if str(raw.iloc[i, 0]).strip() == "交易时间":
            hdr = i
            break
    if hdr is None:
        raise ValueError("未找到微信账单表头")
    df = raw.iloc[hdr + 1:].reset_index(drop=True)
    df.columns = WECHAT_COLS[: len(df.columns)]
    df["金额"] = pd.to_numeric(df["金额"], errors="coerce")
    df["交易时间"] = pd.to_datetime(df["交易时间"], errors="coerce")
    df["商品说明"] = df["商品"].fillna("")
    df["来源"] = "微信"
    return df


def parse_alipay(path):
    # 先按行读，定位表头所在行，避免头部元数据列数不一致导致解析失败
    with open(path, "r", encoding="gbk", errors="replace") as f:
        lines = f.readlines()
    hdr = next(
        (i for i, ln in enumerate(lines) if ln.lstrip().startswith("交易时间")),
        None,
    )
    if hdr is None:
        raise ValueError("未找到支付宝账单表头")
    df = pd.read_csv(path, encoding="gbk", skiprows=hdr, dtype=str)
    if len(df.columns) == len(ALIPAY_COLS) - 1:
        df.columns = ALIPAY_COLS[:-1]
    else:
        df.columns = ALIPAY_COLS[: len(df.columns)]
    df = df.drop(columns=["空"], errors="ignore")
    df["金额"] = pd.to_numeric(df["金额"], errors="coerce")
    df["交易时间"] = pd.to_datetime(df["交易时间"], errors="coerce")
    df["商品说明"] = df["商品说明"].fillna("")
    df["来源"] = "支付宝"
    return df


def annotate(spend):
    spend = spend.copy()
    spend["交易对方"] = spend["交易对方"].fillna("").astype(str)
    spend["商品说明"] = spend["商品说明"].fillna("").astype(str)
    norm = spend["交易对方"].apply(normalize)
    spend["规范名"] = norm.apply(lambda x: x[0])
    spend["分类"] = norm.apply(lambda x: x[1])
    spend["文本"] = spend["商品说明"] + " " + spend["交易对方"]
    spend["kw"] = spend["文本"].apply(lambda t: bool(SUB_KEYWORD.search(t)))
    spend["kw_year"] = spend["文本"].apply(lambda t: bool(YEAR_KEYWORD.search(t)))
    spend["kw_month"] = spend["文本"].apply(lambda t: bool(MONTH_KEYWORD.search(t)))
    spend["kw_recharge"] = spend["文本"].apply(lambda t: bool(RECHARGE_KEYWORD.search(t)))
    # 灰色 = 明确的转售关键词，或"掩码个人卖家 + 订阅关键词"
    spend["is_gray"] = spend["文本"].apply(has_gray_keyword) | (
        spend["交易对方"].apply(is_masked) & spend["kw"]
    )
    return spend


def median_interval(g):
    times = sorted(g["交易时间"].dropna())
    if len(times) < 2:
        return 9999
    iv = [(times[i + 1] - times[i]).days for i in range(len(times) - 1)]
    return statistics.median(iv)


def make_sub(name, g, status, spend):
    amounts = sorted(g["金额"].dropna())
    median_amount = amounts[len(amounts) // 2] if amounts else 0
    if status in ("月付订阅", "月付订阅(金额波动)"):
        annual = round(median_amount * 12, 2)
    else:
        annual = round(float(g["金额"].sum()), 2)
    sample = " ".join(g["商品说明"].dropna().unique())[:80]
    return {
        "规范名": name,
        "分类": g["分类"].iloc[0],
        "来源": set(g["来源"].unique()),
        "笔数": int(len(g)),
        "总额": round(float(g["金额"].sum()), 2),
        "中位金额": round(float(median_amount), 2),
        "金额范围": f"{min(amounts):.2f}~{max(amounts):.2f}" if amounts else "-",
        "首笔": g["交易时间"].min(),
        "末笔": g["交易时间"].max(),
        "状态": status,
        "年化": annual,
        "样本": sample,
    }


def find_subscriptions(spend):
    subs, seen = [], set()
    # 灰色渠道优先，避免被后面的关键词分支抢先标记
    for name, g in spend[spend["is_gray"]].groupby("规范名"):
        if name in seen or name == "":
            continue
        sub = make_sub(name, g, "灰色渠道", spend)
        sub["显示名"] = gray_label(" ".join(g["商品说明"])) or name
        subs.append(sub)
        seen.add(name)
    # 同商户 + 同金额，周期稳定
    for (name, amt), g in spend.groupby(["规范名", spend["金额"].round(2)]):
        if name in seen or name == "" or len(g) < 3:
            continue
        if g["分类"].iloc[0] in CONSUMPTION_CATEGORIES:
            continue
        iv = median_interval(g)
        if 25 <= iv <= 40:
            subs.append(make_sub(name, g, "月付订阅", spend))
            seen.add(name)
        elif 330 <= iv <= 400:
            subs.append(make_sub(name, g, "年卡", spend))
            seen.add(name)
    # 同商户（金额有波动）按月重复
    for name, g in spend.groupby("规范名"):
        if name in seen or name == "" or len(g) < 5:
            continue
        if g["分类"].iloc[0] in CONSUMPTION_CATEGORIES:
            continue
        iv = median_interval(g)
        if 25 <= iv <= 40:
            subs.append(make_sub(name, g, "月付订阅(金额波动)", spend))
            seen.add(name)
    # 关键词命中但未进入周期检测
    for name, g in spend[spend["kw"]].groupby("规范名"):
        if name in seen or name == "":
            continue
        txt = " ".join(g["文本"])
        if g["kw_year"].any():
            subs.append(make_sub(name, g, "年卡", spend))
        elif g["kw_recharge"].any() and not g["kw_month"].any():
            subs.append(make_sub(name, g, "充值(非订阅)", spend))
        elif len(g) == 1 and g["kw_month"].any():
            subs.append(make_sub(name, g, "疑似已取消", spend))
        else:
            subs.append(make_sub(name, g, "一次性/买断", spend))
        seen.add(name)
    return subs


def enrich_with_hikes(spend, subs):
    """为月付/年卡订阅补充涨价信息（只看重复出现过的金额）。"""
    for s in subs:
        if not (s["状态"].startswith("月付") or s["状态"] == "年卡"):
            continue
        g = spend[spend["规范名"] == s["规范名"]][["交易时间", "金额"]].dropna()
        if len(g) < 2:
            continue
        vc = g["金额"].value_counts()
        recurring = vc[vc >= 2].index.tolist()
        if len(recurring) < 2:
            continue
        first_seen = g[g["金额"].isin(recurring)].groupby("金额")["交易时间"].min()
        ordered = first_seen.sort_values().index.tolist()
        old, new = ordered[0], ordered[-1]
        if new > old and (new - old) >= 0.5:
            s["涨价_from"] = round(float(old), 2)
            s["涨价_to"] = round(float(new), 2)
            s["涨价_pct"] = round((new - old) / old * 100, 1)
            rec_mask = g["金额"].isin(recurring)
            s["笔数"] = int(rec_mask.sum())
            s["总额"] = round(float(g.loc[rec_mask, "金额"].sum()), 2)
            s["金额范围"] = f"{min(recurring):.2f}~{max(recurring):.2f}"
            s["中位金额"] = round(float(new), 2)
            if s["状态"].startswith("月付"):
                s["年化"] = round(float(new) * 12, 2)
    return subs


def _table_lines(items):
    lines = [
        "| 服务 | 来源 | 分类 | 状态 | 频率/笔数 | 金额范围 | 涨价 | 年化估算 | 管理入口 |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for s in sorted(items, key=lambda x: -x["年化"]):
        src = "+".join(sorted(s["来源"]))
        entry = cancel_entry_for(s["规范名"], s["来源"])
        disp = s.get("显示名") or s["规范名"]
        freq = (
            f"{s['中位金额']}元/月 ×{s['笔数']}笔"
            if s["状态"].startswith("月付")
            else f"{s['笔数']}笔"
        )
        hike = (
            f"{s['涨价_from']:.2f} → {s['涨价_to']:.2f} (+{s['涨价_pct']}%)"
            if "涨价_to" in s
            else "-"
        )
        lines.append(
            f"| {disp} | {src} | {s['分类']} | {s['状态']} | {freq} "
            f"| {s['金额范围']} | {hike} | {s['年化']:,.2f} 元 | {entry} |"
        )
    return lines


def build_report(spend, subs):
    lines = []
    lines.append("# 账单订阅分析报告")
    lines.append("")
    for source in ["微信", "支付宝"]:
        s = spend[spend["来源"] == source]
        if len(s):
            lines.append(
                f"- {source}：支出 {len(s)} 笔，共 {s['金额'].sum():,.2f} 元"
            )
    lines.append("")

    normal = [s for s in subs if s["状态"] != "灰色渠道"]
    gray = [s for s in subs if s["状态"] == "灰色渠道"]
    lines.append("## 正规订阅 / 买断")
    lines.append("")
    lines += _table_lines(normal)
    lines.append("")
    lines.append("## 灰色渠道 / 不明扣费")
    lines.append("")
    lines += _table_lines(gray)
    lines.append("")

    if gray:
        lines.append("## 灰色渠道风险提示")
        lines.append("")
        for s in gray:
            disp = s.get("显示名") or s["规范名"]
            lines.append(f"- {disp}（账单名：{s['规范名']}）：{s['样本'] or '（无商品说明）'}，共 {s['总额']:,.2f} 元。无官方取消入口，建议停止购买或自行联系卖家。")
        lines.append("")

    non_sub = spend[~spend["规范名"].isin([s["规范名"] for s in subs])]
    top = (
        non_sub.groupby("规范名")
        .agg(笔数=("金额", "size"), 总额=("金额", "sum"))
        .sort_values("笔数", ascending=False)
        .head(10)
    )
    lines.append("## 高频消费（非订阅，供参考）")
    lines.append("")
    lines.append("| 商户 | 笔数 | 总额 |")
    lines.append("|---|---|---|")
    for name, row in top.iterrows():
        lines.append(f"| {name} | {int(row['笔数'])} | {row['总额']:,.2f} 元 |")
    lines.append("")
    lines.append("> 本报告本地生成，不包含姓名、账号等个人信息；管理入口仅用于引导，不代用户取消订阅。")
    return "\n".join(lines)


def _chat_table_lines(items):
    lines = [
        "| 服务 | 来源 | 状态 | 频率/笔数 | 年化 | 备注 |",
        "|---|---|---|---|---|---|",
    ]
    for s in sorted(items, key=lambda x: -x["年化"]):
        disp = s.get("显示名") or s["规范名"]
        src = "+".join(sorted(s["来源"]))
        freq = (
            f"{s['中位金额']}元/月 ×{s['笔数']}笔"
            if s["状态"].startswith("月付")
            else f"{s['笔数']}笔"
        )
        notes = []
        if "涨价_to" in s:
            notes.append(f"涨价 {s['涨价_from']:.2f}→{s['涨价_to']:.2f}")
        if s["状态"] == "灰色渠道":
            notes.append("灰产·无取消入口")
        elif s["状态"] == "疑似已取消":
            notes.append("已停扣")
        note = "；".join(notes) or "-"
        lines.append(
            f"| {disp} | {src} | {s['状态']} | {freq} | {s['年化']:,.0f} 元 | {note} |"
        )
    return lines


def build_chat_table(subs):
    """聊天框精简表格：正规订阅与灰色渠道分开两张表。"""
    normal = [s for s in subs if s["状态"] != "灰色渠道"]
    gray = [s for s in subs if s["状态"] == "灰色渠道"]
    parts = []
    if normal:
        parts.append("**正规订阅 / 买断**")
        parts += _chat_table_lines(normal)
    if gray:
        if parts:
            parts.append("")
        parts.append("**灰色渠道 / 不明扣费**")
        parts += _chat_table_lines(gray)
    return "\n".join(parts)


def main():
    if sys.stdout and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("wechat", nargs="?", help="微信支付账单 xlsx 路径")
    ap.add_argument("alipay", nargs="?", help="支付宝交易明细 csv 路径")
    ap.add_argument("--out", help="输出报告到文件")
    ap.add_argument("--chat", action="store_true", help="在聊天框输出精简表格")
    args = ap.parse_args()
    if not args.wechat and not args.alipay:
        ap.error("至少提供一个账单文件")

    frames = []
    if args.wechat:
        frames.append(parse_wechat(args.wechat))
    if args.alipay:
        frames.append(parse_alipay(args.alipay))
    all_df = pd.concat(frames, ignore_index=True)
    spend = all_df[all_df["收支"] == "支出"].copy()
    if spend.empty:
        print("未找到支出记录")
        return
    spend = annotate(spend)
    # 订阅判定只对"商户消费"做，剔除微信里的个人转账/提现
    candidates = spend[
        ~(
            (spend["来源"] == "微信")
            & (spend["交易类型"].isin(WECHAT_TRANSFER_TYPES))
        )
    ].copy()
    subs = find_subscriptions(candidates)
    subs = enrich_with_hikes(candidates, subs)
    report = build_report(spend, subs)
    if args.chat:
        print(build_chat_table(subs))
    elif not args.out:
        print(report)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(report)
        print(f"报告已写入 {args.out}")


if __name__ == "__main__":
    main()
