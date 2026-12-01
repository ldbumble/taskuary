"""THE EVAL SET: the walks' scenarios as scored tasks, so a new model or a new build can be measured and a regression seen (evals/README.md).

    python -m evals list
    python -m evals run --road hipaa --model <name> [--tasks a,b] [--budget 6]
    python -m evals compare <run> <baseline>

Dev tooling, not the product: it is outside the `taskuary` package (nothing here ships in the wheel) and beside tests/, whose stand-in
CLI it borrows. Live runs are on demand only; CI runs the scorer's own tests (tests/test_evals.py), which need no model."""
VERSION = 1
