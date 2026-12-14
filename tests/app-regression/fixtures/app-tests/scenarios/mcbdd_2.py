from regression_api import scenario
from screens import cards, open_products, query, set_period


@scenario(start='products-empty')
def test_query_by_click_updates_cards(ctx):
    start, end = ctx.value('date_start'), ctx.value('date_end')
    ctx.step(lambda a: (open_products(a), set_period(a, start, end))[1])
    ctx.step(query)
    ctx.step(cards)
