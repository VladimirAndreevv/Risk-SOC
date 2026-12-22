import os,time,logging
from pathlib import Path
from contextlib import closing
import psycopg2
from clickhouse_driver import Client
from pyspark.sql import SparkSession
from pyspark.sql.functions import col
from pyspark.sql.types import StructType,StructField,LongType,IntegerType,TimestampType,DecimalType,StringType
logging.basicConfig(level=logging.INFO)
spark=SparkSession.builder.appName('RiskAnalytics').config('spark.sql.session.timeZone','UTC').getOrCreate();spark.sparkContext.setLogLevel('WARN')
schema=StructType([StructField('incident_id',LongType()),StructField('transaction_id',LongType()),StructField('event_time',TimestampType()),StructField('user_id',IntegerType()),StructField('rule_id',IntegerType()),StructField('risk_score',IntegerType()),StructField('amount',DecimalType(15,2)),StructField('currency',StringType()),StructField('reason',StringType())])
while True:
    try:
        with closing(psycopg2.connect(host='postgres',dbname='risk_db',user='risk',password=os.environ['PG_PASSWORD'],connect_timeout=5)) as conn, conn, conn.cursor() as q:
            q.execute('SELECT i.incident_id,i.transaction_id,t.event_time,i.user_id,i.rule_id,i.risk_assessment,t.amount,t.currency,i.reason FROM incidents i JOIN transactions t USING(transaction_id) WHERE NOT i.exported ORDER BY i.incident_id LIMIT 500')
            rows=q.fetchall()
            if rows:
                df=spark.createDataFrame(rows,schema).filter(col('risk_score')>=60).dropDuplicates(['incident_id'])
                data=[tuple(r) for r in df.collect()]
                ch=Client('clickhouse',user='risk',password=os.environ['CH_PASSWORD'],database='risk_dwh',connect_timeout=5,send_receive_timeout=15)
                ch.execute('INSERT INTO incident_facts VALUES',data);ch.disconnect()
                q.execute('UPDATE incidents SET exported=true WHERE incident_id=ANY(%s)',([r[0] for r in data],))
                logging.info('Exported %s incidents',len(data))
        Path('/tmp/heartbeat').touch()
    except Exception: logging.exception('ETL retry')
    time.sleep(5)
