"""Capture recorded Docker experiment output in a real X terminal."""
import json,shlex,subprocess
from pathlib import Path
raw=Path('evidence/raw');out=Path('evidence/terminal');out.mkdir(exist_ok=True)
names=['environment','fig1','fig2','fig3','fig4','fig5','fig6-a','fig6','fig7','fig7-postman','fig8','fig9','fig13-a','fig13','fig14-before','fig14','race-before-result','race-after-result','next-after-result','bonus1','bonus1-volume','redis-concurrency','bonus2-outage','bonus2-recovery','tests-pass','tests-fail']
# Keep the original host and command visible above every excerpt.
for name in names:
    text=(raw/(name+'.txt')).read_text(errors='replace').splitlines()
    commands=[line for line in text if '@' in line and '$ ' in line]
    selected=text[-38:] if name in ['fig1','fig4','fig5','fig6-a','fig7','fig13-a','fig13','fig14-before','fig14','bonus1','tests-fail'] else text[:38]
    display=out/(name+'.txt')
    prefix=commands[0] if commands else 'Recorded Docker experiment output'
    display.write_text(prefix+'\n[Recorded command output excerpt; full transcript is included]\n'+'\n'.join(selected)+'\n')
    cmd=f'cat {shlex.quote(str(display))}; sleep 3'
    screen=f'xterm -geometry 156x46 -fa "DejaVu Sans Mono" -fs 10 -bg "#101820" -fg "#e9edf0" -T "Recorded Docker command output" -e bash -c {shlex.quote(cmd)} & sleep 1; import -window root {out/name}.png; wait'
    subprocess.run(['xvfb-run','-a','-s','-screen 0 1600x1000x24','bash','-c',screen],check=True)
# The original collection has no test scripts: validate its actual response bodies here.
r=json.loads((raw/'newman.json').read_text());actual=[]
for x in r['run']['executions']:
    response=x['response'];actual.append((x['item']['name'],response['code'],bytes(response['stream']['data']).decode()))
assert [(s,b) for n,s,b in actual]==[(200,'ok'),(200,'1'),(400,'invalid name'),(200,'Ali'),(404,'empty')]
(raw/'newman-verified.json').write_text(json.dumps(actual,indent=2))
