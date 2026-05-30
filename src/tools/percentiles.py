def percentile(sorted_values: list[float], p: float) -> float | None:
    if not sorted_values:
        return None
    if len(sorted_values) == 1:
        return sorted_values[0]
    k = (len(sorted_values) - 1) * (p / 100.0)
    f = int(k)
    c = min(f + 1, len(sorted_values) - 1)
    if f == c:
        return sorted_values[f]
    return sorted_values[f] + (sorted_values[c] - sorted_values[f]) * (k - f)


def latency_percentiles(durations: list[float]) -> dict[str, float | None]:
    if not durations:
        return {"p50": None, "p95": None, "p99": None}
    sorted_d = sorted(durations)
    return {
        "p50": percentile(sorted_d, 50),
        "p95": percentile(sorted_d, 95),
        "p99": percentile(sorted_d, 99),
    }
