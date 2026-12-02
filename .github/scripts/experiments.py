"""Run the assignment experiments on an isolated Linux Docker host."""
import json
import os
import shlex
import subprocess
import time
from pathlib import Path
from urllib.request import urlopen

ROOT = Path.cwd()
OUT = ROOT / 'evidence'
OUT.mkdir(exist_ok=True)
OWNER = os.environ['GHCR_OWNER'].lower()


def run(cmd, file, cwd=ROOT, check=True):
    with (OUT / (file + '.txt')).open('a') as log:
        log.write(f'\n{os.environ.get("USER", "runner")}@{os.uname().nodename}:{Path(cwd).name}$ {cmd}\n')
        log.flush()
        p = subprocess.run('set -e\n' + cmd, shell=True, executable='/bin/bash', cwd=cwd,
                           stdout=log, stderr=subprocess.STDOUT)
        log.write(f'\n[exit {p.returncode}]\n')
    if check and p.returncode:
        print((OUT / (file + '.txt')).read_text(), flush=True)
        raise RuntimeError(f'{file}: {cmd}')
    return p.returncode


def ready(url):
    for _ in range(60):
        try:
            with urlopen(url, timeout=2) as r:
                if r.status == 200:
                    return
        except OSError:
            pass
        time.sleep(1)
    raise RuntimeError('Not ready: ' + url)


def shot(file, lines=42, tail=False):
    # Capture an actual X terminal displaying the recorded, unedited command output.
    source = OUT / (file + '.txt')
    display = OUT / (file + '-view.txt')
    text = source.read_text(errors='replace').splitlines()
    selected = text[-lines:] if tail else text[:lines]
    if tail and len(text) > lines:
        selected = [text[1], '[recorded output excerpt]', *selected]
    display.write_text('\n'.join(selected) + '\n')
    command = f'cat {shlex.quote(str(display))}; sleep 3'
    screen = f'xterm -geometry 156x{len(selected) + 2} -fa "DejaVu Sans Mono" -fs 10 -bg "#101820" -fg "#e9edf0" -T "Recorded Docker command output" -e bash -c {shlex.quote(command)} & sleep 1; import -window root {shlex.quote(str(OUT / (file + ".png")))}; wait'
    subprocess.run(['xvfb-run', '-a', '-s', '-screen 0 1600x1000x24', 'bash', '-c', screen], check=True)


def browser(url, filename):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={'width': 1440, 'height': 1000})
        page.goto(url, wait_until='domcontentloaded')
        page.wait_for_timeout(1500)
        page.screenshot(path=str(OUT / filename), full_page=True)
        b.close()


run('uname -a; docker version; docker compose version', 'environment')
run('python -m pip install -r part2/requirements-dev.txt; cd part2 && pytest', 'tests-pass')
Path('/tmp/hw2-starter').mkdir(exist_ok=True)
run('git archive d735bf8 | tar -x -C /tmp/hw2-starter; cd /tmp/hw2-starter/part2 && pytest', 'tests-fail', check=False)
run('docker pull gosonic/sonic:latest; docker image ls gosonic/sonic:latest; docker image history gosonic/sonic:latest; docker image inspect --format "architecture={{.Architecture}} layers={{len .RootFS.Layers}} ports={{json .Config.ExposedPorts}}" gosonic/sonic:latest', 'fig1')
run('docker run -d --name cc-hello -p 8080:8080 gosonic/sonic:latest', 'fig2')
ready('http://localhost:8080')
browser('http://localhost:8080', 'fig2-browser.png')
run('curl -fsS -o /dev/null -w "HTTP %{http_code}\\n" http://localhost:8080; docker logs cc-hello', 'fig2')
run('docker run -d --name cc-hello-2 -p 8081:8080 gosonic/sonic:latest', 'fig3')
ready('http://localhost:8081')
run('docker ps --filter ancestor=gosonic/sonic:latest; curl -fsS -o /dev/null -w "8080 HTTP %{http_code}\\n" http://localhost:8080; curl -fsS -o /dev/null -w "8081 HTTP %{http_code}\\n" http://localhost:8081; docker stop cc-hello cc-hello-2; docker rm cc-hello cc-hello-2; docker ps -a --filter ancestor=gosonic/sonic:latest; docker image ls gosonic/sonic:latest', 'fig3')
p1 = ROOT / 'part1'
run('docker build --progress=plain -t full .; docker run --rm full', 'fig4', p1)
run('docker build --progress=plain -f Dockerfile.slim -t slim .', 'slim-build', p1)
run('docker image inspect --format "{{json .RepoTags}} {{.Size}} bytes" full slim', 'fig5')
ref = f'ghcr.io/{OWNER}/cc-hello:slim'
run(f'docker tag slim {ref}; docker push {ref}; docker image rm {ref} slim; docker pull {ref}; docker run --rm {ref}; docker image inspect --format "{{{{json .RepoTags}}}} {{{{.Size}}}} bytes" full {ref}', 'fig5')
run('docker build --no-cache --progress=plain -t full .', 'fig6-a', p1)
app = p1 / 'app.py'; original = app.read_text()
try:
    app.write_text(original + '\n# Source-only cache experiment\n')
    run('docker build --progress=plain -t full .', 'fig6', p1)
finally:
    app.write_text(original)
secret = p1 / 'secrets'
run('docker build -f Dockerfile.leaky -t secret-leaky .; docker run --rm secret-leaky; docker save -o /tmp/leaky.tar secret-leaky; python inspect_layers.py /tmp/leaky.tar --expect present', 'fig13-a', secret)
run('docker build --no-cache -f Dockerfile.secret --secret id=demo,src=secret.txt -t secret-safe .; docker run --rm secret-safe; docker save -o /tmp/safe.tar secret-safe; python inspect_layers.py /tmp/safe.tar --expect absent', 'fig13', secret)
run('docker image history --no-trunc secret-safe', 'secret-history', secret)
p2 = ROOT / 'part2'
(p2 / '.env').write_text('APP_PORT=8000\nREDIS_PASSWORD=' + os.urandom(24).hex() + '\n')
single = 'docker compose -p hw2-single -f compose.single.yaml '
run(single + 'up -d --build', 'fig7', p2)
ready('http://localhost:8000/health')
run('newman run postman/lab-queue.postman_collection.json --reporters cli,json --reporter-json-export ' + str(OUT / 'newman.json'), 'fig7-postman', p2)
run(single + 'ps; docker ps -a --filter label=com.docker.compose.project=hw2-single; docker stats --no-stream $(' + single + 'ps -q app); docker inspect --format "{{json .Mounts}}" $(' + single + 'ps -q app)', 'fig8', p2)
run('curl -fsS -X POST -H "Content-Type: application/json" -d \'{"name":"kept-A"}\' localhost:8000/join; curl -fsS -X POST -H "Content-Type: application/json" -d \'{"name":"kept-B"}\' localhost:8000/join; ' + single + 'exec -T app cat /data/queue.txt; ' + single + 'rm -sf app; ' + single + 'up -d app; ' + single + 'exec -T app cat /data/queue.txt', 'fig9', p2)
server = p2 / 'app/server.py'; text = server.read_text()
try:
    server.write_text(text + '\n# Rebuild experiment\n')
    run(single + 'up -d --build', 'compose-rebuild', p2)
finally:
    server.write_text(text)
run(single + 'down', 'fig9', p2)
# Isolated historical checkout and volume for the deliberately unlocked version.
old = ROOT.parent / 'hw2-unlocked'
run('git worktree add --detach ' + shlex.quote(str(old)) + ' d388ff5', 'fig14-before')
old2 = old / 'part2'
(old2 / '.env').write_text('APP_PORT=8000\n')
# Measure the historical race without changing its queue implementation.
run('docker compose -p hw2-unlocked up -d --build --scale app=3', 'fig14-before', old2)
ready('http://localhost:8000/health')
run('python ' + shlex.quote(str(p2 / 'tools/concurrent_join.py')) + ' --url http://localhost:8000 --drain', 'race-before-result', old2, check=False)
run('docker compose -p hw2-unlocked ps; docker compose -p hw2-unlocked logs --no-log-prefix proxy | grep upstream= | sort | uniq -c; docker compose -p hw2-unlocked down', 'fig14-before', old2)
filecompose = 'docker compose -p hw2-file '
run(filecompose + 'up -d --build --scale app=3', 'fig14', p2)
ready('http://localhost:8000/health')
run('python tools/concurrent_join.py --url http://localhost:8000 --drain', 'race-after-result', p2)
run('python tools/concurrent_next.py --url http://localhost:8000', 'next-after-result', p2)
run(filecompose + 'ps; ' + filecompose + "logs --no-log-prefix proxy | sed -n 's/.*upstream=//p' | sort | uniq -c; " + filecompose + 'down', 'fig14', p2)
redis = 'docker compose -p hw2-redis -f compose.redis.yaml -f compose.monitor.yaml '
run(redis + 'up -d --build --scale app=3', 'bonus1-build', p2)
ready('http://localhost:8000/health'); ready('http://localhost:9090/-/ready')
run('python tools/concurrent_join.py --url http://localhost:8000 --drain; python tools/concurrent_next.py --url http://localhost:8000', 'redis-concurrency', p2)
run('curl -i -sS -X POST -H "Content-Type: application/json" -d \'{"name":""}\' localhost:8000/join; curl -fsS -X POST -H "Content-Type: application/json" -d \'{"name":"kept-A"}\' localhost:8000/join; curl -fsS -X POST -H "Content-Type: application/json" -d \'{"name":"kept-B"}\' localhost:8000/join', 'bonus1', p2)
readlist = 'exec -T db sh -c \'REDISCLI_AUTH="$REDIS_PASSWORD" redis-cli LRANGE lab-queue 0 -1\''
run(redis + readlist + '; ' + redis + 'rm -sf db; ' + redis + 'up -d --wait db; ' + redis + readlist, 'bonus1-volume', p2)
run('curl -i -sS -X POST localhost:8000/next; curl -i -sS -X POST localhost:8000/next; curl -i -sS -X POST localhost:8000/next', 'bonus1', p2)
run(redis + 'ps', 'bonus1', p2)
run('python tools/monitor_load.py --url http://localhost:8000', 'monitor-load', p2)
time.sleep(12)

def prom(stage):
    targets = json.load(urlopen('http://localhost:9090/api/v1/targets'))
    (OUT / f'targets-{stage}.json').write_text(json.dumps(targets, indent=2))
    from urllib.parse import urlencode
    queries = ['up', 'redis_up', 'redis_memory_used_bytes', 'redis_commands_processed_total', 'sum by (operation,result)(db_operation_duration_seconds_count)', 'sum(rate(http_requests_total{job="app",route!="/metrics"}[1m]))', 'sum(rate(http_request_duration_seconds_sum{job="app"}[1m])) / sum(rate(http_request_duration_seconds_count{job="app"}[1m]))']
    result = {q:json.load(urlopen('http://localhost:9090/api/v1/query?' + urlencode({'query':q}))) for q in queries}
    (OUT / f'metrics-{stage}.json').write_text(json.dumps(result, indent=2))
    run('curl -fsS localhost:9090/api/v1/query?query=redis_up', 'bonus2-' + stage)

prom('before')
browser('http://localhost:9090/targets', 'bonus2-targets.png')
run(redis + 'stop db; curl -i -sS -X POST localhost:8000/next', 'bonus2-outage', p2)
time.sleep(15); prom('outage')
run(redis + 'up -d --wait db', 'bonus2-recovery', p2)
run('curl -i -sS -X POST -H "Content-Type: application/json" -d \'{"name":"recovery"}\' localhost:8000/join; curl -i -sS -X POST localhost:8000/next', 'bonus2-recovery', p2)
time.sleep(15); prom('recovery')
from urllib.parse import urlencode
end = time.time()
for title, query in [('requests','sum(rate(http_requests_total{job="app",route!="/metrics"}[1m]))'),('latency','sum(rate(http_request_duration_seconds_sum{job="app"}[1m])) / sum(rate(http_request_duration_seconds_count{job="app"}[1m]))'),('redis','redis_up{job="db"}')]:
    url = 'http://localhost:9090/api/v1/query_range?' + urlencode({'query':query,'start':end-240,'end':end,'step':5})
    (OUT / ('range-' + title + '.json')).write_text(urlopen(url).read().decode())
    browser('http://localhost:9090/query?' + urlencode({'g0.expr':query,'g0.tab':0,'g0.range_input':'5m'}), 'bonus2-' + title + '.png')
run(redis + 'down', 'cleanup', p2)
for name in ['environment','fig1','fig2','fig3','fig4','fig5','fig6','fig7','fig7-postman','fig8','fig9','fig13-a','fig13','fig14-before','fig14','race-before-result','race-after-result','next-after-result','bonus1','bonus1-volume','redis-concurrency','bonus2-outage','bonus2-recovery','tests-pass','tests-fail']:
    shot(name, tail=name in ['fig1','fig4','fig5','fig7','fig13-a','fig13','bonus1','tests-fail'])
print('All Docker experiments completed successfully.')
