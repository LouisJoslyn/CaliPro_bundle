"""Custom pass-set rule example: the epidemic must peak between day 10 and day 35."""


def peak_in_window(outputs, params, iteration):
    peak_day = outputs.loc[outputs["I"].idxmax(), "time"]
    return 10 <= peak_day <= 35
