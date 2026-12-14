from regression_api import scenario
from screens import DATES, open_products, query, set_period, table_rows, total_geral


@scenario(start='products-empty')
def test_sums_same_product_across_orders(ctx):
    start, end = ctx.value('date_start'), ctx.value('date_end')
    ctx.step(open_products, DATES)
    ctx.step(lambda a: (set_period(a, start, end), query(a))[0])
    ctx.step(lambda a: {f'product:{name}': units for name, units in table_rows(a).items()})
    ctx.step(total_geral)
