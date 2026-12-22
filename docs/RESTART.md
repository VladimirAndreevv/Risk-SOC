# Быстрый повторный запуск после выключения обоих ноутбуков

Существующий кластер не надо создавать повторно. Не используйте `deploy.sh` для обычного включения, не удаляйте namespace `risk`, PVC или локальные образы. Включите обе VM (лучше сначала сервер), дождитесь доступности сети.

## На первом ноутбуке (`user`)

```bash
sudo swapoff -a
sudo systemctl start tailscaled
tailscale ip -4
tailscale status
sudo systemctl start k3s
sudo systemctl is-active k3s
```

## На втором ноутбуке (`risk-worker`)

```bash
sudo swapoff -a
sudo systemctl start tailscaled
tailscale ip -4
read -rp 'Tailscale IP первого узла: ' SERVER_IP
tailscale ping "$SERVER_IP"
sudo systemctl start k3s-agent
sudo systemctl is-active k3s-agent
```

## Проверка на первом ноутбуке

```bash
sudo kubectl get nodes -o wide
sudo kubectl -n risk get pods -o wide
sudo kubectl -n risk exec kafka-0 -- /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server kafka:9092 --describe --group risk-v2
sudo kubectl -n risk logs deploy/spark-aggregator --tail=20
```

Ожидается 2 Ready, 14 Running 1/1; четыре Consumer и Spark на risk-worker. LAG при догоняющей обработке может быть больше нуля. Дождитесь готовности без лишних перезапусков. Подробности при неисправностях: [TROUBLESHOOTING](TROUBLESHOOTING.md).

## Grafana на Windows

Откройте `http://<доступный-IP-сервера>:30300` с хоста или устройства в tailnet. В папке Risk SOC выберите бизнес- или инфраструктурный дашборд, время **Last 5 minutes** или **Last 15 minutes**, автообновление 5s. Старый абсолютный диапазон отображает только архивные инциденты.

## pgAdmin на Windows

На новом стенде создайте пользователя только для чтения. На первом ноутбуке из репозитория:

```bash
bash scripts/create-viewer.sh
```

В psql будет предложено ввести новый пароль. На существующем стенде используйте уже настроенную учётную запись; без необходимости пароль не меняйте. Пароль не публикуйте.

Для просмотра через VMware NAT на первом ноутбуке найдите адрес адаптера `ens33`:

```bash
ip -4 -br addr
read -rp 'IPv4 VMware-интерфейса первого узла: ' VM_IP
sudo kubectl -n risk port-forward --address "$VM_IP" svc/postgres 5432:5432
```

Оставьте терминал открытым; после остановки VM проброс запускается заново. В pgAdmin: Host = VM_IP, Port = 5432, Maintenance database = `risk_db`, Username = `risk_viewer`, пароль выбран при создании роли. Откройте Query Tool именно у базы `risk_db`, схема `public`. Проверьте `SELECT current_database();`. При подключении по SSH безопаснее пробрасывать порт через туннель к localhost вместо биндинга на адрес VM. Доступ только доверенному Windows-хосту.

## ClickHouse

В Ubuntu на первом ноутбуке:

```bash
sudo kubectl -n risk exec -it clickhouse-0 -- sh -c 'clickhouse-client --user "$CLICKHOUSE_USER" --password "$CLICKHOUSE_PASSWORD"'
```

В клиенте выполняйте [ClickHouse SQL](../sql/clickhouse-demo.sql). Выйти: `exit` или `Ctrl+D`. Команды `cd`, `tar`, `kubectl` вводятся в обычном терминале Ubuntu, а не в SQL-клиенте.
