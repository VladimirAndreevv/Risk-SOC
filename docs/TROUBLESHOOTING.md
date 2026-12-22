# Диагностика

| Симптом | Действия |
|---|---|
| Worker `NotReady` | На втором проверить `tailscale status`, `tailscale ping <SERVER_IP>`, `sudo systemctl status k3s-agent --no-pager`, `sudo journalctl -u k3s-agent -n 80 --no-pager`; на первом проверить `sudo kubectl get nodes -o wide`. |
| Worker сеть есть, агент не восстановился | После проверки связи перезапустить `sudo systemctl restart k3s-agent` на втором. Если Tailscale не активен — сначала восстановить его, затем агент. |
| Pod `ContainerCreating` / `ImagePullBackOff` | `sudo kubectl -n risk describe pod <POD>` и `sudo kubectl -n risk get events --sort-by=.lastTimestamp`; проверить наличие образа на соответствующем узле: `sudo k3s crictl images`. |
| Не хватает места | `df -h /`; не удалять PVC, данные или образы вслепую. Проверить место на обоих узлах и при необходимости увеличить виртуальный диск. |
| Pod `CrashLoopBackOff` | `sudo kubectl -n risk logs <POD> --previous --tail=100`; при изменении Python-кода проверить `python3 -m py_compile app/main.py`; собрать новый тег, импортировать на нужный узел. |
| Kafka `rebalancing` | Подождать перераспределения партиций и повторить describe. Не сбрасывать offsets для обычного восстановления. |
| Большой LAG | Проверить четыре Consumer, связь между узлами, логи и ресурсы; дать обработать накопившуюся очередь. Не очищать Kafka и БД. |
| Spark startup probe failed | Проверить готовность PostgreSQL/ClickHouse, логи Spark, наличие импортированного образа и память; heartbeat создаётся после успешного цикла. |
| Grafana показывает старые даты | Выбрать относительный диапазон Last 5/15 minutes и обновить 5s. Проверить SQL в PostgreSQL. |
| pgAdmin connection timeout | `ip -4 -br addr`, `sudo ss -lntp | grep 5432`; новый port-forward, не закрывать терминал. Убедиться, что Windows использует правильный IP и порт. |
| pgAdmin relation does not exist | `SELECT current_database();` должно дать `risk_db`, схема `public`. |
| ClickHouse `Unrecognized token` при Linux-команде | Выйти из clickhouse-client (`exit` / Ctrl+D). |
| Запуск VMware: VM appears to be in use | Убедиться, что машина не запущена в другом процессе; не удалять виртуальные диски. `Remove from Library` не равен удалению с диска; открыть существующий `.vmx`. |

## Если образы Docker Hub скачиваются медленно

Сначала проверьте конкретный образ и события. Docker и K3s используют разные хранилища. Если образ уже скачан Docker, можно `docker save -o <archive.tar> <image:tag>` и `sudo k3s ctr images import <archive.tar>` на нужном узле. Готовый скрипт для инфраструктуры: `bash scripts/cache-infra-images.sh` (первый ноутбук).

Для системных образов K3s используйте официальный `k3s-airgap-images-amd64.tar.zst` **той же версии**, что бинарник K3s. Скачайте его из [релизов K3s](https://github.com/k3s-io/k3s/releases), проверьте происхождение и контрольную сумму при наличии, перенесите в каталог `/var/lib/rancher/k3s/agent/images/` нужного узла. Проверка: `sudo k3s crictl images`. Сценарий применялся для задержки скачивания Traefik. При необходимости перезапустите соответствующую службу K3s после проверки импорта; не меняйте pullPolicy на Never без предварительной проверки образа по точному тегу.

## Наблюдение

```bash
sudo kubectl -n risk get pods -o wide
sudo kubectl top nodes
sudo kubectl top pods -n risk
sudo kubectl -n risk get events --sort-by=.lastTimestamp | tail -n 25
```

Количество `RESTARTS` накопительное: старые рестарты не доказывают текущую неисправность. При оценке P95 учитывайте очередь и задержку связи между ноутбуками. После восстановления узла старые записи увеличивают P95, пока не выйдут из выбранного временного окна.

Остановка: завершите наблюдение и port-forward, корректно выключите VM. Не удаляйте namespace — локальные тома имеют политику удаления, и такое действие может уничтожить данные.
