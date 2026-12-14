import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ENGINE = HERE.parents[1] / 'actions' / 'app-regression' / 'engine'
FIXTURES = HERE / 'fixtures'
sys.path.insert(0, str(ENGINE))
