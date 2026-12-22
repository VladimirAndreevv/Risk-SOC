import json,sys,unittest
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'app'))
from rules import score
class Tests(unittest.TestCase):
    def test_normal(self):self.assertEqual(score({'amount':1000,'currency':'RUB','velocity':1,'new_device':False})[0],10)
    def test_large(self):self.assertEqual(score({'amount':50001,'currency':'RUB'})[0],85)
    def test_velocity(self):self.assertEqual(score({'amount':1000,'currency':'RUB','velocity':6})[0],90)
    def test_device(self):self.assertEqual(score({'amount':1000,'currency':'RUB','new_device':True})[0],65)
    def test_foreign(self):self.assertEqual(score({'amount':1000,'currency':'USD'})[0],50)
    def test_multiple(self):self.assertEqual(score({'amount':90000,'currency':'USD','new_device':True,'velocity':9})[0],100)
    def test_dashboards(self):
        for p in (root/'grafana').glob('*.json'):
            d=json.loads(p.read_text());panels=d['panels'];self.assertEqual(len(panels),len({x['id'] for x in panels}));self.assertTrue(all(x['targets'] for x in panels))
            for i,a in enumerate(panels):
                x=a['gridPos'];self.assertLessEqual(x['x']+x['w'],24)
                for b in panels[i+1:]:
                    y=b['gridPos'];self.assertFalse(x['x']<y['x']+y['w'] and y['x']<x['x']+x['w'] and x['y']<y['y']+y['h'] and y['y']<x['y']+x['h'])
    def test_scoring_thresholds(self):
        self.assertEqual(score({'amount':50000,'currency':'RUB','velocity':5}), (10,'Обычная операция',3))
        self.assertEqual(score({'amount':50001,'currency':'RUB','new_device':True})[0],90)
    def test_manifest_matches_demo(self):
        import yaml
        objects=list(yaml.safe_load_all((root/'k8s'/'workloads.yaml').read_text()))
        dep={x['metadata']['name']:x['spec'] for x in objects if x['kind']=='Deployment'}
        sts={x['metadata']['name']:x['spec'] for x in objects if x['kind']=='StatefulSet'}
        self.assertEqual(sum(x['replicas'] for x in [*dep.values(),*sts.values()]),14)
        self.assertEqual(dep['consumer']['replicas'],4)
        self.assertEqual(dep['spark-aggregator']['replicas'],1)
        for name in ('consumer','spark-aggregator'):
            self.assertEqual(dep[name]['template']['spec']['nodeSelector'],{'kubernetes.io/hostname':'risk-worker'})
        c=dep['transaction-generator']['template']['spec']['containers'][0]
        env={x['name']:x.get('value') for x in c['env']}
        self.assertEqual(c['image'],'risk-demo/app:2.2')
        self.assertEqual((env['EVENTS_PER_TICK'],env['GENERATOR_INTERVAL']),('1','5'))
        self.assertFalse(any(x['kind']=='Secret' for x in objects))
        for x in [*dep.values(),*sts.values()]:
            for c in x['template']['spec']['containers']:
                for e in c.get('env',[]):
                    if 'PASSWORD' in e['name']:
                        self.assertIn('secretKeyRef',e['valueFrom'])
    def test_publication_assets(self):
        import re
        self.assertEqual(len(list((root/'docs'/'screenshots').glob('*.webp'))),18)
        for p in root.rglob('*.md'):
            for link in re.findall(r'\]\(([^)]+)\)',p.read_text()):
                if '://' not in link and not link.startswith('#'):
                    self.assertTrue((p.parent/link.split('#')[0]).exists(),f'{p}: {link}')
if __name__=='__main__':unittest.main(verbosity=2)
