# Развёртывание с нуля (два ноутбука)

> Эта инструкция предназначена для новых VM. Для существующего рабочего кластера используйте [RESTART](RESTART.md). Не переустанавливайте K3s и не удаляйте PVC без необходимости.

## 1. Подготовка виртуальных машин

Используйте VMware Workstation с NAT и доступом в интернет. Создайте две Ubuntu x86_64 VM: сервер `user` (24.04 LTS, 10 ГБ RAM / 60 ГБ диск) и агент `risk-worker` (22.04 LTS, 6 ГБ RAM / 20 ГБ диск). Параметры взяты из работающего стенда, не являются гарантированным минимумом; оставьте запас места под образы. Ubuntu-пользователь может иметь любое имя — Kubernetes-имена узлов должны соответствовать инструкции. Не клонируйте уже зарегистрированный Tailscale/K3s-узел с его ключами.

На обоих узлах:

```bash
sudo apt update
sudo apt install -y curl ca-certificates openssl unzip
sudo swapoff -a
free -h
```

Временно отключённый swap может снова включиться после перезагрузки. Перед стартом проверяйте его. На время показа отключите сон ноутбуков.

## 2. Приватная сеть Tailscale

На обоих узлах:

```bash
curl -fsSL https://tailscale.com/install.sh -o /tmp/install-tailscale.sh
# Ознакомьтесь со скачанным скриптом перед выполнением.
sudo sh /tmp/install-tailscale.sh
sudo systemctl enable --now tailscaled
sudo tailscale up
tailscale ip -4
tailscale status
```

Авторизуйте обе машины в одной приватной tailnet. Скопируйте реальные IP: `SERVER_IP` и `WORKER_IP`. IP из скриншотов (100.101.132.31 и 100.66.60.60) принадлежат конкретному учебному стенду; не используйте их в чужой tailnet. В обычных условиях IP Tailscale сохраняется при смене Wi-Fi, пока сохраняются регистрация машины и доступ к сети. Проверяйте доступность обеих сторон через `tailscale ping <IP>`.

Правила firewall/ACL на доверенной tailnet должны разрешать агенту TCP 6443 до сервера, между узлами UDP 8472 (Flannel VXLAN) и требуемые K3s порты, включая TCP 10250. На интерфейсах вне tailnet ограничьте доступ. Grafana 30300 и Prometheus 30900 предназначены только для демонстрации в закрытой сети; не открывайте их в интернет. См. [требования K3s](https://docs.k3s.io/installation/requirements).

## 3. K3s server (первый ноутбук)

```bash
sudo hostnamectl set-hostname user
SERVER_IP=$(tailscale ip -4)
# Зафиксированная версия в демонстрации; при недоступности выберите доступный релиз и поставьте ЕГО ЖЕ на агент.
K3S_VERSION='v1.37.3+k3s1'
curl -fsSL https://get.k3s.io -o /tmp/install-k3s.sh
sudo env INSTALL_K3S_VERSION="$K3S_VERSION" sh /tmp/install-k3s.sh server \
  --node-name user --node-ip "$SERVER_IP" \
  --advertise-address "$SERVER_IP" --tls-san "$SERVER_IP" \
  --flannel-iface tailscale0 --flannel-backend vxlan
sudo k3s kubectl get nodes -o wide
sudo k3s --version
```

Версия указана по фактическому выводу владельцев стенда, доступность этого релиза для новой установки отдельно не проверялась. Если релиз не доступен, проверьте официальные [релизы K3s](https://github.com/k3s-io/k3s/releases), используйте одну версию на обоих узлах и проверьте совместимость. Не используйте вместо `SERVER_IP` NAT-адрес. На первом узле получите токен агента **приватно**:

```bash
sudo cat /var/lib/rancher/k3s/server/agent-token
```

Не отправляйте токен в чат, README или GitHub. Не используйте прежний опубликованный токен для нового стенда.

## 4. K3s agent (второй ноутбук)

```bash
sudo hostnamectl set-hostname risk-worker
WORKER_IP=$(tailscale ip -4)
read -rp 'Tailscale IP сервера: ' SERVER_IP
K3S_VERSION='v1.37.3+k3s1' # такая же версия, как на сервере
curl -fsSL https://get.k3s.io -o /tmp/install-k3s.sh
read -rsp 'Agent token: ' TOKEN; echo
sudo env INSTALL_K3S_VERSION="$K3S_VERSION" K3S_URL="https://$SERVER_IP:6443" K3S_TOKEN="$TOKEN" \
  sh /tmp/install-k3s.sh agent --node-name risk-worker --node-ip "$WORKER_IP" --flannel-iface tailscale0
unset TOKEN
sudo systemctl status k3s-agent --no-pager
```

На первом:

```bash
sudo kubectl get nodes -o wide
sudo kubectl get pods -A
sudo kubectl get storageclass
```

Ожидайте оба узла `Ready`, системные поды `Running` или завершённые установочные Job `Completed`, StorageClass `local-path`. При зависании системных образов смотрите [TROUBLESHOOTING](TROUBLESHOOTING.md).

## 5. Сборка образов (первый ноутбук)

Распакуйте ZIP в Ubuntu, войдите в папку `Risk-SOC`.

```bash
sudo apt install -y docker.io
sudo systemctl enable --now docker
bash scripts/build-images.sh
bash scripts/import-images.sh
```

Первый build скачивает Python и Spark; размер образов заметно превышает размер исходников. Docker нужен для сборки; K3s работает через собственный containerd, поэтому импорт обязателен. Сборка сохраняет `risk-demo/app:2.0`, `risk-demo/app:2.2` и `risk-demo/spark:2.0`. Два app-тега получают один актуальный исходный код; на первоначальном стенде 2.2 создан после изменения таймера генератора. Не утверждается побайтовое совпадение пересобранных образов с первоначальными.

Передайте большой `risk-images.tar` на второй ноутбук по флешке, VMware или SCP. Если SSH настроен на втором, пример (подставьте фактического пользователя и IP):

```bash
scp risk-images.tar user2@<WORKER_IP>:/home/user2/
```

Проверьте ключ SSH сервера перед подтверждением. На втором:

```bash
sudo k3s ctr images import ~/risk-images.tar
sudo k3s crictl images | grep risk-demo
```

Необязательно, если Docker Hub доступен, но K3s медленно скачивает инфраструктуру: **на первом** `bash scripts/cache-infra-images.sh`. Скрипт загружает шесть образов инфраструктуры через Docker, сохраняет их в отдельный tar и импортирует в K3s. Архивы образов не входят в GitHub; удалять их следует только после проверки импорта и наличия копии для восстановления. Доступность внешних реестров зависит от сети.

## 6. Развёртывание приложения

На первом ноутбуке из корня репозитория:

```bash
bash scripts/deploy.sh user
sudo kubectl -n risk get pods -o wide -w
```

Скрипт проверяет узлы, отмечает `user` меткой `risk-role=data`, создаёт namespace, секреты со случайными паролями, ConfigMap и применяет манифесты. Существующий Secret не меняет. PostgreSQL и ClickHouse выполняют начальный DDL только при инициализации пустых хранилищ. Не запускайте повторно DDL PostgreSQL на существующей базе.

Когда 14 подов готовы, выйдите из watch (`Ctrl+C`). Проверьте:

```bash
bash scripts/check.sh
sudo kubectl -n risk get pvc
sudo kubectl -n risk exec kafka-0 -- /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server kafka:9092 --describe --group risk-v2
```

Манифесты помещают четыре Consumer и Spark строго на `risk-worker`, генератор создаёт примерно одну операцию раз в пять секунд. Kafka создаёт один топик `transactions_raw` с четырьмя партициями и replication factor 1. Сначала очереди могут расти, пока клиенты и Spark не готовы.

## 7. Интерфейсы

- Grafana: `http://<SERVER_IP>:30300`, папка `Risk SOC`, два provisioned дашборда. Логин `admin`, начальный пароль смотрите приватно:
  ```bash
  sudo kubectl -n risk get secret risk-secrets -o jsonpath='{.data.grafana-password}' | base64 -d; echo
  ```
- Prometheus: `http://<SERVER_IP>:30900`, разделы Targets и Alerts.
- PostgreSQL/pgAdmin и ClickHouse: см. [RESTART](RESTART.md) и [DEMONSTRATION](DEMONSTRATION.md).

На Windows-хосте без Tailscale можно использовать фактический VMware NAT IP первой VM для доступа к Grafana и настраиваемого проброса pgAdmin. Из других сетей используйте Tailscale и разрешённые ACL. Не выставляйте PostgreSQL на публичный интерфейс.

## 8. Документация компонентов

- [Tailscale: установка на Linux](https://tailscale.com/docs/install/linux)
- [K3s: Quick Start](https://docs.k3s.io/quick-start)
- [K3s: параметры конфигурации](https://docs.k3s.io/installation/configuration)
- [K3s: импорт образов](https://docs.k3s.io/add-ons/import-images)
- [Grafana: provisioning](https://grafana.com/docs/grafana/latest/administration/provisioning/)

Для публичной публикации используйте только код, на который есть разрешение. Пароли, токены, VM, образы и реальные выгрузки данных не публикуются.
