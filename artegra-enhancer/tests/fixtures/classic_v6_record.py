"""Write v6's registered change to the classic engine's files (G0c for v6).

5.0.2 froze 5.0.1's classic files and registered one diff, tests/fixtures/sam_lean_5_0_2.diff (the lean SAM node). v6
edits the classic engine by design (the speed port: ClaudeV4Finish `threads`, ClaudeUpscaleModelTiled `fast`,
graph_v5t.apply_speed_port, the two new files v4finish_par.py and dat_fast.py; Halo Reduction (beta): ClaudeV4Finish
`dehalo`, `anchor` and `anchor_factor`, graph_v5t.apply_halo_reduction and the new file v4finish_halo.py), so v6
registers its own diff on top of
5.0.2's, the same way: tests/fixtures/classic_v6.diff (5.0.2's files to v6's) and tests/fixtures/classic_v6.json (the new
files, the top-level definitions the diff changes, and the classic pack's tree hash). tests/test_engine_identity.py undoes
both diffs, in order, and checks 5.0.1's bytes come back.

    python -B tests/fixtures/classic_v6_record.py --root . --base <folder holding 5.0.2's three files at their paths>"""
import argparse
import ast
import difflib
import hashlib
import json
import sys
from pathlib import Path

CHANGED = ('engine/graph_v5t.py', 'node_pack/MANIFEST.json', 'node_pack/claude_creative/__init__.py')
NEW_FILES = ('node_pack/claude_creative/dat_fast.py', 'node_pack/claude_creative/v4finish_par.py',
             'node_pack/claude_creative/v4finish_halo.py')


def defs(source):
    """{top-level name: ast dump} of a module's functions, classes and assignments."""
    out = {}
    for node in ast.parse(source).body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            out[node.name] = ast.dump(node)
        elif isinstance(node, ast.Assign) and all(isinstance(t, ast.Name) for t in node.targets):
            for t in node.targets:
                out[t.id] = ast.dump(node)
    return out


def changed_defs(old, new):
    a, b = defs(old), defs(new)
    return sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', required=True)
    ap.add_argument('--base', required=True)
    a = ap.parse_args(argv)
    root, base = Path(a.root).resolve(), Path(a.base).resolve()
    sys.path.insert(0, str(root))
    from service import config
    diff, names = [], {}
    for rel in CHANGED:
        old = (base / rel).read_bytes().decode('utf8')
        new = (root / rel).read_bytes().decode('utf8')
        diff += difflib.unified_diff(old.replace('\r\n', '\n').splitlines(True), new.replace('\r\n', '\n').splitlines(True),
                                     rel, rel, n=1)
        if rel.endswith('.py'):
            names[rel] = changed_defs(old, new)
    (root / 'tests' / 'fixtures' / 'classic_v6.diff').write_text(''.join(diff), encoding='utf8', newline='\n')
    rec = {'about': ("v6's registered change to the classic engine's files, on top of 5.0.2's (sam_lean_5_0_2.diff): the "
                     'speed port, which changes no pixel by construction and is off in every graph while '
                     'service/engine_options.SPEED_PORT_PROVEN is False; and Halo Reduction (beta) on the last pass '
                     "(v4finish_halo.py, graph_v5t.apply_halo_reduction), which changes pixels only for a job that asks "
                     'for it and is listed only while service/engine_options.halo_ported() holds. Written by '
                     'tests/fixtures/classic_v6_record.py.'),
           'changed_definitions': names,
           'new_files': {rel: hashlib.sha256((root / rel).read_bytes()).hexdigest() for rel in NEW_FILES},
           'classic_tree_sha256': config.verify_node_pack(root / 'node_pack' / 'claude_creative')['tree_sha256']}
    (root / 'tests' / 'fixtures' / 'classic_v6.json').write_text(json.dumps(rec, indent=1, sort_keys=True) + '\n',
                                                                encoding='utf8', newline='\n')
    print(json.dumps({'hunks': sum(1 for x in diff if x.startswith('@@')), 'definitions': names}))


if __name__ == '__main__':
    main()
