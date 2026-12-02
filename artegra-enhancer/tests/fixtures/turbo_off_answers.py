"""The service's answers that Turbo must not change while its switch is off, and Redux's and Bolt's that it must not change
at all (v6 Turbo, turbo:impl, 30 Nov 2026). `answers()` computes them in this process on the in-process fake engine of
tests/test_integ_large_image_job.py; turbo_off_answers.json holds them as the tree before the Turbo port made them (v6 at
13fd7050, written by `python tests/fixtures/turbo_off_answers.py --write` there, before any Turbo code changed). The test
(tests/test_v6_turbo.py) compares this tree's answers with that file: equal while Turbo is off, and equal outside Turbo's
own keys while it is on. Sizes and synthetic pictures only."""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

FIXTURE = Path(__file__).resolve().parent / 'turbo_off_answers.json'
SIZES = ((640, 480), (1200, 800), (2048, 2048), (3500, 2188), (2188, 3500), (3502, 2188), (3872, 2420), (2800, 3500),
         (4096, 2304), (4096, 4096))
CAPS = (29.2, 43.0, 59.0, 122.8)
SCALES = (2, 4)
TURBO_KEYS = ('turbo', 'turbo_refusal')  # a plan card's finish keys that are Turbo's own


def _jsonable(x):
    return json.loads(json.dumps(x, sort_keys=True, default=str))


def engine_answers():
    """engine_options' answers for every size, scale and cap (no service)."""
    from engine import planner
    from service import engine_options as E
    out = {'turbo_info': E.turbo_info(), 'fast_info': E.fast_info(), 'speed_info': E.speed_info(),
           'split_allowed': {m: E.split_allowed(m) for m in ('standard', 'fast', 'turbo')},
           'turbo_refusal': {m: E.turbo_refusal({'mode': m}) for m in ('standard', 'fast', 'turbo')},
           'turbo_max_mp': E.turbo_max_mp(), 'fast_max_mp': E.fast_max_mp(), 'plans': {}}
    for w, h in SIZES:
        for f in SCALES:
            for cap in CAPS:
                p = planner.plan(w, h, f, ram_cap_gb=cap)
                key = f'{w}x{h}@{f}x/{cap}'
                out['plans'][key] = {
                    'finish': E.finish_info(p.minutes, fast_available=True, plan=p, cards={'standard': 1, 'fast': 1},
                                            ram_cap_gb=cap),
                    'run': {m: E.run_info(m, plan=p) for m in ('standard', 'fast')},
                    'fast_refusal': E.fast_refusal({'mode': 'fast', 'scale': f, 'preset': 'Default'}, E.fast_info(), p)}
    return _jsonable(out)


def service_answers(td):
    """The in-process service's answers: /health's engine parts, the plan cards, the estimate and the refusals."""
    from unittest import mock
    import numpy as np
    from PIL import Image
    from engine import banded_plan
    from service import fake_comfy, workers, naming
    from engine import controls
    from service.runner import ApiError
    import tests.test_integ_large_image_job as I
    out = {}
    patches = [mock.patch.dict(banded_plan.BANDED_PROVEN_MP, I.PROVEN), mock.patch.object(Image, 'MAX_IMAGE_PIXELS', None),
               mock.patch.object(fake_comfy, 'FakeComfy', I.InProcessFake), mock.patch.object(workers, 'ComfyClient',
                                                                                              I.InProcessClient),
               mock.patch.object(workers, 'WsListener', I.NoFeed)]
    for p in patches:
        p.start()
    try:
        for ram in (I.RAM_PC, I.RAM_128GB):
            svc = I.InProcessService(Path(td) / f'state-{ram}', ram)
            r = svc.runner
            h = r.health()
            e = h['engine']
            got = {'health': {'fast': e['fast'], 'turbo': e['turbo'], 'speed': e['speed'], 'split': e['split'],
                              'features': h['features']},
                   'controls': naming.controls_doc(controls.describe()), 'cards': {}, 'estimate': {}, 'refusals': {}}
            mids, names = [], {}
            for w, h_ in SIZES:
                path = Path(td) / 'in' / f'{w}x{h_}.png'
                if not path.is_file():
                    path.parent.mkdir(parents=True, exist_ok=True)
                    Image.fromarray(np.full((h_, w, 3), 128, np.uint8)).save(path)
                mid = svc.add(path)
                mids.append(mid)
                names[mid] = f'image-{w}x{h_}'
                rec = svc.media.get(mid)
                cap = float(svc.settings.get()['ram_cap_gb'])
                for f in SCALES:
                    p = r._planned(rec, f, cap)
                    got['cards'][f'{w}x{h_}@{f}x'] = r.finish_info(p.minutes, p)
            for f in SCALES:
                for mode in ('standard', 'fast', 'turbo'):
                    est = r.estimate({'media_ids': mids, 'settings': {'scale': f, 'mode': mode}})
                    got['estimate'][f'{f}x/{mode}'] = est
            for settings in ({'mode': 'turbo'}, {'mode': 'turbo', 'scale': 4}, {'mode': 'turbo', 'preset': 'Light'},
                             {'mode': 'fast', 'scale': 4}, {'mode': 'fast', 'preset': 'Strong'}):
                try:
                    svc.job(mids[:2], settings)
                    got['refusals'][json.dumps(settings, sort_keys=True)] = None
                except ApiError as ex:
                    got['refusals'][json.dumps(settings, sort_keys=True)] = {'status': ex.status, 'code': ex.code,
                                                                             'message': ex.message, 'data': ex.data}
            text = json.dumps(_jsonable(got), sort_keys=True)
            for mid, name in names.items():          # the library's ids are random: each image is named by its size
                text = text.replace(mid, name)
            out[str(ram)] = json.loads(text)
    finally:
        for p in reversed(patches):
            p.stop()
        I.InProcessFake.registry.clear()
    return _jsonable(out)


def answers():
    with tempfile.TemporaryDirectory(prefix='cu-turbo-off-') as td:
        return {'engine': engine_answers(), 'service': service_answers(td)}


if __name__ == '__main__' and '--write' in sys.argv:
    FIXTURE.write_text(json.dumps(answers(), indent=1, sort_keys=True, ensure_ascii=False) + '\n', encoding='utf8')
    print(FIXTURE)
