from regression_api import scenario
from screens import DATES, status


@scenario(start='launch')
def test_opens_authenticated_on_empty_products(ctx):
    ctx.step(lambda a: None, DATES)  # Dado: the fake credential and sheet come with MC_ENVIRONMENT=test
    ctx.step(lambda a: {}, DATES)  # Quando abro o app: the window is open and loaded
    ctx.step(lambda a: {'authenticated': status(a).startswith('Credenciais: configuradas'), 'sheet_active': 'Planilha selecionada:' in status(a)}, DATES)
    ctx.step(lambda a: {'empty_state': 'products.empty_state' in a.ids()}, DATES)
