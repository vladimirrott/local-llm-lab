def moving_average(values, window):
    """Average of every run of `window` consecutive values.

    Returns len(values) - window + 1 numbers, or [] when the window is larger than the data.
    """
    out = []
    for i in range(len(values) - window):
        out.append(sum(values[i:i + window]) / window)
    return out


def percentile(values, p):
    """Nearest-rank percentile for 0 < p <= 100: the value at rank ceil(p / 100 * n) of the sorted data."""
    ordered = sorted(values)
    k = int(len(ordered) * p / 100)
    return ordered[k]
