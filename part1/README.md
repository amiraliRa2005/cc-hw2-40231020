# بخش اول · Docker

فرمان‌ها را از پوشهٔ `part1/` اجرا کنید. در اسکرین‌شات‌ها اعلان ترمینال شامل نام کاربری یا نام میزبان باشد.

## ایمیج آماده

```bash
docker pull gosonic/sonic:latest
docker image ls gosonic/sonic:latest
docker image history gosonic/sonic:latest
docker image inspect --format 'architecture={{.Architecture}} layers={{len .RootFS.Layers}} ports={{json .Config.ExposedPorts}}' gosonic/sonic:latest
```

عدد پورت مشاهده‌شده را در `SONIC_PORT` بگذارید. اگر Docker روی میزبان ARM برای این tag معماری سازگار نیافت، همان tag را با `--platform linux/amd64` بکشید و با همان گزینه اجرا کنید. این تصمیم را کنار خروجی inspect ثبت کنید.

```bash
docker run -d --name cc-hello -p "8080:${SONIC_PORT}" gosonic/sonic:latest
# Open http://localhost:8080 in a browser before collecting the log.
docker logs cc-hello
docker run -d --name cc-hello-2 -p "8081:${SONIC_PORT}" gosonic/sonic:latest
docker ps --filter ancestor=gosonic/sonic:latest
curl -sS -o /dev/null -w '8080 HTTP %{http_code}\n' http://localhost:8080
curl -sS -o /dev/null -w '8081 HTTP %{http_code}\n' http://localhost:8081
docker stop cc-hello cc-hello-2
docker rm cc-hello cc-hello-2
docker ps -a --filter ancestor=gosonic/sonic:latest
docker image ls gosonic/sonic:latest
```

## ساخت، مقایسه، کش و GHCR

```bash
docker build --progress=plain -t full .
docker run --rm full
docker build --progress=plain -f Dockerfile.slim -t slim .
docker image ls --format '{{.Repository}}:{{.Tag}} {{.Size}}' | grep -E '^(full|slim):'
docker image inspect --format '{{.RepoTags}} {{.Size}} bytes' full slim

docker build --no-cache --progress=plain -t full .
printf '\n# Cache experiment: source-only change\n' >> app.py
docker build --progress=plain -t full .
git restore app.py
```

برای GHCR، ابتدا با نام کاربری GitHub و توکن موقت مناسب با `docker login ghcr.io` وارد شوید. متغیر `GHCR_OWNER` باید نام حساب با حروف کوچک باشد. پس از push، دسترسی بستهٔ `cc-hello` را در GitHub روی Public قرار دهید و سپس دانلود را بررسی کنید.

```bash
ref="ghcr.io/${GHCR_OWNER}/cc-hello:slim"
docker tag slim "$ref"
docker push "$ref"
docker image rm "$ref" slim
docker pull "$ref"
docker run --rm "$ref"
```

## آزمایش رمز ساختگی

```bash
cd secrets
docker build -f Dockerfile.leaky -t secret-leaky .
docker run --rm secret-leaky
docker save -o leaky.tar secret-leaky
python inspect_layers.py leaky.tar --expect present

docker build --no-cache -f Dockerfile.secret --secret id=demo,src=secret.txt -t secret-safe .
docker run --rm secret-safe
docker save -o safe.tar secret-safe
python inspect_layers.py safe.tar --expect absent
docker image history --no-trunc secret-safe
docker image inspect secret-safe
```
