"""Helpers shared by the scenario tests: how to reach and read the Produtos screen through UI Automation."""

import re

DATES = ('products.date_start.field', 'products.date_end.field')


def status(app) -> str:
    return app.text_of('status_bar.text')


def open_products(app) -> None:
    app.click('sidebar.item.products')
    if not app.screen_ids('products'):
        raise RuntimeError('the Produtos screen did not show its controls')


def set_period(app, start: str, end: str) -> dict:
    """Sets both dates; each set_date returns what the field shows after the paste."""
    return {'date_start': app.set_date(DATES[0], start), 'date_end': app.set_date(DATES[1], end)}


def query(app) -> None:
    app.click('products.query')
    if not app.until(lambda: 'products.empty_state' not in app.ids(), 30):
        raise RuntimeError('the empty state did not go away after Consultar')
    app.until(lambda: app.text_of('products.stat_orders.value').isdigit(), 10)


def cards(app) -> dict:
    return {'orders': int(app.text_of('products.stat_orders.value')), 'items': int(app.text_of('products.stat_items.value')),
            'products': int(app.text_of('products.stat_unique.value'))}


def table_rows(app) -> dict[str, int]:
    """Product name -> units, from the cells of the summary table (cells come as name, total, name, total, ...)."""
    cells = [e.window_text() for e in app.find('products.table.table').descendants(control_type='DataItem')]
    return {name: int(re.match(r'\d+', total).group(0)) for name, total in zip(cells[0::2], cells[1::2])}


def total_geral(app) -> dict:
    """The footer row "Total geral" is painted without a UI Automation text, so the total is the sum of the rows read,
    required to equal the "itens a expedir" card; the footer pixels are covered by the reference image."""
    total = sum(table_rows(app).values())
    if total != cards(app)['items']:
        raise RuntimeError(f'rows add up to {total} but the items card says {cards(app)["items"]}')
    return {'total': total}
