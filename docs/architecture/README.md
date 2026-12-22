# Архитектура и данные

## Поток обработки

1. Генератор создаёт синтетические записи в PostgreSQL, выбирает сценарий из `normal` (72%), `large` (10%), `burst` (7%), `device` (6%), `foreign` (5%). Это вероятности выбора сценария, не статистика реального мошенничества. В режиме демонстрации — одна запись каждые ~5 секунд.
2. Коннектор опрашивает неопубликованные записи (`FOR UPDATE SKIP LOCKED`), отправляет их в Kafka с ключом `transaction_id`, ждёт подтверждения брокера и отмечает `published=true`. Это polling/outbox-подобный подход, не Debezium/CDC.
3. Kafka распределяет сообщения по четырём партициям посредством стандартного хеширования сериализованного ключа в kafka-python; одинаковый ключ попадает в ту же партицию при неизменном числе партиций. Нагрузка приблизительно распределена, точное равенство не гарантируется. Четыре Consumer в группе `risk-v2` позволяют обрабатывать партиции параллельно; одна партиция назначается одному активному участнику группы.
4. Consumer вычисляет скоринг `app/rules.py`, пишет решение и при `risk_score >= 60` — инцидент. В PostgreSQL идентификатор транзакции уникален в `decisions` и `incidents`. Kafka offset фиксируется после успешной записи в БД. Возможна повторная доставка при сбое; уникальность защищает от дублирования результатов. Это не гарантия глобальной exactly-once доставки.
5. Spark читает до 500 неэкспортированных инцидентов за цикл, соединяет их с исходными операциями, фильтрует риск, удаляет дубликаты внутри пакета, записывает факты в ClickHouse. Затем отмечает `exported=true` в PostgreSQL. При сбое между БД возможно повторение вставки, поэтому логические выборки делают с `FINAL`. Spark в режиме `local[2]` на втором ноутбуке, цикл около 5 секунд плюс обработка.
6. Risk Metrics получает агрегаты через SQL и экспортирует Prometheus gauges. kube-state-metrics предоставляет состояние объектов Kubernetes. Grafana читает бизнес-метрики напрямую из PostgreSQL, инфраструктурные — из Prometheus. ClickHouse — отдельный аналитический контур, проверяется SQL; дашборды не заявлены как ClickHouse datasource.

## Формула скоринга

Сумма > 50 000: 85, `velocity >= 6`: 90, новое устройство: 65, иностранная валюта: 50. Если совпало `n` правил, `score = min(100, max(баллы) + 5*(n-1))`; при `n=0` — 10. ID берётся у правила с максимальным баллом, причина содержит все совпавшие признаки. Например, крупная сумма и новое устройство дают 90; иностранная валюта отдельно — 50, не инцидент. Данные и пороги учебные. Проверяется функция, а не эффективность антифрода на реальной выборке.

## Реализованная ERD PostgreSQL

Именно три таблицы фактического прототипа, определённые в [postgres.sql](../../k8s/postgres.sql). Пользователь представлен `user_id`, а правило `rule_id` — числовым идентификатором в коде; отдельные таблицы клиентов, персонала, сессий, уведомлений и архивов в этом стенде не развёрнуты.

```mermaid
erDiagram
    TRANSACTIONS ||--o| DECISIONS : "transaction_id"
    TRANSACTIONS ||--o| INCIDENTS : "transaction_id"
    TRANSACTIONS {
        BIGINT transaction_id PK
        TIMESTAMPTZ event_time
        INTEGER user_id
        NUMERIC amount
        TEXT currency
        BOOLEAN new_device
        INTEGER velocity
        TEXT scenario
        BOOLEAN published
    }
    DECISIONS {
        BIGINT transaction_id PK, FK
        INTEGER risk_score
        TEXT reason
        INTEGER rule_id
        TEXT decision
        DOUBLE latency_ms
        TEXT worker
        TIMESTAMPTZ processed_at
    }
    INCIDENTS {
        BIGINT incident_id PK
        BIGINT transaction_id FK, UK
        INTEGER risk_assessment
        TEXT reason
        INTEGER rule_id
        INTEGER user_id
        TEXT status
        TIMESTAMPTZ date_creation
        BOOLEAN exported
    }
```

## Реализованная схема ClickHouse

[clickhouse.sql](../../k8s/clickhouse.sql): БД `risk_dwh`, таблица `incident_facts`, `ReplacingMergeTree ORDER BY incident_id`. Это денормализованная аналитическая таблица, физические FK не реализованы. `transaction_id` и `incident_id` логически связывают факты с PostgreSQL. ORDER BY не является уникальным ограничением.

| Поле | Тип | Значение |
|---|---|---|
| incident_id | UInt64 | Идентификатор инцидента |
| transaction_id | UInt64 | Идентификатор операции |
| event_time | DateTime64(3, 'UTC') | Время исходной операции |
| user_id | UInt32 | Синтетический клиент |
| rule_id | UInt16 | Наиболее значимое правило |
| risk_score | UInt8 | Рейтинг |
| amount | Decimal(15,2) | Сумма |
| currency | String | Валюта |
| reason | String | Причина |

## Метрики и восстановление

- `risk_queue_pending` — количество строк transactions без записи decisions, не Kafka LAG.
- `risk_etl_pending` — количество incidents с `exported=false`.
- `risk_latency_p95_ms` — 95-й процентиль асинхронной задержки записи решения, за последние пять минут обработки, в миллисекундах. Сюда входят очередь, доставка и SQL; не только вычисление риска.
- `risk_db_up`, `kube_node_status_condition`, `kube_deployment_status_replicas_available`, накопленные рестарты.
- Prometheus оценивает правила алертов, они видны в интерфейсе. Alertmanager/Telegram отправка не реализованы.

При отказе рабочего узла правила размещения не разрешают запуск Consumer/Spark на сервере. Новые транзакции могут копиться; после восстановления обработчики догоняют очередь. При отказе первого узла control plane и БД недоступны. Kubernetes может создать замену pod на том же доступном узле, но локальное хранилище не является резервной копией. Режим HA, полная безотказность, репликация Kafka и данные реальных банков не входят в реализованный объём.
