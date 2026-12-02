import json
import zipfile

import pytest

from support_bundle import create_bundle, sanitize, sanitize_line


def test_redacts_structured_secrets_paths_and_identifiers():
    path = 'Z:' + chr(92) + 'private' + chr(92) + 'client.png'
    source = {'token': 'keep-out', 'model_dir': path, 'user': 'person',
              'msg': 'File "' + path + '" failed; Bearer secret-value',
              'nested': {'endpoint': 'http://example.invalid/run?token=keep-out'}}
    result = json.dumps(sanitize(source))
    for private in ('keep-out', path, 'person', 'secret-value', 'example.invalid'):
        assert private not in result


def test_bundle_contains_only_sanitized_text_not_images_or_links(tmp_path):
    state = tmp_path / 'state'
    state.mkdir()
    (state / 'host.log').write_text('Bearer dont-share\n')
    (state / 'config.json').write_text(json.dumps({'token': 'dont-share', 'models_dir': str(tmp_path)}))
    (state / 'image.png').write_bytes(b'private-image')
    destination = tmp_path / 'support.zip'
    result = create_bundle(state, destination)
    assert result['files'] == 2
    with zipfile.ZipFile(destination) as archive:
        contents = b''.join(archive.read(name) for name in archive.namelist())
        assert b'dont-share' not in contents
        assert b'private-image' not in contents
        assert b'image.png' not in contents
        assert str(tmp_path).encode() not in contents


def test_a_second_save_replaces_the_old_zip(tmp_path):
    # The save dialog has already asked whether to replace the file: the person who says yes gets a new ZIP,
    # never the old one kept without a word.
    state = tmp_path / 'state'
    state.mkdir()
    (state / 'host.log').write_text('first save\n')
    target = tmp_path / 'support.zip'
    create_bundle(state, target)
    (state / 'host.log').write_text('second save\n')
    result = create_bundle(state, target)
    assert result['files'] == 1
    with zipfile.ZipFile(target) as archive:
        contents = b''.join(archive.read(name) for name in archive.namelist())
    assert b'second save' in contents and b'first save' not in contents
    assert sorted(p.name for p in tmp_path.iterdir()) == ['state', 'support.zip']      # no temporary file is left


def test_a_failed_save_never_damages_the_old_zip(tmp_path, monkeypatch):
    target = tmp_path / 'already.zip'
    target.write_bytes(b'existing')
    (tmp_path / 'host.log').write_text('a line\n')

    def full_disk(*args, **kwargs):
        raise OSError('No space left on device')
    monkeypatch.setattr(zipfile.ZipFile, 'writestr', full_disk)
    with pytest.raises(OSError):
        create_bundle(tmp_path, target)
    assert target.read_bytes() == b'existing'
    assert sorted(p.name for p in tmp_path.iterdir()) == ['already.zip', 'host.log']   # the half-written copy is gone


# File names as the service's own log lines carry them (service/media.py, runner.py, images.py, store.py): every word
# of each name is a marker that must not reach the ZIP. The names hold the characters Windows and browsers give (a
# duplicate's "(1)"), and that people use in project names.
NAMES = ['Quokka Residence (final).png', 'Wallaby (1).png', 'Kookaburra [v3].tif', 'Wombat Lot 12 & 13.jpg',
         "Bilby's lounge.png", 'Numbat Tower, Level 3.png', 'Dingo #4.exr', 'Echidna House_cu2x.json',
         'Possum plan.psd', 'Platypus.v2.final.jpeg', 'Koala.jpg copy.webp', 'Ōtaki Gecko café.png',
         '.Bandicoot Hall_cu2x.0a1b2c3d.partial.png', '.Cassowary Farm_cu2x.json.a1b2c3.tmp',
         'Wallaroo House .png', 'Quoll Hut  .tif', 'Bettong\u00a0Lodge\u00a0.jpg', '.Potoroo .png']
MARKERS = ['Quokka', 'Wallaby', 'Kookaburra', 'Wombat', 'Bilby', 'Numbat', 'Dingo', 'Echidna', 'Possum', 'Platypus',
           'Koala', 'Gecko', 'Bandicoot', 'Cassowary', 'Wallaroo', 'Quoll', 'Bettong', 'Potoroo']
TEMPLATES = ['Added {} (3500 × 2188, PNG)', 'Removed {} from the list', '{}: Not an image file.',
             '{} is already in the list', 'Saved {}', '{} was already saved', 'Recipe file written for {}',
             'The recipe file of {} was written after a restart', 'The size of {} could not be read: bad header',
             'The recipe file {} could not be read: Expecting value', '{} is saved but its recipe file is not yet: busy',
             'Temporary file {} could not be removed: in use']


def _bundle_text(state, tmp_path):
    target = tmp_path / 'support.zip'
    create_bundle(state, target)
    with zipfile.ZipFile(target) as archive:
        return b''.join(archive.read(name) for name in archive.namelist()).decode('utf-8')


def _log_state(tmp_path, rows, echo):
    state = tmp_path / 'state'
    (state / 'logs').mkdir(parents=True)
    (state / 'logs' / 'app-20261129.jsonl').write_text(
        ''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows), encoding='utf-8')
    (state / 'host-service.log').write_text(''.join(line + '\n' for line in echo), encoding='utf-8')
    return state


def _row(event, msg, data=None):
    return {'ts': '2026-11-29T12:34:56.789+11:00', 'level': 'info', 'event': event, 'job': 'j0123456789ab',
            'item': 'i001', 'stage': None, 'msg': msg, 'data': data}


@pytest.mark.parametrize('template', TEMPLATES)
def test_every_file_name_the_logs_carry_is_redacted(tmp_path, template):
    """in the app's JSON log rows and in the service's echo lines (host-service.log), whatever the name holds."""
    rows = [_row('input_added', template.format(name)) for name in NAMES]
    echo = ['12:34:56.789 INFO input_added job=j0123456789ab item=i001 ' + template.format(name) for name in NAMES]
    text = _bundle_text(_log_state(tmp_path, rows, echo), tmp_path)
    for marker in MARKERS:
        assert marker not in text, (marker, template)
    assert text.count('<redacted>') >= 2 * len(NAMES)
    # what support needs stays: the event, the level, the ids, and the words after the name (words before it in the
    # same sentence go with it: the event says what happened)
    assert text.count('input_added') == 2 * len(NAMES) and 'INFO' in text and 'j0123456789ab' in text
    after = template.split('{}')[1].strip(' :')
    if after:
        assert text.count(after) == 2 * len(NAMES), after


def test_a_name_with_any_extension_is_redacted_where_its_row_names_the_path(tmp_path):
    """A dropped file of any type is logged by its name ("Plan.pdf: Not an image file.") with its full path in the row's
    data. The path's name is then redacted everywhere in the bundle, the echo of the same line included."""
    path = 'Z:' + chr(92) + 'Jobs' + chr(92) + 'Bilby Lodge brief.pdf'
    rows = [_row('input_rejected', 'Bilby Lodge brief.pdf: Not an image file.', {'path': path}),
            _row('item_queued', 'queued', {'source': path, 'name': 'Bilby Lodge brief.pdf'})]
    echo = ['12:34:56.789 INFO input_rejected Bilby Lodge brief.pdf: Not an image file.']
    text = _bundle_text(_log_state(tmp_path, rows, echo), tmp_path)
    assert 'Bilby' not in text and 'brief' not in text
    assert text.count('Not an image file.') == 2 and 'input_rejected' in text


@pytest.mark.parametrize('name', ['Quoll 10.0.0.1 .png', 'Quoll a@b.co .png', 'Quoll Bearer xyz .png',
                                  'Quoll token=abc .png'])
def test_a_named_path_is_redacted_whole_though_another_pass_takes_part_of_it(tmp_path, name):
    """A name that holds an address or an assignment is cut by that pass's own <redacted> first, and the rest of the
    name ("Quoll <redacted> .png") no longer looks like a name. Where a row gives the path, the name is a known name
    and goes whole, in every file."""
    path = 'Z:' + chr(92) + 'Jobs' + chr(92) + name
    rows = [_row('input_added', 'Added ' + name + ' (1 x 1, PNG)', {'path': path})]
    echo = ['12:34:56.789 INFO input_added job=j0123456789ab item=i001 Added ' + name + ' (1 x 1, PNG)']
    text = _bundle_text(_log_state(tmp_path, rows, echo), tmp_path)
    assert 'Quoll' not in text, text
    assert text.count('(1 x 1, PNG)') == 2 and 'input_added' in text


def test_the_apps_own_words_and_names_survive(tmp_path):
    """The redaction stays narrow: sizes, the app's own files, code names in errors and plain sentences are kept."""
    rows = [_row('settings_unreadable', 'config.json could not be read; folders.json was used'),
            _row('engine_error', "AttributeError: module 'torch.cuda' has no attribute 'mem_get_info'"),
            _row('store_bad', 'A job record could not be read and was set aside (j0123456789ab.json.bad).'),
            _row('input_added', 'Added <name> (3500 × 2188, PNG)'),
            _row('plan', 'Types: .png, .tif .exr under Output, version 5.0.2, 2× of 3500 × 2188'),
            _row('input_rejected', 'unknown file extension: .webp'),
            _row('plan', '.png is the default type')]
    echo = ['12:34:56.789 WARN engine_error stage=s1 Checking stage0.graph.json; host.log is fine',
            '12:34:56.789 INFO plan .json beside each result']
    text = _bundle_text(_log_state(tmp_path, rows, echo), tmp_path)
    for kept in ('config.json', 'folders.json', 'torch.cuda', 'mem_get_info', 'j0123456789ab.json.bad', '3500 × 2188',
                 'Types: .png, .tif .exr under Output', '5.0.2', '12:34:56.789 WARN engine_error stage=s1',
                 'stage0.graph.json', 'host.log', 'unknown file extension: .webp', '.png is the default type',
                 '12:34:56.789 INFO plan .json beside each result'):
        assert kept in text, kept


def test_a_name_with_a_space_before_its_extension_is_redacted():
    """Windows keeps a space before the extension ("Smith House .png"), and 0aba9c40 redacted such a name.
    A word, then spaces, then a type is always taken as a name, so a sentence such as "Choose .png or .tif" loses its
    words too: no rule can tell it from a file of that name. Only a type with nothing but spaces back to the start of
    the text, a character no file name holds (":" or a quote), or another such type stays."""
    assert sanitize('Added Smith House .png (1 x 1, PNG)') == '<redacted> (1 x 1, PNG)'
    assert sanitize({'msg': 'Removed Smith House .png from the list'}) == {'msg': '<redacted> from the list'}
    prefix = '12:34:56.789 INFO input_added job=j0123456789ab item=i001 '
    assert sanitize_line(prefix + 'Added Smith House .png (1 x 1, PNG)') == prefix + '<redacted> (1 x 1, PNG)'
    for text in ('Saved Smith House  .tif', 'Saved Smith\u00a0House\u00a0.tif', 'Saved Smith House .json',
                 'Types: .png Smith House .tif', 'Types: .png, Smith .tif', '.Smith .png: Not an image file.',
                 'Types: .png.Smith', '"Smith .exr"', 'Choose .png or .tif'):
        result = sanitize(text)
        assert 'Smith' not in result and 'House' not in result and 'Choose' not in result, (text, result)
    for text in ('Types: .png .tif', 'Types: .png, .tif', 'unknown file extension: .webp', '.png is the default type',
                 '"\u00a0.tif"'):
        assert sanitize(text) == text, text


def test_code_in_a_traceback_stays(tmp_path):
    trace = ('Traceback (most recent call last):\n    data = response.json()\n    frame = self.raw.read()\n'
             'ValueError: bad value\n')
    rows = [_row('engine_error', 'The engine stopped', {'traceback': trace})]
    text = _bundle_text(_log_state(tmp_path, rows, []), tmp_path)
    assert 'data = response.json()' in text and 'self.raw.read()' in text


def test_many_known_names_are_redacted_quickly(tmp_path):
    """A busy fortnight names thousands of files, and the save runs while the window waits for it."""
    import random
    import string
    import time
    rng = random.Random(2)
    word = lambda: ''.join(rng.choice(string.ascii_letters) for _ in range(rng.randint(3, 9)))
    names = sorted({word() + ' ' + word() + '.pdf' for _ in range(2000)})
    words = [word() for _ in range(5000)]
    state = _log_state(tmp_path, [], [])
    (state / 'logs' / 'app-20261129.jsonl').unlink()
    # the bundle reads the last 256 KiB of 14 daily logs and of the service's echo log: fill each of them
    for day in range(14):
        rows = [_row('input_rejected', name + ': Not an image file.', {'path': 'Z:' + chr(92) + name})
                for name in names[day::14]]
        lines = [json.dumps(row) for row in rows]
        while sum(map(len, lines)) < 300 * 1024:
            lines.append(json.dumps(_row('note', ' '.join(rng.choice(words) for _ in range(12)) + ' Saved Quokka.png')))
        (state / 'logs' / f'app-202611{day + 1:02d}.jsonl').write_text('\n'.join(reversed(lines)) + '\n')
    echo = []
    while sum(map(len, echo)) < 300 * 1024:
        echo.append('12:34:56.789 INFO note ' + ' '.join(rng.choice(words) for _ in range(12)) + ' ' + rng.choice(names))
    (state / 'host-service.log').write_text('\n'.join(echo) + '\n')
    started = time.perf_counter()
    text = _bundle_text(state, tmp_path)
    took = time.perf_counter() - started
    assert took < 3.0, took
    assert not any(name in text for name in names) and 'Quokka' not in text


def test_pretty_json_and_raw_assignments_are_scrubbed(tmp_path):
    (tmp_path / 'config.json').write_text(json.dumps({'token': 'keep-private'}, indent=2))
    (tmp_path / 'host.log').write_text('api_key=keep-private\npassword: keep-private\n')
    target = tmp_path / 'support.zip'
    create_bundle(tmp_path, target)
    with zipfile.ZipFile(target) as archive:
        assert b'keep-private' not in b''.join(archive.read(name) for name in archive.namelist())
