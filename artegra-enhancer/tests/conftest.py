"""Suite-wide test setup.

The service's memory defaults follow the computer's RAM (service/settings.py machine_ram_gb), so a suite that read the real
figure would plan differently on each machine: on GitHub's 16 GB runner 98 tests failed against the Beta. Every test sees
TEST_MACHINE_RAM_GB instead, through the environment variable that machine_ram_gb() reads first, so the pin also reaches
every service the tests start (directly, through tests/qa/launch_service.py, or through the host). A test that is about
the RAM figure itself passes its own (Settings(total_ram_gb=...) or default_ram_cap_gb(total)) or sets the variable."""
import atexit
import os
import shutil
import tempfile

TEST_MACHINE_RAM_GB = 127.37
os.environ['ENHANCER_TEST_RAM_GB'] = str(TEST_MACHINE_RAM_GB)

# Every host, driver and service the suite starts runs at below-normal priority, so a test run never competes with the
# person's own work (some v4 demo hosts ran at normal priority). The class is set on the test
# process itself; on Windows a process started from a below-normal one inherits that class. CU_TEST_NORMAL_PRIORITY=1
# leaves it alone.
if os.name == 'nt' and os.environ.get('CU_TEST_NORMAL_PRIORITY') != '1':
    import ctypes
    ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)

# Qt's QML disk cache: every engine the suite makes, in this process or in a host, probe, capture or service it
# starts (they inherit the environment), compiles into a folder of this run, never into the installed app's cache folder
# (%LOCALAPPDATA%/<organisation>/<app>/cache/qmlcache, which every test run used to fill). A folder the caller chose is kept.
if not os.environ.get('QML_DISK_CACHE_PATH'):
    _QML_CACHE = tempfile.mkdtemp(prefix='cu-test-qmlcache-')
    os.environ['QML_DISK_CACHE_PATH'] = _QML_CACHE
    atexit.register(shutil.rmtree, _QML_CACHE, True)


def scan_line():
    """The public scan's private-word checks run only where the maintainer's untracked .local/private-terms.txt is
    (tools/public_scan.py), and a run without them once read as a full pass: every run says which it was, in its
    header and, since -q hides the header, again before its summary."""
    try:
        from tools.public_scan import FORBIDDEN
    except Exception:
        FORBIDDEN = ()
    if FORBIDDEN:
        return 'public scan: private-word list found, so its checks ran'
    return 'public scan: no private-word list here, so only the generic checks ran (not a full pass)'


def pytest_report_header(config):
    return scan_line()


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    terminalreporter.write_line(scan_line())
