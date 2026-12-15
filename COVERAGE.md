# Test Coverage Report

Generated with `pytest-cov` (branch coverage enabled in `.coveragerc`; migrations and test files are excluded).

## Summary

| Scope | Requirement | Result |
|---|---|---|
| Models with AI-generated tests: `Order`, `OrderItem`, `User` | ≥ 60% | **100%** |
| All models (incl. `Book`, `Category`) | n/a | **100%** |
| Whole project | n/a | **87.8%** (136 tests) |

The 100% for the models is measured with the **model tests only** (no view or integration tests), so it shows what the unit tests themselves cover. Before this homework `orders/models.py` was covered only indirectly by view tests (93.9%), and `accounts/models.py` was at 87.5%.

## 1. Models

Command:

```bash
pytest tests/test_order_models.py tests/test_user_model.py tests/test_catalog_models.py \
    --cov=orders.models --cov=accounts.models --cov=catalog.models --cov-report=term-missing
```

Result:

```text
_______________ coverage: platform linux, python 3.13.18-final-0 _______________

Name                 Stmts   Miss Branch BrPart   Cover   Missing
-----------------------------------------------------------------
accounts/models.py       8      0      0      0  100.0%
catalog/models.py       24      0      0      0  100.0%
orders/models.py        47      0      2      0  100.0%
-----------------------------------------------------------------
TOTAL                   79      0      2      0  100.0%
39 passed in 4.72s
```

New test files:

- `tests/test_order_models.py`: 21 tests for `Order` and `OrderItem`
- `tests/test_user_model.py`: 6 tests for `User`
- factories `OrderFactory` and `OrderItemFactory` in `tests/factories.py`

## 2. Whole project

Command:

```bash
pytest --cov --cov-report=term-missing
```

Result:

```text
_______________ coverage: platform linux, python 3.13.18-final-0 _______________

Name                                           Stmts   Miss Branch BrPart  Cover   Missing
------------------------------------------------------------------------------------------
accounts/admin.py                                  6      0      0      0 100.0%
accounts/apps.py                                   4      0      0      0 100.0%
accounts/forms.py                                 15      0      2      0 100.0%
accounts/management/commands/setup_groups.py      14     14      2      0   0.0%   1-51
accounts/models.py                                 8      0      0      0 100.0%
accounts/urls.py                                   5      0      0      0 100.0%
accounts/views.py                                 22      1      2      1  91.7%   26
catalog/admin.py                                  20      0      0      0 100.0%
catalog/apps.py                                    4      0      0      0 100.0%
catalog/async_views.py                            31      0     10      0 100.0%
catalog/models.py                                 24      0      0      0 100.0%
catalog/orm_examples.py                           15     15      0      0   0.0%   1-30
catalog/urls.py                                    5      0      0      0 100.0%
catalog/views.py                                  52      3      6      3  89.7%   47, 52, 55
orders/admin.py                                   19      2      0      0  89.5%   58, 61
orders/apps.py                                     4      0      0      0 100.0%
orders/cart.py                                    45      2     12      3  91.2%   25, 32, 45->exit
orders/emails.py                                  17      0      0      0 100.0%
orders/forms.py                                    7      0      0      0 100.0%
orders/models.py                                  47      0      2      0 100.0%
orders/money.py                                    6      0      2      0 100.0%
orders/payments.py                                49      3     14      3  90.5%   43, 86, 91
orders/services.py                                47      1     14      1  96.7%   98
orders/urls.py                                     4      0      0      0 100.0%
orders/views.py                                   60      5      8      4  86.8%   45-49, 119-120, 125->140, 138
orders/webhooks.py                               106     19     34      9  80.0%   32->35, 40-41, 61, 72, 76-77, 83, 90-91, 97, 105, 123, 182-183, 197, 211, 225-228
------------------------------------------------------------------------------------------
TOTAL                                            636     65    108     24  87.8%
136 passed in 10.27s
```

Files at 0% are not application code paths: `catalog/orm_examples.py` is a lesson script with ORM examples, and `setup_groups.py` is a management command that is run by hand.

## How to get an HTML report

```bash
pytest --cov --cov-report=html
xdg-open htmlcov/index.html
```

`htmlcov/` is listed in `.gitignore`, so the HTML report is not committed; this file is the committed version of the report.
