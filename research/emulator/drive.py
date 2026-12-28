"""Presses keys on the emulated camera and takes screenshots.
Usage: drive.py RUN STEP...
Steps: key:NAME[*TIMES]  wait:SECONDS  shot:LABEL (-> RUN-LABEL.png)  shoot  quit
Keys: ret, arrows, m = MENU, p = Playback, s = half press, spc = full press
"""
import socket,json,sys,time,subprocess
n=sys.argv[1]; k=socket.socket(socket.AF_UNIX); k.connect(f'{n}.q'); f=k.makefile('rw')
def x(c,**a):
    f.write(json.dumps({'execute':c,'arguments':a})+'\n'); f.flush()
    while 1:
        r=json.loads(f.readline())
        if 'return' in r or 'error' in r: return r
def h(c): return x('human-monitor-command',**{'command-line':c}).get('return')
f.readline(); x('qmp_capabilities')
for s in sys.argv[2:]:
    c,_,v=s.partition(':')
    if c=='wait': time.sleep(float(v))
    elif c=='key':
        key,_,m=v.partition('*')
        for _ in range(int(m or 1)): h(f'sendkey {key} 300'); time.sleep(2)
    elif c=='shot':
        o=f'{n}-{v}'; r=h(f'screendump {o}.ppm vph 0'); r and print(r)
        subprocess.run(['sips','-s','format','png',o+'.ppm','--out',o+'.png'],capture_output=True)
    elif c=='shoot': h('sendkey s 3000'); time.sleep(4); h('sendkey spc 1500'); time.sleep(14)
    elif c=='cmd': print(h(v))
    elif c=='quit': x('quit')
