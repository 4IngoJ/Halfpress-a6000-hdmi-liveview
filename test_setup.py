"""Backup, patch and restore as the app runs them, on a simulated camera: python3 test_setup.py"""
import os
import subprocess
import tempfile
import time

import a6000_remote as a

HERE = os.path.dirname(os.path.abspath(__file__))
with tempfile.TemporaryDirectory(prefix="a6000 it's ") as folder:          # the space and the quote are part of the test
    os.environ.update(A6K_PMCA=os.path.join(HERE, 'testcam'), TESTCAM=folder + '/flash')
    setup = a.Setup(folder)

    def run(mode, fault='', serial='1'):
        os.environ.update(TESTCAM_FAULT=fault, TESTCAM_SERIAL=serial)
        setup.start(mode)
        assert setup.busy() and setup.state()['busy']
        try:
            setup.start(mode)
            raise AssertionError('started twice')
        except a.Rejected:
            pass
        while setup.busy():
            time.sleep(0.02)
        state = setup.state()
        with open(folder + '/flash', 'rb') as f:
            f.seek(0x22b720c)
            return state['result'], f.read(2).hex(), state

    assert setup.state()['result'] is None and not setup.state()['backup']
    result = run('backup', 'model')
    assert result[0] == 'model' and 'ILCE-7' in result[2]['text'], result
    assert run('backup', 'none')[0] == 'failed' and not setup.state()['backup']
    result = run('backup', 'denied')
    assert result[0] == 'access' and 'Traceback' not in result[2]['text'], result
    result = run('backup', 'timeout')
    assert result[0] == 'timeout' and result[2]['step'] == 'confirm', result
    assert run('backup', 'part')[0] == 'failed' and not setup.state()['backup']     # incomplete ones do not count
    time.sleep(1)       # the name of a backup is its time in seconds, and the incomplete one is still there
    result = run('backup')
    assert result[:2] == ('ok', '73b9') and result[2]['backup'] and result[2]['total'], result
    good = [n for n in os.listdir(folder + '/backup') if not n.endswith('-incomplete')]
    names = os.listdir(folder + '/backup/' + good[0])
    assert len(good) == 1
    assert {'nflasha15', 'nflasha', 'info.txt', 'SHA256SUMS', 'Backup.bin'} <= set(names) and not [n for n in names if n.endswith('.part')]
    assert run('patch', serial='2')[:2] == ('nobackup', '73b9')            # the backup of another camera
    damaged = folder + '/backup/a6000-29991231-000000'                      # the newest one is damaged: take the one before
    subprocess.run(['cp', '-cR', folder + '/backup/' + good[0], damaged], check=True)
    with open(damaged + '/nflasha15', 'r+b') as f:
        f.write(b'!')
    assert run('patch', 'bad1')[:2] == ('undone', '73b9')
    assert run('patch')[:2] == ('ok', '0ee0')
    assert run('patch')[:2] == ('ok', '0ee0')                              # already there
    assert run('backup')[:2] == ('patched', '0ee0')
    assert run('restore')[:2] == ('ok', '73b9')
    assert run('patch', 'bad2')[0] == 'halt' and 'Do NOT turn off' in setup.state()['text']
    assert run('restore')[:2] == ('ok', '73b9')                            # repairs its own sector
    with open(folder + '/flash', 'r+b') as f:
        f.seek(5)
        f.write(b'!')
    assert run('patch')[:2] == ('unknown', '73b9') and run('backup')[0] == 'unknown'
    # This program ends in the middle of writing, and the tool does not survive either
    with open(folder + '/flash', 'r+b') as f:
        f.seek(5)
        f.write(b'\0')
    os.environ.update(TESTCAM_SLOW='3', TESTCAM_FAULT='')
    setup.start('patch')
    while setup.state()['step'] != 'verify':
        time.sleep(0.05)
    again = a.Setup(folder)
    assert again.busy() and again.state()['mode'] == 'patch' and again.state()['result'] is None
    try:
        again.start('restore')
        raise AssertionError('started twice')
    except a.Rejected:
        pass
    subprocess.run(['pkill', '-KILL', '-f', 'a6000_hdmi.py patch --app --backups ' + folder], check=True)
    setup.process.wait()
    assert setup.state()['result'] == 'halt' and again.state()['result'] == 'halt' and a.Setup(folder).state()['result'] == 'halt'
print('all cases OK')
