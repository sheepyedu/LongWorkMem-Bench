"""Read commercial terms and their successor boundary in one SQLite snapshot."""


def selected_row(store, band, currency, instant):
    row=store.connect().execute(
        "SELECT t.valid_from,t.rate_bps,t.fx_num,t.fx_den,t.authority, "
        "(SELECT min(n.valid_from) FROM tariff n WHERE n.band=t.band AND n.unit_code=t.unit_code "
        "AND n.valid_from>t.valid_from) AS next_from FROM tariff t "
        "WHERE t.band=? AND t.unit_code=? AND t.valid_from<=? ORDER BY t.valid_from DESC LIMIT 1",
        (band,currency,instant)).fetchone()
    if row is None:raise ValueError("no published tariff")
    return dict(row)


def row_at(store, band, currency, instant):
    value=selected_row(store,band,currency,instant)
    del value["next_from"]
    return value
