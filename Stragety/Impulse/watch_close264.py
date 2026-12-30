# -*- coding: utf-8 -*-
"""python Stragety/Impulse/watch_close264.py. Offline display of V264 conditional queues only."""
from fractions import Fraction
from html import escape
import json

import pandas as pd

from check_close264 import NEXT, OUT, SEAL, SIDES, threshold
from observation_core import require


def panel(side, plan, data):
    dip = side == "dip"
    title = "急跌优先" if dip else "急涨"
    comparison = "不高于" if dip else "不低于"
    limit = plan["dip_max" if dip else "jump_min"]
    head = [f'<article class="{side}"><h2>{title} <span>510300 {comparison} '
            f'<b id="{side}">{limit:.3f}</b> 元</span></h2>',
            '<p>按昨收范围先看五只</p><table><tr><th>原序</th><th>代码及原名</th>'
            '<th>昨收</th><th>条件区间</th></tr>']
    for c in plan[side+"_previous"][:5]:
        head.append(line(data.loc[c], side))
    head.append('</table><details><summary>展开历史评分全表 · 按原序</summary><table>'
                '<tr><th>原序</th><th>代码及原名</th><th>昨收</th><th>条件区间</th></tr>')
    for c in plan[side]:
        head.append(line(data.loc[c], side))
    head.append('</table></details></article>')
    return "".join(head)


def line(row, side):
    span = "无可行分价"
    if pd.notna(row.min_if_unchanged):
        span = f"{row.min_if_unchanged:.2f}–{row.max_if_unchanged:.2f}"
    return (f"<tr><td>{int(row[side])}</td><td>{row.name} {escape(row.original_name)}</td>"
            f"<td>{row.previous_close:.2f}</td><td>{span}</td></tr>")


def render(plan, data):
    require(plan["day"] == NEXT and plan["seal"] == SEAL and plan["status"] == "conditional_only"
            and not plan["orders_allowed"] and not plan["archive_passed"] and plan["hold_state"] == "unknown",
            "incorrect plan")
    notice = "002594 新浪五分钟响应为空，整批未通过。排序所用 106 个标的的分时及两路日线单独核验通过。没有补记早盘或推定仓位。"
    return render_page(plan, data, "12月30日", notice)


def render_page(plan, data, title, notice):
    require(plan["status"] == "conditional_only" and not plan["orders_allowed"] and
            plan["hold_state"] == "unknown", "observation only")
    require(len(data) == 105 and data.index.is_unique, "incorrect stocks")
    ratios = [Fraction(plan[k]) for k in ("dip_ratio", "jump_ratio")]
    expected = threshold([r*Fraction(str(plan["previous_close"])) for r in ratios], Fraction(str(plan["previous_close"])))
    require(all(plan[k] == v for k, v in expected.items()), "unexpected threshold")
    for s in SIDES:
        for k in (s, s+"_previous"):
            require(plan[k] == list(data.sort_values(k).index), "different queue")
    body = "".join(panel(s, plan, data) for s in SIDES)
    band = data.loc["000568"]
    page = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>原105股 · @title条件观察</title>
<style>
*{box-sizing:border-box}body{background:#f2f6f6;color:#172e3c;margin:0;font:16px/1.6 "Microsoft YaHei",sans-serif}
main{max-width:1120px;margin:24px auto;padding:0 20px}h1,h2,p{margin:0}
h1{font-size:28px;margin:4px 0}small,footer{color:#506572}header{display:flex;align-items:center;
flex-wrap:wrap;justify-content:space-between;gap:8px}label{display:block;font-size:14px;}
input{font:inherit;font-weight:bold;width:86px;padding:4px 8px;border:1px solid #a4b9c0;border-radius:5px}
section{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;margin:16px 0}
article,aside{background:white;padding:18px;border-radius:7px}article{border-top:4px solid #137466}
article.jump{border-color:#2e56a4}h2{color:#12685d;font-size:20px;display:flex;flex-wrap:wrap;
gap:6px 12px;justify-content:space-between;align-items:center}.jump h2{color:#284d97}
h2 span{font-size:15px;font-weight:400}article p,summary{margin:12px 0 4px;font-size:15px;font-weight:bold}
table{width:100%;border-collapse:collapse;font-size:14px;font-variant-numeric:tabular-nums}
th,td{text-align:right;padding:8px 3px;border-bottom:1px solid #dfebee}th{color:#506572;font-weight:400}
td:nth-child(2),th:nth-child(2){text-align:left;padding-left:10px}summary{cursor:pointer;color:#26506c}
aside{font-size:15px}aside p+p{margin-top:6px}.caution{color:#854617}footer{margin-top:14px;font-size:14px}
@media(max-width:860px){section{grid-template-columns:1fr}main{margin:14px auto;padding:0 10px}
article{padding:10px}h1{font-size:22px}table{font-size:13px}}@media print{details{display:none}}
</style></head><body><main><header><div><small>原105股　/　历史截至 @asof　/　仅作核查</small>
<h1>@title · 两列条件候选</h1></div>
<label>510300 参考价（元） <input id="ref" inputmode="decimal" maxlength="6" value="@ref"></label>
</header><p>仅适用于可新开一轮的情形。持有状态未知，09:35 没有提示也须在十点核查全池。</p>
<small id="help">暂按昨收计算。修改框内的参考价，仅更新两列十点边界。</small>
<section>@body</section>
<aside><p><strong>当心昨收过滤漏选</strong>　000568 泸州老窖在急涨原序排第 @rank，昨收 @close 元。若当日参考价不变，十点仍可能在 @min–@max 元内合格。</p>
<p><strong>怎样核对</strong>　上表按昨收严格在 3 至 90 元内的股票优先。区间假设个股参考价不变。十点按实际参考价、股价、有量及绝对涨跌低于 9.3% 重新核对，依历史评分顺序取五只。若两方向同时达标，急跌优先。</p>
<p class="caution"><strong>独立资料</strong>　@notice</p>
</aside><footer>名称沿用研究名单，以代码为准。09:33 条件候选由原生观察脚本另行读取。此页离线使用，无交易接口。</footer>
</main><script>
const input=document.getElementById("ref");
const limits=@ratios;
function update() {
 const ok=/^[0-9]{1,2}(?:[.][0-9]{1,3})?$/.test(input.value) && Number(input.value)>0;
 const ticks=Math.round(Number(input.value)*1000);
 for (const [i,side] of ["dip","jump"].entries()) {
  const numerator=ticks*limits[i][0];
  const denominator=limits[i][1];
  const value=i===0 ? Math.floor((numerator-1)/denominator) : Math.floor(numerator/denominator)+1;
  document.getElementById(side).textContent=ok ? (value/1000).toFixed(3) : "—";
 }
 document.getElementById("help").textContent=ok ? "按输入值试算，仅更新两列十点边界。请核对当日有效参考价。" : "请填入正数，最多两位整数、三位小数。";
}
input.addEventListener("input",update);
</script></body></html>"""
    return (page.replace("@body", body).replace("@ref", f'{plan["previous_close"]:.3f}')
            .replace("@title", escape(title)).replace("@asof", escape(plan["asof"]))
            .replace("@rank", str(int(band.jump))).replace("@notice", escape(notice))
            .replace("@close", f"{band.previous_close:.2f}").replace("@min", f"{band.min_if_unchanged:.2f}")
            .replace("@max", f"{band.max_if_unchanged:.2f}")
            .replace("@ratios", json.dumps([[r.numerator, r.denominator] for r in ratios])))


def run():
    plan = json.loads((OUT/"plan.json").read_bytes())
    data = pd.read_csv(OUT/"queue.csv", dtype={"code": str}).set_index("code")
    page = render(plan, data)
    path = OUT/"20261230_watch.html"
    path.write_text(page, encoding="utf-8")
    print(path)


if __name__ == "__main__":
    run()
