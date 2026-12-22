# Демонстрация курсового проекта

Скриншоты предоставлены владельцами запущенного стенда 21 декабря 2026 года; изображения не синтезированы и не ретушированы. В них показаны разные моменты работы, поэтому номера транзакций и счётчики не обязаны совпадать между снимками.

## 1. Кластер и распределение

На первом ноутбуке: `sudo kubectl get nodes -o wide`. Оба узла Ready.

![Два узла](screenshots/nodes-ready.webp)

`sudo kubectl -n risk get pods -o wide` — в двух частях. Суммарно 14 готовых подов: 9 на первом, 5 на втором.

![Поды часть 1](screenshots/pods-part-1.webp)
![Поды часть 2](screenshots/pods-part-2.webp)

`sudo kubectl top nodes` и `sudo kubectl top pods -n risk`. Зафиксировано 55% RAM на первом и 38% на втором в момент снимка; это моментальные измерения, не минимальные системные требования.

![Ресурсы](screenshots/resources.webp)

На втором ноутбуке: `hostname`, `sudo k3s crictl ps` — доказательство наличия четырёх Consumer и Spark на втором узле.

![Контейнеры второго узла](screenshots/worker-containers.webp)
![Фильтр Consumer и Spark](screenshots/worker-consumer-spark.webp)

`sudo k3s crictl stats` — моментальное использование ресурсов контейнерами.

![Метрики контейнеров](screenshots/worker-stats.webp)

`sudo systemctl status k3s-agent --no-pager` — служба агента активна.

![Служба k3s-agent](screenshots/worker-agent.webp)

## 2. Kafka

На первом ноутбуке:

```bash
sudo kubectl -n risk exec kafka-0 -- /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server kafka:9092 --describe --group risk-v2 --members --verbose
```

Каждой из четырёх партиций назначен отдельный Consumer; адреса относятся к подсети pod второго узла.

![Распределение партиций](screenshots/kafka-assignments.webp)

```bash
sudo kubectl -n risk exec kafka-0 -- /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server kafka:9092 --describe --group risk-v2
```

В момент снимка все четыре значения LAG = 0, current-offset соответствует log-end-offset. Это отражает состояние очереди Kafka и не является само по себе доказательством уникального числа транзакций или отсутствия всех видов потерь.

![Очередь Kafka](screenshots/kafka-lag.webp)

## 3. PostgreSQL

Подключиться pgAdmin к `risk_db` как отдельный пользователь только для чтения (см. [RESTART](RESTART.md)). Выполнять [postgresql-demo.sql](../sql/postgresql-demo.sql) по одному запросу.

![Синтетические операции](screenshots/postgres-transactions.webp)

На снимке показаны новые операции с интервалами около пяти секунд, сценарии и отметка `published=true`.

![Выявленные инциденты](screenshots/postgres-incidents.webp)

Примеры сработавших правил: частые операции — 90, крупная сумма — 85, новое устройство — 65. Синтетические идентификаторы не являются данными реальных клиентов.

## 4. Spark и ClickHouse

```bash
sudo kubectl -n risk logs deploy/spark-aggregator --tail=20
```

![Экспорт Spark](screenshots/spark-export.webp)

Сообщения `Exported ... incidents` показывают обработанные пакеты. Для независимого подтверждения откройте ClickHouse и выполните [clickhouse-demo.sql](../sql/clickhouse-demo.sql).

![Факты ClickHouse](screenshots/clickhouse-facts.webp)

Инциденты записываются с `incident_id`, `transaction_id`, `user_id`, `risk_score`, суммой и причиной. `FINAL` применяется к логическому чтению ReplacingMergeTree.

## 5. Grafana: бизнес-показатели

![Обзор бизнес-показателей](screenshots/grafana-business-1.webp)

![Список инцидентов](screenshots/grafana-business-2.webp)

Показаны потоки, risk-score, доля REVIEW и причины. В одном окне 60 поступлений, 117 решений и 26 инцидентов; 26/117 ≈ 22,2%. Операции фильтруются по event_time, решения — по processed_at, инциденты — по date_creation. При обработке старой очереди показатель решений может временно превышать число входящих событий.

## 6. Grafana: инфраструктура

![Инфраструктура](screenshots/grafana-infra-1.webp)

![Восстановление узлов и P95](screenshots/grafana-infra-2.webp)

В момент снимка сверху: 2 готовых узла, 4 реплики Consumer, 9 необработанных транзакций и 0 неэкспортированных инцидентов. Графики показывают периоды отсутствия готовности рабочего узла, изменения числа доступных реплик и последующее сокращение очереди. P95 в отдельные периоды составляет минуты — это задержка старых транзакций, а не время выполнения одного правила. Точное RTO не измерено; снимки не подтверждают HA или заданный SLA. Разные имена pod в графике по репликам — в том числе исторические, а не число одновременно запущенных обработчиков.

## 7. Порядок показа преподавателю

1. На ноутбуке 1 показать `kubectl get nodes`, `kubectl -n risk get pods -o wide` и Kafka: четыре партиции, четыре Consumer, LAG.
2. На ноутбуке 2 показать `hostname`, `sudo k3s crictl ps` и `sudo k3s crictl stats`. Объяснить обработку параллельными Consumer и Spark.
3. Показать запросы PostgreSQL, причины риска и связь транзакции с инцидентом.
4. Показать логи Spark, SQL ClickHouse, затем бизнес- и инфраструктурный дашборды Grafana (относительный диапазон Last 5/15 minutes).
5. По согласованию с преподавателем можно показать восстановление **одного** Consumer: на первом узле выбрать его имя из `sudo kubectl -n risk get pods -l app=consumer -o wide`, удалить только выбранный pod `sudo kubectl -n risk delete pod <ИМЯ>`, наблюдать замену. Kafka может временно ребалансировать партиции. Дождаться 4/4 и нормализации очереди. Не останавливать весь кластер ради показа готовой системы. Время восстановления измерять отдельно.

### Текст для защиты

«Мы реализовали учебный распределённый стенд мониторинга синтетических банковских операций. Первый ноутбук создаёт и хранит транзакции, передаёт их в Kafka, а второй параллельно рассчитывает риск четырьмя Consumer, после чего Spark экспортирует подозрительные операции в аналитическую БД. В Grafana можно видеть состояние узлов, задержку обработки, причины инцидентов и очереди. При временной недоступности worker данные остаются на первом ноутбуке, обработка продолжается после возвращения узла. Это демонстрация частичной устойчивости и восстановления, а не полностью отказоустойчивый промышленный банковский сервис».
