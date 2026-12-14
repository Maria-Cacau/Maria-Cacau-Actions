"""Start states a scenario can declare besides a fresh launch: each function puts the open app back in that state."""

import screens


def products_empty(app) -> None:
    """Produtos open with no result: the Limpar button empties the result and puts the dates back on the current week."""
    screens.open_products(app)
    if 'products.empty_state' not in app.ids():
        app.click('products.clear')
        if not app.until(lambda: 'products.empty_state' in app.ids(), 15):
            raise RuntimeError('Limpar did not bring back the empty state')


STATES = {'products-empty': products_empty}
