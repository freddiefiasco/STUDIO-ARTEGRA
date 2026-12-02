"""A test's pass record for a v6 switch's gate (engine/proof_gates.py; v6b:engine-fix, 29 Nov 2026): one entry per row of
the gate, each from the packet that registers its marks (proof_gates.REGISTERED_IN) and, for a judged row, with its blind
tally, so the entry counts. A row the tree still holds back (proof_gates.UNREGISTERED) never counts whatever its entry;
`registered(switch)` clears that hold for a test of the switch with its whole gate passed, as the commit that registers those
the service's answers with every switch off, as before the rulings."""
from types import MappingProxyType
from unittest import mock

from engine import proof_gates


def grant(switch):
    """{row: a pass entry that counts} for every row of `switch`'s gate."""
    out = {}
    for r in proof_gates.rows(switch):
        e = {'run': 'test-run', 'packet': proof_gates.REGISTERED_IN.get(r, 'test-packet'), 'verdict': 'PASS'}
        if r in proof_gates.JUDGED:
            e['blind_tally'] = 'test-tally'
        out[r] = e
    return out


def registered(switch):
    """A patch of proof_gates.UNREGISTERED without `switch`'s rows (the commit that registers them)."""
    keep = {k: v for k, v in proof_gates.UNREGISTERED.items() if k not in proof_gates.rows(switch)}
    return mock.patch.dict(proof_gates.UNREGISTERED, keep, clear=True)


def no_rulings():
    return mock.patch.object(proof_gates, 'OWNER_RULINGS', MappingProxyType({}))
