"""Compare the two published SO-101 cohorts at one fixed price schedule."""
import csv
from io import StringIO
from math import isclose

from comparison import label


# Pinned keypose-sensing call totals. See METHODS.md for the source ledgers.
# Successes, calls, input, cached input, output, reasoning, input on first calls.
KEYPOSE = {
    "A":  (15, 134, 1627477,  664704, 40056, 33086, 182938),
    "C":  (15, 270, 2770939, 1416960, 63775, 50835, 147434),
    "E":  (15, 192, 2050990,  742784, 59564, 48249, 148632),
    "AP": (16, 146, 1709445,  777728, 49830, 40538, 174762),
    "F":  (15, 179, 1818494, 1001472, 50246, 38251, 141560),
}


def metrics(n, wins, calls, inp, cached, out, reasoning, first):
    def price(hit):
        return (inp * (8 - 7.60 * hit) + 40 * out) / (1_000_000 * n)

    hit = cached / inp
    return dict(episodes=n, successes=wins, calls=calls, input_tokens=inp,
                cached_input_tokens=cached, output_tokens=out, reasoning_tokens=reasoning,
                calls_per_episode=calls/n, tokens_per_call=(inp+out)/calls,
                tokens_per_episode=(inp+out)/n, first_input_per_episode=first/n,
                reasoning_per_call=reasoning/calls, cache_fraction=hit,
                usd_per_episode=price(hit), usd_without_cache_per_episode=price(0))


def study_rows(data):
    rows = []
    for arm, baseline in KEYPOSE.items():
        s = data["summary"]["arms"][arm]
        first = [e["steps"][1]["input_tokens"] for e in data["episodes"] if e["arm"] == arm]
        assert len(first) == s["episodes"] == 50
        old = metrics(16, *baseline)
        new = metrics(len(first), s["successes"], s["calls"], s["input_tokens"],
                      s["cached_input_tokens"], s["output_tokens"], s["reasoning_tokens"], sum(first))
        assert isclose(new["usd_per_episode"], s["usd_per_episode"], abs_tol=1e-8)
        for name, row, other in (("keypose", old, new), ("keypose-sensing-extended", new, old)):
            # Keep the observed input and output counts. Swap only the cached fraction.
            discount = 7.60 * other["cache_fraction"] * row["input_tokens"] / (1_000_000 * row["episodes"])
            rows.append(dict(study=name, arm=arm, **row,
                             usd_with_other_cache_per_episode=row["usd_without_cache_per_episode"] - discount))
    return rows


def csv_text(rows):
    out = StringIO()
    writer = csv.DictWriter(out, fieldnames=rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: round(v, 10) if isinstance(v, float) else v for k, v in row.items()})
    return out.getvalue()


def comparison_text(rows, page):
    earlier = {r["arm"]: r for r in rows if r["study"] == "keypose"}
    current = {r["arm"]: r for r in rows if r["study"] == "keypose-sensing-extended"}
    text = f"""## 이전 실험과 비교하면 왜 비용 순위가 바뀌었을까?

[기존 실험 · SO-101 Keypose Sensing](https://github.com/hedy23/so101-keypose-sensing) · [기존 결과 페이지](https://hedy23.github.io/so101-keypose-sensing/) · [지표별 비교 그래프]({page}#previous) · [두 실험의 집계 CSV](docs/keypose-comparison.csv)

**A·C·E 중 실행당 비용이 가장 낮은 방식은 A에서 E로 바뀌었다.** 다섯 방식을 모두 보면 기존에는 F, 이번에는 E가 가장 저렴했다. 이번에 E와 A는 모두 50회 성공했고, E는 A보다 실행당 토큰을 23.6%, 환산액을 16.5% 적게 썼다.

아래 화살표는 **기존 → 이번** 순서다. 방식별로 기존 4개 과제 16회, 이번 5개 과제 50회를 집계했다. 실패도 포함하고 같은 API 단가를 적용했다. 기존 보고서의 성공당 비용과 달리 여기서는 총액을 전체 실행 횟수로 나눴다.

| 방식 | 성공 | 실행당 호출 | 호출당 토큰 | 실행당 토큰 | 입력 캐시 비율 | 실행당 환산액 |
|---|---:|---:|---:|---:|---:|---:|
"""
    for arm in KEYPOSE:
        cells = [label(arm)]
        for pattern in ("{successes}/{episodes}", "{calls_per_episode:.2f}", "{tokens_per_call:,.0f}",
                        "{tokens_per_episode:,.0f}", "{cache_fraction:.2%}", "${usd_per_episode:.3f}"):
            cells.append(" → ".join(pattern.format(**r[arm]) for r in (earlier, current)))
        text += "| " + " | ".join(cells) + " |\n"
    text += """
### 호출은 늘었는데 C와 E의 토큰은 왜 줄었나?

실행당 토큰은 평균 호출 수와 호출당 평균 토큰을 곱한 값이다. **A**는 매번 전체 센서를 받는다. 호출당 토큰은 거의 그대로인데 호출이 8.38회에서 12회로 늘어 실행당 토큰이 42.1% 증가했다.

**C**는 센서를 하나씩 요청하고 **E**는 동작 직후 받을 센서를 고른다. 두 방식 모두 이전보다 자주 호출했지만, 호출당 토큰이 각각 54.1%, 41.7% 줄었다. 이 감소 폭이 호출 증가분을 상쇄해 실행당 토큰도 각각 23.9%, 14.3% 줄었다.

### 캐시 적중률이 올라서 순위가 바뀌었나?

캐시로 읽은 입력도 총토큰에 포함된다. 캐시는 같은 입력을 더 낮은 단가로 계산하게 해 준다. 아래는 기록된 입력·출력 토큰 수를 고정하고 각 방식의 캐시 비율만 바꿔 본 실행당 환산액이다. 로봇을 다시 실행하지 않았다.

| 사용량 | 적용한 캐시 비율 | A | C | E |
|---|---|---:|---:|---:|
"""
    for study, source, rate, key in (
        (earlier, "기존", "기존 기록", "usd_per_episode"),
        (earlier, "기존", "이번 비율 가정", "usd_with_other_cache_per_episode"),
        (current, "이번", "기존 비율 가정", "usd_with_other_cache_per_episode"),
        (current, "이번", "할인 없음", "usd_without_cache_per_episode"),
        (current, "이번", "이번 기록", "usd_per_episode"),
    ):
        values = [study[a][key] for a in ("A", "C", "E")]
        amounts = [f"**${v:.3f}**" if v == min(values) else f"${v:.3f}" for v in values]
        text += f"| {source} | {rate} | " + " | ".join(amounts) + " |\n"
    return text + """
기존 사용량에 이번 캐시 비율을 적용해도 A가 가장 저렴하다. 반대로 이번 사용량에서는 할인을 빼도 C와 E가 A보다 저렴하다. **A가 두 방식보다 비싸진 이유를 캐시만으로 설명하기는 어렵다.** 다만 이번 사용량에 기존 캐시 비율을 적용하면 C가 E보다 저렴하다. E의 캐시 비율이 36.22%에서 77.22%로 오른 점은 C와 E의 순위를 가르는 데 영향을 줬다.

### GPT-6.2에서 6.3으로 바뀐 영향은?

기존에는 GPT-6.2 Astra의 Extra High 설정으로 판단마다 새 세션을 열었다. 이번에는 GPT-6.3 Astra의 Ultra 설정으로 한 세션에서 최대 8번 판단했다. 앞선 관측이 대화에 남으면 매번 전체 센서를 받는 A와 일부만 받는 C·E 사이에 입력량 차이가 누적될 수 있다.

이번 실험에서 A·C·E 모두 첫 8회를 같은 세션 안에서 진행한 장면은 42개였다. 8번째 호출의 평균 입력은 A 21,416토큰, C 5,529토큰, E 7,225토큰이었다. 이 중 캐시 할인을 받지 못한 입력도 A 3,016토큰, C 717토큰, E 1,342토큰으로 차이가 났다.

전체 장면을 기준으로 보면 대화 이력이 쌓이기 전인 첫 판단부터 평균 입력이 줄었다. C는 9,215 → 2,438토큰, E는 9,290 → 2,509토큰이었다. 호출당 추론 토큰도 C는 188 → 107개, E는 251 → 148개로 줄었다. 모델 버전과 추론 강도, 입력 구성, 과제와 그리퍼 외형이 함께 달라졌다. 어느 한 요인의 효과를 확인하려면 같은 장면과 설정에서 그 요인만 바꿔 비교해야 한다. [기록 출처와 계산 방법](METHODS.md#keypose)

"""
