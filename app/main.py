import os, time, random, json, logging
from datetime import datetime, timezone
from pathlib import Path
from contextlib import contextmanager
import psycopg2
from psycopg2.extras import RealDictCursor
from kafka import KafkaProducer, KafkaConsumer
from kafka.admin import KafkaAdminClient, NewTopic
from kafka.errors import TopicAlreadyExistsError
from rules import score
from prometheus_client import Gauge, start_http_server

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
ROLE=os.environ['ROLE']; TOPIC='transactions_raw'; BOOT='kafka:9092'
@contextmanager
def db():
    conn=psycopg2.connect(host='postgres',dbname='risk_db',user='risk',password=os.environ['PG_PASSWORD'],connect_timeout=5,options='-c statement_timeout=10000')
    try:
        with conn: yield conn
    finally: conn.close()
def beat(): Path('/tmp/heartbeat').touch()
def generate():
    with db() as c, c.cursor() as q:
        q.execute("SELECT pg_try_advisory_xact_lock(101)")
        if not q.fetchone()[0]: return
        for _ in range(int(os.getenv('EVENTS_PER_TICK','3'))):
            mode=random.choices(['normal','large','burst','device','foreign'],[72,10,7,6,5])[0]
            user=random.randint(1,200)
            amount=round(random.uniform(100,25000) if mode!='large' else random.uniform(60000,200000),2)
            currency='USD' if mode=='foreign' else 'RUB'
            q.execute('INSERT INTO transactions(user_id,amount,currency,new_device,velocity,scenario) VALUES (%s,%s,%s,%s,%s,%s)',(user,amount,currency,mode=='device',random.randint(6,12) if mode=='burst' else random.randint(1,3),mode))
    beat()
def topic():
    a=KafkaAdminClient(bootstrap_servers=BOOT,request_timeout_ms=10000)
    try:
        a.create_topics([NewTopic(TOPIC,4,1)])
    except TopicAlreadyExistsError: pass
    finally: a.close()
def connector():
    topic()
    p=KafkaProducer(bootstrap_servers=BOOT,acks='all',retries=3,request_timeout_ms=10000,max_block_ms=10000,value_serializer=lambda v:json.dumps(v,default=str).encode(),key_serializer=lambda v:str(v).encode())
    try:
        while True:
            with db() as c,c.cursor(cursor_factory=RealDictCursor) as q:
                q.execute('SELECT * FROM transactions WHERE NOT published ORDER BY transaction_id LIMIT 100 FOR UPDATE SKIP LOCKED')
                for r in q.fetchall():
                    p.send(TOPIC,key=r['transaction_id'],value=dict(r)).get(timeout=15)
                    q.execute('UPDATE transactions SET published=true WHERE transaction_id=%s',(r['transaction_id'],))
            beat();time.sleep(1)
    finally: p.close(timeout=2)
def consume():
    topic()
    k=KafkaConsumer(TOPIC,bootstrap_servers=BOOT,group_id='risk-v2',enable_auto_commit=False,auto_offset_reset='earliest',value_deserializer=lambda x:json.loads(x),max_poll_records=25)
    try:
        while True:
            batches=k.poll(timeout_ms=1000)
            for records in batches.values():
                for m in records:
                    r=m.value; s,reason,rule=score(r)
                    with db() as c,c.cursor() as q:
                        q.execute('INSERT INTO decisions(transaction_id,risk_score,reason,rule_id,decision,latency_ms,worker) SELECT transaction_id,%s,%s,%s,%s,GREATEST(0,EXTRACT(EPOCH FROM (clock_timestamp()-event_time))*1000),%s FROM transactions WHERE transaction_id=%s ON CONFLICT(transaction_id) DO NOTHING RETURNING transaction_id',(s,reason,rule,'REVIEW' if s>=60 else 'ALLOW',os.getenv('HOSTNAME','worker'),r['transaction_id']))
                        if q.fetchone() and s>=60:
                            q.execute('INSERT INTO incidents(transaction_id,risk_assessment,reason,rule_id,user_id) VALUES (%s,%s,%s,%s,%s) ON CONFLICT(transaction_id) DO NOTHING',(r['transaction_id'],s,reason,rule,r['user_id']))
                    # If processing fails, outer retry reconnects without committing this batch.
            if batches: k.commit()
            beat()
    finally: k.close(autocommit=False)
GAUGES={}
def observe():
    if not GAUGES:
        for n in ['transactions_total','decisions_total','incidents_total','queue_pending','etl_pending','latency_p95_ms','db_up']:
            GAUGES[n]=Gauge('risk_'+n,'SQL snapshot: '+n)
        start_http_server(8000)
    try:
        with db() as c,c.cursor() as q:
            q.execute('''SELECT (SELECT count(*) FROM transactions),(SELECT count(*) FROM decisions),(SELECT count(*) FROM incidents),(SELECT count(*) FROM transactions t LEFT JOIN decisions d USING(transaction_id) WHERE d.transaction_id IS NULL),(SELECT count(*) FROM incidents WHERE NOT exported),(SELECT coalesce(percentile_cont(0.95) WITHIN GROUP (ORDER BY latency_ms),0) FROM decisions WHERE processed_at > now()-interval '5 minutes')''')
            for name,v in zip(list(GAUGES)[:-1],q.fetchone()): GAUGES[name].set(float(v))
        GAUGES['db_up'].set(1)
    except Exception:
        GAUGES['db_up'].set(0);raise
    beat()
if __name__ == '__main__':
    funcs = {
        'generator': generate,
        'connector': connector,
        'consumer': consume,
        'metrics': observe
    }

    while True:
        try:
            funcs[ROLE]()

            if ROLE == 'generator':
                time.sleep(float(os.getenv('GENERATOR_INTERVAL', '5')))
            else:
                time.sleep(3 if ROLE == 'metrics' else 1)

        except Exception:
            logging.exception('Retrying %s', ROLE)
            time.sleep(3)
