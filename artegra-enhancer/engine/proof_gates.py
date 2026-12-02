"""v6's proof gates: the registered GPU rows each of v6's unproven switches needs before it may flip, and the record of the
rows that passed.

Each switch below is a constant that flips in one commit (engine/executor.py, service/engine_options.py). The rows a switch
needs are listed here, in the tree, and the GPU packet that registers them is built from this list (so the packet's
`flips_on_pass` cannot drift from the code). A switch counts only when every row it names has a pass in PASSED, and the
switches read that at run time (executor.every_plan_proven, engine_options.halo_ported and the speed port's switches), so a
constant set alone moves nothing in a release build. PASSED is empty: no v6 row has run. It is written only by the commit
that flips a switch, from the proof check's record (row id -> its run, its packet and the verdict 'PASS').

The rows (their marks are in the packet's REGISTERED.json):
- EVERY_PLAN_PROVEN (the REPLACE arrangement, after v6's own proofs: a
  Bolt 4x case, the two-card rows, real 8-24 GB cards and real 32/48 GB PCs including R5's 12 GB margin, a visual blind
  comparison once any engine pixel changes, and a time shown honestly or the gap closed; one switch for
  every class at once, so the checks gate the one switch, not a class each).
- SMALL_PC_MEASURED (computers whose memory cap is under the measured small-job peak, in practice 32 GB PCs: until it is
  granted, their plans say so in plain words, engine_options.small_pc_note): the 32 GB emulation rows, fresh and with a
  second image in the same service, the 48 GB emulation's second image (a fresh engine per image under the warm figure),
  a 32 GB PC with a real 24 GB card and a real 32 GB PC (PC32-REAL).
- v6b:memory-port (29 Nov 2026, engine-check-2): the shared row PC-REAL ("a real 32 GB or 48 GB PC") is split, so a
  pass on a 32 GB PC (which has no Large-image class: REPLACE falls back there) can no longer grant REPLACE's row:
  PC32-REAL gates SMALL_PC_MEASURED and PC48-REAL (P48-R and U-1, REPLACE side, on a real 48 GB PC) gates
  EVERY_PLAN_PROVEN. U-1S is U-1's split-finish case: Redux 4x unlightened on the 48 GB
  emulation, whose last pass runs a split finish that pc64's forced plan does not.
- HALO_REDUCTION_PORTED (the "Halo Reduction (beta)" switch is listed): GPU rows with the option on at 2x, 4x, 6x and 8x on
  each executor that carries it, each with the CPU replay equal to the GPU output and the halo metric recorded.
- BOLT_4X_PROVEN (Bolt at 4x: its recipe's 2x stage on each stage of a 4x plan at supersample 2;
  inputs and seeds, its first pass equal to Bolt 2x's output, its memory and each stage's time measured; it replaces B4-1,
  see below) and B4-32 (the 32 GB emulation). B4-2 also stays in EVERY_PLAN_PROVEN's rows.
- FULLER_PLAN_PROVEN (with REPLACE on, the Large-image engine's own plan where 5.0.1's is held lighter by its side limit):
  that plan's output equal to a smaller machine's output of the same plan, and a blind comparison against 5.0.1's own
  lighter plan (U-2J), since its pixels have no 5.0.1 reference.
- The speed port's three switches and Turbo: the rows their own packets name.
- TURBO_HALO_PROVEN (turbo:impl, 30 Nov 2026): Turbo with Halo Reduction (beta), its own row
  PT3-H, never TURBO_PROVEN's. Until it passes a Turbo image withholds the option with its note (service/runner.halo_notes).

`UNREGISTERED` names the rows that cannot count yet, with the reason: they still gate their switch, and no pass of theirs
counts (missing() lists them whatever the record says), so their switch stays off until the commit that registers them
removes the entry. `REGISTERED_IN` names the packet whose REGISTERED.json holds each row's marks; a pass counts only from
that packet. `JUDGED` names the rows whose decision includes a blind comparison: their pass entry also names the tallied
verdicts (`blind_tally`). `WITHDRAWN` names rows a later packet replaced; no gate names them.

v6b:engine-fix (29 Nov 2026, engine-check): B4-1 (v6mp-am1-2ee00ef) registered no quality decision (its bar was a
compared it with Redux 4x (Bolt 4x is proven by a registered GPU row against Redux
4x on the same inputs). It is withdrawn. B4-2 (v6mp-am2) carries the decision as a mark, with the first pass's stage file always kept and
read; it stays in UNREGISTERED until that bar is confirmed, so no pass of
it can count before then. B4-32 is Bolt 4x of a small image on the 32 GB emulation:
the planner admits Bolt 4x there for small inputs. P48-L is a lightened s1.5 stage near the cap on
the 48 GB emulation, the kind of stage M6n-D3 read 1.76 GiB over 5.0.1's bound.

v6b:engine-fix: the halo switch also needs H-C2B (Bolt 2x with the option, on the classic executor), H-W1
(a 128 GB PC classic last pass above 100 MP with it), H-S2 (an image split over two cards with it, equal to the one-card
output) and H-R6 (a classic-admitted image whose classic last pass cannot hold the clamp, run on the Large-image engine with
the classic's own stages: executor.halo_route).

turbo:freeze (30 Nov 2026): Turbo's rows PT1-PT6 and PT3-H are registered in the packet
v6tp-<commit> (its REGISTERED.json holds every mark), frozen from the commit that made this entry, before any Turbo GPU
result existed. PT3, PT4 and PT6 are JUDGED (their pass entry names the blind tally of two judges); PT1,
PT2 and PT5 decide on their marks alone. TURBO_PROVEN needs all six, so it is one switch for every card and memory class at
once; there is no separate Balanced switch (Turbo reaches a Balanced worker only through TURBO_PROVEN, whose gate holds PT6).
PT3-H gates TURBO_HALO_PROVEN only, never TURBO_PROVEN. The constants stay False and PASSED stays empty.

It is a record of its own,
never a pass: PASSED stays empty, every row keeps the verdict it was read with, and missing() still lists every row without
TURBO_PROVEN (Turbo is offered; its rows PT3-PT6 read FAIL) and HALO_REDUCTION_PORTED (Halo Reduction (beta) is listed,
off by default; its rows are not proven). TURBO_HALO_PROVEN (PT3-H failed), BOLT_4X_PROVEN and every other
switch have none and stay off."""
from types import MappingProxyType

GATES = {
    'EVERY_PLAN_PROVEN': {
        'where': 'engine/executor.py',
        'rows': ('Q-1', 'Q-2', 'Q-3', 'Q-4', 'Q-5', 'Q-6', 'Q-7', 'T-W1', 'W-R1', 'W-R2', 'C-R12', 'C-R16', 'C-REAL',
                 'P48-R', 'U-1', 'U-1S', 'PC48-REAL', 'B4-2'),
    },
    'FULLER_PLAN_PROVEN': {
        'where': 'engine/executor.py',
        'rows': ('U-2', 'U-2J'),
    },
    'SMALL_PC_MEASURED': {
        'where': 'service/engine_options.py',
        'rows': ('M6n-1', 'M6n-2', 'M6n-W32', 'P48-W', 'P48-L', 'C24-REAL', 'PC32-REAL'),
    },
    'HALO_REDUCTION_PORTED': {
        'where': 'service/engine_options.py',
        'rows': ('H-B2', 'H-B4', 'H-B6', 'H-B8', 'H-C2', 'H-C4', 'H-C6', 'H-C8', 'H-C2B', 'H-W1', 'H-S2', 'H-R6'),
    },
    'BOLT_4X_PROVEN': {
        'where': 'service/engine_options.py',
        'rows': ('B4-2', 'B4-32'),
    },
    'SPEED_PORT_PROVEN': {'where': 'service/engine_options.py', 'rows': ('PE1',)},
    'SPEED_BALANCED_PROVEN': {'where': 'service/engine_options.py', 'rows': ('PE3',)},
    'SPEED_MULTI_PROVEN': {'where': 'service/engine_options.py', 'rows': ('PWS1', 'PWS2')},
    'TURBO_PROVEN': {'where': 'service/engine_options.py', 'rows': ('PT1', 'PT2', 'PT3', 'PT4', 'PT5', 'PT6')},
    'TURBO_HALO_PROVEN': {'where': 'service/engine_options.py', 'rows': ('PT3-H',)},
}

# 30 Nov 2026: B4-2's bar is CONFIRMED as registered in v6mp-am2-078eb11 before any
# Bolt 4x output exists: for every metric (M1-M6) and both inputs, worse_by(Bolt 4x, Redux 4x) <= worse_by(Bolt 2x, Redux 2x) + floor,
# plus the two blind judges with the Bolt 2x vs Redux 2x calibration pairs (30 Nov 2026).
# UNREGISTERED; B4-32 may run after it.
# 30 Nov 2026 (turbo:freeze): Turbo's rows PT1-PT6 and PT3-H are registered (packet v6tp), before any
# Turbo GPU result exists; this commit removes their entries. TURBO_PROVEN and TURBO_HALO_PROVEN stay False until granted.
UNREGISTERED = {}

# The packet whose REGISTERED.json holds each row's marks (a name prefix: the packet folder is <prefix>-<commit>). A row
# re-registered by a later packet names the later one: v6mp-am2 supersedes v6mp-am1-2ee00ef whole (none of its rows ran) and
# re-registers W-R1, W-R2, C-R12, C-R16, P48-R and U-1 with an end-to-end time mark (engine-check; none had run), and
# C-REAL, which repeats C-R12 / C-R16 on a real card, so that it reads their marks with the time marks.
REGISTERED_IN = {
    **{r: 'v6mp-3a3c205' for r in ('Q-1', 'Q-2', 'Q-3', 'Q-4', 'Q-5', 'Q-6', 'Q-7', 'T-W1', 'U-2', 'U-2J',
                                   'M6n-1', 'M6n-2', 'M6n-W32', 'P48-W', 'C24-REAL', 'H-B2', 'H-B4', 'H-B6', 'H-B8')},
    **{r: 'v6mp-am2' for r in ('W-R1', 'W-R2', 'C-R12', 'C-R16', 'C-REAL', 'P48-R', 'U-1', 'U-1S', 'PC48-REAL', 'PC32-REAL',
                               'P48-L', 'B4-2', 'B4-32', 'H-C2', 'H-C4', 'H-C6', 'H-C8', 'H-C2B', 'H-W1', 'H-S2', 'H-R6')},
    **{r: 'v6ep-3a3c205' for r in ('PE1', 'PE3', 'PWS1', 'PWS2')},
    **{r: 'v6tp' for r in ('PT1', 'PT2', 'PT3', 'PT4', 'PT5', 'PT6', 'PT3-H')},       # turbo:freeze, 30 Nov 2026
}

# Rows whose decision includes a blind comparison: a pass entry also names the tallied verdicts ('blind_tally').
JUDGED = ('B4-2', 'U-2J', 'PT3', 'PT4', 'PT6')

# Rows a later packet replaced (no gate names them; a pass of theirs never counts).
WITHDRAWN = {
    'B4-1': ('v6mp-am1-2ee00ef registered no quality decision: its bar was a proposal and its memory, graph and time marks '
             'decided on their own; replaced by B4-2 (v6mp-am2)'),
}

# Rows the test machines cannot run: they need hardware the test machines do not have, so they pass only on that hardware.
NEEDS_HARDWARE = {
    'C-REAL': 'a real 8, 12, 16 or 24 GB NVIDIA card (the test machines have RTX 5090 32 GB cards only)',
    'PC32-REAL': 'a real 32 GB PC (the test machines are 64 GB and 128 GB PCs)',
    'PC48-REAL': 'a real 48 GB PC (the test machines are 64 GB and 128 GB PCs)',
    'C24-REAL': 'a 32 GB PC with a real 24 GB card',
}

PASSED = {}

# Not a pass: no PASSED entry is written for any row, and each row keeps the verdict it was read with. Read only from this
OWNER_RULINGS = MappingProxyType({
    'TURBO_PROVEN': MappingProxyType({
        'date': '2026-12-01',
        'decision': ("Turbo is offered as built and released with v6; Bolt stays at 2x "
                     "for now"),
        'packet': ('v6tp-9cbaf46',),
        'rows_passed': ('PT1', 'PT2'),
        'rows_not_passed': ('PT3', 'PT4', 'PT5', 'PT6'),
        'rows_read': 'PT1 and PT2 PASS; PT3, PT4, PT5 and PT6 FAIL (machine marks; PT4, PT5 and PT6 on memory and on the '
                     'emulated 12 GB card and 32 GB PC); PT3-H FAIL',
        'what_it_waives': 'PT3, PT4, PT5 and PT6: Turbo is offered (2x, Default, one card per image, its own plan and '
                          'admission as built) without their passes. It waives nothing else: PT3-H stays failed, so Halo '
                          'Reduction (beta) stays withheld from Turbo images (TURBO_HALO_PROVEN), and Bolt stays at 2x '
                          '(BOLT_4X_PROVEN).',
    }),
    'HALO_REDUCTION_PORTED': MappingProxyType({
        'date': '2026-12-01',
        'decision': ("Halo Reduction (beta) ships, off by "
                     "default"),
        'packet': ('v6mp-3a3c205', 'v6mp-am2-078eb11'),
        'rows_passed': (),
        'rows_not_passed': ('H-B2', 'H-B4', 'H-B6', 'H-B8', 'H-C2', 'H-C4', 'H-C6', 'H-C8', 'H-C2B', 'H-W1', 'H-S2', 'H-R6'),
        'rows_read': 'not proven: the rows that ran are invalid (they ran another finish plan than registered), H-C6 has a '
                     'peak counter over its bound and H-S2 a void time mark; the option lowers halos as designed in every '
                     'finished row',
        'what_it_waives': 'the gate\'s rows: Halo Reduction (beta) is listed and offered, off by default '
                          'for every image, preset, restored workspace and new install. It waives nothing else: Turbo images '
                          'run without it (TURBO_HALO_PROVEN, PT3-H).',
    }),
})


def ruled(switch):
    """True when `switch` has a ruling (OWNER_RULINGS), whatever its rows read. Never a pass
    (granted() and missing() read PASSED only), and never from the environment."""
    return switch in OWNER_RULINGS


def ruling_problems():
    """What is wrong with the ruling record (empty when nothing): a ruling for a switch no gate names, one without the
    decision, its date, its packet or what it waives, or one whose rows are not its gate's rows."""
    out = []
    for switch, r in OWNER_RULINGS.items():
        if switch not in GATES:
            out.append(f'{switch}: no gate has this name')
            continue
        if not r.get('decision') or not r.get('date') or not r.get('packet') or not r.get('what_it_waives'):
            out.append(f'{switch}: a ruling needs the owner\'s decision, its date, its packet and what it waives')
        if set(r.get('rows_passed', ())) | set(r.get('rows_not_passed', ())) != set(rows(switch)):
            out.append(f'{switch}: its rows are not the gate\'s rows')
    return out


def rows(switch):
    """The row ids `switch` needs, in order."""
    return tuple(GATES[switch]['rows'])


def entry_problem(row, entry):
    """Why a pass-record entry does not count for `row`, or None: the row is withdrawn or not registered yet, or the entry
    lacks its run, its packet (the row's REGISTERED_IN packet) or the verdict 'PASS', or a judged row's entry lacks its
    blind tally."""
    if row in WITHDRAWN:
        return f'{row}: withdrawn ({WITHDRAWN[row]})'
    if row in UNREGISTERED:
        return f'{row}: not registered yet ({UNREGISTERED[row]})'
    if not isinstance(entry, dict) or not entry.get('run') or not entry.get('packet') or entry.get('verdict') != 'PASS':
        return f'{row}: an entry needs its run, its packet and the verdict PASS'
    want = REGISTERED_IN.get(row)
    if want and not str(entry['packet']).startswith(want):
        return f'{row}: its marks are in {want}, not {entry["packet"]}'
    if row in JUDGED and not entry.get('blind_tally'):
        return f'{row}: a judged row needs its blind tally'
    return None


def missing(switch, passed=None):
    """The rows of `switch` without a pass that counts (passed: PASSED, read now): an unregistered row is always missing."""
    rec = PASSED if passed is None else passed
    return [r for r in rows(switch) if r not in rec or entry_problem(r, rec[r]) is not None]


def granted(switch, passed=None):
    """True when every row `switch` needs has a pass that counts in the record."""
    return not missing(switch, passed)


def record_problems(passed=None):
    """What is wrong with the pass record (empty when nothing): an entry for a row no gate names, or one that cannot count
    (entry_problem)."""
    rec = PASSED if passed is None else passed
    known = {r for g in GATES.values() for r in g['rows']}
    out = []
    for r, e in rec.items():
        if r not in known:
            out.append(f'{r}: no gate names this row' + (f' (withdrawn: {WITHDRAWN[r]})' if r in WITHDRAWN else ''))
            continue
        why = entry_problem(r, e)
        if why:
            out.append(why)
    return out
