"""Formula tools: the argument names of each formula are the arguments of the tool."""
import inspect

from .packbase import num, pack


def one(function):
    names = list(inspect.signature(function).parameters)
    sample = {n: p.default for n, p in inspect.signature(function).parameters.items()}

    def run(a):
        value = function(*[num(a, n) for n in names])
        if isinstance(value, complex):
            raise ValueError("these numbers have no real answer")
        return value

    return run, ", ".join(names), sample


def formulas(space, name, title, words, table):
    pack(space, name, title, words, {k: one(f) for k, f in table.items()})
