"""v6b:integrate, attempt 2: three fix branches merged into v6.
Each test here is about how the merged parts meet; the packages' own tests stay in their files.

Cross note 16: the service's new log lines (Undo of Remove, Resume, the path-limit checks) carry
file names and the output folder, and the support bundle must redact them all, in the app's
JSON log rows and in the service's echo lines."""
import json
import zipfile

import pytest

from service import runner as R
from support_bundle import create_bundle

# names with the characters Windows, browsers and project names give
NAMES = ['Quokka Residence (final).png', 'Wallaby (1).png', 'Kookaburra [v3].tif', 'Wombat Lot 12 & 13.jpg',
         "Bilby's lounge.png", 'Numbat Tower, Level 3.png', 'Wallaroo House .png']
MARKERS = ['Quokka', 'Wallaby', 'Kookaburra', 'Wombat', 'Bilby', 'Numbat', 'Wallaroo']
FOLDER = 'P:' + chr(92) + 'Projects' + chr(92) + 'Sample03 Restaurant' + chr(92) + 'Renders'
FOLDER_MARKERS = ['Sample03', 'Restaurant']
ERR = "[WinError 32] The process cannot access the file because it is being used by another process"


def service_lines(name):
    """(event, message, data) as the merged service writes them (service/media.py, service/runner.py)."""
    path = FOLDER + chr(92) + name
    return [
        ('input_restored', f'Added {name} back to the list', {'media': 'm01', 'path': path}),      # media.py restore
        ('removed_hold_failed', f'The files of {name} could not be kept for Undo: {ERR}', {'media': 'm01'}),
        ('removed_restore_failed', f'{name} could not be brought back as it was: {ERR}; it is added again',
         {'media': 'm01'}),
        ('resume_skipped', f'{name} could not carry on after the pause: The image is no longer in the list.',
         {'reason': 'gone'}),
        ('name_too_long', R.NAME_TOO_LONG_ONE.format(name=name, limit=R.MAX_PATH_CHARS),
         {'output_dir': FOLDER, 'longest': 270}),
        ('name_too_long', R.NAME_TOO_LONG_MANY.format(n=2, names=', '.join([name, 'Wallaby (1).png']),
                                                     limit=R.MAX_PATH_CHARS), {'output_dir': FOLDER, 'longest': 280}),
        ('output_name', R.NAME_TOO_LONG_SAVE.format(folder=FOLDER, limit=R.MAX_PATH_CHARS), {'output': path}),
        ('sidecar_skipped', f'{name.rsplit(".", 1)[0]}_cu2x.png is saved, but its recipe file path is too long for '
         'Windows, so it was not written', {'output': path, 'error': ERR}),
    ]


def _bundle_text(tmp_path, rows, echo):
    state = tmp_path / 'state'
    (state / 'logs').mkdir(parents=True)
    (state / 'logs' / 'app-20261129.jsonl').write_text(
        ''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows), encoding='utf-8')
    (state / 'host-service.log').write_text(''.join(line + '\n' for line in echo), encoding='utf-8')
    target = tmp_path / 'support.zip'
    create_bundle(state, target)
    with zipfile.ZipFile(target) as archive:
        return b''.join(archive.read(n) for n in archive.namelist()).decode('utf-8')


@pytest.mark.parametrize('index', range(8))
def test_the_merged_services_new_log_lines_are_redacted_in_the_support_bundle(tmp_path, index):
    rows, echo = [], []
    for name in NAMES:
        event, msg, data = service_lines(name)[index]
        rows.append({'ts': '2026-11-29T18:40:00.000+11:00', 'level': 'warn', 'event': event, 'job': 'j0123456789ab',
                     'item': 'i001', 'stage': None, 'msg': msg, 'data': data})
        echo.append(f'18:40:00.000 WARN {event} job=j0123456789ab item=i001 {msg}')
    text = _bundle_text(tmp_path, rows, echo)
    for marker in MARKERS + FOLDER_MARKERS:
        assert marker not in text, (marker, service_lines(NAMES[0])[index][0])
    event = service_lines(NAMES[0])[index][0]
    assert text.count(event) >= 2 * len(NAMES)          # what support needs stays: the event and the ids
    assert 'j0123456789ab' in text


def test_an_output_folder_that_is_away_is_said_in_v6s_words(tmp_path):
    from host import config
    with pytest.raises(ValueError) as e:
        config.service_configuration({'output_dir': str(tmp_path / 'away' / 'Renders')})
    text = str(e.value)
    assert text == config.OUTPUT_AWAY
    assert 'Settings' not in text and 'save location' not in text and 'Preferences' in text
    assert all(len(s.split()) <= 16 for s in text.split('. ') if s)


def test_setup_that_left_a_notice_says_it_when_everything_is_ready(tmp_path):
    """host/installation.py sets `notice` when a run kept or moved the output folder (OUTPUT_KEPT, OUTPUT_MOVED); the
    setup window's last words say it after "Everything is ready." instead of hiding it behind the workspace."""
    import os
    import time
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    pytest.importorskip('PySide6')
    from PySide6.QtWidgets import QApplication
    from host import installation
    from host.installation_qt import InstallationBridge
    qt = QApplication.instance() or QApplication([])

    def installer_with(notice):
        class Installer:
            def __init__(self, root, state, *, progress, cancel):
                self.choices = {k: str(tmp_path / k) for k in ('models_dir', 'runtime_dir', 'output_dir')}
                self.terms, self.notice = [], ''
            def is_complete(self): return False
            def terms_accepted(self): return True
            def run(self, *, accept_terms=False):
                self.notice = notice
                return self.choices
        return Installer

    for notice, want in ((installation.OUTPUT_KEPT, 'Everything is ready. ' + installation.OUTPUT_KEPT),
                         ('', None)):
        bridge = InstallationBridge(tmp_path, tmp_path, factory=installer_with(notice))
        try:
            bridge.setAccepted(True)
            bridge.start()
            deadline = time.monotonic() + 5
            while not bridge.complete and time.monotonic() < deadline:
                qt.processEvents()
                time.sleep(0.005)
            qt.processEvents()
            assert bridge.complete
            if want:
                assert bridge.status == want
            else:
                assert bridge.status.startswith('Everything is ready. Opening your workspace')
        finally:
            assert bridge.close()


# ------------------------------------------------------------------ cross note 18: a stray file type in a sentence
def test_a_relative_path_is_refused_in_a_plain_sentence(tmp_path):
    from service import media
    from service.logs import Logger
    lib = media.MediaLibrary(tmp_path / 'media', Logger(tmp_path / 'logs', tmp_path / 'jobs', echo=False))
    _, rejected = lib.expand(['Renders' + chr(92) + 'kitchen.png'])
    reason = rejected[0]['reason']
    assert '.jpg' not in reason and reason == media.RELATIVE_PATH
    assert reason.endswith('.') and reason.count('(') == reason.count(')')