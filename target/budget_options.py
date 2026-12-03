import argparse
import math
from decimal import Decimal, InvalidOperation

def seconds(text):
    if text.lower()=='none':
        return math.inf
    try:
        d=Decimal(text)
        if not d.is_finite() or d<0:
            raise ValueError()
        if d==0:
            return math.inf
        v=float(d)
        if not 0<v<math.inf:
            raise ValueError()
        return v
    except (InvalidOperation,ValueError,OverflowError):
        raise argparse.ArgumentTypeError('Use positive CPU seconds, or 0/none for unlimited.')

def limit_json(v):
    return v if math.isfinite(v) else None

def alternating_rounds(limit,clock):
    """Finite budgets share the remainder once; unlimited budgets revisit all four ops."""
    if math.isfinite(limit):
        yield limit
    else:
        span=2.6
        while True:
            yield clock()+span
            span*=2

