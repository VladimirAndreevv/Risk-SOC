import yaml
from pathlib import Path
root=Path(__file__).resolve().parents[1]
objs=[]
def add(api,kind,name,**kw):
    obj={'apiVersion':api,'kind':kind,'metadata':{'name':name},**kw};objs.append(obj);return obj
def env(name,value):return {'name':name,'value':str(value)}
def secret(name,key):return {'name':name,'valueFrom':{'secretKeyRef':{'name':'risk-secrets','key':key}}}
def resources(cpu,mem,limitcpu,limitmem):return {'requests':{'cpu':cpu,'memory':mem},'limits':{'cpu':limitcpu,'memory':limitmem}}
def configvol(name,cm,path):return ({'name':name,'configMap':{'name':cm}},{'name':name,'mountPath':path,'readOnly':True})
def service(name,port,target=None,nodeport=None):
    p={'port':port,'targetPort':target or port,'name':'tcp'}
    if nodeport:p['nodePort']=nodeport
    add('v1','Service',name,spec={'selector':{'app':name},'ports':[p],'type':'NodePort' if nodeport else 'ClusterIP'})
def probe(cmd,delay=0,period=10,failure=3):return {'exec':{'command':cmd},'initialDelaySeconds':delay,'periodSeconds':period,'timeoutSeconds':5,'failureThreshold':failure}
def container(name,image,ev=None,ports=None,rs=None):
    c={'name':name,'image':image,'imagePullPolicy':'IfNotPresent'}
    if ev:c['env']=ev
    if ports:c['ports']=[{'containerPort':p} for p in ports]
    if rs:c['resources']=rs
    return c
def template(name,c,pin=True,vols=None,other=None):
    spec={'containers':[c]}
    if pin:spec['nodeSelector']={'risk-role':'data'}
    if vols:spec['volumes']=vols
    if other:spec.update(other)
    return {'metadata':{'labels':{'app':name}},'spec':spec}
def deploy(name,c,rep=1,pin=True,vols=None,other=None):
    return add('apps/v1','Deployment',name,spec={'replicas':rep,'strategy':{'type':'Recreate'} if rep==1 else {'type':'RollingUpdate','rollingUpdate':{'maxUnavailable':0,'maxSurge':1}},'selector':{'matchLabels':{'app':name}},'template':template(name,c,pin,vols,other)})
def state(name,c,storage,path,vols=None,other=None):
    c.setdefault('volumeMounts',[]).append({'name':'data','mountPath':path})
    add('apps/v1','StatefulSet',name,spec={'serviceName':name,'replicas':1,'selector':{'matchLabels':{'app':name}},'template':template(name,c,True,vols,other),'volumeClaimTemplates':[{'metadata':{'name':'data'},'spec':{'accessModes':['ReadWriteOnce'],'storageClassName':'local-path','resources':{'requests':{'storage':storage}}}}]})
pg=[secret('PG_PASSWORD','pg-password')]; ch=[secret('CH_PASSWORD','ch-password')]
v,m=configvol('init','postgres-init','/docker-entrypoint-initdb.d')
c=container('postgres','postgres:16.6',[env('POSTGRES_DB','risk_db'),env('POSTGRES_USER','risk'),secret('POSTGRES_PASSWORD','pg-password')],[5432],resources('100m','128Mi','1500m','768Mi'));c['volumeMounts']=[m];c['readinessProbe']=probe(['pg_isready','-U','risk','-d','risk_db']);c['livenessProbe']=probe(['pg_isready','-U','risk','-d','risk_db'],30);state('postgres',c,'5Gi','/var/lib/postgresql/data',[v]);service('postgres',5432)
v,m=configvol('init','clickhouse-init','/docker-entrypoint-initdb.d')
c=container('clickhouse','clickhouse/clickhouse-server:24.8',[env('CLICKHOUSE_DB','risk_dwh'),env('CLICKHOUSE_USER','risk'),secret('CLICKHOUSE_PASSWORD','ch-password'),env('CLICKHOUSE_DEFAULT_ACCESS_MANAGEMENT','1')],[8123,9000],resources('200m','512Mi','2','2Gi'));c['volumeMounts']=[m];c['readinessProbe']={'httpGet':{'path':'/ping','port':8123},'periodSeconds':5};c['livenessProbe']={'httpGet':{'path':'/ping','port':8123},'initialDelaySeconds':60,'periodSeconds':10};state('clickhouse',c,'10Gi','/var/lib/clickhouse',[v]);add('v1','Service','clickhouse',spec={'selector':{'app':'clickhouse'},'ports':[{'name':'http','port':8123},{'name':'native','port':9000}]})
kafkaenv={'KAFKA_NODE_ID':'1','KAFKA_PROCESS_ROLES':'broker,controller','KAFKA_LISTENERS':'PLAINTEXT://:9092,CONTROLLER://:9093','KAFKA_ADVERTISED_LISTENERS':'PLAINTEXT://kafka:9092','KAFKA_CONTROLLER_LISTENER_NAMES':'CONTROLLER','KAFKA_LISTENER_SECURITY_PROTOCOL_MAP':'CONTROLLER:PLAINTEXT,PLAINTEXT:PLAINTEXT','KAFKA_CONTROLLER_QUORUM_VOTERS':'1@localhost:9093','KAFKA_OFFSETS_TOPIC_REPLICATION_FACTOR':'1','KAFKA_TRANSACTION_STATE_LOG_REPLICATION_FACTOR':'1','KAFKA_TRANSACTION_STATE_LOG_MIN_ISR':'1','KAFKA_GROUP_INITIAL_REBALANCE_DELAY_MS':'0','KAFKA_LOG_DIRS':'/var/lib/kafka/data','KAFKA_HEAP_OPTS':'-Xms256m -Xmx512m','KAFKA_AUTO_CREATE_TOPICS_ENABLE':'false','CLUSTER_ID':'MkU3OEVBNTcwNTJENDM2Qk'}
c=container('kafka','apache/kafka:3.7.2',[env(k,v) for k,v in kafkaenv.items()],[9092],resources('200m','512Mi','2','1500Mi'));c['readinessProbe']={'tcpSocket':{'port':9092},'periodSeconds':5};c['livenessProbe']={'tcpSocket':{'port':9092},'initialDelaySeconds':60,'periodSeconds':10};state('kafka',c,'5Gi','/var/lib/kafka/data',other={'securityContext':{'fsGroup':1000}});service('kafka',9092)
heartbeat=['python','-c','import os,time; assert time.time()-os.stat("/tmp/heartbeat").st_mtime < 100']
for role,name,rep,pin in [('generator','transaction-generator',1,True),('connector','postgres-to-kafka',1,True),('consumer','consumer',4,False),('metrics','risk-metrics',1,True)]:
    c=container(role,'risk-demo/app:2.2' if role=='generator' else 'risk-demo/app:2.0',[env('ROLE',role),*pg]+([env('EVENTS_PER_TICK','1'),env('GENERATOR_INTERVAL','5')] if role=='generator' else []),[8000] if role=='metrics' else None,resources('50m','64Mi','500m','256Mi'));c['readinessProbe']=probe(heartbeat,0,5,2);c['livenessProbe']=probe(heartbeat,20,10,3);c['startupProbe']=probe(heartbeat,0,5,60)
    other=None
    if role=='consumer':other={'nodeSelector':{'kubernetes.io/hostname':'risk-worker'},'topologySpreadConstraints':[{'maxSkew':1,'topologyKey':'kubernetes.io/hostname','whenUnsatisfiable':'ScheduleAnyway','labelSelector':{'matchLabels':{'app':'consumer'}}}], 'tolerations':[{'key':'node.kubernetes.io/not-ready','operator':'Exists','effect':'NoExecute','tolerationSeconds':30},{'key':'node.kubernetes.io/unreachable','operator':'Exists','effect':'NoExecute','tolerationSeconds':30}]}
    deploy(name,c,rep,pin,other=other)
service('risk-metrics',8000)
c=container('spark','risk-demo/spark:2.0',[*pg,*ch],[ ],resources('200m','768Mi','2','1800Mi'));hb=['python3','-c','import os,time; assert time.time()-os.stat("/tmp/heartbeat").st_mtime < 120'];c['startupProbe']=probe(hb,0,10,60);c['readinessProbe']=probe(hb,0,10);c['livenessProbe']=probe(hb,0,15);deploy('spark-aggregator',c,pin=False,other={'nodeSelector':{'kubernetes.io/hostname':'risk-worker'}})
add('policy/v1','PodDisruptionBudget','consumer',spec={'minAvailable':1,'selector':{'matchLabels':{'app':'consumer'}}})
# Namespace-scoped install; ClusterRole allows the state observer to read nodes and selected objects.
add('v1','ServiceAccount','kube-state-metrics')
add('rbac.authorization.k8s.io/v1','ClusterRole','risk-kube-state-metrics',rules=[{'apiGroups':[''],'resources':['nodes','pods'],'verbs':['list','watch']},{'apiGroups':['apps'],'resources':['deployments'],'verbs':['list','watch']}])
add('rbac.authorization.k8s.io/v1','ClusterRoleBinding','risk-kube-state-metrics',roleRef={'apiGroup':'rbac.authorization.k8s.io','kind':'ClusterRole','name':'risk-kube-state-metrics'},subjects=[{'kind':'ServiceAccount','name':'kube-state-metrics','namespace':'risk'}])
c=container('ksm','registry.k8s.io/kube-state-metrics/kube-state-metrics:v2.15.0',ports=[8080],rs=resources('50m','64Mi','300m','256Mi'));c['args']=['--resources=nodes,pods,deployments'];deploy('kube-state-metrics',c,other={'serviceAccountName':'kube-state-metrics'});service('kube-state-metrics',8080)
v,m=configvol('config','prometheus-config','/etc/prometheus');c=container('prometheus','prom/prometheus:v3.2.1',ports=[9090],rs=resources('100m','128Mi','1','768Mi'));c['args']=['--config.file=/etc/prometheus/prometheus.yml','--storage.tsdb.path=/prometheus','--storage.tsdb.retention.time=7d'];c['volumeMounts']=[m];state('prometheus',c,'3Gi','/prometheus',[v],{'securityContext':{'fsGroup':65534}});service('prometheus',9090,nodeport=30900)
vs=[];ms=[]
for name,cm,path in [('datasources','grafana-datasources','/etc/grafana/provisioning/datasources'),('provider','grafana-provider','/etc/grafana/provisioning/dashboards'),('dashboards','grafana-dashboards','/var/lib/risk-dashboards')]:
    v,m=configvol(name,cm,path);vs.append(v);ms.append(m)
c=container('grafana','grafana/grafana:11.6.0',[env('GF_SECURITY_ADMIN_USER','admin'),secret('GF_SECURITY_ADMIN_PASSWORD','grafana-password'),secret('PG_PASSWORD','pg-password'),env('GF_USERS_ALLOW_SIGN_UP','false')],[3000],resources('100m','128Mi','1','768Mi'));c['volumeMounts']=ms;c['readinessProbe']={'httpGet':{'path':'/api/health','port':3000},'periodSeconds':5};state('grafana',c,'2Gi','/var/lib/grafana',vs,{'securityContext':{'fsGroup':472}});service('grafana',3000,nodeport=30300)
(root/'k8s'/'workloads.yaml').write_text(yaml.safe_dump_all(objs,sort_keys=False,allow_unicode=True))
